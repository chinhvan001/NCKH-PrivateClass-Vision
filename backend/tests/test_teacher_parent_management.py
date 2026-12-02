from datetime import datetime
from firebase_admin import auth

from services.admin_service import AdminService
from services.parent_service import ParentService
from services.student_service import StudentService
from utils.timestamp_utils import format_date_iso


def test_create_teacher_grants_google_teacher_role_and_saves_birthday(db):
    """Tạo giáo viên bằng Gmail: cấp quyền Google Sign-In role teacher, lưu birthday, không cần đổi mật khẩu."""
    data = {
        "name": "Hoàng Tiến Đạt",
        "birthday": "1995-08-20",
        "email": "hoangtiendat302@gmail.com",
        "phone_number": "09333111588",
        "subject": "Toán",
        "is_active": True,
    }
    res, status_code = AdminService.create_teacher(data)
    assert status_code == 201
    assert res["success"] is True
    assert "reset_password_link" not in res
    assert "initial_password" not in res

    user = res["user"]
    uid = user["id"]
    assert user["birthday"] == "1995-08-20"
    assert user["auth_provider"] == "google"
    assert user["roles"] == ["teacher"]

    # Firebase Auth user đã được tạo & gán custom claims role teacher
    fb_user = auth.get_user_by_email("hoangtiendat302@gmail.com")
    assert fb_user.uid == uid
    assert fb_user.custom_claims.get("role") == "teacher"
    assert fb_user.custom_claims.get("roles") == ["teacher"]

    # Firestore lưu đúng birthday (Timestamp) & auth_provider google; KHÔNG lưu uid và roles
    doc = db.document(f"teachers/{uid}").get().to_dict()
    assert isinstance(doc["birthday"], datetime)
    assert format_date_iso(doc["birthday"]) == "1995-08-20"
    assert doc["auth_provider"] == "google"
    assert doc["email"] == "hoangtiendat302@gmail.com"
    assert "uid" not in doc
    assert "roles" not in doc
    assert "role" not in doc


def test_teacher_with_child_at_school_grants_both_roles_and_creates_parent(db):
    """Giáo viên có con học tại trường: cấp quyền cả teacher & parent trên cùng Gmail và tạo tài khoản phụ huynh + gắn học sinh."""
    db.document("students/ST001").set({
        "student_id": "ST001",
        "full_name": "Hoàng Bé Con",
        "parent_email": "dual.teacher@gmail.com",
        "parent_phonenumber": "0933445566",
    })

    res, code = AdminService.create_teacher({
        "name": "Hoàng Giáo Viên",
        "birthday": "1990-05-12",
        "email": "dual.teacher@gmail.com",
        "phone_number": "0933445566",
        "subject": "Vật Lý",
        "is_active": True,
        "has_child_at_school": True,
    })
    assert code == 201
    assert res["success"] is True

    parent_info = res["parent_account"]
    assert parent_info is not None
    assert parent_info["created"] is True
    parent_id = parent_info["parent_id"]
    assert parent_id is not None

    # Firebase Auth user có cả 2 vai trò parent & teacher
    fb_user = auth.get_user_by_email("dual.teacher@gmail.com")
    assert "teacher" in fb_user.custom_claims.get("roles", [])
    assert "parent" in fb_user.custom_claims.get("roles", [])

    # Document phụ huynh đã được tạo và đồng bộ birthday (Timestamp); KHÔNG lưu uid và roles
    p_doc = db.document(f"parents/{parent_id}").get().to_dict()
    assert p_doc["email"] == "dual.teacher@gmail.com"
    assert isinstance(p_doc["birthday"], datetime)
    assert format_date_iso(p_doc["birthday"]) == "1990-05-12"
    assert p_doc["auth_provider"] == "google"
    assert "uid" not in p_doc
    assert "roles" not in p_doc
    assert "role" not in p_doc

    # Học sinh ST001 được gắn đúng parent_id
    st_doc = db.document("students/ST001").get().to_dict()
    assert st_doc.get("parent_id") == parent_id


def test_duplicate_email_blocked_for_same_role(db):
    """Không cho phép tạo trùng 2 tài khoản giáo viên hoặc 2 tài khoản phụ huynh cùng Gmail."""
    _, code1 = AdminService.create_teacher({
        "name": "GV 1",
        "email": "dup.gv@gmail.com",
        "subject": "Toán",
    })
    assert code1 == 201

    res2, code2 = AdminService.create_teacher({
        "name": "GV 2",
        "email": "DUP.GV@gmail.com",
        "subject": "Lý",
    })
    assert code2 == 409
    assert res2["success"] is False

    p1 = ParentService.create_parent({
        "name": "PH 1",
        "email": "dup.ph@gmail.com",
    })
    assert p1["success"] is True

    p2 = ParentService.create_parent({
        "name": "PH 2",
        "email": "DUP.PH@gmail.com",
    })
    assert p2["success"] is False


