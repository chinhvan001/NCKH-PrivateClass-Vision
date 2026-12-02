"""
Session Service – Business Logic Layer
Xử lý nghiệp vụ: tạo lịch học (kể cả lặp lại), kiểm tra trùng lịch,
khởi tạo monitored_students theo sơ đồ ghế lớp, cập nhật và tính điểm khi kết thúc buổi học.
"""

from datetime import datetime, timedelta
from repositories.session_repository import (
    SessionRepository,
    PERIOD_TIME_RANGES,
    VN_TZ,
    _normalize_date_str,
    _normalize_period,
    _normalize_shift,
    _parse_time_minutes,
)
from routes.test_helpers import json_value

# Trạng thái hợp lệ và chuyển trạng thái cho session
ALLOWED_STATUSES = {"scheduled", "in_progress", "running", "paused", "completed", "ended", "cancelled"}
VALID_TRANSITIONS = {
    "scheduled":   {"in_progress", "running", "completed", "ended", "cancelled"},
    "in_progress": {"paused", "completed", "ended", "cancelled"},
    "running":     {"paused", "completed", "ended", "cancelled"},
    "paused":      {"in_progress", "running", "completed", "ended", "cancelled"},
    "completed":   set(),
    "ended":       set(),
    "cancelled":   set(),
}

SESSION_TYPE_VALUES = {"morning", "afternoon", "evening"}


