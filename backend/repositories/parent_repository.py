from firebase_admin import firestore

db = firestore.client()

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
    def find_or_create_by_email(email, name="", phone_number=""):
        if not email or not isinstance(email, str) or not email.strip():
            return None
        clean_email = email.strip().lower()
        if clean_email in ["nan", "none", "null", "undefined"]:
            return None
        try:
            parents_ref = db.collection('parents')
            # 1. Tìm trực tiếp theo field 'email'
            for doc in parents_ref.where('email', '==', clean_email).limit(1).stream():
                return doc.id

            # 2. Quét kiểm tra cả e-mail hoặc email viết hoa/thường
            for doc in parents_ref.stream():
                data = doc.to_dict() or {}
                em = str(data.get('email') or data.get('e-mail') or '').strip().lower()
                if em == clean_email:
                    return doc.id

            # 3. Chưa có -> Tự động cấp/tạo mới tài khoản phụ huynh
            timestamp = firestore.SERVER_TIMESTAMP
            parent_name = str(name).strip() if name and str(name).strip() not in ['nan', 'None'] else 'Phụ huynh'
            parent_phone = str(phone_number).strip() if phone_number and str(phone_number).strip() not in ['nan', 'None'] else ''

            new_parent_data = {
                'name': parent_name,
                'email': clean_email,
                'phone_number': parent_phone,
                'status': 'Hoạt động',
                'is_active': True,
                'created_at': timestamp,
                'updated_at': timestamp
            }
            ref = parents_ref.document()
            ref.set(new_parent_data)
            return ref.id
        except Exception as e:
            print(f"Error find_or_create_by_email: {e}")
            return None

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
                'updated_at': firestore.SERVER_TIMESTAMP
            })
        else:
            doc_ref.delete()
        return True