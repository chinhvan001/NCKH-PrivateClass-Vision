"""Sao lưu toàn bộ Firestore ra một file JSON trên máy, và khôi phục từ file đó. Gói Spark không có export của
Google Cloud (gcloud firestore export), nên chạy cái này trước mọi job ghi hàng loạt (migrate_schema, link_accounts).
Chạy từ thư mục backend/:

    python -m jobs.backup_firestore                                   # mọi collection -> backups/firestore-<giờ>.json
    python -m jobs.backup_firestore --restore FILE                    # ghi lại mọi document trong file (ghi đè)
    python -m jobs.backup_firestore --restore FILE --only sessions    # chỉ các collection này (kèm subcollection)

File có dữ liệu cá nhân (tên, email, số điện thoại): thư mục backups/ ở gốc repo không đưa lên git, giữ trên máy
trường. Khôi phục chỉ ghi lại document có trong file, không xóa document tạo sau lần sao lưu. Thời gian ghi dạng
{"__timestamp__": "..."} để khôi phục lại đúng kiểu Timestamp.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from routes.test_helpers import db

BACKUP_DIR = Path(__file__).resolve().parents[3] / "backups"


def _encode(value):
    if isinstance(value, datetime):
        return {"__timestamp__": value.isoformat()}
    if isinstance(value, dict):
        return {key: _encode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_encode(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Kiểu {type(value).__name__} không có trong sơ đồ CSDL, chưa sao lưu được.")


def _decode(value):
    if isinstance(value, dict):
        if set(value) == {"__timestamp__"}:
            return datetime.fromisoformat(value["__timestamp__"])
        return {key: _decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_decode(item) for item in value]
    return value


def _dump(collection, documents):
    for doc in collection.stream():
        documents[doc.reference.path] = _encode(doc.to_dict() or {})
        for sub in doc.reference.collections():
            _dump(sub, documents)


def backup(directory=BACKUP_DIR):
    """Ghi mọi document (kể cả subcollection) ra file, trả đường dẫn file."""
    documents = {}
    for collection in db.collections():
        _dump(collection, documents)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"firestore-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(documents, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return path, len(documents)


def restore(path, only=None):
    """Ghi lại các document trong file (set, ghi đè); only: chỉ các collection cấp cao này. Trả số document."""
    documents = json.loads(Path(path).read_text(encoding="utf-8"))
    count = 0
    for doc_path, data in sorted(documents.items()):
        if only and doc_path.split("/", 1)[0] not in only:
            continue
        db.document(doc_path).set(_decode(data))
        count += 1
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sao lưu Firestore ra file JSON, hoặc khôi phục từ file.")
    parser.add_argument("--restore", metavar="FILE", help="khôi phục từ file sao lưu (ghi đè document trong file)")
    parser.add_argument("--only", nargs="+", metavar="COLLECTION", help="khi khôi phục: chỉ các collection này")
    args = parser.parse_args(argv)
    if args.restore:
        print(f"Đã khôi phục {restore(args.restore, args.only)} document từ {args.restore}.")
        return
    path, count = backup()
    print(f"Đã sao lưu {count} document vào {path}.")


if __name__ == "__main__":
    from jobs import utf8_output

    utf8_output()
    main()