class SessionService:

    # ------------------------------------------------------------------ #
    #  READ
    # ------------------------------------------------------------------ #

    @staticmethod
    def fetch_all_schedules():
        """Danh sách tóm tắt tất cả sessions, sắp xếp mới nhất trước."""
        sessions = SessionRepository.get_all_sessions()
        sessions.sort(key=lambda x: str(x.get("session_date") or ""), reverse=True)
        return sessions

    @staticmethod
    def fetch_all_classes():
        return [{
            "id": item.get("id"),
            "class_name": item.get("class_name") or item.get("name", ""),
            "room": item.get("room", ""),
        } for item in SessionRepository.get_all_classes()]

    @staticmethod
    def fetch_all_teachers():
        return SessionRepository.get_all_teachers()

    @staticmethod
    def fetch_all_rooms():
        return SessionRepository.get_all_rooms()

    @staticmethod
    def get_session_detail(session_id):
        """Chi tiết đầy đủ session kèm danh sách ghế monitored_students."""
        detail = SessionRepository.get_session_detail(session_id)
        if not detail:
            return {"success": False, "message": "Không tìm thấy buổi học."}, 404
        return {"success": True, "data": detail}, 200

    # ------------------------------------------------------------------ #
    #  CREATE
    # ------------------------------------------------------------------ #

    @staticmethod
    def create_new_session(data):
        """
        Tạo session (hoặc nhiều session lặp lại theo tuần).
        Fields bắt buộc: class_id, teacher_id, subject.
        Quy tắc:
          1. Kiểm tra trùng lịch: chặn nếu lớp đã có môn học ở khung giờ đó.
          2. Gán sơ đồ chỗ ngồi & khởi tạo monitored_students theo sơ đồ lớp.
          3. Đầy đủ các trường document session chuẩn.
        """
        class_id = data.get("class_id")
        teacher_id = data.get("teacher_id")
        subject = data.get("subject")

        # Validate tham chiếu bắt buộc
        if not class_id or not SessionRepository.get_class_exists(class_id):
            return {"success": False, "message": "Không tìm thấy lớp học.", "status": 404}
        if not teacher_id or not SessionRepository.get_teacher_exists(teacher_id):
            return {"success": False, "message": "Không tìm thấy giáo viên.", "status": 404}
        if not subject or not str(subject).strip():
            return {"success": False, "message": "Môn học không được để trống.", "status": 400}

        # Parse ngày bắt đầu
        start_date_str = str(data.get("session_date", "")).strip()
        try:
            start_date = datetime.strptime(start_date_str[:10], "%Y-%m-%d")
        except (ValueError, TypeError):
            start_date = datetime.now()

        day_configs = data.get("day_configs", {})
        selected_days = sorted([int(k) for k in day_configs.keys()]) if day_configs else [start_date.weekday() + 1]
        if "repeat_weeks" in data and data.get("repeat_weeks") is not None:
            repeat_weeks = max(1, int(data.get("repeat_weeks")))
            repeat_count = repeat_weeks * len(selected_days)
        else:
            repeat_count = max(1, int(data.get("repeat_count", 1)))

        raw_type = (
            data.get("session_type")
            or data.get("seson_type")
            or "morning"
        )
        if raw_type not in SESSION_TYPE_VALUES:
            raw_type = "morning"

        # Khởi tạo sơ đồ chỗ ngồi và thông tin lớp
        monitored_students_template, class_info = SessionRepository.build_monitored_students_from_class(class_id)
        camera_id = data.get("camera_id") or class_info.get("camera_id", "")
        room = data.get("room") or class_info.get("room", "")

        sessions_to_create = []
        created_count = 0
        week_offset = 0

        while created_count < repeat_count:
            for target_day in selected_days:
                if created_count >= repeat_count:
                    break
                py_weekday = target_day - 1
                days_ahead = py_weekday - start_date.weekday()
                if days_ahead < 0:
                    days_ahead += 7
                session_dt = start_date + timedelta(days=days_ahead + week_offset * 7)
                session_date_fmt = session_dt.strftime("%Y-%m-%d")

                config = day_configs.get(str(target_day), {})
                shift = config.get("shift") or raw_type
                if shift not in SESSION_TYPE_VALUES:
                    shift = raw_type
                period = int(config.get("period") or data.get("period") or 1)

                start_time = str(config.get("start_time") or data.get("start_time") or "").strip()
                end_time = str(config.get("end_time") or data.get("end_time") or "").strip()

                # Tự động điền khung giờ chuẩn nếu chưa có
                if not start_time or not end_time:
                    shift_ranges = PERIOD_TIME_RANGES.get(shift, {})
                    if period in shift_ranges:
                        s_min, e_min = shift_ranges[period]
                        if not start_time:
                            start_time = f"{s_min // 60:02d}:{s_min % 60:02d}"
                        if not end_time:
                            end_time = f"{e_min // 60:02d}:{e_min % 60:02d}"

                # 1. KIỂM TRA TRÙNG LỊCH VỚI CÁC SESSION HIỆN TẠI TRONG DATABASE
                conflict_doc, conflict_msg = SessionRepository.check_schedule_conflict(
                    class_id=class_id,
                    session_date=session_date_fmt,
                    period=period,
                    session_type=shift,
                    start_time=start_time,
                    end_time=end_time,
                    teacher_id=teacher_id,
                    room=room
                )
                if conflict_msg:
                    return {"success": False, "message": conflict_msg, "status": 409}

                # Kiểm tra trùng với các session khác cùng nằm trong batch này
                for scheduled in sessions_to_create:
                    if scheduled.get("session_date") == session_date_fmt:
                        same_period = (scheduled.get("period") == period and scheduled.get("session_type") == shift)
                        s1 = _parse_time_minutes(start_time)
                        e1 = _parse_time_minutes(end_time)
                        s2 = _parse_time_minutes(scheduled.get("start_time"))
                        e2 = _parse_time_minutes(scheduled.get("end_time"))
                        overlap = (s1 is not None and e1 is not None and s2 is not None and e2 is not None and max(s1, s2) < min(e1, e2))
                        if same_period or overlap:
                            if scheduled.get("class_id") == class_id:
                                c_name = class_info.get("class_name") or class_id
                                return {
                                    "success": False,
                                    "message": f"Lớp {c_name} đã có môn học {scheduled.get('subject')} ở khung giờ này trong đợt tạo.",
                                    "status": 409
                                }
                            if teacher_id and scheduled.get("teacher_id") == teacher_id:
                                t_name = SessionRepository.get_teacher_name(teacher_id)
                                return {
                                    "success": False,
                                    "message": f"Giáo viên {t_name} đã có lịch dạy môn {scheduled.get('subject')} trong đợt tạo vào khung giờ này.",
                                    "status": 409
                                }
                            if room and scheduled.get("room") and str(scheduled.get("room")).strip().lower() == str(room).strip().lower():
                                return {
                                    "success": False,
                                    "message": f"Phòng học {room} đã được xếp cho lớp khác trong đợt tạo vào khung giờ này.",
                                    "status": 409
                                }

                # Tạo bản sao riêng biệt của monitored_students cho session này
                session_seats = {
                    seat_id: dict(seat_data)
                    for seat_id, seat_data in monitored_students_template.items()
                }

                payload = {
                    "class_id": class_id,
                    "teacher_id": teacher_id,
                    "subject": str(subject).strip(),
                    "session_date": session_date_fmt,
                    "session_type": shift,
                    "period": period,
                    "room": room,
                    "camera_id": camera_id,
                    "start_time": start_time,
                    "end_time": end_time,
                    "class_attention_score": 0.0,
                    "note": str(data.get("note", "")),
                    "status": "scheduled",
                    "monitored_students": session_seats,
                }
                sessions_to_create.append(payload)
                created_count += 1
            week_offset += 1

        created_ids = SessionRepository.create_batch_sessions(sessions_to_create)
        if not created_ids:
            return {"success": False, "message": "Không thể tạo buổi học.", "status": 500}

        return {
            "success": True,
            "message": f"Đã tạo thành công {len(created_ids)} buổi học.",
            "data": {"created_count": len(created_ids), "session_ids": created_ids},
            "status": 201,
        }

    # ------------------------------------------------------------------ #
    #  UPDATE
    # ------------------------------------------------------------------ #

    @staticmethod
    def update_session(session_id, data):
        """Cập nhật thông tin session (partial update)."""
        _, doc = SessionRepository.get_session_by_id(session_id)
        if not doc or not doc.exists:
            return {"success": False, "message": "Không tìm thấy buổi học."}, 404

        existing_data = doc.to_dict() or {}
        update_data = {}
        allowed_fields = {
            "subject", "session_date", "start_time", "end_time",
            "period", "session_type", "room", "camera_id",
            "teacher_id", "note", "status",
        }
        for field in allowed_fields:
            if field in data:
                update_data[field] = data[field]

        # Kiểm tra trùng lịch nếu thay đổi ngày, tiết, thời gian, giáo viên, phòng hoặc lớp
        time_or_target_changed = any(k in update_data for k in (
            "session_date", "period", "session_type", "start_time", "end_time", "teacher_id", "room", "class_id"
        ))
        if time_or_target_changed:
            target_class = update_data.get("class_id") or existing_data.get("class_id")
            target_teacher = update_data.get("teacher_id") or existing_data.get("teacher_id")
            target_room = update_data.get("room") if "room" in update_data else existing_data.get("room", "")
            target_date = update_data.get("session_date") or existing_data.get("session_date")
            target_period = update_data.get("period") or existing_data.get("period")
            target_shift = update_data.get("session_type") or existing_data.get("session_type") or "morning"
            target_start = update_data.get("start_time") if "start_time" in update_data else existing_data.get("start_time", "")
            target_end = update_data.get("end_time") if "end_time" in update_data else existing_data.get("end_time", "")

            conflict_doc, conflict_msg = SessionRepository.check_schedule_conflict(
                class_id=target_class,
                session_date=target_date,
                period=target_period,
                session_type=target_shift,
                start_time=target_start,
                end_time=target_end,
                teacher_id=target_teacher,
                room=target_room,
                exclude_session_id=session_id
            )
            if conflict_msg:
                return {"success": False, "message": conflict_msg, "status": 409}, 409

        # Validate session_type nếu được cập nhật
        if "session_type" in update_data:
            if update_data["session_type"] not in SESSION_TYPE_VALUES:
                update_data["session_type"] = "morning"

        # Validate status nếu được cập nhật
        if "status" in update_data:
            current_status = existing_data.get("status", "scheduled")
            new_status = update_data["status"]
            if new_status not in ALLOWED_STATUSES:
                return {"success": False, "message": f"Trạng thái '{new_status}' không hợp lệ."}, 400
            allowed_next = VALID_TRANSITIONS.get(current_status, set())
            if new_status != current_status and new_status not in allowed_next:
                return {
                    "success": False,
                    "message": f"Không thể chuyển từ '{current_status}' sang '{new_status}'."
                }, 400

            # Nếu chuyển sang completed hoặc ended, tự động tính tổng hợp điểm
            if new_status in ("completed", "ended"):
                SessionRepository.finalize_session_on_end(session_id)

        if not update_data:
            return {"success": False, "message": "Không có trường nào để cập nhật."}, 400

        ok = SessionRepository.update_session(session_id, update_data)
        if not ok:
            return {"success": False, "message": "Cập nhật thất bại."}, 500

        return {"success": True, "message": "Cập nhật buổi học thành công."}, 200

    @staticmethod
    def update_session_status(session_id, new_status, valid_transitions=None):
        """Cập nhật trạng thái session với kiểm tra chuyển trạng thái hợp lệ và tính điểm khi kết thúc."""
        if new_status not in ALLOWED_STATUSES:
            return {"success": False, "message": "Trạng thái không hợp lệ.", "status": 400}

        _, doc = SessionRepository.get_session_by_id(session_id)
        if not doc or not doc.exists:
            return {"success": False, "message": "Không tìm thấy buổi học.", "status": 404}

        current_status = (doc.to_dict() or {}).get("status", "scheduled")
        transitions = valid_transitions or VALID_TRANSITIONS
        allowed_next = transitions.get(current_status, set())

        if new_status != current_status and new_status not in allowed_next:
            return {
                "success": False,
                "message": f"Không thể chuyển từ '{current_status}' sang '{new_status}'.",
                "status": 400,
            }

        # Khi kết thúc lớp (completed / ended), tự động tính toán điểm chú ý
        if new_status in ("completed", "ended"):
            SessionRepository.finalize_session_on_end(session_id)

        ok = SessionRepository.update_session_status(session_id, new_status)
        if not ok:
            return {"success": False, "message": "Cập nhật trạng thái thất bại.", "status": 500}

        return {"success": True, "message": f"Đã cập nhật trạng thái thành '{new_status}'.", "status": 200}

    @staticmethod
    def cancel_upcoming_session(session_id):
        """Chỉ cho phép hủy các lịch học chưa bắt đầu (status == scheduled và thời gian chưa tới)."""
        _, doc = SessionRepository.get_session_by_id(session_id)
        if not doc or not doc.exists:
            return {"success": False, "message": "Không tìm thấy buổi học."}, 404

        s_data = doc.to_dict() or {}
        current_status = str(s_data.get("status") or "scheduled").lower().strip()
        if current_status == "cancelled":
            return {"success": False, "message": "Buổi học này đã được hủy trước đó."}, 400
        if current_status != "scheduled":
            return {
                "success": False,
                "message": "Chỉ có thể hủy các lịch học chưa bắt đầu.",
            }, 400

        now_vn = datetime.now(VN_TZ)
        today_str = now_vn.strftime("%Y-%m-%d")
        now_minutes = now_vn.hour * 60 + now_vn.minute

        s_date = _normalize_date_str(s_data.get("session_date"))
        s_start_min = _parse_time_minutes(s_data.get("start_time"))
        if s_start_min is None:
            s_shift = _normalize_shift(s_data.get("session_type") or s_data.get("seson_type"))
            s_period = _normalize_period(s_data.get("period"))
            if s_period in PERIOD_TIME_RANGES.get(s_shift, {}):
                s_start_min = PERIOD_TIME_RANGES[s_shift][s_period][0]

        if s_date and (
            s_date < today_str
            or (s_date == today_str and s_start_min is not None and now_minutes >= s_start_min)
        ):
            return {
                "success": False,
                "message": "Lịch học đã bắt đầu hoặc đã kết thúc, không thể hủy.",
            }, 400

        ok = SessionRepository.update_session_status(session_id, "cancelled")
        if not ok:
            return {"success": False, "message": "Hủy lịch học thất bại."}, 500

        return {"success": True, "message": "Đã hủy lịch học thành công."}, 200

    @staticmethod
    def finalize_session(session_id):
        """Chủ động tính toán điểm tập trung cho buổi học khi kết thúc."""
        ok, res = SessionRepository.finalize_session_on_end(session_id)
        if not ok:
            return {"success": False, "message": res or "Không thể tổng hợp điểm buổi học."}, 500
        return {"success": True, "message": "Đã tổng hợp điểm buổi học thành công.", "data": res}, 200

    @staticmethod
    def update_seat_note(session_id, seat_id, note_content):
        """
        Cập nhật ghi chú cho một chỗ ngồi trong buổi học.
        Note chỉ nằm trong monitored_students[seat_id].note — KHÔNG ghi vào học sinh.
        """
        if not seat_id:
            return {"success": False, "message": "Thiếu seat_id."}, 400
        ok, error = SessionRepository.update_seat_note(session_id, seat_id, note_content or "")
        if not ok:
            return {"success": False, "message": error or "Cập nhật ghi chú thất bại."}, 404
        return {"success": True, "message": "Đã cập nhật ghi chú chỗ ngồi."}, 200

    @staticmethod
    def upsert_monitored_student(session_id, seat_id, seat_data):
        """Ghi/cập nhật thông tin một ghế (is_present, is_attention, attention_score, note, ...)."""
        if not seat_id:
            return {"success": False, "message": "Thiếu seat_id."}, 400

        allowed = {"student_id", "row", "column", "is_present", "is_attention", "attention_score", "note"}
        clean_data = {k: v for k, v in seat_data.items() if k in allowed}
        if not clean_data:
            return {"success": False, "message": "Không có trường hợp lệ để cập nhật."}, 400

        for bool_field in ("is_present", "is_attention"):
            if bool_field in clean_data:
                clean_data[bool_field] = bool(clean_data[bool_field])
        if "attention_score" in clean_data:
            try:
                clean_data["attention_score"] = float(clean_data["attention_score"])
            except (ValueError, TypeError):
                clean_data["attention_score"] = None

        ok = SessionRepository.upsert_monitored_student(session_id, seat_id, clean_data)
        if not ok:
            return {"success": False, "message": "Cập nhật chỗ ngồi thất bại."}, 500
        return {"success": True, "message": "Đã cập nhật chỗ ngồi."}, 200

    # ------------------------------------------------------------------ #
    #  DELETE
    # ------------------------------------------------------------------ #

    @staticmethod
    def delete_session(session_id):
        """Xóa session và dữ liệu liên quan. Không xóa session đang chạy."""
        result = SessionRepository.delete_session(session_id)
        if result == "not_found":
            return {"success": False, "message": "Không tìm thấy buổi học."}, 404
        if result == "live":
            return {
                "success": False,
                "message": "Không thể xóa buổi học đang diễn ra. Hãy kết thúc trước."
            }, 409
        if result is not None:
            return {"success": False, "message": f"Lỗi khi xóa: {result}"}, 500
        return {"success": True, "message": "Đã xóa buổi học thành công."}, 200
