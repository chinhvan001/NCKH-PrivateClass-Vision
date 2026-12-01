from datetime import datetime, timezone
from firebase_admin import auth, firestore
import requests
from firebase_config import FIREBASE_API_KEY
from repositories.auth_repository import AuthRepository
from repositories.admin_repository import AdminRepository
from repositories.parent_repository import ParentRepository
from utils.account_auth import (
    hash_password,
    validate_new_password,
    verify_password,
)

FIREBASE_SIGN_IN_URL = (
    "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
)

class AuthService:
    @staticmethod
    def google_login(id_token):
        if not id_token:
            return {
                "success": False,
                "message": "Thiếu Firebase ID Token."
            }, 400

        try:
            decoded_token = auth.verify_id_token(id_token)
            uid = decoded_token.get("uid")
            email = decoded_token.get("email", "").strip().lower()

            if not uid or not email:
                return {
                    "success": False,
                    "message": "Firebase Token không hợp lệ."
                }, 401

            admin_id, admin_data = AuthRepository.get_admin_by_uid(uid)

            if not admin_data:
                return {
                    "success": False,
                    "message": "Tài khoản chưa được cấp quyền truy cập Admin."
                }, 403

            is_active = admin_data.get("is_active", True)

            if is_active is False:
                return {
                    "success": False,
                    "message": "Tài khoản đã bị vô hiệu hóa."
                }, 403

            return {
                "success": True,
                "message": "Đăng nhập Google thành công.",
                "user": {
                    "uid": uid,
                    "document_id": admin_id,
                    "email": admin_data.get("e-mail", email),
                    "name": admin_data.get("name", ""),
                    "phone_number": admin_data.get("phone_number", ""),
                    "school": admin_data.get("school", ""),
                    "is_active": is_active,
                }
            }, 200

        except Exception as error:
            print("Google login error:", error)
            return {
                "success": False,
                "message": "Firebase Token không hợp lệ hoặc đã hết hạn."
            }, 401

    @staticmethod
    def email_password_login(email, password):
        email = str(email or "").strip().lower()

        if not email or not password:
            return {
                "success": False,
                "message": "Vui lòng nhập email và mật khẩu."
            }, 400

        try:
            response = requests.post(
                f"{FIREBASE_SIGN_IN_URL}?key={FIREBASE_API_KEY}",
                json={
                    "email": email,
                    "password": password,
                    "returnSecureToken": True
                },
                timeout=10
            )
            firebase_data = response.json()

            if response.status_code != 200:
                error_message = firebase_data.get("error", {}).get("message", "")
                print("Firebase email login error:", error_message)

                if error_message in {"INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND"}:
                    return {
                        "success": False,
                        "message": "Email hoặc mật khẩu không chính xác."
                    }, 401
                if error_message == "USER_DISABLED":
                    return {
                        "success": False,
                        "message": "Tài khoản đã bị vô hiệu hóa."
                    }, 403

                return {
                    "success": False,
                    "message": "Không thể đăng nhập. Vui lòng thử lại."
                }, 401

            firebase_id_token = firebase_data.get("idToken")

            if not firebase_id_token:
                return {
                    "success": False,
                    "message": "Không nhận được Firebase ID Token."
                }, 401

            decoded_token = auth.verify_id_token(firebase_id_token)
            uid = decoded_token.get("uid")
            firebase_email = decoded_token.get("email", email).strip().lower()

            if not uid or not firebase_email:
                return {
                    "success": False,
                    "message": "Firebase Token không hợp lệ."
                }, 401

            admin_id, admin_data = AuthRepository.get_admin_by_uid(uid)

            if not admin_data:
                return {
                    "success": False,
                    "message": "Tài khoản chưa được cấp quyền truy cập Admin."
                }, 403

            is_active = admin_data.get("is_active", True)

            if is_active is False:
                return {
                    "success": False,
                    "message": "Tài khoản đã bị vô hiệu hóa."
                }, 403

            return {
                "success": True,
                "message": "Đăng nhập thành công.",
                "idToken": firebase_id_token,
                "user": {
                    "uid": uid,
                    "document_id": admin_id,
                    "email": admin_data.get("e-mail", firebase_email),
                    "name": admin_data.get("name", ""),
                    "phone_number": admin_data.get("phone_number", ""),
                    "school": admin_data.get("school", ""),
                    "is_active": is_active,
                }
            }, 200

        except requests.RequestException as error:
            print("Firebase request error:", error)
            return {
                "success": False,
                "message": "Không thể kết nối đến Firebase."
            }, 503
        except Exception as error:
            print("Email/password login error:", error)
            return {
                "success": False,
                "message": "Đăng nhập thất bại."
            }, 500

    @staticmethod
    def _find_account_by_token(token, role):
        role_key = "parent" if str(role or "").strip().lower() == "parent" else "teacher"
        if role_key == "parent":
            doc = ParentRepository.find_parent_by_reset_token(token)
        else:
            doc = AdminRepository.find_teacher_by_reset_token(token)
        return role_key, doc

    @staticmethod
    def _is_token_expired(expires_at_str):
        if not expires_at_str:
            return False
        try:
            expires_at = datetime.fromisoformat(str(expires_at_str))
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            return datetime.now(timezone.utc) > expires_at
        except Exception:
            return False

    @classmethod
    def verify_reset_token(cls, token, role):
        if not token:
            return {
                "success": False,
                "message": "Thiếu mã xác thực đổi mật khẩu."
            }, 400

        role_key, doc = cls._find_account_by_token(token, role)
        if not doc:
            return {
                "success": False,
                "message": "Đường dẫn đổi mật khẩu không hợp lệ hoặc đã được sử dụng."
            }, 404

        data = doc.to_dict() or {}
        if cls._is_token_expired(data.get("password_reset_expires_at")):
            return {
                "success": False,
                "message": "Đường dẫn đổi mật khẩu đã hết hạn. Vui lòng liên hệ nhà trường để cấp lại."
            }, 400

        role_label = "Phụ huynh" if role_key == "parent" else "Giáo viên"
        return {
            "success": True,
            "account": {
                "id": doc.id,
                "name": data.get("name", ""),
                "email": data.get("email", ""),
                "role": role_key,
                "role_label": role_label,
                "must_change_password": data.get("must_change_password", True),
            }
        }, 200

    @classmethod
    def change_password_with_token(cls, data):
        token = str(data.get("token") or "").strip()
        role = str(data.get("role") or "teacher").strip().lower()
        current_password = str(data.get("current_password") or "")
        new_password = str(data.get("new_password") or "")

        if not token:
            return {
                "success": False,
                "message": "Thiếu mã xác thực đổi mật khẩu."
            }, 400

        if not current_password:
            return {
                "success": False,
                "message": "Vui lòng nhập mật khẩu hiện tại (mật khẩu mặc định ban đầu là 1)."
            }, 400

        is_valid_pwd, pwd_error = validate_new_password(new_password)
        if not is_valid_pwd:
            return {
                "success": False,
                "message": pwd_error
            }, 400

        role_key, doc = cls._find_account_by_token(token, role)
        if not doc:
            return {
                "success": False,
                "message": "Đường dẫn đổi mật khẩu không hợp lệ hoặc đã được sử dụng."
            }, 404

        acc_data = doc.to_dict() or {}
        if cls._is_token_expired(acc_data.get("password_reset_expires_at")):
            return {
                "success": False,
                "message": "Đường dẫn đổi mật khẩu đã hết hạn."
            }, 400

        stored_hash = acc_data.get("password_hash")
        if stored_hash and not verify_password(stored_hash, current_password):
            return {
                "success": False,
                "message": "Mật khẩu hiện tại không chính xác."
            }, 401

        update_payload = {
            "password_hash": hash_password(new_password),
            "must_change_password": False,
            "auth_status": "active",
            "password_reset_token": None,
            "password_reset_expires_at": None,
            "password_changed_at": firestore.SERVER_TIMESTAMP,
        }

        if role_key == "parent":
            ParentRepository.update_parent(doc.id, update_payload)
        else:
            AdminRepository.update_teacher(doc.id, update_payload)

        role_label = "Phụ huynh" if role_key == "parent" else "Giáo viên"
        return {
            "success": True,
            "message": f"Đổi mật khẩu tài khoản {role_label} thành công!",
            "role": role_key,
            "email": acc_data.get("email", ""),
        }, 200
