"""
Firestore Timestamp Normalization & Formatting Utilities.
Đảm bảo mọi trường ngày/giờ (birthday, session_date, start_time, end_time, create_date, created_at, updated_at)
được lưu trong Firestore dưới dạng Timestamp chuẩn (datetime có múi giờ UTC+7),
đồng thời chuẩn hóa chuỗi trả về cho Web Frontend ("YYYY-MM-DD" và "HH:MM") không làm vỡ UI.
"""

from datetime import datetime, timezone, timedelta

VN_TZ = timezone(timedelta(hours=7))


def to_firestore_timestamp(value, base_date=None):
    """
    Chuyển chuỗi ngày/giờ ("YYYY-MM-DD", "DD/MM/YYYY", ISO-8601, "HH:MM")
    hoặc datetime sang datetime có múi giờ (Firestore sẽ tự lưu thành kiểu Timestamp).
    Trả về None nếu giá trị rỗng hoặc không hợp lệ.
    """
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=VN_TZ)
        return value

    # Hỗ trợ dict {_seconds: ...} nếu nhận từ client
    if isinstance(value, dict) and ("_seconds" in value or "seconds" in value):
        sec = value.get("_seconds", value.get("seconds"))
        try:
            return datetime.fromtimestamp(float(sec), tz=VN_TZ)
        except Exception:
            return None

    s = str(value).strip()
    if not s or s.lower() in {"none", "null", "nan", "undefined", "---"}:
        return None

    # 1. Dạng giờ "HH:MM" hoặc "HH:MM:SS" kết hợp với base_date
    if ":" in s and len(s) <= 8 and "-" not in s and "/" not in s:
        parts = s.split(":")
        try:
            hh = int(parts[0])
            mm = int(parts[1]) if len(parts) > 1 else 0
            ss = int(parts[2]) if len(parts) > 2 else 0
            base_dt = to_firestore_timestamp(base_date) if base_date else datetime.now(VN_TZ)
            if base_dt is None:
                base_dt = datetime.now(VN_TZ)
            base_local = base_dt.astimezone(VN_TZ)
            return datetime(base_local.year, base_local.month, base_local.day, hh, mm, ss, tzinfo=VN_TZ)
        except Exception:
            return None

    # 2. Dạng ISO-8601 (có T hoặc dấu -)
    try:
        iso_candidate = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=VN_TZ)
        return dt
    except Exception:
        pass

    # 3. Các định dạng ngày phổ biến
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=VN_TZ)
        except ValueError:
            continue

    return None


def format_date_iso(value) -> str:
    """Chuyển Firestore Timestamp / datetime / chuỗi ngày về chuỗi 'YYYY-MM-DD' cho Web UI."""
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        dt = value.astimezone(VN_TZ) if value.tzinfo else value
        return dt.strftime("%Y-%m-%d")
    dt = to_firestore_timestamp(value)
    if dt is not None:
        return dt.astimezone(VN_TZ).strftime("%Y-%m-%d")
    return str(value).strip()


def format_time_hm(value) -> str:
    """Chuyển Firestore Timestamp / datetime / chuỗi giờ về chuỗi 'HH:MM' cho Web UI."""
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        dt = value.astimezone(VN_TZ) if value.tzinfo else value
        return dt.strftime("%H:%M")
    s = str(value).strip()
    if ":" in s and len(s) <= 8 and "-" not in s:
        parts = s.split(":")
        try:
            return f"{int(parts[0]):02d}:{int(parts[1]):02d}"
        except Exception:
            return s
    dt = to_firestore_timestamp(value)
    if dt is not None:
        return dt.astimezone(VN_TZ).strftime("%H:%M")
    return s
