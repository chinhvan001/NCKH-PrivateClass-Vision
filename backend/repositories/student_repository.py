from firebase_admin import firestore
from repositories.parent_repository import ParentRepository
from utils.timestamp_utils import to_firestore_timestamp

db = firestore.client()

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
    def create_student(student_data):
        timestamp = firestore.SERVER_TIMESTAMP
        class_id_raw = student_data.pop('class_id', None)
        clean_class_id = str(class_id_raw).strip() if class_id_raw and str(class_id_raw).strip() not in ['None', 'null', 'undefined', 'nan'] else ""
        student_data['class_id'] = clean_class_id

        # 1 & 2. Gmail trong hồ sơ học sinh chính là Gmail của Phụ huynh (parent_email)
        legacy_email = (
            student_data.pop('e-mail', None)
            or student_data.pop('email', None)
            or student_data.pop('student_email', None)
            or ""
        )
        parent_email_raw = (
            student_data.pop('parent_email', None)
            or student_data.pop('parentEmail', None)
            or student_data.pop('parent_mail', None)
            or legacy_email
            or ""
        )
        clean_parent_email = (
            str(parent_email_raw).strip().lower()
            if parent_email_raw and str(parent_email_raw).strip().lower() not in ['nan', 'none', 'null', '']
            else ""
        )
        student_data['parent_email'] = clean_parent_email
        student_data['e-mail'] = clean_parent_email

        parent_name = student_data.get('parent_name', '')
        parent_phone = student_data.get('parent_phonenumber') or student_data.get('phone_number') or ""

        if clean_parent_email:
            ensure_res = ParentRepository.ensure_parent_account_by_email(
                email=clean_parent_email,
                name=parent_name,
                phone_number=parent_phone,
                send_email=True,
            )
            resolved_parent_id = ensure_res.get('parent_id')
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

        # 4. Khởi tạo student_note & chuyển birthday sang Firestore Timestamp
        if 'student_note' not in student_data:
            student_data['student_note'] = {}

        if 'birthday' in student_data:
            student_data['birthday'] = to_firestore_timestamp(student_data.get('birthday'))

        student_data['created_at'] = timestamp
        student_data['updated_at'] = timestamp

        ref = db.collection('students').document()
        ref.set(student_data)
        student_id = ref.id

        if clean_class_id:
            db.collection('class_members').add({
                'student_id': student_id,
                'class_id': clean_class_id,
                'status': 'active',
                'assigned_at': timestamp
            })

        return student_id

    @staticmethod
    def update_student(student_id, student_data):
        timestamp = firestore.SERVER_TIMESTAMP
        has_class_id = 'class_id' in student_data
        class_id_raw = student_data.pop('class_id', None)
        clean_class_id = (
            str(class_id_raw).strip()
            if class_id_raw and str(class_id_raw).strip() not in ['None', 'null', 'undefined', 'nan']
            else ""
        )
        if has_class_id:
            student_data['class_id'] = clean_class_id
        
        status_val = student_data.pop('status', None)
        if status_val is not None:
            if status_val == "Đang học":
                student_data['is_active'] = True
            elif status_val == "Tạm nghỉ":
                student_data['is_active'] = 'paused'
            elif status_val == "Đã thôi học":
                student_data['is_active'] = False

        # Nếu cập nhật parent_email -> lưu parent_email & tự động gắn parent_id (quét hoặc cấp mới tài khoản phụ huynh)
        if 'parent_email' in student_data or 'parentEmail' in student_data:
            raw_pe = student_data.pop('parentEmail', None)
            if 'parent_email' in student_data:
                raw_pe = student_data.get('parent_email')
            clean_pe = (
                str(raw_pe).strip().lower()
                if raw_pe and str(raw_pe).strip().lower() not in ['nan', 'none', 'null', '']
                else ""
            )
            student_data['parent_email'] = clean_pe
            if clean_pe:
                ensure_res = ParentRepository.ensure_parent_account_by_email(
                    email=clean_pe,
                    name=student_data.get('parent_name', ''),
                    phone_number=student_data.get('parent_phonenumber', ''),
                    send_email=True,
                )
                if ensure_res.get('parent_id'):
                    student_data['parent_id'] = ensure_res['parent_id']

        if 'birthday' in student_data:
            student_data['birthday'] = to_firestore_timestamp(student_data.get('birthday'))

        student_data['updated_at'] = timestamp
        
        doc_ref = db.collection('students').document(student_id)
        if not doc_ref.get().exists:
            return False
            
        doc_ref.update(student_data)

        if has_class_id:
            members_ref = list(db.collection('class_members').where('student_id', '==', student_id).stream())
            if clean_class_id:
                updated = False
                for m in members_ref:
                    db.collection('class_members').document(m.id).update({
                        'class_id': clean_class_id,
                        'status': 'active',
                        'updated_at': timestamp
                    })
                    updated = True
                if not updated:
                    db.collection('class_members').add({
                        'student_id': student_id,
                        'class_id': clean_class_id,
                        'status': 'active',
                        'assigned_at': timestamp
                    })
            else:
                for m in members_ref:
                    db.collection('class_members').document(m.id).update({
                        'status': 'inactive',
                        'updated_at': timestamp
                    })

        return True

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
        """
        Tải 1 lần duy nhất bảng classes và class_members để ánh xạ student_id -> (class_id, class_name),
        loại bỏ hoàn toàn lỗi truy vấn N+1 khi tải danh sách học sinh.
        """
        student_map = {}
        class_names = {}
        try:
            for col in ['classes', 'classrooms']:
                docs = list(db.collection(col).stream())
                for d in docs:
                    c_data = d.to_dict() or {}
                    c_name = c_data.get('name') or c_data.get('class_name') or 'Chưa rõ'
                    class_names[d.id] = c_name
                    seat_map = c_data.get('seat_map') or c_data.get('seatmap') or {}
                    if isinstance(seat_map, dict):
                        for seat_val in seat_map.values():
                            if isinstance(seat_val, dict) and seat_val.get('student_id'):
                                student_map[seat_val['student_id']] = (d.id, c_name)
                if docs:
                    break

            for m in db.collection('class_members').stream():
                m_data = m.to_dict() or {}
                if m_data.get('status') == 'active':
                    sid = m_data.get('student_id')
                    cid = m_data.get('class_id')
                    if sid and cid and sid not in student_map:
                        student_map[sid] = (cid, class_names.get(cid, 'Chưa rõ'))
        except Exception as e:
            print(f"Error building student class map: {e}")

        classes_list = [{"id": cid, "name": cname} for cid, cname in class_names.items()]
        return student_map, classes_list

    @staticmethod
    def get_current_class_id_and_name(student_id):
        """Ưu tiên đọc class_id trực tiếp trên document students rồi truy vấn sang classes; fallback sang seat_map/class_members."""
        try:
            student_doc = db.collection('students').document(student_id).get()
            if student_doc.exists:
                s_data = student_doc.to_dict() or {}
                direct_class_id = str(s_data.get('class_id') or '').strip()
                if direct_class_id:
                    class_doc = db.collection('classes').document(direct_class_id).get()
                    if class_doc.exists:
                        c_data = class_doc.to_dict() or {}
                        return direct_class_id, c_data.get('name') or c_data.get('class_name', 'Chưa rõ')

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