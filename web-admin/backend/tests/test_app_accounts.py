"""Dữ liệu web ghi phải đúng dạng app giáo viên/phụ huynh (Flutter, lib/) đọc: tài khoản theo uid Firebase Auth,
map ghế monitored_students ở session_seats kèm có mặt và điểm (app giáo viên), bản của từng học sinh ở
students/{hs}/reports (app phụ huynh), session_results cho màn điểm danh."""

from datetime import datetime, timezone

import conftest
from jobs import link_accounts
from services import edge_store, report_service

NOW = datetime(2026, 11, 10, 2, 0, tzinfo=timezone.utc)


def test_web_created_teacher_gets_the_firebase_uid_as_document_id(client, db, admin):
    created = client.post("/api/admin/teachers", headers=admin, json={"name": "Lê Thu Hà", "email": "ha@example.com", "subject": "Toán"})
    assert created.status_code == 201, created.get_json()
    uid = conftest.AUTH_USERS["ha@example.com"]
    teacher = db.document(f"teachers/{uid}").get().to_dict()
    assert "uid" not in teacher and teacher["name"] == "Lê Thu Hà"  # app: teachers/{uid}.name, uid là ID document
    assert conftest.AUTH_CLAIMS[uid]["roles"] == ["teacher"]  # vai trò trong custom claims


def test_parent_email_links_a_parent_account_to_the_student(client, db, admin):
    student = {"full_name": "An", "parent_name": "Mai", "parent_email": "Mai@Gmail.com", "parent_phonenumber": "0901"}
    created = client.post("/api/v1/students", headers=admin, json=student)
    student = db.document(f"students/{created.get_json()['id']}").get().to_dict()
    uid = conftest.AUTH_USERS["mai@gmail.com"]
    assert student["parent_id"] == uid  # app phụ huynh: students where parent_id == uid
    parent = db.document(f"parents/{uid}").get().to_dict()
    assert parent.items() >= {"name": "Mai", "email": "mai@gmail.com", "phone_number": "0901", "is_active": True}.items()


def test_parent_page_needs_admin_and_keeps_parents_at_their_app_uid(client, db, admin):
    """Trang Quản lý phụ huynh: họ tên, email, SĐT chỉ admin xem/sửa; phụ huynh có email nằm ở parents/{uid}."""
    assert client.get("/api/v1/parents").status_code == 401
    assert client.post("/api/v1/parents", json={"name": "X", "email": "x@example.com"}).status_code == 401

    created = client.post("/api/v1/parents", headers=admin, json={
        "name": "Mai", "email": "Mai@Gmail.com", "phone_number": "0901", "status": "Hoạt động", "is_admin": True,
    })
    assert created.status_code == 201, created.get_json()
    uid = conftest.AUTH_USERS["mai@gmail.com"]
    assert created.get_json()["id"] == uid  # app phụ huynh: parents/{uid}
    assert "is_admin" not in db.document(f"parents/{uid}").get().to_dict()  # field lạ không được ghi
    assert client.post("/api/v1/parents", headers=admin, json={"name": "Mai 2", "email": "mai@gmail.com"}).status_code == 409

    moved = client.put(f"/api/v1/parents/{uid}", headers=admin, json={"name": "Mai", "email": "khac@gmail.com"})
    assert moved.status_code == 400  # email là tài khoản đăng nhập app
    locked = client.put(f"/api/v1/parents/{uid}", headers=admin, json={"name": "Trần Mai", "email": "mai@gmail.com", "status": "Đã khóa"})
    assert locked.status_code == 200
    parent = db.document(f"parents/{uid}").get().to_dict()
    assert (parent["name"], parent["is_active"], parent["status"]) == ("Trần Mai", False, "Đã khóa")
    assert client.put("/api/v1/parents/khong-co", headers=admin, json={"name": "A"}).status_code == 404


