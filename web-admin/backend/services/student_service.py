import unicodedata

from repositories.class_repository import ClassRepository
from repositories.student_repository import StudentRepository
from repositories.parent_repository import ParentRepository
from services.class_service import ClassService
from routes.test_helpers import birthday_text
from utils.cache import app_cache
from utils.timestamp_utils import format_date_iso

STUDENTS_OVERVIEW_CACHE_KEY = "students:overview"
STUDENTS_CACHE_TTL = 60.0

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

        class_names = {item["id"]: item["name"] for item in classes}
        result_list = []
        for s in raw_students:
            student_id = s.get('id')
            if 'class_id' in s:  # lớp là students.class_id (rỗng: chưa phân lớp); seat_map chỉ là chỗ ngồi
                class_id = s['class_id'] if s['class_id'] in class_names else ''
                current_class = class_names.get(class_id, 'Chưa phân lớp')
            else:  # dữ liệu cũ chưa có class_id: theo seat_map, class_members
                class_id, current_class = student_class_map.get(student_id, ('', 'Chưa phân lớp'))
            
            status_str = StudentService._parse_status(s.get('is_active'))
            parent_id = s.get('parent_id', '') or ''
            parent_email = s.get('parent_email') or s.get('e-mail') or s.get('email') or parent_email_by_id.get(parent_id, '')

            result_list.append({
                "id": student_id,
                "full_name": s.get('full_name', ''),
                "birthday": format_date_iso(s.get('birthday')),
                "gender": gender_label(s.get('gender')),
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

        student['gender'] = gender_label(student.get('gender'))
        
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
        if 'birthday' in data:  # ngày sinh lưu "YYYY-MM-DD"
            data['birthday'] = birthday_text(data['birthday'])
            if data['birthday'] is None:
                return {"success": False, "error": "Ngày sinh không hợp lệ (ngày/tháng/năm)."}
        new_id = StudentRepository.create_student(data)
        app_cache.invalidate(STUDENTS_OVERVIEW_CACHE_KEY, "parents:overview", "dashboard:summary")
        ClassService._invalidate_classes_cache()  # trang lớp: sĩ số, danh sách học sinh
        return {"success": True, "id": new_id, "message": "Thêm học sinh thành công"}

    @staticmethod
    def update_student(student_id, data):
        class_changed = 'class_id' in data
        if 'birthday' in data:  # ngày sinh lưu "YYYY-MM-DD"
            data['birthday'] = birthday_text(data['birthday'])
            if data['birthday'] is None:
                return {"success": False, "error": "Ngày sinh không hợp lệ (ngày/tháng/năm)."}
        success = StudentRepository.update_student(student_id, data)
        if not success:
            return {"success": False, "error": "Cập nhật thất bại hoặc không tìm thấy học sinh"}
        app_cache.invalidate(STUDENTS_OVERVIEW_CACHE_KEY, "parents:overview", "dashboard:summary")
        if class_changed:  # trang lớp: danh sách học sinh, ghế (học sinh rời ghế ở lớp cũ)
            ClassService._invalidate_classes_cache()
            ClassRepository.invalidate_student_cache(student_id)
        return {"success": True, "message": "Cập nhật thành công"}

    @staticmethod
    def delete_student(student_id):
        success = StudentRepository.delete_student(student_id, soft_delete=True)
        if not success:
            return {"success": False, "error": "Xóa học sinh thất bại"}
        app_cache.invalidate(STUDENTS_OVERVIEW_CACHE_KEY, "dashboard:summary")
        return {"success": True, "message": "Đã chuyển trạng thái học sinh thành thôi học"}