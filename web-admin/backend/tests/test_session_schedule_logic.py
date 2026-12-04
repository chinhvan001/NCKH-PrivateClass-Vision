"""
Unit tests cho logic quản lý lịch học (sessions) theo cấu trúc chuẩn:
1. Kiểm tra trùng lịch khi tạo session mới:
   - So sánh session_date và period / session_type
   - Hoặc giao nhau giữa start_time và end_time
   - Bỏ qua các session đã hủy (cancelled)
   - Chặn tạo mới và trả về thông báo lỗi: "Lớp {tên lớp} đã có môn học {subject} do giáo viên {tên giáo viên} dạy"
2. Gán sơ đồ chỗ ngồi & khởi tạo monitored_students (session_seats/{tiết}, không trong document tiết) theo class_id:
   - Đầy đủ các key vị trí ghế S01, S02, ...
   - Đầy đủ các trường con: student_id (None nếu ghế trống), row, column, attention_score (None: chưa chấm),
     is_attention, is_present, note ("")
   - Các trường cấp cao nhất của session đầy đủ như document mẫu (camera_id ghi lúc bắt đầu tiết)
3. Quản lý is_present, note và tính điểm chú ý khi kết thúc lớp:
   - note do giáo viên quản lý => không bị ghi đè khi kết thúc lớp; is_present theo giáo viên nếu giáo viên đã điểm
     danh trên app (present_student), không thì theo camera AI
   - Điểm từ đánh giá camera AI (edge-data, không phải Firestore) do job báo cáo điền sau khi camera AI chốt kết
     quả, kèm class_attention_score
"""

from datetime import datetime, timezone

from services import edge_store, monitoring_service, report_service


def test_conflict_detection_same_period_and_shift(client, db, admin):
    """Kiểm tra chặn tạo session mới khi trùng ngày, trùng tiết và buổi học."""
    # Setup data
    db.collection("classes").document("class_10a").set({
        "class_name": "10A1",
        "room": "301",
        "row_count": 5,
        "column_count": 8,
    })
    db.collection("teachers").document("teacher_toan").set({
        "name": "Thầy Hoàng Văn Toán",
        "email": "toan@example.com"
    })
    db.collection("teachers").document("teacher_van").set({
        "name": "Cô Lê Thị Văn",
        "email": "van@example.com"
    })

    # Tạo một session đã có trước đó
    db.collection("sessions").document("s_existing").set({
        "class_id": "class_10a",
        "teacher_id": "teacher_toan",
        "subject": "Toán Học",
        "session_date": "2026-11-25",
        "period": 2,
        "session_type": "morning",
        "status": "scheduled",
    })

    # Cố tình tạo một session mới trùng ngày và tiết 2 buổi sáng
    new_payload = {
        "class_id": "class_10a",
        "teacher_id": "teacher_van",
        "subject": "Ngữ Văn",
        "session_date": "2026-11-25",
        "period": 2,
        "session_type": "morning",
    }

    res = client.post("/api/admin/schedules", json=new_payload, headers=admin)
    assert res.status_code == 409
    res_data = res.get_json()
    assert res_data["success"] is False
    # Kiểm tra format thông báo lỗi
    assert "Lớp 10A1 đã có môn học Toán Học do giáo viên Thầy Hoàng Văn Toán dạy" in res_data["message"]


