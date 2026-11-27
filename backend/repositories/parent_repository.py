from firebase_admin import auth, firestore
from firebase_config import db
from utils.account_auth import (
    grant_google_role_access,
    send_account_granted_email,
)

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
    def find_parent_by_email(email):
        """Tìm phụ huynh theo email (chuẩn hóa chữ thường và quét dự phòng)."""
        if not email:
            return None
        clean_email = str(email).strip().lower()
        if clean_email in ["nan", "none", "null", "undefined"]:
            return None
        try:
            parents_ref = db.collection('parents')
            for doc in parents_ref.where('email', '==', clean_email).limit(1).stream():
                return doc
            for doc in parents_ref.stream():
                data = doc.to_dict() or {}
                em = str(data.get('email') or data.get('e-mail') or '').strip().lower()
                if em == clean_email:
                    return doc
            return None
        except Exception as e:
            print(f"Error find_parent_by_email: {e}")
            return None

    @staticmethod
    def find_parent_by_reset_token(token):
        if not token:
            return None
        clean_token = str(token).strip()
        try:
            parents_ref = db.collection('parents')
            for doc in parents_ref.where('password_reset_token', '==', clean_token).limit(1).stream():
                return doc
            for doc in parents_ref.stream():
                data = doc.to_dict() or {}
                if data.get('password_reset_token') == clean_token:
                    return doc
            return None
        except Exception as e:
            print(f"Error find_parent_by_reset_token: {e}")
            return None

    @staticmethod
    def ensure_parent_account_by_email(email, name="", phone_number="", send_email=True, extra_fields=None):
        """
        Quét collection `parents` theo email:
        - Nếu Gmail đã có tài khoản phụ huynh: BỎ QUA việc cấp mới và gửi email, trả về parent_id hiện có.
        - Nếu Gmail chưa có tài khoản phụ huynh: Tự động cấp 1 tài khoản phụ huynh mới với mật khẩu khởi tạo "1",
          sinh token đổi mật khẩu riêng và gửi email yêu cầu đổi mật khẩu (> 8 ký tự, 1 chữ số, 1 ký tự đặc biệt).
        Trả về dict: {"parent_id": str | None, "created": bool, "email_info": dict | None}
        """
        if not email or not isinstance(email, str) or not email.strip():
            return {"parent_id": None, "created": False, "email_info": None}
        clean_email = email.strip().lower()
        if clean_email in ["nan", "none", "null", "undefined"]:
            return {"parent_id": None, "created": False, "email_info": None}

        try:
            existing_doc = ParentRepository.find_parent_by_email(clean_email)
            if existing_doc:
                return {"parent_id": existing_doc.id, "created": False, "email_info": None}

            timestamp = firestore.SERVER_TIMESTAMP
            parent_name = str(name).strip() if name and str(name).strip() not in ['nan', 'None'] else 'Phụ huynh'
            parent_phone = str(phone_number).strip() if phone_number and str(phone_number).strip() not in ['nan', 'None'] else ''

            # Cấp quyền truy cập Google Sign-In với role "parent" trên Firebase Auth
            auth_uid, merged_roles, _ = grant_google_role_access(
                email=clean_email,
                name=parent_name,
                roles=["parent"],
            )

            # Không lưu uid và roles vào document Firestore (Document ID là uid, role xác định theo collection parents)
            ref = db.collection('parents').document(auth_uid) if auth_uid else db.collection('parents').document()
            new_parent_data = {
                'name': parent_name,
                'email': clean_email,
                'phone_number': parent_phone,
                'status': 'Hoạt động',
                'is_active': True,
                'auth_provider': 'google',
                'auth_status': 'active',
                'create_date': timestamp,
                'created_at': timestamp,
                'updated_at': timestamp,
            }
            if isinstance(extra_fields, dict):
                new_parent_data.update(extra_fields)

            ref.set(new_parent_data)

            email_info = None
            if send_email:
                email_info = send_account_granted_email(
                    email=clean_email,
                    name=parent_name,
                    roles=["parent"],
                )

            return {"parent_id": ref.id, "created": True, "email_info": email_info}
        except Exception as e:
            print(f"Error ensure_parent_account_by_email: {e}")
            return {"parent_id": None, "created": False, "email_info": None}

    @staticmethod
    def find_or_create_by_email(email, name="", phone_number=""):
        res = ParentRepository.ensure_parent_account_by_email(
            email=email,
            name=name,
            phone_number=phone_number,
            send_email=True,
        )
        return res.get("parent_id")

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
    def create_parent(parent_data, uid=None):
        """
        Tạo document phụ huynh trong collection `parents`.
        Nếu có uid (từ Firebase Auth), dùng uid làm Document ID.
        Đảm bảo `create_date`, `created_at`, `updated_at` là server timestamp.
        """
        timestamp = firestore.SERVER_TIMESTAMP
        parent_data.setdefault('create_date', timestamp)
        parent_data.setdefault('created_at', timestamp)
        parent_data['updated_at'] = timestamp
        if 'is_active' not in parent_data:
            parent_data['is_active'] = True

        if uid:
            ref = db.collection('parents').document(uid)
        else:
            ref = db.collection('parents').document()

        ref.set(parent_data)
        return ref.id

    @staticmethod
    def update_parent(parent_id, parent_data):
        parent_data['updated_at'] = firestore.SERVER_TIMESTAMP
        doc_ref = db.collection('parents').document(parent_id)
        if not doc_ref.get().exists:
            return False
        doc_ref.update(parent_data)
        return True

    @staticmethod
    def delete_parent(parent_id, soft_delete=True, firebase_uid=None):
        doc_ref = db.collection('parents').document(parent_id)
        if not doc_ref.get().exists:
            return False

        if firebase_uid:
            try:
                auth.delete_user(firebase_uid)
            except Exception:
                pass

        if soft_delete:
            doc_ref.update({
                'is_active': False,
                'updated_at': firestore.SERVER_TIMESTAMP
            })
        else:
            doc_ref.delete()
        return True

    @staticmethod
    def link_parent_to_students(parent_id, parent_email, parent_phone="", parent_name="", student_ids=None):
        """
        Liên kết dữ liệu phụ huynh vào collection `students`:
        - Nếu có danh sách student_ids cụ thể: cập nhật trực tiếp.
        - Tự động quét các học sinh có parent_email hoặc parent_phonenumber khớp để cập nhật parent_id.
        """
        updated_count = 0
        clean_email = str(parent_email or "").strip().lower()
        clean_phone = str(parent_phone or "").strip()
        clean_name = str(parent_name or "").strip()

        # 1. Cập nhật theo danh sách student_ids nếu được chỉ định
        if student_ids and isinstance(student_ids, (list, tuple, set)):
            for sid in student_ids:
                if not sid:
                    continue
                try:
                    s_ref = db.collection('students').document(str(sid))
                    if s_ref.get().exists:
                        update_payload = {
                            "parent_id": parent_id,
                            "updated_at": firestore.SERVER_TIMESTAMP
                        }
                        if clean_name:
                            update_payload["parent_name"] = clean_name
                        if clean_phone:
                            update_payload["parent_phonenumber"] = clean_phone
                        if clean_email:
                            update_payload["parent_email"] = clean_email
                        s_ref.update(update_payload)
                        updated_count += 1
                except Exception as e:
                    print(f"Error linking student {sid} to parent {parent_id}: {e}")

        # 2. Quét tự động học sinh trong students có email hoặc số điện thoại trùng khớp
        try:
            for s_doc in db.collection('students').stream():
                s_data = s_doc.to_dict() or {}
                s_parent_email = str(s_data.get('parent_email') or s_data.get('email') or '').strip().lower()
                s_parent_phone = str(s_data.get('parent_phonenumber') or '').strip()

                should_link = False
                if clean_email and s_parent_email == clean_email:
                    should_link = True
                elif clean_phone and s_parent_phone == clean_phone and clean_phone not in ["", "null", "none"]:
                    should_link = True

                if should_link:
                    cur_pid = str(s_data.get('parent_id') or '').strip()
                    if cur_pid != parent_id:
                        s_ref = getattr(s_doc, "reference", None) or db.collection('students').document(s_doc.id)
                        s_ref.update({
                            "parent_id": parent_id,
                            "updated_at": firestore.SERVER_TIMESTAMP
                        })
                        updated_count += 1
        except Exception as e:
            print(f"Error auto-linking students by email/phone for parent {parent_id}: {e}")

        return updated_count