def test_link_accounts_job_moves_old_teachers_and_links_parents(db):
    db.document("teachers/old-id").set({"name": "Cô Lan", "email": "lan@example.com", "uid": None})
    db.document("classes/c1").set({"class_name": "11A1", "teacher_id": "old-id"})
    db.document("sessions/s1").set({"class_id": "c1", "teacher_id": "old-id", "status": "scheduled"})
    db.document("students/st1").set({"full_name": "An", "parent_email": "ph@example.com"})
    assert len(link_accounts.plan()) == 2
    link_accounts.main([])
    assert conftest.AUTH_USERS == {}  # chạy thử không tạo tài khoản Firebase Auth
    link_accounts.main(["--apply"])
    uid = conftest.AUTH_USERS["lan@example.com"]
    assert db.document(f"teachers/{uid}").get().to_dict()["name"] == "Cô Lan"  # uid là ID document, không lưu field uid
    assert not db.document("teachers/old-id").get().exists
    assert db.document("classes/c1").get().to_dict()["teacher_id"] == uid
    assert db.document("sessions/s1").get().to_dict()["teacher_id"] == uid
    assert db.document("students/st1").get().to_dict()["parent_id"] == conftest.AUTH_USERS["ph@example.com"]
    assert link_accounts.plan() == []


def test_link_accounts_job_never_merges_two_teachers_who_share_an_email(db, capsys):
    """Dữ liệu thật có 2 giáo viên khác tên dùng chung một email thử: gộp thì lớp và tiết của người này chuyển
    sang người kia. Hai bản giống hệt nhau của cùng một người thì vẫn gộp."""
    db.document("teachers/a1").set({"name": "Nguyễn Thái Công", "email": "chung@gmail.com"})
    db.document("teachers/a2").set({"name": "Hoàng Anh Dung", "email": "Chung@gmail.com"})
    db.document("teachers/b1").set({"name": "Lê Hà", "email": "ha@gmail.com"})
    db.document("teachers/b2").set({"name": "lê  hà", "email": "ha@gmail.com"})
    db.document("sessions/s1").set({"class_id": "c1", "teacher_id": "a1"})
    link_accounts.main(["--apply"])
    assert "email trùng với giáo viên khác tên" in capsys.readouterr().out
    assert db.document("teachers/a1").get().exists and db.document("teachers/a2").get().exists
    assert db.document("sessions/s1").get().to_dict()["teacher_id"] == "a1"
    uid = conftest.AUTH_USERS["ha@gmail.com"]
    assert db.document(f"teachers/{uid}").get().exists
    assert not db.document("teachers/b1").get().exists and not db.document("teachers/b2").get().exists


def test_link_accounts_job_moves_parents_left_at_auto_ids(db):
    """Phụ huynh web tạo ở ID tự sinh, học sinh chỉ có parent_id đó (không có parent_email): app không tìm thấy."""
    db.document("parents/auto1").set({"name": "Mai", "email": "mai@gmail.com", "phone_number": "0901", "is_active": True})
    db.document("students/an").set({"full_name": "An", "parent_id": "auto1"})
    assert len(link_accounts.plan()) == 1
    assert conftest.AUTH_USERS == {}  # chạy thử chỉ tra cứu Firebase Auth
    link_accounts.main(["--apply"])
    uid = conftest.AUTH_USERS["mai@gmail.com"]
    assert db.document(f"parents/{uid}").get().to_dict()["phone_number"] == "0901"
    assert not db.document("parents/auto1").get().exists
    assert db.document("students/an").get().to_dict()["parent_id"] == uid
    assert link_accounts.plan() == []


