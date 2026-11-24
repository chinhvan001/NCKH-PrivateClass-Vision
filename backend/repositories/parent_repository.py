from firebase_admin import firestore

from routes.test_helpers import account_uid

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
                data = doc.to_dict()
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
    def find_or_create_by_email(email, name="", phone_number=""):
        """ID hồ sơ phụ huynh của email: parents/{uid Firebase Auth}, tạo tài khoản và hồ sơ nếu chưa có, vì app phụ
        huynh đọc parents/{uid} và tìm con theo students2.parent_id == uid. Hồ sơ cũ cùng email ở ID tự sinh (tạo
        trước khi web dùng uid) được chuyển sang parents/{uid}, kèm parent_id của học sinh.
        None khi email trống hoặc Firebase Auth lỗi."""
        email = clean_email(email)
        if not email:
            return None
        uid = account_uid(email, clean_text(name))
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
            'created_at': timestamp,
        }
        for _, old_data in old:
            data.update(old_data)
        data.update(current.to_dict() or {})  # hồ sơ đã ở uid giữ thông tin của nó
        data['updated_at'] = timestamp
        ref.set(data)
        for old_id, _ in old:  # xóa hồ sơ cũ sau cùng: lỗi giữa chừng thì lần sau chuyển tiếp
            for student in db.collection('students2').where('parent_id', '==', old_id).stream():
                db.collection('students2').document(student.id).update({'parent_id': uid})
            db.collection('parents').document(old_id).delete()
        return uid

    @staticmethod
    def get_parent_by_id(parent_id):
        try:
            doc = db.collection('parents').document(parent_id).get()
            if not doc.exists:
                return None
            data = doc.to_dict()
            data['id'] = doc.id
            return data
        except Exception as e:
            print(f"Error fetching parent {parent_id}: {e}")
            return None

    @staticmethod
    def create_parent(parent_data):
        """Hồ sơ phụ huynh không có email (chỉ để liên hệ, không đăng nhập app được): ID tự sinh."""
        timestamp = firestore.SERVER_TIMESTAMP
        parent_data['created_at'] = timestamp
        parent_data['updated_at'] = timestamp
        if 'is_active' not in parent_data:
            parent_data['is_active'] = True

        ref = db.collection('parents').document()
        ref.set(parent_data)
        return ref.id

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
