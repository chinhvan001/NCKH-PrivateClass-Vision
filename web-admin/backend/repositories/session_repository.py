"""
Session Repository – Data Access Layer
Đọc/ghi collection `sessions`: danh sách, chi tiết, tạo theo đợt, sửa, ghi chú theo ghế và kiểm tra trùng lịch.
Map chỗ ngồi `monitored_students` (ghế -> học sinh, có mặt, điểm, ghi chú) nằm ở session_seats/{session_id}, không
trong document tiết (phụ huynh đọc được document tiết); bản chốt lúc bắt đầu, bản của phụ huynh và việc xóa tiết cùng
dữ liệu camera AI ở services/monitoring_service.py.
"""

from datetime import datetime, timezone, timedelta
from routes.test_helpers import commit_writes, db, json_value, server_timestamp
from services import monitoring_service

VN_TZ = timezone(timedelta(hours=7))

# Giờ từng tiết, như periodsConfigMap trong frontend SessionPanel.jsx (sửa cả hai chỗ). start_time/end_time
# của tiết dùng cho kiểm tra trùng lịch, tự kết thúc tiết bị quên, báo cáo phụ huynh và trang đánh giá.
PERIOD_TIMES = {
    "morning": {1: ("07:00", "07:45"), 2: ("07:55", "08:40"), 3: ("08:50", "09:35"), 4: ("09:45", "10:30"), 5: ("10:40", "11:25")},
    "afternoon": {1: ("13:00", "13:45"), 2: ("13:55", "14:40"), 3: ("14:50", "15:35"), 4: ("15:45", "16:30"), 5: ("16:40", "17:25")},
}


