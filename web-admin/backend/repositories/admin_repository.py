from firebase_admin import auth, firestore
from firebase_config import db

class AdminRepository:
    @staticmethod
    def get_all_teachers():
        docs = db.collection("teachers").stream()
        teachers = []
        for doc in docs:
            data = doc.to_dict() or {}
            data["id"] = doc.id
            teachers.append(data)
        return teachers

    @staticmethod
    def get_teacher_by_id(teacher_id):
        if not teacher_id:
            return None, None
        ref = db.collection("teachers").document(teacher_id)
        doc = ref.get()
        if not doc.exists:
            return None, None
        data = doc.to_dict() or {}
        data["id"] = doc.id
        return ref, data

    @staticmethod
    def find_teacher_by_email(email):
        if not email:
            return None
        clean_email = str(email).strip().lower()
        existing_teachers = (
            db.collection("teachers")
            .where("email", "==", clean_email)
            .limit(1)
            .stream()
        )
        found = next(existing_teachers, None)
        if found:
            return found

        # Quét dự phòng trường hợp hoa/thường hoặc khoảng trắng
        for doc in db.collection("teachers").stream():
            data = doc.to_dict() or {}
            em = str(data.get("email") or "").strip().lower()
            if em == clean_email:
                return doc
        return None

    @staticmethod
    def find_teacher_by_reset_token(token):
        """Giáo viên có mã đổi mật khẩu này, hoặc None. Chỉ truy vấn theo field: endpoint đổi mật khẩu không cần đăng
        nhập, quét cả collection mỗi lần gọi thì ai gọi lặp lại cũng đốt hết hạn mức đọc Firestore."""
        token = str(token or "").strip()
        if not token:
            return None
        return next(db.collection("teachers").where("password_reset_token", "==", token).limit(1).stream(), None)

    @staticmethod
    def create_teacher(teacher_data, uid=None):
        """teachers/{uid Firebase Auth} để app giáo viên tìm thấy (uid truyền vào hoặc teacher_data["uid"] của file
        nhập); ID tự sinh khi Firebase Auth lỗi. create_date, created_at, updated_at là giờ máy chủ."""
        timestamp = firestore.SERVER_TIMESTAMP
        teacher_data.setdefault("create_date", timestamp)
        teacher_data.setdefault("created_at", timestamp)
        teacher_data["updated_at"] = timestamp
        doc_ref = db.collection("teachers").document(uid or teacher_data.get("uid"))
        doc_ref.set(teacher_data)
        return doc_ref.id

    @staticmethod
    def update_teacher(teacher_id, update_data):
        ref = db.collection("teachers").document(teacher_id)
        update_data["updated_at"] = firestore.SERVER_TIMESTAMP
        ref.update(update_data)

    @staticmethod
    def delete_teacher(teacher_id, firebase_uid=None):
        # Tai khoan Auth lay theo email (account_uid) co the cung la admin hoac phu huynh: chi xoa khi khong ai khac dung
        shared = firebase_uid and any(
            db.collection(role).document(firebase_uid).get().exists for role in ("admins", "parents")
        )
        if firebase_uid and not shared:
            try:
                auth.delete_user(firebase_uid)
            except Exception:
                pass
        db.collection("teachers").document(teacher_id).delete()

    @staticmethod
    def get_admin_by_uid(uid):
        if not uid:
            return None, None
        ref = db.collection("admins").document(uid)
        doc = ref.get()
        if not doc.exists:
            return None, None
        data = doc.to_dict() or {}
        return ref, data

    @staticmethod
    def update_admin_profile(uid, update_data):
        ref = db.collection("admins").document(uid)
        ref.update(update_data)

    @staticmethod
    def update_admin_password(uid, new_password):
        auth.update_user(uid, password=new_password)
