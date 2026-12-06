from firebase_admin import auth
from repositories.parent_repository import ParentRepository
from utils.account_auth import (
    grant_google_role_access,
    send_account_granted_email,
)
from utils.cache import app_cache
from utils.timestamp_utils import format_date_iso, to_firestore_timestamp

PARENTS_OVERVIEW_CACHE_KEY = "parents:overview"
PARENTS_CACHE_TTL = 60.0

class ParentService:
    @staticmethod
    def _parse_status(is_active):
        if is_active is True or is_active == "Hoạt động":
            return "Hoạt động"
        else:
            return "Đã khóa"

    @staticmethod
    def get_parents_overview():
        cached = app_cache.get(PARENTS_OVERVIEW_CACHE_KEY)
        if cached is not None:
            return cached

        raw_parents = ParentRepository.get_all_parents()
        
        total = len(raw_parents)
        active_count = sum(1 for p in raw_parents if p.get('is_active') is True or p.get('is_active') == "Hoạt động")
        inactive_count = total - active_count

        result_list = []
        for p in raw_parents:
            parent_id = p.get('id')
            status_str = ParentService._parse_status(p.get('is_active'))

            result_list.append({
                "id": parent_id,
                "uid": p.get('uid') or parent_id,
                "name": p.get('name', ''),
                "birthday": format_date_iso(p.get('birthday')),
                "email": p.get('email', ''),
                "phone_number": p.get('phone_number', ''),
                "status": status_str,
                "is_active": p.get('is_active', True),
                "create_date": p.get('create_date')
            })

        payload = {
            "success": True,
            "stats": {
                "total": total,
                "active": active_count,
                "inactive": inactive_count
            },
            "data": result_list
        }
        app_cache.set(PARENTS_OVERVIEW_CACHE_KEY, payload, ttl=PARENTS_CACHE_TTL)
        return payload

    @staticmethod
    def get_parent_detail(parent_id):
        parent = ParentRepository.get_parent_by_id(parent_id)
        if not parent:
            return {"success": False, "error": "Không tìm thấy phụ huynh"}
        
        parent.pop('password_hash', None)
        parent.pop('password_reset_token', None)
        parent['status'] = ParentService._parse_status(parent.get('is_active'))
        parent['birthday'] = format_date_iso(parent.get('birthday'))
        return {"success": True, "data": parent}

    @staticmethod
    def get_or_create_parent_by_email(email, name="", phone_number=""):
        return ParentRepository.find_or_create_by_email(email, name, phone_number)

    @staticmethod
    def create_parent(data):
        name = str(data.get('name') or '').strip()
        email = str(data.get('email') or '').strip().lower()
        phone_number = str(data.get('phone_number') or '').strip()
        student_ids = data.get('student_ids')

        if not name:
            return {"success": False, "error": "Họ và tên phụ huynh không được để trống"}

        if not email:
            return {"success": False, "error": "Email phụ huynh không được để trống"}

        # Không cho phép tạo trùng tài khoản phụ huynh trên cùng 1 Gmail
        existing_parent = ParentRepository.find_parent_by_email(email)
        if existing_parent:
            return {"success": False, "error": "Phụ huynh với email này đã tồn tại trong hệ thống"}

        # Chuẩn hóa trạng thái
        is_active = True
        if 'is_active' in data:
            is_active = bool(data.get('is_active'))
        if 'status' in data:
            is_active = (data.pop('status') == "Hoạt động")

        # 1. Cấp quyền truy cập Google Sign-In trên Firebase Auth với role "parent"
        auth_uid, merged_roles, _ = grant_google_role_access(
            email=email,
            name=name,
            roles=["parent"],
        )

        # Không lưu uid và roles vào document Firestore (Document ID là uid, role xác định theo collection parents)
        parent_payload = {
            "name": name,
            "email": email,
            "phone_number": phone_number,
            "is_active": is_active,
            "auth_provider": "google",
            "auth_status": "active",
        }
        if 'birthday' in data and data['birthday']:
            parent_payload['birthday'] = to_firestore_timestamp(data['birthday'])

        # 2. Tạo document phụ huynh trong collection parents (dùng auth_uid làm Document ID nếu có)
        new_id = ParentRepository.create_parent(parent_payload, uid=auth_uid)

        # 3. Tự động liên kết phụ huynh vào các hồ sơ học sinh
        ParentRepository.link_parent_to_students(
            parent_id=new_id,
            parent_email=email,
            parent_phone=phone_number,
            parent_name=name,
            student_ids=student_ids
        )

        # 4. Gửi email thông báo đã cấp quyền truy cập tài khoản phụ huynh
        email_info = send_account_granted_email(
            email=email,
            name=name,
            roles=["parent"],
        )

        app_cache.invalidate(PARENTS_OVERVIEW_CACHE_KEY, "students:overview")

        return {
            "success": True,
            "id": new_id,
            "message": "Cấp tài khoản phụ huynh thành công.",
            "email_sent": email_info.get("email_sent", False),
            "smtp_configured": email_info.get("smtp_configured", False),
            "email_error": email_info.get("error"),
        }

    @staticmethod
    def update_parent(parent_id, data):
        data = dict(data or {})
        student_ids = data.pop('student_ids', None)
        has_student_ids = student_ids is not None

        if 'email' in data:
            new_email = str(data.get('email') or '').strip().lower()
            if not new_email:
                return {"success": False, "error": "Email phụ huynh không được để trống"}
            existing = ParentRepository.find_parent_by_email(new_email)
            if existing and existing.get('id') != parent_id:
                return {"success": False, "error": "Email này đã được sử dụng bởi phụ huynh khác"}
            data['email'] = new_email

        if 'status' in data:
            data['is_active'] = (data.pop('status') == "Hoạt động")
        if 'birthday' in data:
            data['birthday'] = to_firestore_timestamp(data.get('birthday'))

        # Đồng bộ trạng thái khóa/mở với Firebase Auth
        if 'is_active' in data:
            try:
                auth.update_user(parent_id, disabled=not data.get('is_active'))
            except Exception as auth_err:
                print(f"Warning: could not update Auth user status for {parent_id}: {auth_err}")

        # Nếu có cập nhật liên kết học sinh
        if has_student_ids or 'name' in data or 'phone_number' in data:
            parent = ParentRepository.get_parent_by_id(parent_id) or {}
            ParentRepository.link_parent_to_students(
                parent_id=parent_id,
                parent_email=data.get('email') or parent.get('email', ''),
                parent_phone=data.get('phone_number') or parent.get('phone_number', ''),
                parent_name=data.get('name') or parent.get('name', ''),
                student_ids=student_ids
            )

        success = ParentRepository.update_parent(parent_id, data)
        if not success:
            return {"success": False, "error": "Cập nhật thất bại hoặc không tìm thấy phụ huynh"}
        app_cache.invalidate(PARENTS_OVERVIEW_CACHE_KEY, "students:overview")
        return {"success": True, "message": "Cập nhật thông tin thành công"}

    @staticmethod
    def delete_parent(parent_id):
        try:
            auth.update_user(parent_id, disabled=True)
        except Exception:
            pass
        success = ParentRepository.delete_parent(parent_id, soft_delete=True, firebase_uid=parent_id)
        if not success:
            return {"success": False, "error": "Xóa phụ huynh thất bại"}
        app_cache.invalidate(PARENTS_OVERVIEW_CACHE_KEY, "students:overview")
        return {"success": True, "message": "Đã vô hiệu hóa tài khoản phụ huynh"}