from firebase_admin import firestore
from repositories.parent_repository import ParentRepository

db = firestore.client()

class StudentRepository:
    @staticmethod
    def get_all_students(filters=None):
        try:
            ref = db.collection('students2')
            docs = ref.stream()
            students = []
            for doc in docs:
                data = doc.to_dict()
                data['id'] = doc.id
                students.append(data)
            return students
        except Exception as e:
            print(f"Error fetching students: {e}")
            return []

    @staticmethod
    def get_all_classes():
        try:
            classes = []
            for col in ['classes2', 'classes', 'classrooms']:
                docs = db.collection(col).stream()
                for d in docs:
                    c_data = d.to_dict() or {}
                    classes.append({
                        "id": d.id,
                        "name": c_data.get("name") or c_data.get("class_name") or "Lớp học"
                    })
                if classes:
                    break
            return classes
        except Exception:
            return []

    @staticmethod
    def get_student_by_id(student_id):
        doc = db.collection('students2').document(student_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        data['id'] = doc.id
        
        try:
            # 1. Lấy ghi chú của học sinh từ các sessions (monitored_students)
            from repositories.report_repository import ReportRepository
            session_notes = ReportRepository.get_notes_for_student(student_id)
            
            # 2. Lấy thêm ghi chú từ subcollection student_note (nếu có để bảo toàn dữ liệu cũ)
            notes_ref = db.collection('students2').document(student_id).collection('student_note').stream()
            legacy_notes = []
            for n in notes_ref:
                n_data = n.to_dict() or {}
                n_data['id'] = n.id
                legacy_notes.append(n_data)
                
            existing_contents = {n.get('content') for n in session_notes if n.get('content')}
            combined_notes = list(session_notes)
            for leg in legacy_notes:
                if leg.get('content') and leg.get('content') not in existing_contents:
                    combined_notes.append(leg)
                    
            data['notes'] = combined_notes
        except Exception as e:
            print(f"Error loading notes for student {student_id}: {e}")
            data['notes'] = []
            
        return data

    @staticmethod
    def create_student(student_data):
        timestamp = firestore.SERVER_TIMESTAMP
        class_id = student_data.pop('class_id', None)

        # 1. Bổ sung và chuẩn hóa trường email của học sinh (e-mail)
        student_email = (
            student_data.pop('e-mail', None)
            or student_data.pop('email', None)
            or student_data.pop('student_email', None)
            or ""
        )
        student_data['e-mail'] = str(student_email).strip() if student_email and str(student_email).strip() not in ['nan', 'None'] else ""

        # 2. Logic tự động xử lý tài khoản Phụ huynh (parent_id) và Email Phụ huynh
        parent_email = (
            student_data.pop('parent_email', None)
            or student_data.pop('parentEmail', None)
            or student_data.pop('parent_mail', None)
            or ""
        )
        parent_name = student_data.get('parent_name', '')
        parent_phone = student_data.get('parent_phonenumber') or student_data.get('phone_number') or ""

        if parent_email and str(parent_email).strip() not in ['nan', 'None', '']:
            resolved_parent_id = ParentRepository.find_or_create_by_email(str(parent_email).strip(), parent_name, parent_phone)
            if resolved_parent_id:
                student_data['parent_id'] = resolved_parent_id

        if 'parent_id' not in student_data or student_data['parent_id'] is None:
            student_data['parent_id'] = ""

        # 3. Chuẩn hóa các trường bắt buộc
        student_data['full_name'] = str(student_data.get('full_name', '')).strip()
        gender_val = student_data.get('gender')
        student_data['gender'] = "Nữ" if gender_val in ['female', 'Female', 'Nữ'] else "Nam"

        status_val = student_data.get('status', 'Đang học')
        student_data['status'] = status_val if status_val in ['Đang học', 'Tạm nghỉ', 'Đã thôi học'] else 'Đang học'

        if 'is_active' not in student_data or student_data['is_active'] is None:
            if student_data['status'] == 'Đang học':
                student_data['is_active'] = True
            elif student_data['status'] == 'Tạm nghỉ':
                student_data['is_active'] = 'paused'
            else:
                student_data['is_active'] = False

        student_data['parent_name'] = str(parent_name).strip() if parent_name and str(parent_name).strip() not in ['nan', 'None'] else ""
        student_data['parent_phonenumber'] = str(parent_phone).strip() if parent_phone and str(parent_phone).strip() not in ['nan', 'None'] else ""

        # 4. Khởi tạo student_note
        if 'student_note' not in student_data:
            student_data['student_note'] = {}

        student_data['created_at'] = timestamp
        student_data['updated_at'] = timestamp

        ref = db.collection('students2').document()
        ref.set(student_data)
        student_id = ref.id

        if class_id:
            db.collection('class_members').add({
                'student_id': student_id,
                'class_id': class_id,
                'status': 'active',
                'assigned_at': timestamp
            })

        return student_id

    @staticmethod
    def update_student(student_id, student_data):
        timestamp = firestore.SERVER_TIMESTAMP
        class_id = student_data.pop('class_id', None)
        
        status_val = student_data.pop('status', None)
        if status_val is not None:
            if status_val == "Đang học":
                student_data['is_active'] = True
            elif status_val == "Tạm nghỉ":
                student_data['is_active'] = 'paused'
            elif status_val == "Đã thôi học":
                student_data['is_active'] = False

        student_data['updated_at'] = timestamp
        
        doc_ref = db.collection('students2').document(student_id)
        if not doc_ref.get().exists:
            return False
            
        doc_ref.update(student_data)

        if class_id is not None:
            members_ref = db.collection('class_members').where('student_id', '==', student_id).stream()
            updated = False
            for m in members_ref:
                db.collection('class_members').document(m.id).update({
                    'class_id': class_id,
                    'status': 'active',
                    'updated_at': timestamp
                })
                updated = True
            if not updated and class_id:
                db.collection('class_members').add({
                    'student_id': student_id,
                    'class_id': class_id,
                    'status': 'active',
                    'assigned_at': timestamp
                })

        return True

    @staticmethod
    def delete_student(student_id, soft_delete=True):
        doc_ref = db.collection('students2').document(student_id)
        if not doc_ref.get().exists:
            return False
        if soft_delete:
            doc_ref.update({
                'is_active': False,
                'updated_at': firestore.SERVER_TIMESTAMP
            })
        else:
            doc_ref.delete()
        return True

    @staticmethod
    def get_current_class_id_and_name(student_id):
        """Hàm này đã được tối ưu hóa sẵn, bạn có thể truyền thêm map dữ liệu vào nếu muốn quét hàng loạt"""
        try:
            for col in ['classes2', 'classes', 'classrooms']:
                docs = db.collection(col).stream()
                for d in docs:
                    c_data = d.to_dict() or {}
                    seat_map = c_data.get('seat_map', {})
                    if isinstance(seat_map, dict):
                        for seat_key, seat_val in seat_map.items():
                            if isinstance(seat_val, dict) and seat_val.get('student_id') == student_id:
                                c_name = c_data.get('name') or c_data.get('class_name', 'Chưa rõ')
                                return d.id, c_name

            members = db.collection('class_members').where('student_id', '==', student_id).stream()
            for m in members:
                m_data = m.to_dict()
                if m_data.get('status') == 'active':
                    class_id = m_data.get('class_id')
                    if class_id:
                        class_doc = db.collection('classes2').document(class_id).get()
                        if class_doc.exists:
                            c_data = class_doc.to_dict()
                            return class_id, c_data.get('name') or c_data.get('class_name', 'Chưa rõ')
        except Exception as e:
            print(f"Error getting class for student {student_id}: {e}")
        return '', 'Chưa phân lớp'