from repositories.parent_repository import ParentRepository

class ParentService:
    @staticmethod
    def _parse_status(is_active):
        if is_active is True or is_active == "Hoạt động":
            return "Hoạt động"
        else:
            return "Đã khóa"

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
            return {"success": False, "error": "Không tìm thấy phụ huynh"}
        
        parent['status'] = ParentService._parse_status(parent.get('is_active'))
        return {"success": True, "data": parent}

    @staticmethod
    def get_or_create_parent_by_email(email, name="", phone_number=""):
        return ParentRepository.find_or_create_by_email(email, name, phone_number)

    @staticmethod
    def create_parent(data):
        if not data.get('name'):
            return {"success": False, "error": "Họ và tên phụ huynh không được để trống"}
        
        # Chuẩn hóa trạng thái sang boolean nếu nhận từ form string
        if 'status' in data:
            data['is_active'] = (data.pop('status') == "Hoạt động")

        new_id = ParentRepository.create_parent(data)
        return {"success": True, "id": new_id, "message": "Thêm phụ huynh thành công"}

    @staticmethod
    def update_parent(parent_id, data):
        if 'status' in data:
            data['is_active'] = (data.pop('status') == "Hoạt động")

        success = ParentRepository.update_parent(parent_id, data)
        if not success:
            return {"success": False, "error": "Cập nhật thất bại hoặc không tìm thấy phụ huynh"}
        return {"success": True, "message": "Cập nhật thông tin thành công"}

    @staticmethod
    def delete_parent(parent_id):
        success = ParentRepository.delete_parent(parent_id, soft_delete=True)
        if not success:
            return {"success": False, "error": "Xóa phụ huynh thất bại"}
        return {"success": True, "message": "Đã vô hiệu hóa tài khoản phụ huynh"}