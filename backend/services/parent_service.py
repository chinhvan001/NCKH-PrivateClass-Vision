from repositories.parent_repository import ParentRepository, clean_email, clean_text

EDITABLE_FIELDS = ('name', 'birthday', 'phone_number')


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
        if 'status' in data:
            fields['is_active'] = data['status'] == "Hoạt động"
            fields['status'] = ParentService._parse_status(fields['is_active'])
        return fields

    @staticmethod
    def get_parents_overview():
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
                "name": p.get('name', ''),
                "birthday": p.get('birthday'),
                "email": p.get('email', ''),
                "phone_number": p.get('phone_number', ''),
                "status": status_str,
                "is_active": p.get('is_active', True)
            })

        return {
            "success": True,
            "stats": {
                "total": total,
                "active": active_count,
                "inactive": inactive_count
            },
            "data": result_list
        }

    @staticmethod
    def get_parent_detail(parent_id):
        parent = ParentRepository.get_parent_by_id(parent_id)
        if not parent:
            return {"success": False, "error": "Không tìm thấy phụ huynh", "status": 404}

        parent['status'] = ParentService._parse_status(parent.get('is_active'))
        return {"success": True, "data": parent}

    @staticmethod
    def create_parent(data):
        """Có email: hồ sơ parents/{uid} kèm tài khoản đăng nhập app phụ huynh. Không có email: chỉ để liên hệ."""
        fields = ParentService._fields(data)
        if not fields.get('name'):
            return {"success": False, "error": "Họ và tên phụ huynh không được để trống", "status": 400}
        email = clean_email(data.get('email'))
        if not email:
            new_id = ParentRepository.create_parent({**fields, 'email': ''})
        else:
            if ParentRepository.find_by_email(email):
                return {"success": False, "error": "Email này đã có hồ sơ phụ huynh", "status": 409}
            new_id = ParentRepository.find_or_create_by_email(email, fields['name'], fields.get('phone_number', ''))
            if not new_id:
                return {"success": False, "error": "Không tạo được tài khoản đăng nhập cho phụ huynh, hãy thử lại", "status": 503}
            ParentRepository.update_parent(new_id, fields)
        return {"success": True, "id": new_id, "message": "Thêm phụ huynh thành công", "status": 201}

    @staticmethod
    def update_parent(parent_id, data):
        parent = ParentRepository.get_parent_by_id(parent_id)
        if not parent:
            return {"success": False, "error": "Không tìm thấy phụ huynh", "status": 404}
        if 'email' in data and clean_email(data['email']) != clean_email(parent.get('email')):
            # email là tài khoản đăng nhập app (parents/{uid}): đổi email phải tạo phụ huynh mới
            return {"success": False, "error": "Không sửa được email: email là tài khoản đăng nhập app của phụ huynh", "status": 400}
        fields = ParentService._fields(data)
        if 'name' in fields and not fields['name']:
            return {"success": False, "error": "Họ và tên phụ huynh không được để trống", "status": 400}
        if not ParentRepository.update_parent(parent_id, fields):
            return {"success": False, "error": "Không tìm thấy phụ huynh", "status": 404}
        return {"success": True, "message": "Cập nhật thông tin thành công"}

    @staticmethod
    def delete_parent(parent_id):
        success = ParentRepository.delete_parent(parent_id, soft_delete=True)
        if not success:
            return {"success": False, "error": "Không tìm thấy phụ huynh", "status": 404}
        return {"success": True, "message": "Đã vô hiệu hóa tài khoản phụ huynh"}