def test_seat_map_and_parent_records_carry_attendance_and_scores_for_the_app(client, db, admin, monkeypatch, edge_files):
    from services import monitoring_service

    monkeypatch.setattr(monitoring_service, "utc_now", lambda: NOW)
    db.document("classes/c1").set({
        "class_name": "11A1",
        "row_count": 1,
        "column_count": 2,
        "seat_map": {
            "S01": {"seat_id": "S01", "row": 1, "column": 1, "student_id": "an", "status": "occupied"},
            "S02": {"seat_id": "S02", "row": 1, "column": 2, "student_id": "binh", "status": "occupied"},
        },
    })
    db.document("students/an").set({"full_name": "An"})
    db.document("students/binh").set({"full_name": "Bình"})
    db.document("sessions/s1").set({"class_id": "c1", "subject": "Toán", "status": "scheduled", "session_date": "2026-11-10", "end_time": "07:45"})
    assert client.put("/api/admin/schedules/s1/status", json={"status": "running", "force": True}, headers=admin).status_code == 200
    roster = db.document("session_seats/s1").get().to_dict()["monitored_students"]
    assert roster["S01"] == {"student_id": "an", "row": 1, "column": 1, "is_present": True, "is_attention": True, "attention_score": None, "note": ""}
    assert "monitored_students" not in db.document("sessions/s1").get().to_dict()  # phụ huynh đọc document tiết
    assert db.document("session_seats/s1").get().to_dict()["student_ids"] == ["an", "binh"]  # Rules: ai được ghi bản

    assert client.put("/api/admin/schedules/s1/status", json={"status": "completed"}, headers=admin).status_code == 200
    result = {"session_id": "s1", "camera_id": "CAM-1", "captured_at": NOW, "monitoring_status": "completed"}
    edge_store.write_session_file("s1", "result.json", {**result, "result_map": {"S01": {"status": "drowsy"}}})
    edge_store.write_session_file("s1", "evaluations.json", {
        "S01": {"session_id": "s1", "seat_id": "S01", "captured_at": NOW, "concentration": 40, "avg_concentration": 40, "distraction": 1, "observed_sec": 2400},
        "S02": {"session_id": "s1", "seat_id": "S02", "captured_at": NOW, "concentration": 0, "avg_concentration": 0, "distraction": 0, "observed_sec": 0},
    })
    assert report_service.build_session_reports("s1") == 1
    seats = db.document("session_seats/s1").get().to_dict()["monitored_students"]
    assert seats["S01"] == {
        "student_id": "an", "row": 1, "column": 1, "is_present": True, "is_attention": False, "attention_score": 40, "note": "",
    }
    assert seats["S02"]["is_present"] is False
    session = db.document("sessions/s1").get().to_dict()
    assert (session["report_count"], session["present_student"]) == (1, 1) and "monitored_students" not in session
    an = db.document("students/an/reports/s1").get().to_dict()
    binh = db.document("students/binh/reports/s1").get().to_dict()  # vắng: có mặt và ghi chú, không có điểm
    assert (an["is_present"], an["attention_score"], an["avg_concentration"], an["class_id"]) == (True, 40, 40, "c1")
    assert (binh["is_present"], binh["attention_score"], binh["note"]) == (False, None, "") and "avg_concentration" not in binh
    assert not {"seat_id", "student_id", "row", "column"} & (set(an) | set(binh))  # không lộ ghế hay mã học sinh khác
    result = db.document("session_results/s1").get().to_dict()
    assert result["result_map"] == {"S01": {"student_id": "an", "status": "drowsy"}, "S02": {"student_id": "binh", "status": "absent"}}
    assert result["monitoring_status"] == "completed"


def test_admin_seats_a_class_student_from_the_class_page(client, db, admin):
    """Màn Thống kê & Sơ đồ lớp: bấm ghế, chọn học sinh của lớp, lưu (PUT seats). Chuyển ghế thì ghế cũ trống."""
    db.document("teachers/t1").set({"name": "GV"})
    created = client.post("/api/admin/classes", headers=admin, json={"class_name": "11A1", "teacher_id": "t1", "school_year": "2026-2027", "row_count": 1, "column_count": 2})
    class_id = created.get_json()["data"]["id"]
    student_id = client.post("/api/v1/students", headers=admin, json={"full_name": "An", "class_id": class_id}).get_json()["id"]
    students = client.get(f"/api/admin/classes/{class_id}/students", headers=admin).get_json()["data"]
    assert [s["student_id"] for s in students] == [student_id]  # danh sách để chọn trong ô ghế

    assert client.put(f"/api/admin/classes/{class_id}/seats/S01", headers=admin, json={"student_id": student_id}).status_code == 200
    assert client.put(f"/api/admin/classes/{class_id}/seats/S02", headers=admin, json={"student_id": student_id}).status_code == 200
    seat_map = db.document(f"classes/{class_id}").get().to_dict()["seat_map"]
    assert (seat_map["S01"]["student_id"], seat_map["S01"]["status"]) == (None, "empty")
    assert (seat_map["S02"]["student_id"], seat_map["S02"]["status"]) == (student_id, "occupied")
    assert client.put(f"/api/admin/classes/{class_id}/seats/S02", headers=admin, json={"student_id": None}).status_code == 200
    assert db.document(f"classes/{class_id}").get().to_dict()["seat_map"]["S02"]["student_id"] is None


