from firebase_admin import firestore

from utils.account_auth import grant_google_role_access, send_account_granted_email

db = firestore.client()
EMPTY_TEXT = ("", "nan", "none", "null", "undefined")  # ô trống khi đọc file


def clean_email(email):
    text = str(email or "").strip().lower()
    return "" if text in EMPTY_TEXT else text


def clean_text(value):
    text = str(value or "").strip()
    return "" if text.lower() in EMPTY_TEXT else text


class ParentRepository:
    @staticmethod
    def get_all_parents():
        try:
            ref = db.collection('parents')
            docs = ref.stream()
            parents = []
            for doc in docs:
                data = doc.to_dict() or {}
                data['id'] = doc.id
                parents.append(data)
            return parents
        except Exception as e:
            print(f"Error fetching parents: {e}")
            return []

    @staticmethod
    def find_by_email(email):
        """[(id, data)] các hồ sơ phụ huynh có email này."""
        return [(doc.id, doc.to_dict() or {}) for doc in db.collection('parents').where('email', '==', email).stream()]

    @staticmethod
    def find_parent_by_email(email):
        """Document phụ huynh có email này (lưu chữ thường), hoặc None."""
        email = clean_email(email)
        if not email:
            return None
        return next(db.collection('parents').where('email', '==', email).limit(1).stream(), None)

    @staticmethod
    def find_parent_by_reset_token(token):
        """Phụ huynh có mã đổi mật khẩu này, hoặc None. Chỉ truy vấn theo field: endpoint đổi mật khẩu không cần đăng
        nhập, quét cả collection mỗi lần gọi thì ai gọi lặp lại cũng đốt hết hạn mức đọc Firestore."""
        token = str(token or "").strip()
        if not token:
            return None
        return next(db.collection('parents').where('password_reset_token', '==', token).limit(1).stream(), None)

    @staticmethod
    def find_or_create_by_email(email, name="", phone_number="", extra_fields=None):
        """ID hồ sơ phụ huynh của email: parents/{uid Firebase Auth}, tạo tài khoản (vai trò parent trong custom claims)
        và hồ sơ nếu chưa có, vì app phụ huynh đọc parents/{uid} và tìm con theo students.parent_id == uid. Hồ sơ cũ
        cùng email ở ID tự sinh (tạo trước khi web dùng uid) được chuyển sang parents/{uid}, kèm parent_id của học
        sinh. extra_fields chỉ ghi vào hồ sơ mới (phụ huynh là giáo viên của trường).
        None khi email trống hoặc Firebase Auth lỗi."""
        email = clean_email(email)
        if not email:
            return None
        uid, _, _ = grant_google_role_access(email, clean_text(name), roles=["parent"])
        if not uid:
            return None
        ref = db.collection('parents').document(uid)
        current = ref.get()
        old = [(old_id, data) for old_id, data in ParentRepository.find_by_email(email) if old_id != uid]
        if current.exists and not old:
            return uid

        timestamp = firestore.SERVER_TIMESTAMP
        data = {
            'name': clean_text(name) or 'Phụ huynh',
            'email': email,
            'phone_number': clean_text(phone_number),
            'status': 'Hoạt động',
            'is_active': True,
            'auth_provider': 'google',
            'auth_status': 'active',
            'create_date': timestamp,
            'created_at': timestamp,
            **(extra_fields or {}),
        }
        for _, old_data in old:
            data.update(old_data)
        data.update(current.to_dict() or {})  # hồ sơ đã ở uid giữ thông tin của nó
        data['updated_at'] = timestamp
        ref.set(data)
        for old_id, _ in old:  # xóa hồ sơ cũ sau cùng: lỗi giữa chừng thì lần sau chuyển tiếp
            for student in db.collection('students').where('parent_id', '==', old_id).stream():
                db.collection('students').document(student.id).update({'parent_id': uid})
            db.collection('parents').document(old_id).delete()
        return uid

    @staticmethod
    def ensure_parent_account_by_email(email, name="", phone_number="", send_email=True, extra_fields=None):
        """Như find_or_create_by_email, kèm email báo Gmail đã được cấp quyền vào app khi tài khoản phụ huynh vừa được
        tạo. Trả {"parent_id": uid hoặc None, "created": bool, "email_info": dict hoặc None}."""
        existed = bool(clean_email(email)) and bool(ParentRepository.find_by_email(clean_email(email)))
        parent_id = ParentRepository.find_or_create_by_email(email, name, phone_number, extra_fields)
        created = bool(parent_id) and not existed
        email_info = None
        if created and send_email:
            email_info = send_account_granted_email(email=clean_email(email), name=clean_text(name), roles=["parent"])
        return {"parent_id": parent_id, "created": created, "email_info": email_info}

    @staticmethod
    def get_parent_by_id(parent_id):
        try:
            doc = db.collection('parents').document(parent_id).get()
            if not doc.exists:
                return None
            data = doc.to_dict() or {}
            data['id'] = doc.id
            return data
        except Exception as e:
            print(f"Error fetching parent {parent_id}: {e}")
            return None

    @staticmethod
    def update_parent(parent_id, parent_data):
        timestamp = firestore.SERVER_TIMESTAMP
        parent_data['updated_at'] = timestamp

        doc_ref = db.collection('parents').document(parent_id)
        if not doc_ref.get().exists:
            return False

        doc_ref.update(parent_data)
        return True

    @staticmethod
    def delete_parent(parent_id, soft_delete=True):
        """Khóa (mặc định) hoặc xóa hồ sơ. Không xóa tài khoản Firebase Auth: khóa thì mở lại được, và uid có thể còn
        là tài khoản giáo viên (giáo viên có con học tại trường)."""
        doc_ref = db.collection('parents').document(parent_id)
        if not doc_ref.get().exists:
            return False
        if soft_delete:
            doc_ref.update({
                'is_active': False,
                'status': 'Đã khóa',
                'updated_at': firestore.SERVER_TIMESTAMP
            })
        else:
            doc_ref.delete()
        return True

    @staticmethod
    def link_parent_to_students(parent_id, parent_email, parent_phone="", parent_name="", student_ids=None):
        """Gắn parent_id cho học sinh admin chọn (student_ids, kèm tên, số điện thoại, email phụ huynh) và cho học sinh có
        parent_email là email này. Không gắn theo số điện thoại: số trùng hoặc số giả (0123...) sẽ cho phụ huynh xem con
        nhà khác. Trả số học sinh đã gắn."""
        email = clean_email(parent_email)
        timestamp = firestore.SERVER_TIMESTAMP
        info = {'parent_id': parent_id, 'updated_at': timestamp}
        info.update({key: value for key, value in (('parent_name', clean_text(parent_name)),
                                                   ('parent_phonenumber', clean_text(parent_phone)),
                                                   ('parent_email', email)) if value})
        updated = 0
        chosen = {str(sid) for sid in student_ids if sid} if isinstance(student_ids, (list, tuple, set)) else set()
        for student_id in chosen:
            ref = db.collection('students').document(student_id)
            if ref.get().exists:
                ref.update(info)
                updated += 1
        if email:
            for doc in db.collection('students').where('parent_email', '==', email).stream():
                if doc.id not in chosen and (doc.to_dict() or {}).get('parent_id') != parent_id:
                    db.collection('students').document(doc.id).update({'parent_id': parent_id, 'updated_at': timestamp})
                    updated += 1
        return updated
