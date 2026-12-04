"""Báo cáo cho phụ huynh (UC03): students/{student_id}/reports/{session_id}.

Job jobs/parent_reports.py gọi build_pending_reports() định kỳ: tiết kết thúc mang reports_at = null (web và job ghi
lúc kết thúc), job chỉ đọc các tiết đó, tạo báo cáo một lần khi camera AI đã chốt kết quả, rồi ghi reports_at và
report_count. Mỗi lượt chỉ đọc tiết còn chờ, không đọc lại các tiết đã xong (hạn mức đọc Firestore).
Một báo cáo chỉ có thông tin tiết học và kết quả của chính học sinh đó, không có seat_id hay học sinh khác. Mọi học
sinh có ghế trong tiết đều có báo cáo (có mặt, ghi chú: app phụ huynh đọc ở đây, không đọc map ghế của tiết); học sinh
có điểm từ camera AI có thêm điểm, mức và cảnh báo.
"""

import threading
import time
from collections import Counter

from repositories.report_repository import ReportRepository
from routes.test_helpers import commit_writes, db, server_timestamp
from services import edge_store, monitoring_service, scoring_service
from services.evaluation_service import level, usable

PENDING = None  # reports_at của tiết đã kết thúc mà chưa tạo báo cáo


class ReportService:
    @staticmethod
    def _vn_first_name_key(full_name):
        parts = str(full_name or "").strip().split()
        first = parts[-1].lower() if parts else "zzz"
        return (first, str(full_name or "").strip().lower())

    @staticmethod
    def get_reports_overview(query_params):
        """Danh sách nhận xét (data, trang cũ) và bản gom theo lớp (classes, trang Báo cáo). refresh=1 bỏ qua cache
        30 giây của repository."""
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


