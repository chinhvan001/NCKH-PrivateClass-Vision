from flask import Blueprint, request, jsonify
import pandas as pd
from datetime import datetime
import re
import io
import pdfplumber

import_bp = Blueprint('import_bp', __name__)
from firebase_config import db
from repositories.parent_repository import ParentRepository
from utils.account_auth import (
    grant_google_role_access,
    send_account_granted_email,
)
from utils.cache import app_cache
from utils.timestamp_utils import to_firestore_timestamp, VN_TZ


def parse_pdf_to_records(file_storage):
    """
    Đọc dữ liệu từ file PDF tải lên và chuyển thành danh sách các dictionary records.
    Hỗ trợ đọc bảng nhiều trang và tự động trích xuất các cột thông tin.
    """
    records = []
    file_bytes = file_storage.read()
    file_storage.seek(0)

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        header = None
        for page in pdf.pages:
            tables = page.extract_tables()
            if not tables:
                tables = page.extract_tables(table_settings={"vertical_strategy": "text", "horizontal_strategy": "text"})

            for table in (tables or []):
                if not table or len(table) < 2:
                    continue

                start_row = 0
                if header is None:
                    for r_idx, row in enumerate(table):
                        row_str = " ".join([str(c) for c in row if c])
                        if any(kw in row_str.lower() for kw in ["họ và tên", "họ tên", "tên", "email", "gmail", "sđt", "phụ huynh", "ngày sinh"]):
                            header = [str(c).strip() if c else f"col_{ci}" for ci, c in enumerate(row)]
                            start_row = r_idx + 1
                            break
                    if header is None:
                        header = [str(c).strip() if c else f"col_{ci}" for ci, c in enumerate(table[0])]
                        start_row = 1

                for row in table[start_row:]:
                    if not any(row):
                        continue
                    row_str = " ".join([str(c) for c in row if c])
                    if any(kw in row_str.lower() for kw in ["họ và tên", "họ tên", "tên học sinh"]) and len(row_str) < 50:
                        continue

                    item = {}
                    for col_idx, cell in enumerate(row):
                        if col_idx < len(header):
                            col_name = header[col_idx]
                            item[col_name] = str(cell).strip() if cell is not None else ""
                    if any(item.values()):
                        records.append(item)

    return records


def get_field_val(item, keywords, default=""):
    """Tìm giá trị trong dict item theo danh sách từ khóa khớp không phân biệt hoa thường"""
    for k, v in item.items():
        k_clean = str(k).strip().lower()
        for kw in keywords:
            if kw.lower() == k_clean or kw.lower() in k_clean:
                val = str(v).strip() if v is not None else ""
                if val and val not in ["nan", "None"]:
                    return val
    return default


def extract_parent_email(item):
    """Trích xuất email phụ huynh từ dict record"""
    for k, v in item.items():
        k_lower = str(k).strip().lower()
        if any(kw in k_lower for kw in ["phụ huynh", "parent", "ph"]):
            if any(em in k_lower for em in ["email", "gmail", "e-mail", "mail"]):
                val = str(v).strip() if v is not None else ""
                if val and val not in ["nan", "None"]:
                    return val

    for kw in ["parent_email", "parent_mail", "email phụ huynh", "gmail phụ huynh", "email ph", "gmail ph"]:
        val = item.get(kw)
        if val and str(val).strip() not in ["nan", "None", ""]:
            return str(val).strip()
    return ""


def extract_student_email(item):
    """Trích xuất email của học sinh (không lấy email phụ huynh)"""
    for k, v in item.items():
        k_lower = str(k).strip().lower()
        if "phụ huynh" not in k_lower and "parent" not in k_lower and "ph" not in k_lower:
            if any(em in k_lower for em in ["email", "gmail", "e-mail"]):
                val = str(v).strip() if v is not None else ""
                if val and val not in ["nan", "None"]:
                    return val

    for kw in ["e-mail", "email", "student_email", "email học sinh", "gmail học sinh"]:
        val = item.get(kw)
        if val and str(val).strip() not in ["nan", "None", ""]:
            return str(val).strip()
    return ""