def test_conflict_detection_time_overlap(client, db, admin):
    """Kiểm tra chặn tạo session khi khoảng thời gian start_time và end_time giao nhau."""
    db.collection("classes").document("class_10b").set({
        "class_name": "10B2",
        "room": "302",
        "row_count": 5,
        "column_count": 8,
    })
    db.collection("teachers").document("teacher_ly").set({
        "name": "Thầy Lý",
        "email": "ly@example.com"
    })
    db.collection("teachers").document("teacher_hoa").set({
        "name": "Cô Hóa",
        "email": "hoa@example.com"
    })

    # Session 1: 07:30 - 08:30
    db.collection("sessions").document("s_ly").set({
        "class_id": "class_10b",
        "teacher_id": "teacher_ly",
        "subject": "Vật Lý",
        "session_date": "2026-11-26",
        "start_time": "07:30",
        "end_time": "08:30",
        "period": 1,
        "session_type": "morning",
        "status": "scheduled",
    })

    # Session 2 cố tình tạo từ 08:00 - 09:00 (giao nhau từ 08:00 đến 08:30)
    conflict_payload = {
        "class_id": "class_10b",
        "teacher_id": "teacher_hoa",
        "subject": "Hóa Học",
        "session_date": "2026-11-26",
        "start_time": "08:00",
        "end_time": "09:00",
        "period": 2,
        "session_type": "morning",
    }

    res = client.post("/api/admin/schedules", json=conflict_payload, headers=admin)
    assert res.status_code == 409
    data = res.get_json()
    assert data["success"] is False
    assert "Lớp 10B2 đã có môn học Vật Lý do giáo viên Thầy Lý dạy" in data["message"]


def test_ignore_cancelled_sessions(client, db, admin):
    """Kiểm tra bỏ qua session có trạng thái cancelled khi check trùng lịch."""
    db.collection("classes").document("class_10c").set({
        "class_name": "10C3",
        "room": "303",
        "row_count": 5,
        "column_count": 8,
    })
    db.collection("teachers").document("teacher_anh").set({
        "name": "Cô Tiếng Anh",
        "email": "anh@example.com"
    })

    # Session bị hủy
    db.collection("sessions").document("s_cancelled").set({
        "class_id": "class_10c",
        "teacher_id": "teacher_anh",
        "subject": "Tiếng Anh Cũ",
        "session_date": "2026-11-27",
        "period": 3,
        "session_type": "morning",
        "status": "cancelled",
    })

    # Tạo mới trùng đúng khung giờ của session đã hủy => Phải cho phép tạo thành công
    payload = {
        "class_id": "class_10c",
        "teacher_id": "teacher_anh",
        "subject": "Tiếng Anh Mới",
        "session_date": "2026-11-27",
        "period": 3,
        "session_type": "morning",
    }

    res = client.post("/api/admin/schedules", json=payload, headers=admin)
    assert res.status_code == 201
    assert res.get_json()["success"] is True


def test_seatmap_and_monitored_students_initialization(client, db, admin):
    """Kiểm tra gán sơ đồ chỗ ngồi và khởi tạo monitored_students theo class_id."""
    # Lớp có 2 hàng, 3 cột = 6 ghế S01..S06
    db.collection("classes").document("class_test_seats").set({
        "class_name": "12A_Test",
        "room": "Phòng 401",
        "camera_id": "CAM_401",
        "row_count": 2,
        "column_count": 3,
        "seat_map": {
            "S01": {"row": 1, "column": 1, "student_id": "student_01", "status": "occupied"},
            "S02": {"row": 1, "column": 2, "student_id": "student_02", "status": "occupied"},
            "S03": {"row": 1, "column": 3, "student_id": None, "status": "empty"},
            "S04": {"row": 2, "column": 1, "student_id": "student_04", "status": "occupied"},
            "S05": {"row": 2, "column": 2, "student_id": "", "status": "empty"},
            "S06": {"row": 2, "column": 3, "student_id": None, "status": "empty"},
        }
    })
    db.collection("teachers").document("teacher_tin").set({
        "name": "Thầy Tin Học",
        "email": "tin@example.com"
    })

    payload = {
        "class_id": "class_test_seats",
        "teacher_id": "teacher_tin",
        "subject": "Tin Học",
        "session_date": "2026-11-28",
        "period": 1,
        "session_type": "morning",
        "note": "Tiết thực hành"
    }

    res = client.post("/api/admin/schedules", json=payload, headers=admin)
    assert res.status_code == 201
    created_id = res.get_json()["data"]["session_ids"][0]

    # Đọc lại session trực tiếp từ database để kiểm tra cấu trúc
    session_doc = db.collection("sessions").document(created_id).get()
    assert session_doc.exists
    sdata = session_doc.to_dict()

    # Kiểm tra các trường cấp cao nhất
    assert sdata["class_id"] == "class_test_seats"
    assert sdata["teacher_id"] == "teacher_tin"
    assert sdata["subject"] == "Tin Học"
    assert sdata["room"] == "Phòng 401"
    assert "camera_id" not in sdata  # camera của tiết là camera của lớp lúc bắt đầu tiết (monitoring_service)
    assert sdata["status"] == "scheduled"
    assert sdata["class_attention_score"] == 0.0
    assert sdata["note"] == "Tiết thực hành"
    assert sdata["period"] == 1
    assert sdata["session_type"] == "morning"
    assert "start_time" in sdata and "end_time" in sdata
    assert "created_at" in sdata and "updated_at" in sdata

    # Kiểm tra monitored_students: ở session_seats, không trong document tiết (phụ huynh đọc được document tiết)
    assert "monitored_students" not in sdata
    mon = db.collection("session_seats").document(created_id).get().to_dict()["monitored_students"]
    assert len(mon) == 6
    assert set(mon.keys()) == {"S01", "S02", "S03", "S04", "S05", "S06"}

    # Kiểm tra chi tiết ghế có học sinh S01
    s01 = mon["S01"]
    assert s01["student_id"] == "student_01"
    assert s01["row"] == 1
    assert s01["column"] == 1
    assert s01["attention_score"] is None  # chưa chấm: app không tính như 0%
    assert s01["is_attention"] is True
    assert s01["is_present"] is True  # job báo cáo điền theo camera AI hoặc điểm danh của giáo viên
    assert s01["note"] == ""

    # Ghế trống S03: chỉ vị trí, student_id None (không có mặt, điểm, ghi chú)
    assert mon["S03"] == {"student_id": None, "row": 1, "column": 3}


