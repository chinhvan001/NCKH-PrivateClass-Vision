from repositories.parent_repository import ParentRepository, clean_email, clean_text
from routes.test_helpers import birthday_text, set_login_disabled
from utils.cache import app_cache
from utils.timestamp_utils import format_date_iso

EDITABLE_FIELDS = ('name', 'birthday', 'phone_number')
SECRET_FIELDS = ('password_hash', 'password_reset_token', 'password_reset_expires_at')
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
    def _fields(data):
        """Field form được ghi (không nhận field lạ); status trên form -> is_active."""
        fields = {key: clean_text(data[key]) for key in EDITABLE_FIELDS if key in data}
        if 'birthday' in fields:  # "YYYY-MM-DD"; không hợp lệ thì None, create/update báo lỗi
            fields['birthday'] = birthday_text(data['birthday'])
        if 'status' in data:
            fields['is_active'] = data['status'] == "Hoạt động"
            fields['status'] = ParentService._parse_status(fields['is_active'])
        return fields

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
            return {"success": False, "error": "Không tìm thấy phụ huynh", "status": 404}

        for key in SECRET_FIELDS:
            parent.pop(key, None)
        parent['status'] = ParentService._parse_status(parent.get('is_active'))
        parent['birthday'] = format_date_iso(parent.get('birthday'))
        return {"success": True, "data": parent}

    @staticmethod
    def create_parent(data):
        """Hồ sơ parents/{uid} kèm tài khoản đăng nhập Google của app phụ huynh (vai trò parent), gắn con (student_ids
        chọn trên form, cộng học sinh có parent_email là email này) và gửi email báo đã cấp quyền."""
        fields = ParentService._fields(data)
        if not fields.get('name'):
            return {"success": False, "error": "Họ và tên phụ huynh không được để trống", "status": 400}
        if fields.get('birthday', '') is None:
            return {"success": False, "error": "Ngày sinh không hợp lệ (ngày/tháng/năm).", "status": 400}
        email = clean_email(data.get('email'))
        if not email:
            return {"success": False, "error": "Email phụ huynh không được để trống", "status": 400}
        if ParentRepository.find_by_email(email):
            return {"success": False, "error": "Email này đã có hồ sơ phụ huynh", "status": 409}
        account = ParentRepository.ensure_parent_account_by_email(email, fields['name'], fields.get('phone_number', ''))
        new_id = account['parent_id']
        if not new_id:
            return {"success": False, "error": "Không tạo được tài khoản đăng nhập cho phụ huynh, hãy thử lại", "status": 503}
        ParentRepository.update_parent(new_id, fields)
        ParentRepository.link_parent_to_students(
            new_id, email, fields.get('phone_number', ''), fields['name'], data.get('student_ids')
        )
        app_cache.invalidate(PARENTS_OVERVIEW_CACHE_KEY, "students:overview")
        email_info = account.get('email_info') or {}
        return {
            "success": True,
            "id": new_id,
            "message": "Cấp tài khoản phụ huynh thành công.",
            "email_sent": email_info.get("email_sent", False),
            "smtp_configured": email_info.get("smtp_configured", False),
            "email_error": email_info.get("error"),
            "status": 201,
        }

    @staticmethod
    def update_parent(parent_id, data):
        parent = ParentRepository.get_parent_by_id(parent_id)
        if not parent:
            return {"success": False, "error": "Không tìm thấy phụ huynh", "status": 404}
        if 'email' in data and clean_email(data['email']) != clean_email(parent.get('email')):
            # email là tài khoản đăng nhập app (parents/{uid}): đổi email phải tạo phụ huynh mới
            return {"success": False, "error": "Không sửa được email: email là tài khoản đăng nhập app của phụ huynh", "status": 400}
        fields = ParentService._fields(data)
        if fields.get('birthday', '') is None:
            return {"success": False, "error": "Ngày sinh không hợp lệ (ngày/tháng/năm).", "status": 400}
        if 'name' in fields and not fields['name']:
            return {"success": False, "error": "Họ và tên phụ huynh không được để trống", "status": 400}
        if not ParentRepository.update_parent(parent_id, fields):
            return {"success": False, "error": "Không tìm thấy phụ huynh", "status": 404}
        if 'is_active' in fields:
            set_login_disabled(parent_id, not fields['is_active'], 'parents')
        if 'student_ids' in data or 'name' in fields or 'phone_number' in fields:
            ParentRepository.link_parent_to_students(
                parent_id,
                parent.get('email', ''),
                fields.get('phone_number', parent.get('phone_number', '')),
                fields.get('name') or parent.get('name', ''),
                data.get('student_ids'),
            )
        app_cache.invalidate(PARENTS_OVERVIEW_CACHE_KEY, "students:overview")
        return {"success": True, "message": "Cập nhật thông tin thành công"}

    @staticmethod
    def delete_parent(parent_id):
        success = ParentRepository.delete_parent(parent_id, soft_delete=True)
        if not success:
            return {"success": False, "error": "Không tìm thấy phụ huynh", "status": 404}
        set_login_disabled(parent_id, True, 'parents')
        app_cache.invalidate(PARENTS_OVERVIEW_CACHE_KEY, "students:overview")
        return {"success": True, "message": "Đã vô hiệu hóa tài khoản phụ huynh"}
