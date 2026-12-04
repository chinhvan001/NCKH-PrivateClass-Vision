from firebase_admin import firestore

from repositories.parent_repository import ParentRepository, clean_email
from routes.test_helpers import commit_writes

db = firestore.client()
# Trạng thái trên form -> is_active (web lưu 'paused' cho Tạm nghỉ; StudentService._parse_status đọc ngược lại)
STATUS_ACTIVE = {'Đang học': True, 'Tạm nghỉ': 'paused', 'Đã thôi học': False}
PARENT_EMAIL_KEYS = ('parent_email', 'parentEmail', 'parent_mail')  # tên cột của form và các file nhập


def clean_text(value):
    """Chuỗi gọn; '' cho None và 'nan'/'None' (ô trống khi đọc file), 'null'/'undefined' (form gửi giá trị rỗng)."""
    text = str(value or '').strip()
    return '' if text in ('nan', 'None', 'null', 'undefined') else text


class StudentRepository:
    @staticmethod
    def get_all_students(filters=None):
        try:
            ref = db.collection('students')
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
            for col in ['classes', 'classrooms']:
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
        doc = db.collection('students').document(student_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        data['id'] = doc.id
        
        try:
            # 1. Lấy ghi chú của học sinh từ các sessions (monitored_students)
            from repositories.report_repository import ReportRepository
            session_notes = ReportRepository.get_notes_for_student(student_id)
            
            # 2. Lấy thêm ghi chú từ subcollection student_note (nếu có để bảo toàn dữ liệu cũ)
            notes_ref = db.collection('students').document(student_id).collection('student_note').stream()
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
    def link_parent(student_data):
        """parent_email -> hồ sơ parents/{uid}, tài khoản Google vai trò parent (email báo đã cấp quyền khi tài khoản
        mới) và students.parent_id (app phụ huynh tìm con theo parent_id == uid). parent_email vẫn lưu trên học sinh để
        jobs/link_accounts.py liên kết lại khi Firebase Auth lỗi; ô để trống thì lưu '' và giữ parent_id."""
        values = [clean_email(student_data.pop(key)) for key in PARENT_EMAIL_KEYS if key in student_data]
        if not values:
            return
        email = next((value for value in values if value), '')
        student_data['parent_email'] = email
        if not email:
            return
        account = ParentRepository.ensure_parent_account_by_email(
            email, student_data.get('parent_name', ''), student_data.get('parent_phonenumber', '')
        )
        if account['parent_id']:
            student_data['parent_id'] = account['parent_id']

    @staticmethod
    def new_student_writes(student_data):
        """[(ref, data)] thêm 1 học sinh (form Thêm học sinh và nhập từ file); lớp lưu ở students.class_id."""
        timestamp = firestore.SERVER_TIMESTAMP
        student_data['class_id'] = clean_text(student_data.get('class_id'))
        # Gmail trong hồ sơ học sinh là Gmail phụ huynh: e-mail cũ của form và file nhập dùng làm parent_email
        emails = [clean_text(student_data.pop(key, None)) for key in ('e-mail', 'email', 'student_email')]
        legacy_email = next((email for email in emails if email), '')
        if legacy_email and not any(clean_email(student_data.get(key)) for key in PARENT_EMAIL_KEYS):
            student_data['parent_email'] = legacy_email
        StudentRepository.link_parent(student_data)
        student_data.setdefault('parent_email', '')
        student_data['e-mail'] = student_data['parent_email']
        student_data.setdefault('parent_id', '')
        student_data['full_name'] = clean_text(student_data.get('full_name'))
        student_data['parent_name'] = clean_text(student_data.get('parent_name'))
        student_data['parent_phonenumber'] = clean_text(student_data.get('parent_phonenumber'))
        if student_data.get('status') not in STATUS_ACTIVE:
            student_data['status'] = 'Đang học'
        if student_data.get('is_active') is None:
            student_data['is_active'] = STATUS_ACTIVE[student_data['status']]
        student_data.setdefault('student_note', {})
        student_data['created_at'] = timestamp
        student_data['updated_at'] = timestamp

        return [(db.collection('students').document(), student_data)]

    @staticmethod
    def create_student(student_data):
        writes = StudentRepository.new_student_writes(student_data)
        commit_writes(writes)
        return writes[0][0].id

    @staticmethod
    def update_student(student_id, student_data):
        timestamp = firestore.SERVER_TIMESTAMP
        if 'class_id' in student_data:  # lớp của học sinh: students.class_id ('' là chưa phân lớp)
            student_data['class_id'] = clean_text(student_data['class_id'])

        status_val = student_data.pop('status', None)
        if status_val in STATUS_ACTIVE:  # lưu cả status để khớp is_active (lúc tạo cũng lưu cả hai)
            student_data['status'] = status_val
            student_data['is_active'] = STATUS_ACTIVE[status_val]

        StudentRepository.link_parent(student_data)
        student_data['updated_at'] = timestamp
        
        doc_ref = db.collection('students').document(student_id)
        current = doc_ref.get()
        if not current.exists:
            return False

        doc_ref.update(student_data)
        if 'class_id' in student_data and student_data['class_id'] != (current.to_dict() or {}).get('class_id'):
            StudentRepository.leave_other_seats(student_id, student_data['class_id'])
        return True

    @staticmethod
    def leave_other_seats(student_id, class_id):
        """Bỏ học sinh khỏi ghế ở các lớp không phải class_id (đổi lớp): lớp là students.class_id, seat_map chỉ là chỗ
        ngồi trong lớp đó. Trả các lớp đã sửa."""
        changed = []
        for doc in db.collection('classes').stream():
            seat_map = (doc.to_dict() or {}).get('seat_map')
            if doc.id == class_id or not isinstance(seat_map, dict):
                continue
            seats = [seat for seat in seat_map.values() if isinstance(seat, dict) and seat.get('student_id') == student_id]
            for seat in seats:
                seat.update({'student_id': None, 'status': 'empty'})
            if seats:
                db.collection('classes').document(doc.id).update(
                    {'seat_map': seat_map, 'updated_at': firestore.SERVER_TIMESTAMP}
                )
                changed.append(doc.id)
        return changed

    @staticmethod
    def delete_student(student_id, soft_delete=True):
        doc_ref = db.collection('students').document(student_id)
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
    def get_student_class_map():
        """({student_id: (class_id, tên lớp)}, [{id, name}] các lớp cho ô chọn lớp), đọc mỗi collection một lần:
        seat_map trước, rồi class_members đang học của lớp còn tồn tại. Danh sách học sinh từng đọc lại mọi lớp cho
        từng học sinh (400 học sinh, 12 lớp: hơn 5.000 lượt đọc mỗi lần tải trang, hạn mức Firestore)."""
        student_map, class_names = {}, {}
        try:
            for col in ['classes', 'classrooms']:
                docs = list(db.collection(col).stream())
                for d in docs:
                    c_data = d.to_dict() or {}
                    c_name = c_data.get('name') or c_data.get('class_name') or 'Chưa rõ'
                    class_names[d.id] = c_name
                    seat_map = c_data.get('seat_map') or c_data.get('seatmap') or {}
                    for seat_val in (seat_map.values() if isinstance(seat_map, dict) else ()):
                        if isinstance(seat_val, dict) and seat_val.get('student_id'):
                            student_map.setdefault(seat_val['student_id'], (d.id, c_name))
                if docs:
                    break
            for m in db.collection('class_members').where('status', '==', 'active').stream():
                m_data = m.to_dict() or {}
                if m_data.get('student_id') and m_data.get('class_id') in class_names:
                    student_map.setdefault(m_data['student_id'], (m_data['class_id'], class_names[m_data['class_id']]))
        except Exception as e:
            print(f"Error building student class map: {e}")
        return student_map, [{"id": cid, "name": name} for cid, name in class_names.items()]

    @staticmethod
    def get_current_class_id_and_name(student_id):
        """Lớp hiện tại của một học sinh (hồ sơ chi tiết): students.class_id, rồi seat_map, rồi class_members cũ;
        danh sách dùng get_student_class_map."""
        try:
            student = db.collection('students').document(student_id).get(field_paths=['class_id']).to_dict() or {}
            if 'class_id' in student:  # lớp là students.class_id (rỗng: chưa phân lớp); không suy từ seat_map
                class_doc = db.collection('classes').document(student['class_id']).get() if student['class_id'] else None
                if class_doc is None or not class_doc.exists:
                    return '', 'Chưa phân lớp'
                c_data = class_doc.to_dict() or {}
                return class_doc.id, c_data.get('name') or c_data.get('class_name', 'Chưa rõ')
            for col in ['classes', 'classrooms']:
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
                        class_doc = db.collection('classes').document(class_id).get()
                        if class_doc.exists:
                            c_data = class_doc.to_dict()
                            return class_id, c_data.get('name') or c_data.get('class_name', 'Chưa rõ')
        except Exception as e:
            print(f"Error getting class for student {student_id}: {e}")
        return '', 'Chưa phân lớp'