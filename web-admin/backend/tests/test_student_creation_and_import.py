"""Thêm học sinh (form và file Excel): tự liên kết tài khoản phụ huynh theo email ở parents/{uid Firebase Auth}
(app phụ huynh đọc parents/{uid} và tìm con theo students.parent_id == uid), đủ các trường của học sinh."""

import conftest
from test_import import upload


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

    # 1. Tài khoản phụ huynh: parents/{uid} của email
    parent_docs = [
        (doc.id, doc.to_dict()) for doc in db.collection("parents").stream()
        if (doc.to_dict() or {}).get("email") == "hung.nguyen@example.com"
    ]
    assert len(parent_docs) == 1
    parent_id, parent_info = parent_docs[0]
    assert parent_id == conftest.AUTH_USERS["hung.nguyen@example.com"]
    assert parent_info["name"] == "Nguyễn Văn Hùng"
    assert parent_info["phone_number"] == "0987654321"
    assert parent_info["is_active"] is True
    assert parent_info["status"] == "Hoạt động"

    # 2. Kiểm tra thông tin học sinh trong 'students'
    student_doc = db.collection("students").document(student_id).get()
    assert student_doc.exists
    s_data = student_doc.to_dict()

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
    assert s_data["parent_email"] == "hung.nguyen@example.com"
    assert s_data["student_note"] == {}


def test_student_creation_with_existing_parent_email(client, db, admin):
    """
    Test 2: Email phụ huynh ĐÃ CÓ hồ sơ ở ID tự sinh (tạo trước khi web dùng uid).
    Không tạo phụ huynh trùng email: hồ sơ cũ chuyển sang parents/{uid}, giữ nguyên thông tin, con cũ đổi parent_id.
    """
    db.collection("parents").document("p_vip_001").set({
        "name": "Trần Thị Mai",
        "email": "mai.tran@example.com",
        "phone_number": "0912345678",
        "status": "Hoạt động",
        "is_active": True
    })
    db.collection("students").document("older_child").set({"full_name": "Trần Mai Anh", "parent_id": "p_vip_001"})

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

    uid = conftest.AUTH_USERS["mai.tran@example.com"]
    student_doc = db.collection("students").document(student_id).get().to_dict()
    assert student_doc["parent_id"] == uid
    assert student_doc["parent_email"] == "mai.tran@example.com"
    assert student_doc["e-mail"] == "mai.tran@example.com"  # Gmail trong hồ sơ học sinh là Gmail phụ huynh
    assert db.collection("students").document("older_child").get().to_dict()["parent_id"] == uid
    assert not db.collection("parents").document("p_vip_001").get().exists
    assert db.collection("parents").document(uid).get().to_dict()["phone_number"] == "0912345678"

    # Đảm bảo không tạo thêm tài khoản phụ huynh trùng email
    all_parents = [d.to_dict() for d in db.collection("parents").stream() if d.to_dict().get("email") == "mai.tran@example.com"]
    assert len(all_parents) == 1


def test_import_students_with_student_and_parent_emails(client, db, admin):
    """
    Test 3: Nhập danh sách học sinh từ file Excel có email học sinh và email phụ huynh.
    Trích xuất đầy đủ thông tin, tự động tạo tài khoản phụ huynh và gán parent_id.
    """
    db.collection("classes").document("c10a1").set({"class_name": "10A1"})
    response = upload(client, "/api/import/students", admin, [
        ["Họ và tên", "Ngày sinh", "Giới tính", "Lớp", "Phụ huynh", "Số điện thoại", "Email học sinh", "Email phụ huynh"],
        ["Lê Thị Hương", "20/08/2010", "Nữ", "10A1", "Lê Văn Đức", "0901234567", "huong.le@school.edu.vn", "Duc.Le@gmail.com"],
        ["Phạm Minh Khôi", "05/11/2010", "Nam", "10A1", "Phạm Văn Tuấn", "0909888777", "khoi.pm@school.edu.vn", "tuan.pham@gmail.com"],
    ])
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["success_count"] == 2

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
    assert huong["parent_id"] == conftest.AUTH_USERS["duc.le@gmail.com"]

    parent_duc = db.collection("parents").document(huong["parent_id"]).get().to_dict()
    assert parent_duc["name"] == "Lê Văn Đức"
    assert parent_duc["email"] == "duc.le@gmail.com"
    assert parent_duc["phone_number"] == "0901234567"

    bad = upload(client, "/api/import/students", admin, [
        ["Họ và tên", "Email phụ huynh"],
        ["Ngô Văn A", "khong-phai-email"],
    ])
    assert bad.status_code == 400
    assert "không hợp lệ" in bad.get_json()["errors"][0]


