from datetime import date, datetime, timedelta, timezone

from flask import jsonify, request
from firebase_admin import auth, firestore

from firebase_config import db
from utils.auth import (
    get_current_user,
    get_json_body,
    is_admin_user,
    verify_request_token,
)


def account_uid(email, display_name=""):
    """uid Firebase Auth của email (tạo tài khoản nếu chưa có): app giáo viên/phụ huynh tìm tài khoản theo
    teachers/{uid}, parents/{uid}, nên document phải mang đúng uid. Đăng nhập Google cùng email sau đó dùng lại
    uid này (Firebase: một tài khoản cho mỗi email). None khi không gọi được Auth."""
    email = str(email or "").strip().lower()
    if not email:
        return None
    try:
        try:
            return auth.get_user_by_email(email).uid
        except auth.UserNotFoundError:
            return auth.create_user(email=email, display_name=display_name or None, email_verified=True).uid
    except Exception as error:  # Auth lỗi: vẫn lưu được, tài khoản chờ liên kết sau (jobs/link_accounts.py)
        print("Firebase Auth error:", type(error).__name__)
        return None


SCHOOL_TZ = timezone(timedelta(hours=7))  # Việt Nam không đổi giờ theo mùa


def birthday_text(value):
    """Ngày sinh "YYYY-MM-DD" (ngày lịch, không giờ: Timestamp đọc theo UTC lệch một ngày). Nhận "YYYY-MM-DD",
    "dd/mm/yyyy" hoặc Timestamp (ngày theo giờ Việt Nam). "" khi trống, None khi không hợp lệ."""
    if isinstance(value, datetime):
        return (value.astimezone(SCHOOL_TZ) if value.tzinfo else value).strftime("%Y-%m-%d")
    text = str(value or "").strip()
    if not text:
        return ""
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def set_login_disabled(uid, disabled, role):
    """Khóa/mở đăng nhập Firebase Auth theo is_active của một vai trò (role: 'teachers' hoặc 'parents'). Bỏ qua khi uid
    còn là admin hoặc vai trò kia (giáo viên có con học tại trường): khóa Auth thì vai trò kia cũng mất đăng nhập, còn
    Rules đã chặn vai trò bị khóa theo is_active."""
    if not uid or any(db.collection(other).document(uid).get().exists
                      for other in ("admins", "teachers", "parents") if other != role):
        return
    try:
        auth.update_user(uid, disabled=disabled)
    except Exception as error:
        print("Firebase Auth error:", type(error).__name__)


def require_admin():
    decoded_token = verify_request_token()
    if not decoded_token:
        return None, (jsonify({"success": False, "message": "Unauthorized."}), 401)

    _, user_data = get_current_user(decoded_token)
    if not user_data:
        return None, (jsonify({"success": False, "message": "Tài khoản admin không tồn tại."}), 403)

    if not is_admin_user(user_data):
        return None, (jsonify({"success": False, "message": "Tài khoản admin đã bị vô hiệu hóa."}), 403)

    return decoded_token.get("uid"), None


def admin_only(blueprint):
    """Mọi route của blueprint cần admin; preflight CORS (OPTIONS) thì không."""

    @blueprint.before_request
    def check_admin():
        if request.method != "OPTIONS":
            return require_admin()[1]

    return blueprint


def json_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_value(item) for item in value]
    return value


def json_document(doc):
    return {"id": doc.id, **json_value(doc.to_dict() or {})}


def get_document(collection_name, document_id):
    ref = db.collection(collection_name).document(document_id)
    doc = ref.get()
    return ref, doc


def required_string(data, field_name):
    value = data.get(field_name)
    if not isinstance(value, str) or not value.strip():
        return None, f"{field_name} là bắt buộc."
    return value.strip(), None


def numeric_value(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def server_timestamp():
    return firestore.SERVER_TIMESTAMP


def commit_writes(writes, batch_size=450):
    """writes: [(document_ref, data)], data None là xóa. Firestore nhận tối đa 500 thao tác mỗi batch."""
    for start in range(0, len(writes), batch_size):
        batch = db.batch()
        for ref, data in writes[start:start + batch_size]:
            if data is None:
                batch.delete(ref)
            else:
                batch.set(ref, data)
        batch.commit()


__all__ = [
    "admin_only",
    "commit_writes",
    "db",
    "get_json_body",
    "get_document",
    "json_document",
    "json_value",
    "numeric_value",
    "required_string",
    "require_admin",
    "server_timestamp",
]