def test_student_creation_scans_and_grants_parent_role_and_attaches_parent_id(db):
    """
    Thêm học sinh mới có Gmail phụ huynh:
    - Chưa có tài khoản phụ huynh -> cấp quyền Google Sign-In role parent + tạo parents doc + lưu parent_email & parent_id.
    - Học sinh thứ 2 cùng Gmail phụ huynh -> bỏ qua tạo mới, gắn chung parent_id.
    """
    st1 = StudentService.create_student({
        "full_name": "Nguyễn Học Sinh 1",
        "gender": "Nam",
        "parent_name": "Nguyễn Văn Cha",
        "parent_phonenumber": "0912345678",
        "parent_email": "phuhuynh.new@gmail.com",
    })
    assert st1["success"] is True
    st1_doc = db.document(f"students/{st1['id']}").get().to_dict()
    assert st1_doc["parent_email"] == "phuhuynh.new@gmail.com"
    assert st1_doc["parent_id"] != ""

    parent_id_1 = st1_doc["parent_id"]
    parent_doc = db.document(f"parents/{parent_id_1}").get().to_dict()
    assert parent_doc["email"] == "phuhuynh.new@gmail.com"
    assert parent_doc["auth_provider"] == "google"

    fb_user = auth.get_user_by_email("phuhuynh.new@gmail.com")
    assert "parent" in fb_user.custom_claims.get("roles", [])

    # Thêm học sinh thứ 2 dùng chung Gmail phụ huynh -> không tạo trùng parent
    st2 = StudentService.create_student({
        "full_name": "Nguyễn Học Sinh 2",
        "gender": "Nữ",
        "parent_name": "Nguyễn Văn Cha",
        "parent_phonenumber": "0912345678",
        "parent_email": "PHUHUYNH.NEW@gmail.com",
    })
    assert st2["success"] is True
    st2_doc = db.document(f"students/{st2['id']}").get().to_dict()
    assert st2_doc["parent_id"] == parent_id_1

    matched_parents = [
        d for d in db.collection("parents").stream()
        if (d.to_dict() or {}).get("email") == "phuhuynh.new@gmail.com"
    ]
    assert len(matched_parents) == 1


def test_create_class_generates_seat_map_matrix_and_allows_assigning_student(client, db, admin):
    """Tạo lớp học mới (8x8 = 64 chỗ) sinh đúng ma trận seat_map S01..S64 như mẫu và cho phép gán học sinh."""
    db.document("teachers/gv1").set({"name": "Hoàng Tiến Đạt", "email": "gv1@gmail.com", "is_active": True})
    db.document("students/st1").set({"full_name": "Hoàng Tiến Minh", "is_active": True})

    res = client.post(
        "/api/admin/classes",
        json={
            "class_name": "10A1",
            "teacher_id": "gv1",
            "school_year": "2026-2027",
            "row_count": 8,
            "column_count": 8,
        },
        headers=admin,
    )
    assert res.status_code == 201, res.get_json()
    payload = res.get_json()
    assert payload["success"] is True
    class_id = payload["data"]["id"]
    assert payload["data"]["seat_capacity"] == 64

    # Kiểm tra cấu trúc seat_map và 2 trường room, camera_id trong Firestore khớp 100% với mẫu
    class_doc = db.document(f"classes/{class_id}").get().to_dict()
    assert "room" in class_doc
    assert "camera_id" in class_doc
    seat_map = class_doc["seat_map"]
    assert len(seat_map) == 64
    assert seat_map["S01"]["seat_id"] == "S01"
    assert seat_map["S01"]["row"] == 1
    assert seat_map["S01"]["column"] == 1
    assert seat_map["S01"]["status"] == "empty"
    assert seat_map["S01"]["student_id"] is None
    assert seat_map["S01"]["updated_at"] is not None
    assert seat_map["S64"]["row"] == 8
    assert seat_map["S64"]["column"] == 8

    # Gán học sinh vào ghế S01
    assign_res = client.put(
        f"/api/admin/classes/{class_id}/seats/S01",
        json={"student_id": "st1"},
        headers=admin,
    )
    assert assign_res.status_code == 200
    updated_doc = db.document(f"classes/{class_id}").get().to_dict()
    assert updated_doc["seat_map"]["S01"]["student_id"] == "st1"
    assert updated_doc["seat_map"]["S01"]["status"] == "occupied"

    # Đổi kích thước lớp sang 3x3 -> reset ma trận mới S01..S09 trống
    resize_res = client.put(
        f"/api/admin/classes/{class_id}",
        json={"row_count": 3, "column_count": 3},
        headers=admin,
    )
    assert resize_res.status_code == 200
    resized_doc = db.document(f"classes/{class_id}").get().to_dict()
    assert len(resized_doc["seat_map"]) == 9
    assert resized_doc["seat_map"]["S01"]["student_id"] is None
    assert resized_doc["seat_map"]["S09"]["row"] == 3
    assert resized_doc["seat_map"]["S09"]["column"] == 3
