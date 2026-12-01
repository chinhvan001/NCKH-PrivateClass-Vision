"""Script đưa dữ liệu về sơ đồ đã chốt (jobs/migrate_schema.py) trên các kiểu dữ liệu cũ thấy ở Firestore thật."""

from datetime import datetime, timedelta, timezone

from jobs import migrate_schema

SECRET_URL = "rtsp://admin:matkhau@192.168.1.103:554/stream"


def seed(db):
    db.document("classrooms/room-301").set(
        {"classroom_name": "301", "camera_name": "Camera 201", "ip_address": "192.168.1.219", "rtsp_port": "554"}
    )
    db.document("cameras/p302").set({"camera_name": "supernatural\n\n", "room_name": "Phòng 302", "rtsp_url": SECRET_URL})
    db.document("camera_configs/Camera 201").set({"class_id": "c1", "source": SECRET_URL})
    seat_map = {"S01": {"row": 1, "column": 1, "student_id": "an"}}
    db.document("classes/c1").set(
        {"class_name": "11B2", "row_count": 2, "column_count": 2, "seat_map": seat_map, "seatmap": {"x": {"1": 1}}}
    )
    db.document("classes/broken").set({"seat_map": seat_map})
    db.document("sessions/old").set({
        "class_id": "c1",
        "status": "completed",
        "session_date": datetime(2026, 10, 14, 17, 0, tzinfo=timezone.utc),  # 15/10 giờ Việt Nam
        "end_time": datetime(2026, 10, 15, 1, 45, tzinfo=timezone.utc),
        "aggregated_evaluation": {"S01": {"concentration": 5}},
        "day_of_week": None,
        "class_attention_score": 80.0,
        "monitored_students": {"S01": {"student_id": "an", "row": 1, "column": 1, "attention_score": 80}},
    })
    db.document("sessions/new").set({"class_id": "c1", "status": "completed", "session_date": "2026-10-20"})
    db.document("sessions/next").set({  # chưa học: chỉ ghế có ghi chú có bản của phụ huynh
        "class_id": "c1",
        "status": "scheduled",
        "session_date": "2026-12-01",
        "monitored_students": {
            "S01": {"student_id": "an", "is_present": True, "note": "Mang sách"},
            "S02": {"student_id": "binh", "is_present": True, "note": ""},
            "S03": {"student_id": "null", "row": 1, "column": 3, "is_present": False, "attention_score": 0.0},  # web cũ
        },
    })
    db.document("students/an/reports/old").set({"session_id": "old", "avg_concentration": 80})  # job báo cáo ghi
    db.document("sessions/moved").set({"class_id": "c1", "status": "scheduled", "session_date": "2026-12-02"})
    db.document("session_seats/moved").set({  # S02: học sinh giáo viên tự ghi vào map ghế
        "monitored_students": {"S01": {"student_id": "an"}, "S02": {"student_id": "binh"}},
    })
    db.document("session_rosters/new").set({"class_id": "c1", "seats": {"S01": "an"}, "report_count": 1})
    db.document("teachers/t1").set({"name": "Cô Ngân", "nphuongngan311@gmail.com": "x"})
    db.document("teachers/t2").set({"name": "Thầy Đạt", "birthday": datetime(1998, 1, 6, 17, 0, tzinfo=timezone.utc)})
    db.document("parents/p1").set({"name": "Phụ huynh", "e-mail": "ph@example.com", "birthday": "1980-01-01"})
    db.document("students/an").set({
        "full_name": "Nguyễn Văn An",
        "is_active": "true",
        "gender": "Nam",
        "birthday": datetime(2010, 5, 14, 17, 0, tzinfo=timezone.utc),  # 15/05 giờ Việt Nam, file nhập cũ
        "parent_id": "null",  # chuỗi giữ chỗ: chưa liên kết phụ huynh
    })
    db.document("students/binh").set({"full_name": "Bình", "birthday": "2010-06-01", "parent_id": "p1", "is_active": "paused"})
    db.document("enrollments/e1").set({"student_id": "an"})
    db.document("class_members/m1").set({"student_id": "an", "class_id": "c1", "status": "active"})
    db.document("session_evaluations/old_S01").set({"session_id": "old", "seat_id": "S01"})
    db.document("edge_nodes/CAM-1").set({"online": False})
    db.document("session_results/old").set({"camera_id": "CAM-1", "expire_at": datetime(2026, 10, 1, tzinfo=timezone.utc)})
    db.document("session_results/new").set({"class_id": "c1", "monitoring_status": "completed", "result_map": {}})


