import unicodedata

from repositories.student_repository import StudentRepository

GENDER_LABELS = {"nam": "Nam", "male": "Nam", "nữ": "Nữ", "nu": "Nữ", "female": "Nữ"}


def gender_label(value):
    """'Nam'/'Nữ' từ giới tính web (Nam, Nữ) hoặc app (male, female) lưu; '' nếu không rõ."""
    return GENDER_LABELS.get(unicodedata.normalize("NFC", str(value or "")).strip().lower(), "")


class StudentService:
    @staticmethod
    def _parse_status(is_active):
        """Hàm phụ trợ chuẩn hóa trạng thái học sinh"""
        if is_active is True or is_active == "Đang học":
            return "Đang học"
        elif is_active == 'paused' or is_active == "Tạm nghỉ":
            return "Tạm nghỉ"
        else:
            return "Đã thôi học"

    @staticmethod
    def get_students_overview(query_params):
        raw_students = StudentRepository.get_all_students()
        
        total = len(raw_students)
        active_count = sum(1 for s in raw_students if s.get('is_active') is True or s.get('is_active') == "Đang học")
        paused_count = sum(1 for s in raw_students if s.get('is_active') == 'paused' or s.get('is_active') == "Tạm nghỉ")
        dropped_count = sum(1 for s in raw_students if s.get('is_active') is False or s.get('is_active') == "Đã thôi học")

        result_list = []
        class_map = StudentRepository.get_class_map()
        for s in raw_students:
            student_id = s.get('id')
            class_id, current_class = class_map.get(student_id, ('', 'Chưa phân lớp'))
            
            status_str = StudentService._parse_status(s.get('is_active'))

            result_list.append({
                "id": student_id,
                "full_name": s.get('full_name', ''),
                "birthday": s.get('birthday'),
                "gender": gender_label(s.get('gender')),
                "class_id": class_id,
                "current_class": current_class,
                "status": status_str,
                "phone_number": s.get('parent_phonenumber', ''),
                "parent_name": s.get('parent_name', 'Chưa cập nhật'),
                "parent_phonenumber": s.get('parent_phonenumber', ''),
                "e-mail": s.get('e-mail') or s.get('email', ''),
                "parent_id": s.get('parent_id', ''),
                "parent_email": s.get('parent_email', ''),
            })

        classes = StudentRepository.get_all_classes()

        return {
            "success": True,
            "stats": {
                "total": total,
                "active": active_count,
                "paused": paused_count,
                "dropped": dropped_count
            },
            "classes": classes,
            "data": result_list
        }

    @staticmethod
    def get_student_detail(student_id):
        student = StudentRepository.get_student_by_id(student_id)
        if not student:
            return {"success": False, "error": "Không tìm thấy học sinh"}
        
        class_id, current_class = StudentRepository.get_current_class_id_and_name(student_id)
        student['class_id'] = class_id
        student['current_class'] = current_class

        student['gender'] = gender_label(student.get('gender'))
        
        # Đồng bộ hóa trạng thái chi tiết khớp tuyệt đối với danh sách chung
        student['status'] = StudentService._parse_status(student.get('is_active'))

        # Chuẩn hóa các trường bổ sung
        student['e-mail'] = student.get('e-mail') or student.get('email', '')
        student['parent_id'] = student.get('parent_id', '')

        return {"success": True, "data": student}

    @staticmethod
    def create_student(data):
        if not data.get('full_name'):
            return {"success": False, "error": "Họ và tên không được để trống"}
        new_id = StudentRepository.create_student(data)
        return {"success": True, "id": new_id, "message": "Thêm học sinh thành công"}

    @staticmethod
    def update_student(student_id, data):
        success = StudentRepository.update_student(student_id, data)
        if not success:
            return {"success": False, "error": "Cập nhật thất bại hoặc không tìm thấy học sinh"}
        return {"success": True, "message": "Cập nhật thành công"}

    @staticmethod
    def delete_student(student_id):
        success = StudentRepository.delete_student(student_id, soft_delete=True)
        if not success:
            return {"success": False, "error": "Xóa học sinh thất bại"}
        return {"success": True, "message": "Đã chuyển trạng thái học sinh thành thôi học"}