@import_bp.route('/api/import/<data_type>', methods=['POST'])
def import_file(data_type):
    from routes.test_helpers import require_admin
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    if 'file' not in request.files:
        return jsonify({"success": False, "message": "Không tìm thấy file tải lên"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "message": "Chưa chọn file"}), 400

    filename = file.filename.lower()
    try:
        if not filename.endswith(('.xlsx', '.xls', '.pdf')):
            return jsonify({"success": False, "message": "Vui lòng sử dụng file Excel (.xlsx, .xls) hoặc PDF (.pdf)"}), 400

        # Đọc dữ liệu từ file PDF hoặc Excel
        if filename.endswith('.pdf'):
            records = parse_pdf_to_records(file)
            if not records:
                return jsonify({"success": False, "message": "Không thể trích xuất bảng dữ liệu từ file PDF đã chọn"}), 400
        else:
            # Đọc file Excel bằng pandas
            df = pd.read_excel(file, header=None)
            header_row_idx = 0
            for idx, row in df.iterrows():
                row_str = str(row.values)
                if any(keyword in row_str for keyword in ["Họ và tên", "Tên", "Email", "Gmail", "Số điện thoại", "SĐT"]):
                    header_row_idx = idx
                    break

            df = pd.read_excel(file, header=header_row_idx)
            df.dropna(how='all', inplace=True)
            records = df.to_dict(orient='records')

        success_count = 0
        duplicates = []
        parents_created_count = 0
        parents_skipped_count = 0

        # ==================== XỬ LÝ NHẬP GIÁO VIÊN ====================
        if data_type == 'teachers':
            existing_emails = set()
            teachers_ref = db.collection("teachers").stream()
            for doc in teachers_ref:
                doc_data = doc.to_dict()
                email_val = doc_data.get("email")
                if email_val and email_val != "Chưa có email":
                    existing_emails.add(email_val.strip().lower())

            for item in records:
                name = str(item.get("Họ và tên", item.get("Tên", item.get("name", "")))).strip()
                email = str(item.get("Email", item.get("Gmail", item.get("email", "")))).strip()
                phone = str(item.get("Số điện thoại", item.get("SĐT", item.get("phone_number", "")))).strip()
                subject = str(item.get("Bộ môn", item.get("Môn", item.get("subject", "")))).strip()
                birthday_raw = get_field_val(item, ["Ngày sinh", "Birthday", "birthday", "dob"])
                status = str(item.get("Trạng thái", "Đang hoạt động")).strip()

                if not name or name == "nan" or name == "None":
                    continue

                formatted_email = email.lower() if email and email != "nan" else "Chưa có email"
                email_lower = formatted_email.lower()

                if email_lower != "chưa có email" and email_lower in existing_emails:
                    duplicates.append(name)
                    continue

                auth_uid = None
                roles = ["teacher"]
                if email_lower != "chưa có email":
                    auth_uid, merged_roles, _ = grant_google_role_access(
                        email=formatted_email,
                        name=name,
                        roles=["teacher"],
                    )
                    roles = merged_roles or ["teacher"]

                teacher_data = {
                    "name": name,
                    "email": formatted_email,
                    "phone_number": phone if phone and phone != "nan" else "",
                    "subject": subject if subject and subject != "nan" else "Chưa cập nhật",
                    "birthday": to_firestore_timestamp(birthday_raw),
                    "is_active": False if "vô hiệu" in status.lower() else True,
                    "auth_provider": "google",
                    "auth_status": "active",
                    "create_date": datetime.now(VN_TZ),
                }

                if auth_uid:
                    db.collection("teachers").document(auth_uid).set(teacher_data)
                else:
                    db.collection("teachers").add(teacher_data)

                if email_lower != "chưa có email":
                    existing_emails.add(email_lower)
                    send_account_granted_email(
                        email=formatted_email,
                        name=name,
                        roles=roles,
                    )
                success_count += 1

        # ==================== XỬ LÝ NHẬP HỌC SINH (SỬ DỤNG BẢNG students) ====================
        elif data_type == 'students':
            def clean_str(val):
                """Hàm chuẩn hóa chuỗi: xóa khoảng trắng thừa, đưa về chữ thường"""
                if not val or val == "nan" or val == "None":
                    return ""
                return re.sub(r'\s+', ' ', str(val)).strip().lower()

            # 1. Tải danh sách lớp hiện có để map tên lớp
            classes_map = {}
            for col in ['classes']:
                for c_doc in db.collection(col).stream():
                    c_data = c_doc.to_dict() or {}
                    c_name = clean_str(c_data.get("name") or c_data.get("class_name", ""))
                    if c_name and c_name not in classes_map:
                        classes_map[c_name] = c_doc.id

            # 2. Tải danh sách học sinh từ bảng "students" để check trùng 4 yếu tố
            existing_students = []
            students_ref = db.collection("students").stream()
            for doc in students_ref:
                doc_data = doc.to_dict()
                cls_val = clean_str(doc_data.get("current_class", doc_data.get("class_id", "")))

                existing_students.append({
                    "full_name": clean_str(doc_data.get("full_name", "")),
                    "class_name": cls_val,
                    "parent_name": clean_str(doc_data.get("parent_name", "")),
                    "parent_phonenumber": clean_str(doc_data.get("parent_phonenumber", doc_data.get("phone_number", "")))
                })

            for item in records:
                name_raw = get_field_val(item, ["Họ và tên", "Họ tên", "Tên", "full_name", "student_name"])
                if not name_raw:
                    continue

                phone_raw = get_field_val(item, ["Số điện thoại", "SĐT", "parent_phonenumber", "phone_number", "phone"])
                gender_raw = get_field_val(item, ["Giới tính", "gender"], "Nam")
                status_raw = get_field_val(item, ["Trạng thái", "status"], "Đang học")
                parent_name_raw = get_field_val(item, ["Phụ huynh", "Tên phụ huynh", "parent_name"])
                class_excel_raw = get_field_val(item, ["Lớp hiện tại", "Lớp", "class", "current_class"])
                birthday_raw = get_field_val(item, ["Ngày sinh", "Birthday", "birthday", "dob"])

                # Gmail trong danh sách học sinh là Gmail của phụ huynh
                parent_email_raw = extract_parent_email(item) or extract_student_email(item)
                student_email_raw = parent_email_raw

                name_clean = clean_str(name_raw)
                parent_name_clean = clean_str(parent_name_raw)
                phone_clean = clean_str(phone_raw)
                class_clean = clean_str(class_excel_raw)

                resolved_class_id = classes_map.get(class_clean, class_excel_raw)
                resolved_class_clean = clean_str(resolved_class_id)

                # Kiểm tra trùng lặp: Bắt buộc CẢ 4 YẾU TỐ phải khớp hoàn toàn
                is_duplicate = False
                for ex in existing_students:
                    if (ex["full_name"] == name_clean and 
                        (ex["class_name"] == class_clean or ex["class_name"] == resolved_class_clean) and
                        ex["parent_name"] == parent_name_clean and 
                        ex["parent_phonenumber"] == phone_clean):
                        is_duplicate = True
                        break

                if is_duplicate:
                    duplicates.append(name_raw)
                    continue  # Trùng cả 4 yếu tố -> Bỏ qua

                # Xử lý tự động tài khoản phụ huynh và gán parent_id từ parent_email
                # Quét qua collection parents: đã có -> bỏ qua tạo mới, lấy parent_id;
                # chưa có -> cấp 1 tài khoản phụ huynh với pass "1", gửi mail yêu cầu đổi mật khẩu và gắn parent_id.
                parent_id = ""
                clean_parent_email = clean_str(parent_email_raw)
                if clean_parent_email and clean_parent_email not in ["nan", "none", "null", ""]:
                    ensure_res = ParentRepository.ensure_parent_account_by_email(
                        email=clean_parent_email,
                        name=parent_name_raw,
                        phone_number=phone_raw,
                        send_email=True,
                    )
                    resolved_pid = ensure_res.get("parent_id")
                    if resolved_pid:
                        parent_id = resolved_pid
                    if ensure_res.get("created"):
                        parents_created_count += 1
                    elif resolved_pid:
                        parents_skipped_count += 1
                else:
                    clean_parent_email = ""

                # Chuẩn hóa trạng thái và is_active
                status_final = status_raw if status_raw in ["Đang học", "Tạm nghỉ", "Đã thôi học"] else "Đang học"
                if status_final == "Đang học":
                    is_active_val = True
                elif status_final == "Tạm nghỉ":
                    is_active_val = 'paused'
                else:
                    is_active_val = False

                now_dt = datetime.now(VN_TZ)

                # Thêm mới học sinh vào bảng "students" với ĐẦY ĐỦ các trường:
                # full_name, gender, status, is_active, created_at, updated_at, parent_name, parent_phonenumber, parent_email, e-mail, parent_id, student_note
                student_data = {
                    "full_name": name_raw,
                    "gender": "Nữ" if gender_raw in ["Nữ", "female", "Female"] else "Nam",
                    "status": status_final,
                    "is_active": is_active_val,
                    "created_at": now_dt,
                    "updated_at": now_dt,
                    "parent_name": parent_name_raw,
                    "parent_phonenumber": phone_raw,
                    "parent_email": clean_parent_email,
                    "e-mail": student_email_raw,
                    "parent_id": parent_id,
                    "student_note": {},
                    "birthday": to_firestore_timestamp(birthday_raw),
                    "class_id": resolved_class_id,
                    "current_class": class_excel_raw
                }

                _, doc_ref = db.collection("students").add(student_data)

                # Ghi nhận vào class_members nếu có mã lớp
                if resolved_class_id:
                    try:
                        db.collection('class_members').add({
                            'student_id': doc_ref.id,
                            'class_id': resolved_class_id,
                            'status': 'active',
                            'assigned_at': now_dt
                        })
                    except Exception:
                        pass

                # Cập nhật vào danh sách tạm để check trùng với các dòng phía sau trong cùng file
                existing_students.append({
                    "full_name": name_clean,
                    "class_name": class_clean,
                    "parent_name": parent_name_clean,
                    "parent_phonenumber": phone_clean
                })
                success_count += 1
        else:
            return jsonify({"success": False, "message": "Loại dữ liệu không hợp lệ"}), 400

        # Vô hiệu hóa cache sau khi import dữ liệu mới
        app_cache.invalidate("students:overview", "parents:overview", "dashboard:summary")
        if data_type == 'teachers':
            from services.admin_service import AdminService
            AdminService._invalidate_teachers_cache()

        target_name = "giáo viên" if data_type == 'teachers' else "học sinh"
        msg = f"Đã nhập thành công {success_count} {target_name}."
        if data_type == 'students' and (parents_created_count > 0 or parents_skipped_count > 0):
            msg += (
                f" Tự động cấp mới {parents_created_count} tài khoản phụ huynh "
                f"và liên kết {parents_skipped_count} phụ huynh đã có tài khoản."
            )
        return jsonify({
            "success": True, 
            "success_count": success_count,
            "parents_created_count": parents_created_count,
            "parents_skipped_count": parents_skipped_count,
            "duplicates": duplicates,
            "message": msg
        }), 200

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi xử lý file: {str(e)}"}), 500