def test_dry_run_writes_nothing_and_apply_brings_the_data_to_the_agreed_diagram(db, capsys):
    seed(db)
    before = {path: dict(doc) for path, doc in db.docs.items()}
    migrate_schema.main([])
    out = capsys.readouterr().out
    assert db.docs == before
    assert "chưa ghi" in out and "matkhau" not in out and "Nguyễn" not in out  # chỉ ID và tên field

    migrate_schema.main(["--apply"])
    assert db.docs["cameras/Camera 201"] == {
        "camera_name": "Camera 201",
        "room_name": "301",
        "ip_address": "192.168.1.219",
        "rtsp_port": "554",
    }
    assert db.docs["cameras/p302"] == {"camera_name": "supernatural", "room_name": "Phòng 302"}
    assert db.docs["classes/c1"]["camera_id"] == "Camera 201" and "seatmap" not in db.docs["classes/c1"]
    assert db.docs["camera_configs/Camera 201"] == {"source": SECRET_URL}
    old = db.docs["sessions/old"]
    # Ngày giờ tiết dạng Timestamp giờ Việt Nam: đã là Timestamp thì giữ, chuỗi của web cũ thì đổi
    assert old["session_date"] == datetime(2026, 10, 14, 17, 0, tzinfo=timezone.utc)
    assert old["end_time"] == datetime(2026, 10, 15, 1, 45, tzinfo=timezone.utc)
    assert db.docs["sessions/new"]["session_date"] == datetime(2026, 10, 20, tzinfo=timezone(timedelta(hours=7)))
    assert db.docs["teachers/t2"]["birthday"] == "1998-01-07"  # Timestamp 00:00 giờ Việt Nam -> ngày lịch
    assert not {"aggregated_evaluation", "day_of_week"} & set(old)
    # map ghế rời document tiết (phụ huynh đọc được document tiết); điểm cả lớp vẫn ở tiết
    assert "monitored_students" not in old and old["class_attention_score"] == 80.0
    assert db.docs["session_seats/old"]["monitored_students"]["S01"]["attention_score"] == 80
    assert db.docs["session_seats/next"]["monitored_students"]["S02"]["student_id"] == "binh"
    assert db.docs["session_seats/next"]["monitored_students"]["S03"] == {"student_id": None, "row": 1, "column": 3}
    # student_ids theo seat_map của lớp (chưa chốt), không theo map ghế giáo viên sửa được
    assert db.docs["session_seats/next"]["student_ids"] == ["an"]
    assert db.docs["session_seats/moved"]["student_ids"] == ["an"]  # chuyển trước khi có student_ids
    record = db.docs["students/an/reports/old"]  # tiết đã học: bản của phụ huynh, giữ điểm job đã ghi
    assert {key: record[key] for key in ("session_id", "class_id", "attention_score", "avg_concentration")} == {
        "session_id": "old", "class_id": "c1", "attention_score": 80, "avg_concentration": 80
    }
    assert db.docs["students/an/reports/next"]["note"] == "Mang sách" and "is_present" in db.docs["students/an/reports/next"]
    assert "students/binh/reports/next" not in db.docs and "monitored_students" not in db.docs["sessions/next"]
    assert db.docs["sessions/new/monitored_students/S01"] == {"student_id": "an", "row": 1, "column": 1}
    assert db.docs["sessions/new"]["report_count"] == 1 and "session_rosters/new" not in db.docs
    assert db.docs["teachers/t1"] == {"name": "Cô Ngân"}
    assert db.docs["parents/p1"] == {"name": "Phụ huynh", "email": "ph@example.com", "birthday": "1980-01-01"}
    assert db.docs["students/an"]["is_active"] is True
    assert (db.docs["students/an"]["birthday"], db.docs["students/an"]["parent_id"]) == ("2010-05-15", "")
    assert db.docs["students/binh"] == {"full_name": "Bình", "birthday": "2010-06-01", "parent_id": "p1", "is_active": "paused"}
    # tiết đã kết thúc mà chưa có báo cáo: job báo cáo sẽ tạo
    assert old["reports_at"] is None and db.docs["sessions/new"]["reports_at"] is None
    # dữ liệu thử camera AI ghi Firestore trước edge-data/: xóa; bản job báo cáo ghi cho app: giữ
    assert not {"session_evaluations/old_S01", "edge_nodes/CAM-1", "session_results/old"} & set(db.docs)
    assert "session_results/new" in db.docs
    assert "classrooms/room-301" in db.docs and "enrollments/e1" in db.docs  # app vẫn đọc: không xóa

    changes, review = migrate_schema.plan()
    assert changes == []  # chạy lại không còn gì để sửa
    assert any("classes/broken" in item for item in review)
    assert any(item.startswith("enrollments: 1 document cũ") for item in review)
    assert not any(item.startswith(("class_members", "parents/p1", "students", "session_evaluations")) for item in review)
