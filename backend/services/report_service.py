from repositories.report_repository import ReportRepository

class ReportService:
    @staticmethod
    def _vn_first_name_key(full_name):
        parts = str(full_name or "").strip().split()
        first = parts[-1].lower() if parts else "zzz"
        return (first, str(full_name or "").strip().lower())

    @staticmethod
    def get_reports_overview(query_params):
        force_refresh = str((query_params or {}).get("refresh", "")).lower() in ("1", "true")
        raw_reports = ReportRepository.get_all_reports(force_refresh=force_refresh)
        meta = ReportRepository.get_cached_meta()
        classes_meta = meta.get("classes_meta", {})
        students_map = meta.get("students_map", {})

        # Gom nhóm nhận xét theo học sinh
        notes_by_student = {}
        subject_stats = {}
        total_notes = 0
        for r in raw_reports:
            if r.get("type") != "student_note" or not r.get("has_note"):
                continue
            total_notes += 1
            subj = r.get("subject", "Khác")
            subject_stats[subj] = subject_stats.get(subj, 0) + 1
            sid = str(r.get("student_id") or "")
            if sid:
                notes_by_student.setdefault(sid, []).append({
                    "id": r.get("id"),
                    "session_id": r.get("session_id"),
                    "seat_id": r.get("seat_id"),
                    "student_id": sid,
                    "student_name": r.get("student_name", ""),
                    "teacher_name": r.get("teacher_name", "Giáo viên"),
                    "subject": r.get("subject", "---"),
                    "period": r.get("period", "—"),
                    "session_date": r.get("session_date") or r.get("created_at") or "",
                    "start_time": r.get("start_time", ""),
                    "end_time": r.get("end_time", ""),
                    "content": r.get("content", ""),
                })

        # Sắp xếp nhận xét mới nhất lên đầu cho mỗi học sinh
        for sid, items in notes_by_student.items():
            items.sort(key=lambda x: (x.get("session_date", ""), x.get("start_time", "")), reverse=True)

        # Gom học sinh theo lớp
        class_buckets = {}
        for cid, cinfo in classes_meta.items():
            if cinfo.get("status") == "inactive":
                continue
            class_buckets[cid] = {
                "class_id": cid,
                "class_name": cinfo.get("class_name", "Chưa rõ"),
                "teacher_name": cinfo.get("teacher_name", "Chưa phân công"),
                "school_year": cinfo.get("school_year", ""),
                "students": [],
            }

        unassigned_students = []
        for sid, smeta in students_map.items():
            if smeta.get("is_active") is False or smeta.get("status") == "Đã thôi học":
                continue
            st_notes = notes_by_student.get(sid, [])
            st_entry = {
                "student_id": sid,
                "full_name": smeta.get("full_name", "Chưa rõ"),
                "gender": smeta.get("gender", ""),
                "birthday": smeta.get("birthday", ""),
                "report_count": len(st_notes),
                "has_reports": len(st_notes) > 0,
                "latest_report": st_notes[0] if st_notes else None,
                "reports": st_notes,
            }
            cid = smeta.get("class_id", "")
            if cid and cid in class_buckets:
                class_buckets[cid]["students"].append(st_entry)
            elif len(st_notes) > 0:
                unassigned_students.append(st_entry)

        if unassigned_students:
            class_buckets["__unassigned__"] = {
                "class_id": "",
                "class_name": "Chưa phân lớp",
                "teacher_name": "—",
                "school_year": "",
                "students": unassigned_students,
            }

        classes_summary = []
        max_report_count = 0
        for bucket in class_buckets.values():
            bucket["students"].sort(
                key=lambda s: (-s["report_count"], ReportService._vn_first_name_key(s["full_name"]))
            )
            report_count = sum(s["report_count"] for s in bucket["students"])
            students_with_reports = sum(1 for s in bucket["students"] if s["report_count"] > 0)
            if report_count > max_report_count:
                max_report_count = report_count
            classes_summary.append({
                "class_id": bucket["class_id"],
                "class_name": bucket["class_name"],
                "teacher_name": bucket["teacher_name"],
                "school_year": bucket["school_year"],
                "student_count": len(bucket["students"]),
                "students_with_reports": students_with_reports,
                "report_count": report_count,
                "students": bucket["students"],
            })

        # Đánh dấu cảnh báo cho lớp có nhiều báo cáo nhất (khi > 0)
        most_reported_classes = []
        for cls_item in classes_summary:
            is_top_warning = max_report_count > 0 and cls_item["report_count"] == max_report_count
            cls_item["is_warning"] = is_top_warning
            if is_top_warning:
                most_reported_classes.append({
                    "class_id": cls_item["class_id"],
                    "class_name": cls_item["class_name"],
                    "report_count": cls_item["report_count"],
                    "students_with_reports": cls_item["students_with_reports"],
                })

        # Sắp xếp lớp có nhiều báo cáo nhất lên đầu, sau đó theo tên lớp
        classes_summary.sort(key=lambda c: (-c["report_count"], c["class_name"]))

        return {
            "success": True,
            "stats": {
                "total": total_notes,
                "total_reports": total_notes,
                "total_classes": len(classes_summary),
                "classes_with_reports": sum(1 for c in classes_summary if c["report_count"] > 0),
                "students_with_reports": len(notes_by_student),
                "most_reported_classes": most_reported_classes,
                "subjects": subject_stats,
            },
            "classes": classes_summary,
            "data": raw_reports,
        }

    @staticmethod
    def create_report(data):
        student_id = data.get('student_id')
        content = data.get('content')
        if not student_id or not content:
            return {"success": False, "error": "Thiếu học sinh hoặc nội dung báo cáo"}
            
        report_data = {
            "content": content,
            "session_id": data.get('session_id', ''),
            "created_by": data.get('teacher_id', '')
        }
        
        new_id = ReportRepository.create_report(student_id, report_data)
        return {"success": True, "id": new_id, "message": "Tạo báo cáo thành công"}

    @staticmethod
    def update_report(student_id, report_id, data):
        success = ReportRepository.update_report(student_id, report_id, data)
        if not success:
            return {"success": False, "error": "Cập nhật báo cáo thất bại"}
        return {"success": True, "message": "Cập nhật báo cáo thành công"}

    @staticmethod
    def delete_report(student_id, report_id):
        success = ReportRepository.delete_report(student_id, report_id)
        if not success:
            return {"success": False, "error": "Xóa báo cáo thất bại"}
        return {"success": True, "message": "Xóa báo cáo thành công"}