def build_session_reports(session_id, force=False):
    """Ghi báo cáo của tiết cho từng học sinh có dữ liệu. Trả số báo cáo đã ghi, hoặc None khi chưa tạo
    được: tiết chưa kết thúc, hoặc camera AI chưa chốt kết quả (force=True thì không chờ)."""
    session_doc = db.collection("sessions").document(session_id).get()
    session = (session_doc.to_dict() or {}) if session_doc.exists else {}
    if session.get("status") != "completed":
        return None
    status = monitoring_service.data_status(session, monitoring_service.result_status(session_id))
    if status == "pending" and not force:
        return None
    if status == "no_data":
        # Camera AI không ghi gì cho tiết (camera hỏng, edge node tắt): không biết ai có mặt nên không đánh vắng ai
        db.collection("sessions").document(session_id).update({"reports_at": server_timestamp(), "report_count": 0})
        return 0

    class_id = session.get("class_id")
    class_doc = db.collection("classes").document(class_id).get() if class_id else None
    class_data = (class_doc.to_dict() or {}) if class_doc and class_doc.exists else {}
    # Map ghế đọc trước khi chốt: chốt lại làm mới map theo sơ đồ lớp, mất điểm danh giáo viên đã lưu
    roster = monitoring_service.seats_of(session_id, session)
    seats = monitoring_service.roster_data(session_id)
    if seats is None:  # tiết bắt đầu trước khi có bản chốt: chốt sơ đồ hiện tại để báo cáo tạo lại vẫn như cũ
        monitoring_service.freeze_roster(session_id, class_data)
        seats = monitoring_service.seat_assignments(class_data)
    evaluations = {evaluation.get("seat_id"): evaluation for evaluation in edge_store.evaluations(session_id)}
    if not evaluations:
        windows = edge_store.windows(session_id)
        if windows:
            _, evaluations = scoring_service.compute_session_scores(windows)
    if not any(usable(evaluation) for evaluation in evaluations.values()):
        # Camera AI không thấy ai đủ lâu (camera hỏng ngay đầu tiết, bấm Bắt đầu rồi Kết thúc nhầm): như không có
        # dữ liệu, không đánh vắng cả lớp
        db.collection("sessions").document(session_id).update({"reports_at": server_timestamp(), "report_count": 0})
        return 0
    alerts = Counter((alert.get("seat_id"), alert.get("type")) for alert in edge_store.alerts(session_id))

    # App giáo viên: điền có mặt và điểm vào map ghế của tiết (session_seats), và session_results cho màn điểm danh.
    # Giáo viên đã điểm danh trên app (app ghi present_student) thì có mặt theo giáo viên, camera AI chỉ cho điểm.
    teacher_attendance = session.get("present_student") is not None
    live = (edge_store.result(session_id) or {}).get("result_map") or {}
    writes, result_map, scores = [], {}, []
    for seat, student_id in seats.items():
        evaluation = evaluations.get(seat)
        seen = evaluation is not None and usable(evaluation)  # không: vắng, ngoài khung hình hoặc chỉ đi ngang qua
        entry = dict(roster.get(seat) or {})
        entry["student_id"] = student_id
        present = entry.get("is_present") is True if teacher_attendance else seen
        score = evaluation["avg_concentration"] if present and seen else None
        entry["is_present"] = present
        if score is not None or not present:  # có mặt mà camera không có điểm: giữ điểm đang có
            entry.update({"attention_score": score, "is_attention": bool(score is not None and score >= 70)})
        roster[seat] = entry
        seat_status = live.get(seat, {}).get("status", "focused") if present else "absent"
        result_map[seat] = {"student_id": student_id, "status": seat_status}
        report = monitoring_service.parent_record(session_id, session, entry)
        report_ref = db.collection("students").document(student_id).collection("reports").document(session_id)
        writes.append((report_ref, report))
        if score is None:
            continue  # chỉ có mặt và ghi chú, không có điểm
        scores.append(score)
        report.update({
            "class_name": class_data.get("class_name", ""),
            "subject": session.get("subject", ""),
            "session_date": session.get("session_date"),
            "start_time": session.get("start_time"),
            "end_time": session.get("end_time"),
            "avg_concentration": evaluation["avg_concentration"],
            "level": level(evaluation["avg_concentration"]),
            "observed_min": round(evaluation["observed_sec"] / 60),
            "alerts": {alert_type: alerts[(seat, alert_type)] for alert_type in monitoring_service.ALERT_TYPES},
            "partial": status != "complete",  # tiết bị gián đoạn: điểm chỉ phản ánh một phần tiết
            "created_at": server_timestamp(),
        })

    writes.append((monitoring_service.seats_ref(session_id), monitoring_service.seat_document(roster, seats.values())))
    writes.append((db.collection("session_results").document(session_id), {
        "session_id": session_id,
        "class_id": class_id,
        "captured_at": session.get("ended_at") or server_timestamp(),
        "monitoring_status": "completed" if status == "complete" else "incomplete",
        "result_map": result_map,
    }))
    commit_writes(writes)
    # report_count: số báo cáo có điểm. present_student: số có mặt cho thẻ tiết của app giáo viên (map ghế không còn
    # trong document tiết)
    update = {"reports_at": server_timestamp(), "report_count": len(scores)}
    if not teacher_attendance:
        update["present_student"] = sum(1 for seat in seats if roster[seat]["is_present"])
    if scores:  # app giáo viên: độ tập trung của cả lớp, trung bình các học sinh có mặt
        update["class_attention_score"] = round(sum(scores) / len(scores), 1)
    if "monitored_students" in session:  # map kiểu cũ trong document tiết
        update["monitored_students"] = monitoring_service.DELETE_FIELD
    db.collection("sessions").document(session_id).update(update)
    return len(scores)


def build_when_final(session_id, wait_sec=90, poll_sec=3):
    """Tạo báo cáo ngay khi camera AI chốt kết quả (vài giây sau khi web kết thúc tiết), để phụ huynh và giáo viên
    không chờ job 10 phút/lần. Quá wait_sec chưa chốt (edge node tắt) thì để job làm. Trả số báo cáo hoặc None."""
    deadline = time.monotonic() + wait_sec
    while True:
        count = build_session_reports(session_id)
        if count is not None or time.monotonic() >= deadline:
            return count
        time.sleep(poll_sec)


def build_soon(session_id):
    """build_when_final trên thread nền: không giữ request kết thúc tiết. Lỗi thì job 10 phút/lần làm lại."""

    def run():
        try:
            build_when_final(session_id)
        except Exception as error:
            print("Build reports error:", session_id, type(error).__name__, error)

    threading.Thread(target=run, name=f"reports-{session_id}", daemon=True).start()


def build_pending_reports():
    """Tạo báo cáo cho các tiết đã kết thúc mà chưa có (reports_at = null). Trả {session_id: số báo cáo}."""
    built = {}
    for doc in db.collection("sessions").where("reports_at", "==", PENDING).stream():
        count = build_session_reports(doc.id)
        if count is not None:
            built[doc.id] = count
    return built
