import time
from threading import Lock
from firebase_admin import firestore as admin_firestore
from repositories.student_repository import StudentRepository
from services import monitoring_service

db = admin_firestore.client()

class ReportRepository:
    _cache = None
    _classes = {}  # {class_id: {class_name, teacher_name}} cùng lần tải với _cache: lớp chưa có học sinh vẫn hiện
    _cache_time = 0
    _CACHE_TTL = 30  # 30 seconds
    _cache_lock = Lock()

    @classmethod
    def invalidate_cache(cls):
        with cls._cache_lock:
            cls._cache = None
            cls._cache_time = 0

    @classmethod
    def get_all_reports(cls, force_refresh=False):
        """Lấy danh sách tất cả học sinh và ghi chú từ các session cụ thể (monitored_students),
        ánh xạ giáo viên, môn học và tối ưu hóa bộ nhớ đệm RAM để tránh quá tải Firebase"""
        with cls._cache_lock:
            if not force_refresh and cls._cache is not None and (time.time() - cls._cache_time < cls._CACHE_TTL):
                return list(cls._cache)

        try:
            reports = []

            # 1. Tải trước toàn bộ bảng Teachers vào bộ nhớ RAM
            teachers_map = {}
            try:
                for t_doc in db.collection('teachers').stream():
                    t_data = t_doc.to_dict() or {}
                    teachers_map[t_doc.id] = t_data.get('full_name') or t_data.get('name') or 'Giáo viên'
            except Exception:
                pass

            # 2. Tải trước danh sách Lớp học và sơ đồ chỗ ngồi để map học sinh -> lớp
            classes_map = {}
            class_directory = {}
            student_to_class = {}
            try:
                for col in ['classes', 'classrooms']:
                    for c_doc in db.collection(col).stream():
                        c_data = c_doc.to_dict() or {}
                        c_name = c_data.get('name') or c_data.get('class_name') or c_data.get('room_name')
                        if c_name:
                            classes_map[c_doc.id] = c_name
                        if col == 'classes' and c_data.get('status') != 'inactive':  # lớp đã xóa (xóa mềm) thì bỏ
                            class_directory[c_doc.id] = {
                                'class_name': c_name or c_doc.id,
                                'teacher_name': teachers_map.get(str(c_data.get('teacher_id') or '').strip(), ''),
                            }
                        smap = c_data.get('seat_map', {})
                        if isinstance(smap, dict):
                            for sk, sv in smap.items():
                                if isinstance(sv, dict) and sv.get('student_id'):
                                    student_to_class[sv.get('student_id')] = (c_doc.id, c_name)
            except Exception:
                pass

            try:
                for m in db.collection('class_members').stream():
                    md = m.to_dict() or {}
                    st_id = md.get('student_id')
                    cid = md.get('class_id')
                    if st_id and cid and st_id not in student_to_class:
                        student_to_class[st_id] = (cid, classes_map.get(cid, 'Chưa rõ'))
            except Exception:
                pass

            # 3. Lấy danh sách học sinh toàn trường
            raw_students = StudentRepository.get_all_students()
            students_map = {}
            for s in raw_students:
                s_id = s.get('id')
                if not s_id:
                    continue
                # Lớp của học sinh là students.class_id; sơ đồ ghế, class_members chỉ cho dữ liệu cũ chưa có trường này
                if 'class_id' in s:
                    c_id = str(s.get('class_id') or '').strip()
                    c_name = classes_map.get(c_id, 'Chưa phân lớp') if c_id else 'Chưa phân lớp'
                else:
                    c_id, c_name = student_to_class.get(s_id, ('', 'Chưa phân lớp'))
                students_map[s_id] = {
                    'full_name': s.get('full_name', 'Chưa rõ'),
                    'class_id': c_id,
                    'current_class': c_name,
                    'birthday': s.get('birthday') if isinstance(s.get('birthday'), str) else '',
                    'gender': s.get('gender') or '',
                }

            # 4. Truy vấn các ghi chú (note) nằm bên trong map ghế của từng session (session_seats; tiết cũ: trong
            # document tiết)
            from repositories.session_repository import local_strings  # session_repository import gián tiếp file này

            students_with_notes = set()

            try:
                seat_maps = {
                    doc.id: (doc.to_dict() or {}).get('monitored_students')
                    for doc in db.collection(monitoring_service.SEATS).stream()
                }
                for s_doc in db.collection('sessions').stream():
                    s_data = s_doc.to_dict() or {}
                    s_id = s_doc.id

                    session_teacher_id = s_data.get('teacher_id') or s_data.get('created_by')
                    teacher_name = 'Giáo viên'
                    if session_teacher_id:
                        clean_teacher_id = str(session_teacher_id).strip()
                        if clean_teacher_id in teachers_map:
                            teacher_name = teachers_map[clean_teacher_id]

                    subject = s_data.get('subject') or s_data.get('ten_mon', '---')
                    s_class_id = s_data.get('class_id', '')
                    s_class_name = classes_map.get(s_class_id) or s_data.get('class_name', '')

                    s_date = s_data.get('session_date') or s_data.get('date') or s_data.get('created_at')
                    if s_date and hasattr(s_date, 'isoformat'):
                        s_date = s_date.isoformat()
                    elif s_date:
                        s_date = str(s_date)

                    # Ngày giờ tiết theo giờ Việt Nam (Timestamp -> "YYYY-MM-DD", "HH:MM"; dữ liệu cũ đã là chuỗi)
                    when = {key: s_data.get(key) for key in ('session_date', 'start_time', 'end_time')}
                    when = {key: value if isinstance(value, str) else '' for key, value in when.items()}
                    when.update(local_strings(s_data))
                    monitored = seat_maps.get(s_id) or s_data.get('monitored_students')
                    if monitored and isinstance(monitored, dict):
                        for seat_key, st_info in monitored.items():
                            if isinstance(st_info, dict):
                                note_content = st_info.get('note')
                                if note_content and isinstance(note_content, str) and note_content.strip():
                                    st_id = st_info.get('student_id') or seat_key
                                    st_id_str = str(st_id).strip()
                                    students_with_notes.add(st_id_str)

                                    student_meta = students_map.get(st_id_str, {})
                                    st_name = student_meta.get('full_name') or st_info.get('full_name') or st_info.get('student_name') or 'Chưa rõ'
                                    st_class = student_meta.get('current_class') or s_class_name or 'Chưa phân lớp'
                                    st_class_id = student_meta.get('class_id') or s_class_id or ''

                                    reports.append({
                                        "id": f"{s_id}_{seat_key}",
                                        "session_id": s_id,
                                        "seat_id": seat_key,
                                        "student_id": st_id_str,
                                        "student_name": st_name,
                                        "class_id": st_class_id,
                                        "current_class": st_class,
                                        "teacher_name": teacher_name,
                                        "subject": subject,
                                        "content": note_content.strip(),
                                        "created_at": s_date,
                                        "period": s_data.get('period'),
                                        "session_date": when['session_date'][:10],
                                        "start_time": when['start_time'],
                                        "end_time": when['end_time'],
                                        "student_birthday": student_meta.get('birthday', ''),
                                        "student_gender": student_meta.get('gender', ''),
                                        "has_note": True,
                                        "type": "student_note"
                                    })
            except Exception as e:
                print(f"Error fetching session notes: {e}")

            # 5. Đối với học sinh chưa có nhận xét trong session nào, thêm dòng 'Chưa có nhận xét'
            for student in raw_students:
                s_id = student.get('id')
                if s_id and s_id not in students_with_notes:
                    student_meta = students_map.get(s_id, {})
                    reports.append({
                        "id": None,
                        "session_id": None,
                        "seat_id": None,
                        "student_id": s_id,
                        "student_name": student_meta.get('full_name', student.get('full_name', 'Chưa rõ')),
                        "class_id": student_meta.get('class_id', ''),
                        "current_class": student_meta.get('current_class', 'Chưa phân lớp'),
                        "teacher_name": "---",
                        "subject": "---",
                        "content": "Chưa có nhận xét",
                        "student_birthday": student_meta.get('birthday', ''),
                        "student_gender": student_meta.get('gender', ''),
                        "has_note": False,
                        "type": "student_note"
                    })

            # 6. Truy vấn Báo cáo hệ thống (system_issues)
            try:
                for issue in db.collection('system_issues').stream():
                    i_data = issue.to_dict() or {}
                    reports.append({
                        "id": issue.id,
                        "student_id": i_data.get('sender_id', ''),
                        "student_name": i_data.get('sender_name', 'Hệ thống'),
                        "class_id": '',
                        "current_class": 'Toàn hệ thống',
                        "teacher_name": i_data.get('reporter', 'Giáo viên/Phụ huynh'),
                        "subject": i_data.get('issue_type', 'Sự cố'),
                        "content": i_data.get('content', ''),
                        "has_note": True,
                        "type": "system_issue"
                    })
            except Exception:
                pass

            # 7. Truy vấn Ý kiến đóng góp (user_feedbacks)
            try:
                for fb in db.collection('user_feedbacks').stream():
                    f_data = fb.to_dict() or {}
                    reports.append({
                        "id": fb.id,
                        "student_id": f_data.get('user_id', ''),
                        "student_name": f_data.get('user_name', 'Người dùng'),
                        "class_id": '',
                        "current_class": 'Đóng góp',
                        "teacher_name": f_data.get('role', 'Phụ huynh'),
                        "subject": f_data.get('topic', 'Góp ý'),
                        "content": f_data.get('content', ''),
                        "has_note": True,
                        "type": "user_feedback"
                    })
            except Exception:
                pass

            with cls._cache_lock:
                cls._cache = reports
                cls._classes = class_directory
                cls._cache_time = time.time()

            return reports
        except Exception as e:
            print(f"Error fetching all reports: {e}")
            return []

    @classmethod
    def get_class_directory(cls):
        """{class_id: {class_name, teacher_name}} của lần get_all_reports gần nhất (lớp đang hoạt động)."""
        with cls._cache_lock:
            return dict(cls._classes)

    @classmethod
    def get_notes_for_student(cls, student_id):
        """Lấy danh sách các ghi chú của một học sinh cụ thể từ các sessions"""
        all_reports = cls.get_all_reports()
        notes = []
        for r in all_reports:
            if r.get('type') == 'student_note' and str(r.get('student_id')) == str(student_id) and r.get('has_note'):
                notes.append({
                    "id": r.get('id'),
                    "session_id": r.get('session_id'),
                    "seat_id": r.get('seat_id'),
                    "teacher_name": r.get('teacher_name'),
                    "subject": r.get('subject'),
                    "content": r.get('content'),
                    # Ngày tiết theo giờ Việt Nam ("YYYY-MM-DD"); created_at là Timestamp UTC: 23/11 hiện thành 22/11
                    "created_at": r.get('session_date') or r.get('created_at'),
                })
        return notes

    @classmethod
    def create_report(cls, student_id, report_data):
        cls.invalidate_cache()
        session_id = report_data.get('session_id')
        content = report_data.get('content', '')

        if session_id:
            try:
                s_doc = db.collection('sessions').document(session_id).get()
                if s_doc.exists:
                    s_data = s_doc.to_dict() or {}
                    mon = monitoring_service.seats_of(session_id, s_data)
                    target_seat = next((seat for seat in mon if _seat_of(mon, seat, student_id)), None)
                    if target_seat:
                        mon[target_seat]['note'] = content
                        monitoring_service.save_seats(session_id, s_data, mon, changed=[target_seat])
                        return f"{session_id}_{target_seat}"
            except Exception as e:
                print(f"Error creating note in session: {e}")

        timestamp = admin_firestore.SERVER_TIMESTAMP
        report_data['created_at'] = timestamp
        ref = db.collection('students').document(student_id).collection('student_note').document()
        ref.set(report_data)
        return ref.id

    @classmethod
    def update_report(cls, student_id, report_id, report_data):
        cls.invalidate_cache()
        updated = False
        new_content = report_data.get('content', '')

        if report_id and '_' in report_id:
            parts = report_id.rsplit('_', 1)
            session_id, seat_id = parts[0], parts[1]
            try:
                s_doc = db.collection('sessions').document(session_id).get()
                if s_doc.exists:
                    s_data = s_doc.to_dict() or {}
                    mon = monitoring_service.seats_of(session_id, s_data)
                    if _seat_of(mon, seat_id, student_id):
                        mon[seat_id]['note'] = new_content
                        monitoring_service.save_seats(session_id, s_data, mon, changed=[seat_id])
                        updated = True
            except Exception as e:
                print(f"Error updating note in session {session_id}: {e}")

        try:
            doc_ref = db.collection('students').document(student_id).collection('student_note').document(report_id)
            if doc_ref.get().exists:
                report_data['updated_at'] = admin_firestore.SERVER_TIMESTAMP
                doc_ref.update(report_data)
                updated = True
        except Exception:
            pass

        return updated

    @classmethod
    def delete_report(cls, student_id, report_id):
        cls.invalidate_cache()
        deleted = False

        if report_id and '_' in report_id:
            parts = report_id.rsplit('_', 1)
            session_id, seat_id = parts[0], parts[1]
            try:
                s_doc = db.collection('sessions').document(session_id).get()
                if s_doc.exists:
                    s_data = s_doc.to_dict() or {}
                    mon = monitoring_service.seats_of(session_id, s_data)
                    if _seat_of(mon, seat_id, student_id):
                        mon[seat_id]['note'] = ''
                        monitoring_service.save_seats(session_id, s_data, mon, changed=[seat_id])
                        deleted = True
            except Exception as e:
                print(f"Error clearing note in session {session_id}: {e}")

        try:
            doc_ref = db.collection('students').document(student_id).collection('student_note').document(report_id)
            if doc_ref.get().exists:
                doc_ref.delete()
                deleted = True
        except Exception:
            pass

        return deleted


def _seat_of(monitored, seat_id, student_id):
    """Ghế seat_id của tiết đúng là của học sinh này (ghi chú {session_id}_{seat_id} không sửa nhầm học sinh khác)."""
    seat = monitored.get(seat_id) if isinstance(monitored, dict) else None
    return isinstance(seat, dict) and str(seat.get('student_id')) == str(student_id)
