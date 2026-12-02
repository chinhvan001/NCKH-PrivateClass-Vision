from repositories.student_repository import StudentRepository
from repositories.parent_repository import ParentRepository
from utils.cache import app_cache
from utils.timestamp_utils import format_date_iso

STUDENTS_OVERVIEW_CACHE_KEY = "students:overview"
STUDENTS_CACHE_TTL = 60.0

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
        cached = app_cache.get(STUDENTS_OVERVIEW_CACHE_KEY)
        if cached is not None:
            return cached

        raw_students = StudentRepository.get_all_students()
        raw_parents = ParentRepository.get_all_parents()
        parent_email_by_id = {
            p.get('id'): (p.get('email') or p.get('e-mail') or '')
            for p in raw_parents
            if p.get('id')
        }

        # Nạp 1 lần bản đồ lớp học thay vì quét lại Firestore cho từng học sinh (khử N+1)
        student_class_map, classes = StudentRepository.get_student_class_map()
        class_name_by_id = {c['id']: c['name'] for c in classes}
        
        total = len(raw_students)
        active_count = sum(1 for s in raw_students if s.get('is_active') is True or s.get('is_active') == "Đang học")
        paused_count = sum(1 for s in raw_students if s.get('is_active') == 'paused' or s.get('is_active') == "Tạm nghỉ")
        dropped_count = sum(1 for s in raw_students if s.get('is_active') is False or s.get('is_active') == "Đã thôi học")

        result_list = []
        for s in raw_students:
            student_id = s.get('id')
            direct_class_id = str(s.get('class_id') or '').strip()
            if direct_class_id and direct_class_id in class_name_by_id:
                class_id, current_class = direct_class_id, class_name_by_id[direct_class_id]
            else:
                class_id, current_class = student_class_map.get(student_id, ('', 'Chưa phân lớp'))
            
            status_str = StudentService._parse_status(s.get('is_active'))
            parent_id = s.get('parent_id', '') or ''
            parent_email = s.get('parent_email') or s.get('e-mail') or s.get('email') or parent_email_by_id.get(parent_id, '')

            result_list.append({
                "id": student_id,
                "full_name": s.get('full_name', ''),
                "birthday": format_date_iso(s.get('birthday')),
                "gender": "Nam" if s.get('gender') in ['male', 'Nam'] else "Nữ",
                "class_id": class_id,
                "current_class": current_class,
                "status": status_str,
                "phone_number": s.get('parent_phonenumber', ''),
                "parent_name": s.get('parent_name', 'Chưa cập nhật'),
                "parent_phonenumber": s.get('parent_phonenumber', ''),
                "parent_email": parent_email,
                "e-mail": s.get('e-mail') or s.get('email', ''),
                "parent_id": parent_id,
            })

        response_payload = {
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
        app_cache.set(STUDENTS_OVERVIEW_CACHE_KEY, response_payload, ttl=STUDENTS_CACHE_TTL)
        return response_payload

    @staticmethod
    def get_student_detail(student_id):
        student = StudentRepository.get_student_by_id(student_id)
        if not student:
            return {"success": False, "error": "Không tìm thấy học sinh"}
        
        class_id, current_class = StudentRepository.get_current_class_id_and_name(student_id)
        student['class_id'] = class_id
        student['current_class'] = current_class

        gender_val = student.get('gender')
        student['gender'] = "Nam" if gender_val in ['male', 'Nam'] else "Nữ"
        
        # Đồng bộ hóa trạng thái chi tiết khớp tuyệt đối với danh sách chung
        student['status'] = StudentService._parse_status(student.get('is_active'))

        # Chuẩn hóa các trường bổ sung
        student['birthday'] = format_date_iso(student.get('birthday'))
        student['e-mail'] = student.get('e-mail') or student.get('email', '')
        student['parent_id'] = student.get('parent_id', '') or ''
        parent_email = student.get('parent_email', '')
        if not parent_email and student['parent_id']:
            p_doc = ParentRepository.get_parent_by_id(student['parent_id'])
            if p_doc:
                parent_email = p_doc.get('email') or p_doc.get('e-mail') or ''
        student['parent_email'] = parent_email

        return {"success": True, "data": student}

    @staticmethod
    def create_student(data):
        if not data.get('full_name'):
            return {"success": False, "error": "Họ và tên không được để trống"}
        new_id = StudentRepository.create_student(data)
        app_cache.invalidate(STUDENTS_OVERVIEW_CACHE_KEY, "parents:overview", "dashboard:summary")
        from services.class_service import ClassService
        ClassService._invalidate_classes_cache()
        return {"success": True, "id": new_id, "message": "Thêm học sinh thành công"}

    @staticmethod
    def update_student(student_id, data):
        success = StudentRepository.update_student(student_id, data)
        if not success:
            return {"success": False, "error": "Cập nhật thất bại hoặc không tìm thấy học sinh"}
        app_cache.invalidate(STUDENTS_OVERVIEW_CACHE_KEY, "parents:overview", "dashboard:summary")
        from services.class_service import ClassService
        ClassService._invalidate_classes_cache()
        return {"success": True, "message": "Cập nhật thành công"}

    @staticmethod
    def delete_student(student_id):
        success = StudentRepository.delete_student(student_id, soft_delete=True)
        if not success:
            return {"success": False, "error": "Xóa học sinh thất bại"}
        app_cache.invalidate(STUDENTS_OVERVIEW_CACHE_KEY, "dashboard:summary")
        return {"success": True, "message": "Đã chuyển trạng thái học sinh thành thôi học"}