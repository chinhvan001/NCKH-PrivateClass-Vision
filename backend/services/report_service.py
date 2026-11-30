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


NOTE_FIELDS = ("id", "session_id", "teacher_name", "subject", "period", "session_date", "start_time", "end_time",
               "content", "created_at")


def class_overview(rows, directory):
    """Nhận xét của giáo viên gom theo lớp cho trang Báo cáo: mỗi lớp (kể cả lớp chưa có học sinh) có học sinh, mỗi
    học sinh có các nhận xét của mình. rows: ReportRepository.get_all_reports (mỗi học sinh ít nhất một dòng).
    Lớp nhiều nhận xét nhất (có thể nhiều lớp bằng nhau) có is_warning."""
    classes = {
        class_id: {"class_id": class_id, "class_name": info["class_name"], "teacher_name": info["teacher_name"],
                   "students": {}}
        for class_id, info in directory.items()
    }
    for row in rows:
        if row.get("type") != "student_note" or not row.get("student_id"):
            continue  # sự cố hệ thống, góp ý: không thuộc học sinh nào
        class_id = row.get("class_id") or ""
        group = classes.setdefault(class_id, {
            "class_id": class_id, "class_name": row.get("current_class") or "Chưa phân lớp", "teacher_name": "",
            "students": {},
        })
        student = group["students"].setdefault(row["student_id"], {
            "student_id": row["student_id"], "full_name": row.get("student_name") or "Chưa rõ",
            "birthday": row.get("student_birthday") or "", "gender": row.get("student_gender") or "", "reports": [],
        })
        if row.get("has_note"):
            student["reports"].append({key: row.get(key) for key in NOTE_FIELDS})

    result = []
    for group in classes.values():
        students = sorted(group.pop("students").values(), key=lambda student: student["full_name"])
        for student in students:
            student["report_count"] = len(student["reports"])
        if not group["class_id"] and not students:
            continue
        result.append({
            **group,
            "teacher_name": group["teacher_name"] or "Chưa có",
            "student_count": len(students),
            "report_count": sum(student["report_count"] for student in students),
            "students_with_reports": sum(1 for student in students if student["report_count"]),
            "students": students,
        })
    top = max((group["report_count"] for group in result), default=0)
    for group in result:
        group["is_warning"] = top > 0 and group["report_count"] == top
    # Lớp chưa phân lớp xếp cuối
    return sorted(result, key=lambda group: (not group["class_id"], group["class_name"]))


class ReportService:
    @staticmethod
    def get_reports_overview(query_params):
        """Danh sách nhận xét (data, trang cũ) và bản gom theo lớp (classes, trang Báo cáo). refresh=1 bỏ qua cache
        30 giây của repository."""
        raw_reports = ReportRepository.get_all_reports(force_refresh=query_params.get("refresh") == "1")
        classes = class_overview(raw_reports, ReportRepository.get_class_directory())

        total = len(raw_reports)
        # Thống kê theo môn học
        subject_stats = {}
        for r in raw_reports:
            subj = r.get('subject', 'Khác')
            subject_stats[subj] = subject_stats.get(subj, 0) + 1

        named = [group for group in classes if group["class_id"]]
        return {
            "success": True,
            "stats": {
                "total": total,
                "subjects": subject_stats,
                "total_reports": sum(group["report_count"] for group in classes),
                "total_classes": len(named),
                "classes_with_reports": sum(1 for group in named if group["report_count"]),
                "students_with_reports": sum(group["students_with_reports"] for group in classes),
                "most_reported_classes": [
                    {key: group[key] for key in ("class_id", "class_name", "report_count", "students_with_reports")}
                    for group in classes if group["is_warning"]
                ],
            },
            "classes": classes,
            "data": raw_reports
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
