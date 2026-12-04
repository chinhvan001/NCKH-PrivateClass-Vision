"""Trang Báo cáo (Web c8ca9504): GET /api/v1/reports gom nhận xét theo lớp và học sinh."""

from datetime import datetime, timedelta, timezone

from repositories.report_repository import ReportRepository

VN = timezone(timedelta(hours=7))


def test_reports_are_grouped_by_class_with_the_most_reported_class_flagged(client, db, admin):
    ReportRepository.invalidate_cache()
    db.document("teachers/t1").set({"full_name": "Cô Lan"})
    db.document("teachers/t2").set({"full_name": "Thầy Nam"})
    db.document("classes/c1").set({"class_name": "10A1", "teacher_id": "t1"})
    db.document("classes/c2").set({"class_name": "10A2", "teacher_id": "t2"})
    db.document("classes/c3").set({"class_name": "10A3", "teacher_id": "t2"})  # chưa có học sinh: vẫn là một lớp
    db.document("classes/old").set({"class_name": "9A9", "status": "inactive"})  # lớp đã xóa
    db.document("students/an").set({"full_name": "An", "class_id": "c1", "birthday": "2010-05-15", "gender": "Nam"})
    db.document("students/binh").set({"full_name": "Bình", "class_id": "c1"})
    db.document("students/chi").set({"full_name": "Chi", "class_id": "c2"})
    db.document("students/dung").set({"full_name": "Dũng", "class_id": ""})  # chưa phân lớp
    # Ghế cũ của An ở lớp khác: students.class_id quyết định lớp
    db.document("classes/c2").update({"seat_map": {"S01": {"student_id": "an"}}})
    db.document("sessions/s1").set({
        "class_id": "c1", "teacher_id": "t1", "subject": "Toán", "period": 2,
        "session_date": datetime(2026, 11, 28, tzinfo=VN),
        "start_time": datetime(2026, 11, 28, 7, 55, tzinfo=VN), "end_time": datetime(2026, 11, 28, 8, 40, tzinfo=VN),
    })
    db.document("session_seats/s1").set({"monitored_students": {
        "S01": {"student_id": "an", "note": "Hay nói chuyện"},
        "S02": {"student_id": "binh", "note": "Ngủ gật"},
    }})
    db.document("sessions/s2").set({"class_id": "c2", "teacher_id": "t2", "subject": "Văn", "session_date": "2026-11-27"})
    db.document("session_seats/s2").set({"monitored_students": {"S01": {"student_id": "chi", "note": "Quên vở"}}})

    data = client.get("/api/v1/reports", headers=admin).get_json()
    assert len(data["data"]) >= 4  # danh sách phẳng của trang cũ vẫn còn
    classes = {group["class_id"]: group for group in data["classes"]}
    # Lớp nhiều nhận xét trước rồi theo tên; lớp đã xóa không có; học sinh chưa phân lớp chỉ hiện khi có nhận xét
    assert list(classes) == ["c1", "c2", "c3"]

    c1 = classes["c1"]
    assert (c1["class_name"], c1["teacher_name"], c1["student_count"], c1["report_count"]) == ("10A1", "Cô Lan", 2, 2)
    assert c1["is_warning"] and not classes["c2"]["is_warning"]
    an = next(student for student in c1["students"] if student["student_id"] == "an")
    assert (an["birthday"], an["gender"], an["report_count"]) == ("2010-05-15", "Nam", 1)
    note = an["reports"][0]
    assert (note["teacher_name"], note["subject"], note["period"]) == ("Cô Lan", "Toán", "Tiết 2")
    assert (note["session_date"], note["start_time"], note["end_time"], note["content"]) == (
        "2026-11-28", "07:55", "08:40", "Hay nói chuyện")  # giờ Việt Nam, không phải UTC
    assert classes["c3"]["student_count"] == 0
    assert all(student["full_name"] != "Dũng" for group in data["classes"] for student in group["students"])

    stats = data["stats"]
    assert (stats["total_reports"], stats["total_classes"], stats["classes_with_reports"],
            stats["students_with_reports"]) == (3, 3, 2, 3)
    assert stats["most_reported_classes"] == [
        {"class_id": "c1", "class_name": "10A1", "report_count": 2, "students_with_reports": 2}]