class SessionRepository:

    # ------------------------------------------------------------------ #
    #  READ – List & helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _build_lookup_maps():
        """Tải trước map teacher_id -> name và class_id -> class_name để tránh truy vấn N+1."""
        teachers_map = {}
        classes_map = {}
        try:
            for t_doc in db.collection("teachers").stream():
                t_data = t_doc.to_dict() or {}
                teachers_map[t_doc.id] = (
                    t_data.get("name")
                    or t_data.get("full_name")
                    or t_data.get("display_name")
                    or t_data.get("email")
                    or "Chưa phân công"
                )
        except Exception:
            pass
        try:
            for c_doc in db.collection("classes").stream():
                c_data = c_doc.to_dict() or {}
                classes_map[c_doc.id] = (
                    c_data.get("class_name")
                    or c_data.get("name")
                    or c_doc.id
                )
        except Exception:
            pass
        return teachers_map, classes_map

    @staticmethod
    def get_all_sessions(class_id=None):
        """Mọi tiết, hoặc chỉ các tiết của lớp class_id."""
        query = db.collection("sessions")
        if class_id:
            query = query.where("class_id", "==", class_id)
        return [{"id": doc.id, **(doc.to_dict() or {})} for doc in query.stream()]

    @staticmethod
    def get_session_by_id(session_id):
        """Trả về (doc_ref, doc) của một session cụ thể."""
        doc_ref = db.collection("sessions").document(session_id)
        return doc_ref, doc_ref.get()

    @staticmethod
    def get_session_detail(session_id):
        """Chi tiết session kèm từng ghế của monitored_students, None nếu không có."""
        doc = db.collection("sessions").document(session_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict() or {}
        seats = monitoring_service.seats_of(session_id, data)
        return {
            "id": session_id,
            **json_value(data),
            **local_strings(data),
            "monitored_students": {seat_id: SessionRepository._format_seat(seat_id, info) for seat_id, info in seats.items()},
        }

    @staticmethod
    def get_all_teachers():
        teachers = []
        for col_name in ["teachers", "users"]:
            try:
                docs = db.collection(col_name).stream()
                for doc in docs:
                    data = doc.to_dict() or {}
                    teachers.append({
                        "id": doc.id,
                        "name": data.get("full_name") or data.get("name") or data.get("email") or doc.id,
                        "subject": data.get("subject") or data.get("subjects") or "",
                        "email": data.get("email") or "",
                    })
                if teachers:
                    break
            except Exception:
                pass
        return teachers

    @staticmethod
    def get_all_rooms():
        rooms_set = set()
        try:
            for doc in db.collection("sessions").stream():
                room = doc.to_dict().get("room")
                if room:
                    rooms_set.add(room)
            for doc in db.collection("classes").stream():
                room = doc.to_dict().get("room") or doc.to_dict().get("name")
                if room:
                    rooms_set.add(room)
        except Exception:
            pass

        if not rooms_set:
            rooms_set = {"301", "302", "303", "401", "402", "Lab 1", "Lab 2"}

        return [{"id": r, "name": r} for r in sorted(rooms_set)]

    # ------------------------------------------------------------------ #
    #  SCHEDULE CONFLICT CHECK
    # ------------------------------------------------------------------ #

    @staticmethod
    def get_class_name(class_id):
        """Lấy tên hiển thị của lớp học từ classes."""
        if not class_id:
            return ""
        try:
            c_doc = db.collection("classes").document(class_id).get()
            if c_doc.exists:
                c_data = c_doc.to_dict() or {}
                return c_data.get("class_name") or c_data.get("name") or class_id
        except Exception:
            pass
        return class_id

    @staticmethod
    def get_teacher_name(teacher_id):
        """Lấy tên hiển thị của giáo viên từ teachers hoặc users."""
        if not teacher_id:
            return "Chưa rõ"
        try:
            t_doc = db.collection("teachers").document(teacher_id).get()
            if t_doc.exists:
                t_data = t_doc.to_dict() or {}
                return (
                    t_data.get("name")
                    or t_data.get("full_name")
                    or t_data.get("display_name")
                    or teacher_id
                )
            u_doc = db.collection("users").document(teacher_id).get()
            if u_doc.exists:
                u_data = u_doc.to_dict() or {}
                return u_data.get("name") or u_data.get("full_name") or teacher_id
        except Exception:
            pass
        return teacher_id

    @staticmethod
    def get_related_sessions(class_id, teacher_id=None, room=None, exclude_session_id=None):
        """Các tiết cùng lớp, cùng giáo viên hoặc cùng phòng (dữ liệu để kiểm tra trùng lịch), mỗi tiết một lần.
        Đọc một lần cho cả đợt tạo nhiều tiết, thay vì 3 truy vấn cho từng tiết (hạn mức đọc Firestore)."""
        found = {}
        for field, value in (("class_id", class_id), ("teacher_id", teacher_id), ("room", str(room or "").strip())):
            if value:
                for doc in db.collection("sessions").where(field, "==", value).stream():
                    if doc.id != exclude_session_id:
                        found[doc.id] = doc.to_dict() or {}
        return list(found.values())

    @staticmethod
    def check_schedule_conflict(
        class_id,
        session_date,
        period=None,
        session_type="morning",
        start_time="",
        end_time="",
        teacher_id=None,
        room=None,
        exclude_session_id=None,
        sessions=None,
    ):
        """
        Trùng lịch với tiết khác (bỏ qua tiết đã hủy) theo thứ tự: trùng lớp, trùng giáo viên, trùng phòng.
        Trùng khi cùng session_date và cùng (period, session_type), hoặc giao nhau giữa start_time và end_time.
        sessions: danh sách tiết đã đọc sẵn (get_related_sessions); None thì tự đọc.
        Trả về (tiết bị trùng, thông báo lỗi) hoặc (None, None).
        """
        if sessions is None:
            sessions = SessionRepository.get_related_sessions(class_id, teacher_id, room, exclude_session_id)
        cand_date = _normalize_date_str(session_date)
        cand_period = _normalize_period(period)
        cand_shift = _normalize_shift(session_type)
        cand_start_m, cand_end_m = _slot_minutes(cand_period, cand_shift, start_time, end_time)
        clashing = [
            sdata for sdata in sessions
            if _is_session_time_conflict(cand_date, cand_period, cand_shift, cand_start_m, cand_end_m, sdata)
        ]
        clean_room = str(room or "").strip()

        for sdata in clashing:
            if class_id and sdata.get("class_id") == class_id:
                class_name = SessionRepository.get_class_name(class_id)
                subject = sdata.get("subject") or "chưa rõ"
                teacher_name = SessionRepository.get_teacher_name(sdata.get("teacher_id"))
                return sdata, f"Lớp {class_name} đã có môn học {subject} do giáo viên {teacher_name} dạy"
        for sdata in clashing:
            if teacher_id and sdata.get("teacher_id") == teacher_id:
                teacher_name = SessionRepository.get_teacher_name(teacher_id)
                target_class = SessionRepository.get_class_name(sdata.get("class_id"))
                subject = sdata.get("subject") or "chưa rõ"
                return sdata, f"Giáo viên {teacher_name} đã có lịch dạy môn {subject} tại lớp {target_class} vào khung giờ này"
        for sdata in clashing:
            if clean_room and str(sdata.get("room") or "").strip() == clean_room:
                target_class = SessionRepository.get_class_name(sdata.get("class_id"))
                subject = sdata.get("subject") or "chưa rõ"
                teacher_name = SessionRepository.get_teacher_name(sdata.get("teacher_id"))
                return sdata, (
                    f"Phòng học {clean_room} đã được xếp cho lớp {target_class} học môn {subject} "
                    f"do giáo viên {teacher_name} dạy vào khung giờ này"
                )
        return None, None

    # ------------------------------------------------------------------ #
    #  CREATE
    # ------------------------------------------------------------------ #

    @staticmethod
    def create_batch_sessions(sessions_payloads, student_ids=()):
        """Tạo nhiều sessions (status "scheduled", created_at, updated_at); payload["monitored_students"] (nếu có) ghi
        vào session_seats/{id} cùng student_ids (học sinh có ghế theo seat_map của lớp). Trả danh sách ID."""
        writes, ids = [], []
        for payload in sessions_payloads:
            seats = payload.pop("monitored_students", None)
            payload["status"] = "scheduled"
            payload["created_at"] = server_timestamp()
            payload["updated_at"] = server_timestamp()
            ref = db.collection("sessions").document()
            writes.append((ref, payload))
            ids.append(ref.id)
            if seats is not None:
                writes.append((monitoring_service.seats_ref(ref.id), monitoring_service.seat_document(seats, student_ids)))
        commit_writes(writes)
        return ids

    # ------------------------------------------------------------------ #
    #  UPDATE
    # ------------------------------------------------------------------ #

    @staticmethod
    def update_status(session_ref, update_data):
        session_ref.update(update_data)
        return session_ref.get()

    @staticmethod
    def update_session(session_id, update_data):
        """Partial-update một session, tự set updated_at. Không sửa monitored_students qua hàm này."""
        update_data.pop("monitored_students", None)
        update_data.pop("created_at", None)
        update_data["updated_at"] = server_timestamp()
        db.collection("sessions").document(session_id).update(update_data)
        return True

    @staticmethod
    def update_seat_note(session_id, seat_id, note_content):
        """
        Cập nhật ghi chú (`note`) cho một chỗ ngồi cụ thể trong monitored_students.
        Ghi note theo seat — không ghi note vào học sinh.
        """
        s_doc = db.collection("sessions").document(session_id).get()
        if not s_doc.exists:
            return False, "Session không tồn tại"
        session = s_doc.to_dict() or {}
        mon = monitoring_service.seats_of(session_id, session)
        if seat_id not in mon:
            return False, f"Chỗ ngồi {seat_id} không tồn tại trong session này"
        if isinstance(mon[seat_id], dict):
            mon[seat_id]["note"] = str(note_content).strip()
        else:
            mon[seat_id] = {"note": str(note_content).strip()}
        monitoring_service.save_seats(session_id, session, mon, changed=[seat_id])
        return True, None

    @staticmethod
    def upsert_monitored_student(session_id, seat_id, seat_data):
        """
        Ghi hoặc cập nhật thông tin một ghế trong monitored_students.
        seat_data: dict chứa student_id, row, column, is_present, is_attention, attention_score, note
        """
        s_doc = db.collection("sessions").document(session_id).get()
        if not s_doc.exists:
            return False
        session = s_doc.to_dict() or {}
        mon = monitoring_service.seats_of(session_id, session)
        existing = mon.get(seat_id, {})
        if isinstance(existing, dict):
            existing.update(seat_data)
        else:
            existing = seat_data
        mon[seat_id] = existing
        monitoring_service.save_seats(session_id, session, mon, changed=[seat_id])
        return True

    # ------------------------------------------------------------------ #
    #  EXISTENCE CHECKS
    # ------------------------------------------------------------------ #

    @staticmethod
    def get_class_exists(class_id):
        return db.collection("classes").document(class_id).get().exists

    @staticmethod
    def get_teacher_exists(teacher_id):
        return (
            db.collection("teachers").document(teacher_id).get().exists or
            db.collection("users").document(teacher_id).get().exists
        )

    # ------------------------------------------------------------------ #
    #  PRIVATE HELPERS
    # ------------------------------------------------------------------ #

    @staticmethod
    def _format_seat(seat_id, seat_info):
        if not isinstance(seat_info, dict):
            seat_info = {}
        return {
            "seat_id": seat_id,
            "row": seat_info.get("row"),
            "column": seat_info.get("column"),
            "student_id": seat_info.get("student_id") or None,
            "is_present": bool(seat_info.get("is_present", False)),
            "is_attention": bool(seat_info.get("is_attention", False)),
            "attention_score": seat_info.get("attention_score"),
            "note": seat_info.get("note", ""),
        }


# ------------------------------------------------------------------ #
#  Module-level helpers
# ------------------------------------------------------------------ #

def lesson_timestamps(session_date, start_time, end_time):
    """{session_date, start_time, end_time} dạng Timestamp (giờ Việt Nam) như web ghi từ 27/11/2026: session_date là
    00:00 của ngày học, giờ bắt đầu/kết thúc cùng ngày đó. Nhận chuỗi "YYYY-MM-DD"/"HH:MM" của form hoặc Timestamp đã
    lưu; giờ không đọc được thì None. None nếu ngày không hợp lệ."""
    try:
        day = datetime.strptime(_normalize_date_str(session_date), "%Y-%m-%d").replace(tzinfo=VN_TZ)
    except ValueError:
        return None

    def at(value):
        minutes = _parse_time_minutes(value)
        return None if minutes is None else day + timedelta(minutes=minutes)

    return {"session_date": day, "start_time": at(start_time), "end_time": at(end_time)}


def local_strings(data):
    """session_date "YYYY-MM-DD", start_time/end_time "HH:MM" theo giờ Việt Nam cho tiết lưu Timestamp (dữ liệu
    app tạo trước đây): lịch web đọc 10 ký tự đầu, Timestamp ra chuỗi UTC thì tiết bị lùi một ngày."""
    strings = {}
    if hasattr(data.get("session_date"), "astimezone"):
        strings["session_date"] = _normalize_date_str(data["session_date"])
    for key in ("start_time", "end_time"):
        minutes = _parse_time_minutes(data.get(key)) if hasattr(data.get(key), "astimezone") else None
        if minutes is not None:
            strings[key] = f"{minutes // 60:02d}:{minutes % 60:02d}"
    return strings


def period_times(session_type, period):
    """("HH:MM", "HH:MM") của tiết theo PERIOD_TIMES, (None, None) nếu không có."""
    return PERIOD_TIMES.get(_normalize_shift(session_type), {}).get(_normalize_period(period), (None, None))


def _slot_minutes(period, shift, start_time, end_time):
    """(phút bắt đầu, phút kết thúc) của tiết: giờ đã lưu, thiếu thì giờ chuẩn của tiết."""
    start_m, end_m = _parse_time_minutes(start_time), _parse_time_minutes(end_time)
    if start_m is None or end_m is None:
        default_start, default_end = period_times(shift, period)
        start_m, end_m = _parse_time_minutes(default_start), _parse_time_minutes(default_end)
    return start_m, end_m


def _normalize_date_str(val):
    if not val:
        return ""
    if hasattr(val, "astimezone"):
        if val.tzinfo is not None:
            return val.astimezone(VN_TZ).strftime("%Y-%m-%d")
        return val.strftime("%Y-%m-%d")
    s = str(val).strip()
    if "T" in s:
        s = s.split("T")[0]
    elif " " in s:
        s = s.split(" ")[0]
    return s[:10]


def _normalize_period(p):
    try:
        return int(p) if p is not None else None
    except (ValueError, TypeError):
        return None


def _normalize_shift(st):
    s = str(st or "").lower().strip()
    if s in ("afternoon", "chieu", "chiều"):
        return "afternoon"
    if s in ("evening", "toi", "tối"):
        return "evening"
    return "morning"


def _parse_time_minutes(t):
    if not t:
        return None
    if hasattr(t, "astimezone"):
        if t.tzinfo is not None:
            dt = t.astimezone(VN_TZ)
            return dt.hour * 60 + dt.minute
        return t.hour * 60 + t.minute
    s = str(t).strip()
    if "T" in s:
        s = s.split("T")[1]
    elif " " in s:
        s = s.split(" ")[1]
    parts = s.split(":")
    if len(parts) >= 2:
        try:
            return int(parts[0]) * 60 + int(parts[1])
        except (ValueError, TypeError):
            return None
    return None


def _is_session_time_conflict(cand_date, cand_period, cand_shift, cand_start_m, cand_end_m, sdata):
    """
    Kiểm tra xem document session hiện có (`sdata`) có trùng khung giờ với candidate hay không:
    - Bỏ qua các session đã hủy (cancelled, cancel, da_huy).
    - Phải trùng ngày (session_date).
    - Trùng theo (period, session_type) HOẶC giao nhau giữa [start_time, end_time].
    """
    status = str(sdata.get("status") or "").lower().strip()
    if status in ("cancelled", "cancel", "da_huy"):
        return False

    ex_date = _normalize_date_str(sdata.get("session_date"))
    if not cand_date or not ex_date or cand_date != ex_date:
        return False

    ex_period = _normalize_period(sdata.get("period"))
    ex_shift = _normalize_shift(sdata.get("session_type") or sdata.get("seson_type"))
    ex_start_m, ex_end_m = _slot_minutes(ex_period, ex_shift, sdata.get("start_time"), sdata.get("end_time"))

    # 1. Trùng theo period và session_type
    if cand_period is not None and ex_period is not None and cand_period == ex_period:
        if cand_shift == ex_shift:
            return True

    # 2. Hoặc giao nhau giữa khoảng thời gian start_time và end_time
    if cand_start_m is not None and cand_end_m is not None and ex_start_m is not None and ex_end_m is not None:
        if cand_start_m < cand_end_m and ex_start_m < ex_end_m:
            if max(cand_start_m, ex_start_m) < min(cand_end_m, ex_end_m):
                return True

    return False
