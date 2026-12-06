import io
from datetime import datetime
import pytest
from conftest import TOKENS


def test_student_creation_with_new_parent_email(client, db, admin):
    """
    Test 1: Tạo mới học sinh khi chưa có tài khoản phụ huynh trong collection parents.
    Hệ thống phải tự động tạo tài khoản phụ huynh và gán parent_id vào học sinh.
    """
    student_payload = {
        "full_name": "Nguyễn Hoàng Nam",
        "gender": "Nam",
        "status": "Đang học",
        "parent_name": "Nguyễn Văn Hùng",
        "parent_phonenumber": "0987654321",
        "parent_email": "hung.nguyen@example.com",
        "e-mail": "nam.nh@example.com",
        "birthday": "2010-05-15"
    }

    res = client.post("/api/v1/students", json=student_payload, headers=admin)
    assert res.status_code == 201, res.get_json()
    res_data = res.get_json()
    assert res_data["success"] is True
    student_id = res_data["id"]

    # 1. Kiểm tra tài khoản phụ huynh được tạo trong collection 'parents'
    parent_docs = [
        (doc.id, doc.to_dict()) for doc in db.collection("parents").stream()
        if (doc.to_dict() or {}).get("email") == "hung.nguyen@example.com"
    ]
    assert len(parent_docs) == 1
    parent_id, parent_info = parent_docs[0]
    assert parent_info["name"] == "Nguyễn Văn Hùng"
    assert parent_info["phone_number"] == "0987654321"
    assert parent_info["is_active"] is True
    assert parent_info["status"] == "Hoạt động"

    # 2. Kiểm tra thông tin học sinh trong 'students'
    student_doc = db.collection("students").document(student_id).get()
    assert student_doc.exists
    s_data = student_doc.to_dict()

    # Kiểm tra đầy đủ các trường theo yêu cầu:
    assert s_data["full_name"] == "Nguyễn Hoàng Nam"
    assert s_data["gender"] == "Nam"
    assert s_data["status"] == "Đang học"
    assert s_data["is_active"] is True
    assert "created_at" in s_data
    assert "updated_at" in s_data
    assert s_data["parent_name"] == "Nguyễn Văn Hùng"
    assert s_data["parent_phonenumber"] == "0987654321"
    assert s_data["parent_email"] == "hung.nguyen@example.com"
    assert s_data["e-mail"] == "hung.nguyen@example.com"
    assert s_data["parent_id"] == parent_id
    assert s_data["student_note"] == {}


def test_student_creation_with_existing_parent_email(client, db, admin):
    """
    Test 2: Tạo mới học sinh khi email phụ huynh ĐÃ TỒN TẠI trong collection parents.
    Hệ thống không tạo thêm phụ huynh mới mà tái sử dụng parent_id hiện có.
    """
    # Tạo sẵn phụ huynh p_vip
    db.collection("parents").document("p_vip_001").set({
        "name": "Trần Thị Mai",
        "email": "mai.tran@example.com",
        "phone_number": "0912345678",
        "status": "Hoạt động",
        "is_active": True
    })

    student_payload = {
        "full_name": "Trần Tuấn Anh",
        "gender": "Nam",
        "parent_name": "Trần Thị Mai",
        "parent_phonenumber": "0912345678",
        "parent_email": "mai.tran@example.com",
        "email": "tuananh.tran@example.com"
    }

    res = client.post("/api/v1/students", json=student_payload, headers=admin)
    assert res.status_code == 201, res.get_json()
    student_id = res.get_json()["id"]

    student_doc = db.collection("students").document(student_id).get().to_dict()
    assert student_doc["parent_id"] == "p_vip_001"
    assert student_doc["parent_email"] == "mai.tran@example.com"
    assert student_doc["e-mail"] == "mai.tran@example.com"

    # Đảm bảo không tạo thêm tài khoản phụ huynh trùng email
    all_parents = [d.to_dict() for d in db.collection("parents").stream() if d.to_dict().get("email") == "mai.tran@example.com"]
    assert len(all_parents) == 1


def test_import_students_via_pdf(client, db, admin, monkeypatch):
    """
    Test 3: Import danh sách học sinh từ file PDF.
    Trích xuất đầy đủ thông tin, tự động tạo tài khoản phụ huynh và gán parent_id.
    """
    from routes import import_routes

    mock_pdf_records = [
        {
            "Họ và tên": "Lê Thị Hương",
            "Ngày sinh": "2010-08-20",
            "Giới tính": "Nữ",
            "Lớp": "10A1",
            "Phụ huynh": "Lê Văn Đức",
            "Số điện thoại": "0901234567",
            "Email học sinh": "huong.le@school.edu.vn",
            "Email phụ huynh": "duc.le@gmail.com"
        },
        {
            "Họ và tên": "Phạm Minh Khôi",
            "Ngày sinh": "2010-11-05",
            "Giới tính": "Nam",
            "Lớp": "10A1",
            "Phụ huynh": "Phạm Văn Tuấn",
            "Số điện thoại": "0909888777",
            "Email học sinh": "khoi.pm@school.edu.vn",
            "Email phụ huynh": "tuan.pham@gmail.com"
        }
    ]

    monkeypatch.setattr(import_routes, "parse_pdf_to_records", lambda f: mock_pdf_records)

    data = {
        'file': (io.BytesIO(b"%PDF-1.4 mock content"), 'danh_sach_hoc_sinh.pdf')
    }

    res = client.post('/api/import/students', data=data, content_type='multipart/form-data', headers=admin)
    assert res.status_code == 200, res.get_json()
    res_json = res.get_json()
    assert res_json["success"] is True
    assert res_json["success_count"] == 2

    # Kiểm tra học sinh được lưu với đầy đủ các trường
    students = [doc.to_dict() for doc in db.collection("students").stream()]
    huong = next((s for s in students if s["full_name"] == "Lê Thị Hương"), None)
    assert huong is not None
    assert huong["gender"] == "Nữ"
    assert huong["status"] == "Đang học"
    assert huong["is_active"] is True
    assert huong["parent_email"] == "duc.le@gmail.com"
    assert huong["e-mail"] == "duc.le@gmail.com"
    assert huong["parent_name"] == "Lê Văn Đức"
    assert huong["parent_phonenumber"] == "0901234567"
    assert huong["student_note"] == {}
    assert huong["parent_id"] != ""

    # Kiểm tra phụ huynh được tạo tự động
    parent_duc = db.collection("parents").document(huong["parent_id"]).get().to_dict()
    assert parent_duc["name"] == "Lê Văn Đức"
    assert parent_duc["email"] == "duc.le@gmail.com"
    assert parent_duc["phone_number"] == "0901234567"
