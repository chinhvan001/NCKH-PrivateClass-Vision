import json
from pathlib import Path
import firebase_admin
from firebase_admin import credentials, firestore
from google.cloud.firestore_v1._helpers import DatetimeWithNanoseconds
from google.cloud.firestore_v1.document import DocumentReference

# 1. Khởi tạo Firebase Admin
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()


def parse_val(v):
    """Chi kieu du lieu, khong bao gio gia tri that (file nay nam trong git: mat khau camera, email, so dien thoai)."""
    if isinstance(v, DatetimeWithNanoseconds):
        return "Timestamp"
    if isinstance(v, DocumentReference):
        return "DocumentReference"
    if isinstance(v, dict):
        # Duyệt đệ quy toàn bộ key bên trong Map (như seat_map, monitored_students)
        return {("<email>" if "@" in str(k) else k): parse_val(val) for k, val in v.items()}  # map theo email
    if isinstance(v, list):
        if not v:
            return ["Empty_List"]
        # Mảng các Map: gộp keys của mọi phần tử để không sót trường
        if isinstance(v[0], dict):
            merged = {}
            for item in v:
                if isinstance(item, dict):
                    for k, val in item.items():
                        merged.setdefault(k, parse_val(val))
            return [merged]
        return [type(v[0]).__name__]
    return type(v).__name__


def export_schema():
    collections = db.collections()
    schema = {}

    for col in collections:
        col_name = col.id
        schema[col_name] = {"type": "Collection", "fields": {}}

        # Quét 3-5 documents mẫu để gom đủ các trường (phòng trường hợp doc đầu bị thiếu field)
        docs = list(col.limit(5).stream())
        if not docs:
            schema[col_name]["status"] = "Collection rỗng"
            continue

        for doc in docs:
            data = doc.to_dict()
            for k, v in data.items():
                # Nếu trường chưa có hoặc trường cũ đang là None, cập nhật giá trị mới
                if k not in schema[col_name]["fields"]:
                    schema[col_name]["fields"][k] = parse_val(v)

    output_path = Path(__file__).resolve().parents[1] / "docs" / "firestore_schema.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(schema, f, ensure_ascii=False, indent=2)

    print(f"-> Xuất schema thành công ra file: {output_path}")


if __name__ == "__main__":
    export_schema()