def test_session_end_preserves_teacher_data_and_calculates_scores(client, db, admin, monkeypatch, edge_files):
    """
    Kết thúc lớp, camera AI chốt kết quả (edge-data), job báo cáo chạy:
    - note và điểm danh giáo viên đã lưu trên app KHÔNG bị ghi đè (kể cả khi camera thấy người ở ghế vắng).
    - attention_score, is_attention lấy từ đánh giá camera AI.
    - class_attention_score là trung bình của học sinh có mặt.
    """
    now = datetime(2026, 11, 29, 3, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(monitoring_service, "utc_now", lambda: now)
    session_id = "s_end_test"
    db.collection("classes").document("c_end").set({
        "class_name": "11B",
        "row_count": 2,
        "column_count": 3,
        "seat_map": {
            f"S0{i}": {"row": 1, "column": i, "student_id": f"student_0{i}", "status": "occupied"} for i in (1, 2, 3)
        },
    })
    db.collection("sessions").document(session_id).set({
        "class_id": "c_end",
        "teacher_id": "t_end",
        "subject": "Sinh Học",
        "session_date": "2026-11-29",
        "status": "scheduled",
    })
    start = client.put(f"/api/admin/schedules/{session_id}/status", json={"status": "running", "force": True}, headers=admin)
    assert start.status_code == 200

    # Trong giờ: giáo viên ghi chú theo ghế và điểm danh trên app (app ghi is_present từng ghế và present_student)
    for seat, note in (("S01", "Em tích cực phát biểu"), ("S02", "Hay ngủ gật"), ("S03", "Nghỉ học có phép")):
        assert client.put(f"/api/admin/schedules/{session_id}/seats/{seat}/note", json={"note": note}, headers=admin).status_code == 200
    mon = db.collection("session_seats").document(session_id).get().to_dict()["monitored_students"]
    mon["S03"]["is_present"] = False
    db.collection("session_seats").document(session_id).update({"monitored_students": mon})
    db.collection("sessions").document(session_id).update({"present_student": 2})

    status_res = client.put(f"/api/admin/schedules/{session_id}/status", json={"status": "completed"}, headers=admin)
    assert status_res.status_code == 200

    # Camera AI chốt kết quả; ghế S03 có người khác ngồi nhưng giáo viên đã điểm danh S03 vắng
    edge_store.write_session_file(session_id, "result.json", {"session_id": session_id, "captured_at": now, "monitoring_status": "completed"})
    edge_store.write_session_file(session_id, "evaluations.json", {
        seat: {"session_id": session_id, "seat_id": seat, "captured_at": now, "avg_concentration": score, "observed_sec": 2400}
        for seat, score in (("S01", 88.0), ("S02", 42.0), ("S03", 75.0))
    })
    assert report_service.build_session_reports(session_id) == 2

    final_data = db.collection("sessions").document(session_id).get().to_dict()
    assert final_data["status"] == "completed"
    mon = db.collection("session_seats").document(session_id).get().to_dict()["monitored_students"]

    # S01: điểm 88.0 => is_attention = True; is_present và note PHẢI GIỮ NGUYÊN
    assert mon["S01"]["attention_score"] == 88.0
    assert mon["S01"]["is_attention"] is True
    assert mon["S01"]["is_present"] is True
    assert mon["S01"]["note"] == "Em tích cực phát biểu"

    # S02: điểm 42.0 => is_attention = False
    assert mon["S02"]["attention_score"] == 42.0
    assert mon["S02"]["is_attention"] is False
    assert mon["S02"]["is_present"] is True
    assert mon["S02"]["note"] == "Hay ngủ gật"

    # S03 (vắng theo giáo viên): is_present và note giữ nguyên, không điểm; phụ huynh thấy vắng và ghi chú
    assert mon["S03"]["is_present"] is False
    assert mon["S03"]["note"] == "Nghỉ học có phép"
    assert mon["S03"]["attention_score"] is None
    record = db.document(f"students/student_03/reports/{session_id}").get().to_dict()
    assert (record["is_present"], record["note"]) == (False, "Nghỉ học có phép") and "avg_concentration" not in record
    assert db.document(f"students/student_01/reports/{session_id}").get().to_dict()["note"] == "Em tích cực phát biểu"

    # S04 (trống): chỉ vị trí
    assert mon["S04"]["student_id"] is None and set(mon["S04"]) == {"student_id", "row", "column"}

    # Điểm trung bình của lớp tính trên học sinh có mặt (S01: 88, S02: 42 => (88 + 42) / 2 = 65.0)
    assert final_data["class_attention_score"] == 65.0


def test_conflict_detection_teacher_busy(client, db, admin):
    """Kiểm tra chặn tạo session khi giáo viên đã có lịch dạy lớp khác cùng khung giờ."""
    db.collection("classes").document("c_1").set({
        "class_name": "11A1",
        "room": "101",
        "row_count": 5,
        "column_count": 8,
    })
    db.collection("classes").document("c_2").set({
        "class_name": "11A2",
        "room": "102",
        "row_count": 5,
        "column_count": 8,
    })
    db.collection("teachers").document("t_busy").set({
        "name": "Thầy Bùi Minh",
        "email": "minh@example.com"
    })

    # Giáo viên t_busy đã có lịch dạy tại lớp 11A1 vào 2026-12-01 tiết 1
    db.collection("sessions").document("s_teacher_busy").set({
        "class_id": "c_1",
        "teacher_id": "t_busy",
        "subject": "Đại Số",
        "session_date": "2026-12-01",
        "period": 1,
        "session_type": "morning",
        "status": "scheduled",
    })

    # Cố tình xếp giáo viên t_busy dạy thêm lớp 11A2 cùng ngày và tiết 1
    payload = {
        "class_id": "c_2",
        "teacher_id": "t_busy",
        "subject": "Hình Học",
        "session_date": "2026-12-01",
        "period": 1,
        "session_type": "morning",
    }

    res = client.post("/api/admin/schedules", json=payload, headers=admin)
    assert res.status_code == 409
    res_data = res.get_json()
    assert res_data["success"] is False
    assert "Giáo viên Thầy Bùi Minh đã có lịch dạy môn Đại Số tại lớp 11A1 vào khung giờ này" in res_data["message"]


def test_conflict_detection_room_busy(client, db, admin):
    """Kiểm tra chặn tạo session khi phòng học đã được xếp cho lớp khác cùng khung giờ."""
    db.collection("classes").document("c_room1").set({
        "class_name": "10A1",
        "room": "Lab 1",
        "row_count": 5,
        "column_count": 8,
    })
    db.collection("classes").document("c_room2").set({
        "class_name": "10A2",
        "room": "Lab 2",
        "row_count": 5,
        "column_count": 8,
    })
    db.collection("teachers").document("t_t1").set({
        "name": "Thầy Tin 1",
        "email": "tin1@example.com"
    })
    db.collection("teachers").document("t_t2").set({
        "name": "Cô Tin 2",
        "email": "tin2@example.com"
    })

    # Phòng Lab 1 đã được xếp cho lớp 10A1 vào 2026-12-02 tiết 2 sáng
    db.collection("sessions").document("s_room_busy").set({
        "class_id": "c_room1",
        "teacher_id": "t_t1",
        "subject": "Tin Học Cơ Bản",
        "room": "Lab 1",
        "session_date": "2026-12-02",
        "period": 2,
        "session_type": "morning",
        "status": "scheduled",
    })

    # Cố tình xếp lớp 10A2 vào phòng Lab 1 cùng ngày và tiết 2 sáng
    payload = {
        "class_id": "c_room2",
        "teacher_id": "t_t2",
        "subject": "Tin Học Nâng Cao",
        "room": "Lab 1",
        "session_date": "2026-12-02",
        "period": 2,
        "session_type": "morning",
    }

    res = client.post("/api/admin/schedules", json=payload, headers=admin)
    assert res.status_code == 409
    res_data = res.get_json()
    assert res_data["success"] is False
    assert "Phòng học Lab 1 đã được xếp cho lớp 10A1 học môn Tin Học Cơ Bản do giáo viên Thầy Tin 1 dạy vào khung giờ này" in res_data["message"]


def test_update_schedule_conflict_and_valid_flow(client, db, admin):
    """Kiểm tra luồng cập nhật lịch học (PUT): chặn khi đổi trùng và cho phép khi hợp lệ."""
    db.collection("classes").document("c_up1").set({"class_name": "12B1", "room": "201", "row_count": 5, "column_count": 8})
    db.collection("classes").document("c_up2").set({"class_name": "12B2", "room": "202", "row_count": 5, "column_count": 8})
    db.collection("teachers").document("t_up1").set({"name": "Thầy Toán 12", "email": "toan12@example.com"})
    db.collection("teachers").document("t_up2").set({"name": "Thầy Hóa 12", "email": "hoa12@example.com"})

    # Session 1 của 12B1 vào ngày 2026-12-03 tiết 1 phòng 201 do Thầy Toán 12 dạy
    db.collection("sessions").document("s_up1").set({
        "class_id": "c_up1",
        "teacher_id": "t_up1",
        "subject": "Toán 12",
        "room": "201",
        "session_date": "2026-12-03",
        "period": 1,
        "session_type": "morning",
        "status": "scheduled",
    })

    # Session 2 của 12B2 vào ngày 2026-12-03 tiết 2 phòng 202 do Thầy Hóa 12 dạy
    db.collection("sessions").document("s_up2").set({
        "class_id": "c_up2",
        "teacher_id": "t_up2",
        "subject": "Hóa 12",
        "room": "202",
        "session_date": "2026-12-03",
        "period": 2,
        "session_type": "morning",
        "status": "scheduled",
    })

    # Case 1: Thử cập nhật Session 2 đổi sang tiết 1 và gán giáo viên Thầy Toán 12 => Trùng giáo viên!
    update_conflict_teacher = {
        "period": 1,
        "teacher_id": "t_up1"
    }
    res1 = client.put("/api/admin/schedules/s_up2", json=update_conflict_teacher, headers=admin)
    assert res1.status_code == 409
    assert "Giáo viên Thầy Toán 12 đã có lịch dạy môn Toán 12 tại lớp 12B1 vào khung giờ này" in res1.get_json()["message"]

    # Case 2: Thử cập nhật Session 2 đổi sang tiết 1 và đổi sang phòng 201 => Trùng phòng học!
    update_conflict_room = {
        "period": 1,
        "room": "201"
    }
    res2 = client.put("/api/admin/schedules/s_up2", json=update_conflict_room, headers=admin)
    assert res2.status_code == 409
    assert "Phòng học 201 đã được xếp cho lớp 12B1 học môn Toán 12 do giáo viên Thầy Toán 12 dạy vào khung giờ này" in res2.get_json()["message"]

    # Case 3: Cập nhật Session 2 sang tiết 3 (khung giờ trống hoàn toàn) => Thành công!
    update_valid = {
        "period": 3,
        "subject": "Hóa Nâng Cao"
    }
    res3 = client.put("/api/admin/schedules/s_up2", json=update_valid, headers=admin)
    assert res3.status_code == 200
    assert res3.get_json()["success"] is True

    # Kiểm tra database đã cập nhật
    s2_doc = db.collection("sessions").document("s_up2").get()
    assert s2_doc.to_dict()["period"] == 3
    assert s2_doc.to_dict()["subject"] == "Hóa Nâng Cao"


def test_schedules_show_app_timestamps_as_vietnam_dates(client, db, admin):
    """Tiết app tạo trước đây lưu Timestamp: 00:00 giờ Việt Nam là 17:00 UTC hôm trước, lịch web đọc 10 ký tự
    đầu của session_date nên tiết từng bị lùi một ngày."""
    db.collection("sessions").document("app1").set({
        "class_id": "c_app",
        "status": "scheduled",
        "session_date": datetime(2026, 11, 9, 17, 0, tzinfo=timezone.utc),
        "start_time": datetime(2026, 11, 10, 0, 0, tzinfo=timezone.utc),
        "end_time": datetime(2026, 11, 10, 0, 45, tzinfo=timezone.utc),
    })
    rows = client.get("/api/admin/schedules", headers=admin).get_json()["data"]
    row = next(item for item in rows if item["id"] == "app1")
    assert (row["session_date"], row["start_time"], row["end_time"]) == ("2026-11-10", "07:00", "07:45")
    detail = client.get("/api/admin/schedules/app1", headers=admin).get_json()["data"]
    assert detail["session_date"] == "2026-11-10"


def test_repeat_weeks_class_day_list_and_cancel_upcoming(client, db, admin):
    """Web c8ca9504: repeat_weeks tạo số tuần × số thứ đã chọn; lịch trong ngày của lớp (trang Lớp học) có tên giáo
    viên, không có tiết đã hủy; chỉ hủy được tiết scheduled chưa tới giờ bắt đầu."""
    db.collection("classes").document("c1").set({"class_name": "10A1", "room": "301", "row_count": 2, "column_count": 2})
    db.collection("teachers").document("t1").set({"name": "Cô Lan"})
    created = client.post("/api/admin/schedules", headers=admin, json={
        "class_id": "c1", "teacher_id": "t1", "subject": "Toán", "session_date": "2030-01-07",  # thứ Hai
        "repeat_weeks": 2, "day_configs": {"1": {"shift": "morning", "period": 1}, "3": {"shift": "morning", "period": 2}},
    })
    assert created.status_code == 201 and created.get_json()["data"]["created_count"] == 4
    monday = created.get_json()["data"]["session_ids"][0]

    day = client.get("/api/admin/classes/c1/sessions?date=2030-01-07", headers=admin).get_json()
    assert [(s["id"], s["teacher_name"], s["start_time"]) for s in day["data"]] == [(monday, "Cô Lan", "07:00")]

    assert client.post(f"/api/admin/schedules/{monday}/cancel", headers=admin).status_code == 200
    assert db.collection("sessions").document(monday).get().to_dict()["status"] == "cancelled"
    assert client.post(f"/api/admin/schedules/{monday}/cancel", headers=admin).status_code == 400  # đã hủy
    assert client.get("/api/admin/classes/c1/sessions?date=2030-01-07", headers=admin).get_json()["data"] == []

    db.collection("sessions").document("past").set({
        "class_id": "c1", "status": "scheduled", "session_date": "2026-11-25", "period": 1, "session_type": "morning",
    })
    assert client.post("/api/admin/schedules/past/cancel", headers=admin).status_code == 400  # đã qua giờ học
    assert db.collection("sessions").document("past").get().to_dict()["status"] == "scheduled"