# ============================================================
# Hàm tạo báo cáo phụ huynh từ dữ liệu Camera AI (UC03)
# Được thêm vào khi sync từ Test workspace
# Dùng bởi jobs/parent_reports.py và jobs/scoring_worker.py
# ============================================================
from collections import Counter
from datetime import timedelta

from routes.test_helpers import commit_writes, db, server_timestamp
from services import monitoring_service, scoring_service


_LOOKBACK_DAYS = 7


def _report_level(score):
    if score >= 80.0:
        return "good"
    if score >= 70.0:
        return "stable"
    return "attention"


def _report_usable(evaluation):
    score = evaluation.get("avg_concentration")
    observed = evaluation.get("observed_sec")
    return (
        isinstance(score, (int, float))
        and isinstance(observed, int)
        and observed >= 60
        and isinstance(evaluation.get("session_id"), str)
    )


def build_session_reports(session_id, force=False):
    """Ghi báo cáo của tiết cho từng học sinh có dữ liệu.
    Trả số báo cáo đã ghi, hoặc None khi chưa tạo được:
    tiết chưa kết thúc, hoặc camera AI chưa chốt kết quả
    (force=True thì không chờ)."""
    session_doc = db.collection("sessions").document(session_id).get()
    session = (session_doc.to_dict() or {}) if session_doc.exists else {}
    if session.get("status") != "completed":
        return None
    status = monitoring_service.data_status(session, monitoring_service.result_status(session_id))
    if status == "pending" and not force:
        return None

    class_id = session.get("class_id")
    class_doc = db.collection("classes").document(class_id).get() if class_id else None
    class_data = (class_doc.to_dict() or {}) if class_doc and class_doc.exists else {}
    seats = monitoring_service.roster_data(session_id)
    if seats is None:
        monitoring_service.freeze_roster(session_id, class_data)
        seats = monitoring_service.seat_assignments(class_data)

    evaluations = {}
    for doc in db.collection("session_evaluations").where("session_id", "==", session_id).stream():
        evaluation = doc.to_dict() or {}
        evaluations[evaluation.get("seat_id")] = evaluation

    if not evaluations:
        windows = [
            d.to_dict()
            for d in db.collection("session_windows").where("session_id", "==", session_id).stream()
            if d.to_dict()
        ]
        if windows:
            _, evals = scoring_service.compute_session_scores(windows)
            evaluations = evals

    alerts = Counter()
    for doc in db.collection("sessions").document(session_id).collection("alerts").stream():
        alert = doc.to_dict() or {}
        alerts[(alert.get("seat_id"), alert.get("type"))] += 1

    writes = []
    for seat, student_id in seats.items():
        evaluation = evaluations.get(seat)
        if evaluation is None or not _report_usable(evaluation):
            continue
        report = {
            "session_id": session_id,
            "class_id": class_id,
            "class_name": class_data.get("class_name", ""),
            "subject": session.get("subject", ""),
            "session_date": session.get("session_date"),
            "start_time": session.get("start_time"),
            "end_time": session.get("end_time"),
            "avg_concentration": evaluation["avg_concentration"],
            "level": _report_level(evaluation["avg_concentration"]),
            "observed_min": round(evaluation["observed_sec"] / 60),
            "alerts": {
                alert_type: alerts[(seat, alert_type)]
                for alert_type in monitoring_service.ALERT_TYPES
            },
            "partial": status != "complete",
            "created_at": server_timestamp(),
        }
        report_ref = (
            db.collection("students").document(student_id).collection("reports").document(session_id)
        )
        writes.append((report_ref, report))

    commit_writes(writes)
    db.collection("sessions").document(session_id).update(
        {"reports_at": server_timestamp(), "report_count": len(writes)}
    )
    return len(writes)


def build_pending_reports():
    """Tạo báo cáo cho các tiết kết thúc trong _LOOKBACK_DAYS ngày qua mà
    chưa có. Trả {session_id: số báo cáo}."""
    since = monitoring_service.utc_now() - timedelta(days=_LOOKBACK_DAYS)
    built = {}
    for doc in db.collection("sessions").where("ended_at", ">=", since).stream():
        if "reports_at" in (doc.to_dict() or {}):
            continue
        count = build_session_reports(doc.id)
        if count is not None:
            built[doc.id] = count
    return built