def test_deleting_a_teacher_keeps_an_account_that_is_also_a_parent(client, db, admin):
    """account_uid dung lai tai khoan Auth theo email: xoa giao vien khong duoc xoa tai khoan cua phu huynh/admin."""
    client.post("/api/v1/students", headers=admin, json={"full_name": "An", "parent_email": "mai@gmail.com"})
    uid = conftest.AUTH_USERS["mai@gmail.com"]
    created = client.post("/api/admin/teachers", headers=admin, json={"name": "Mai", "email": "mai@gmail.com", "subject": "Toán"})
    assert created.get_json()["user"]["uid"] == uid  # cung 1 nguoi: phu huynh kiem giao vien

    assert client.delete(f"/api/admin/teachers/{uid}", headers=admin).status_code == 200
    assert not db.document(f"teachers/{uid}").get().exists
    assert conftest.AUTH_USERS["mai@gmail.com"] == uid  # van dang nhap duoc bang vai tro phu huynh
    assert db.document(f"parents/{uid}").get().exists

    only_teacher = client.post("/api/admin/teachers", headers=admin, json={"name": "Hà", "email": "ha@example.com", "subject": "Toán"})
    assert client.delete(f"/api/admin/teachers/{only_teacher.get_json()['user']['uid']}", headers=admin).status_code == 200
    assert "ha@example.com" not in conftest.AUTH_USERS  # chi la giao vien: tai khoan Auth bi xoa nhu truoc


def test_locking_a_parent_keeps_the_teacher_login_and_phone_numbers_never_link_children(client, db, admin):
    """Giáo viên có con học tại trường dùng một tài khoản Google cho cả hai vai trò: khóa hồ sơ phụ huynh không được
    khóa đăng nhập giáo viên. Con chỉ được gắn theo email phụ huynh, không theo số điện thoại (số trùng, số giả)."""
    db.document("students/by-email").set({"full_name": "Con", "parent_email": "dual@gmail.com"})
    db.document("students/by-phone").set({"full_name": "Con nhà khác", "parent_phonenumber": "0123123123"})
    created = client.post("/api/admin/teachers", headers=admin, json={
        "name": "Giáo Viên", "email": "dual@gmail.com", "phone_number": "0123123123", "subject": "Toán",
        "has_child_at_school": True,
    })
    assert created.status_code == 201, created.get_json()
    uid = conftest.AUTH_USERS["dual@gmail.com"]
    assert sorted(conftest.AUTH_CLAIMS[uid]["roles"]) == ["parent", "teacher"]
    assert db.document("students/by-email").get().to_dict()["parent_id"] == uid
    assert "parent_id" not in db.document("students/by-phone").get().to_dict()

    assert client.delete(f"/api/v1/parents/{uid}", headers=admin).status_code == 200
    assert db.document(f"parents/{uid}").get().to_dict()["is_active"] is False
    assert uid not in conftest.AUTH_DISABLED and "dual@gmail.com" in conftest.AUTH_USERS  # vẫn là giáo viên

    created = client.post("/api/v1/parents", headers=admin, json={"name": "Phụ Huynh", "email": "ph@gmail.com"})
    assert created.status_code == 201, created.get_json()
    parent_uid = conftest.AUTH_USERS["ph@gmail.com"]
    assert client.delete(f"/api/v1/parents/{parent_uid}", headers=admin).status_code == 200
    assert conftest.AUTH_DISABLED[parent_uid] is True  # chỉ là phụ huynh: khóa luôn đăng nhập
    assert client.put(f"/api/v1/parents/{parent_uid}", headers=admin, json={"status": "Hoạt động"}).status_code == 200
    assert conftest.AUTH_DISABLED[parent_uid] is False