def test_student_list_finds_each_class_without_reading_the_classes_per_student(client, db, admin):
    """Lớp của học sinh từ seat_map, không có thì class_members đang học; các lớp chỉ đọc một lần cho cả danh sách."""
    for c in range(3):
        seats = {f"S{i + 1:02d}": {"row": 1, "column": i + 1, "student_id": f"st{c}{i}"} for i in range(10)}
        db.document(f"classes/c{c}").set({"class_name": f"10A{c}", "seat_map": seats})
        for i in range(10):
            db.document(f"students/st{c}{i}").set({"full_name": f"HS {c}{i}", "is_active": True})
    db.document("students/moi").set({"full_name": "HS mới", "is_active": True})
    db.document("class_members/m1").set({"student_id": "moi", "class_id": "c2", "status": "active"})
    db.document("students/le").set({"full_name": "HS chưa xếp lớp", "is_active": True})

    db.reads.clear()
    response = client.get("/api/v1/students", headers=admin)
    assert response.status_code == 200
    rows = {row["id"]: row for row in response.get_json()["data"]}
    assert (rows["st15"]["class_id"], rows["st15"]["current_class"]) == ("c1", "10A1")
    assert (rows["moi"]["class_id"], rows["moi"]["current_class"]) == ("c2", "10A2")
    assert (rows["le"]["class_id"], rows["le"]["current_class"]) == ("", "Chưa phân lớp")
    assert len(db.reads) < 2 * len(rows)  # trước đây mỗi học sinh đọc lại mọi lớp: hơn 3 lượt/học sinh


def test_import_fills_the_parent_of_students_already_in_the_system(client, db, admin):
    """83 học sinh trên dữ liệu thật có parent_id "null": file Excel điền phụ huynh cho họ thay vì sửa từng người.
    Học sinh đã liên kết phụ huynh thì vẫn bỏ qua như cũ."""
    from datetime import datetime, timezone

    db.collection("students").document("an").set({
        "full_name": "Nguyễn Văn An", "birthday": datetime(2010, 5, 14, 17, 0, tzinfo=timezone.utc), "parent_id": "null",
    })
    db.collection("students").document("binh").set({"full_name": "Trần Bình", "birthday": "2010-06-01", "parent_id": "p9"})
    response = upload(client, "/api/import/students", admin, [
        ["Họ và tên", "Ngày sinh", "Phụ huynh", "Số điện thoại", "Email phụ huynh"],
        ["Nguyễn Văn An", "15/05/2010", "Nguyễn Thị Mai", "0901234567", "mai@gmail.com"],
        ["Trần Bình", "01/06/2010", "Trần Lan", "", "lan@gmail.com"],
        ["Lê Chi", "02/02/2010", "", "", ""],
    ])
    body = response.get_json()
    assert response.status_code == 200, body
    assert (body["success_count"], body["updated_count"], body["duplicates"]) == (1, 1, ["Trần Bình (01/06/2010)"])
    an = db.collection("students").document("an").get().to_dict()
    assert an["parent_id"] == conftest.AUTH_USERS["mai@gmail.com"] and an["parent_email"] == "mai@gmail.com"
    assert (an["parent_name"], an["parent_phonenumber"]) == ("Nguyễn Thị Mai", "0901234567")
    assert db.collection("students").document("binh").get().to_dict()["parent_id"] == "p9"  # đã liên kết: không đổi
    assert "lan@gmail.com" not in conftest.AUTH_USERS
