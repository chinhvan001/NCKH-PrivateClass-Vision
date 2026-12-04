"""
Session Service – Business Logic Layer
Tạo lịch học (kể cả lặp lại theo tuần) có kiểm tra trùng lịch, sửa tiết, ghi chú theo ghế, và đổi trạng thái tiết
theo hợp đồng với camera AI (services/monitoring_service.py). Map ghế của tiết (monitored_students) nằm ở
session_seats/{id}, không trong document tiết mà phụ huynh đọc được; có mặt và điểm do job báo cáo điền sau khi camera
AI chốt kết quả (services/report_service.py), giáo viên sửa lại trên app.
"""

from datetime import datetime, timedelta
from repositories.session_repository import (
    PERIOD_TIMES,
    SessionRepository,
    VN_TZ,
    _parse_time_minutes,
    lesson_timestamps,
    local_strings,
    period_times,
)
from routes.test_helpers import db, json_value, server_timestamp
from services import edge_store, monitoring_service, report_service

# Edge node camera-ai giám sát khi running, tắt camera khi paused, chốt kết quả khi completed. Đổi trạng thái chỉ
# qua PUT .../status: các bước báo camera AI nằm ở update_session_status.
ALLOWED_STATUSES = {"scheduled", "running", "paused", "completed", "cancelled"}
VALID_TRANSITIONS = {
    "scheduled": {"running", "cancelled"},
    "running": {"paused", "completed"},
    "paused": {"running", "completed"},
}
EDITABLE_FIELDS = {"subject", "session_date", "start_time", "end_time", "period", "session_type", "room", "teacher_id", "note"}


def _valid_date(value):
    try:
        datetime.strptime(str(value), "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _slot_times(shift, period, start_time=None, end_time=None):
    """(start_time, end_time) của tiết: giờ nhập tay nếu có, không thì giờ chuẩn của tiết; None nếu không hợp lệ."""
    if start_time or end_time:
        start_m, end_m = _parse_time_minutes(start_time), _parse_time_minutes(end_time)
        if start_m is None or end_m is None or start_m >= end_m:
            return None
        return str(start_time).strip(), str(end_time).strip()
    if shift not in PERIOD_TIMES:
        return None
    times = period_times(shift, period)
    return times if times[0] else None


class SessionService:

    # ------------------------------------------------------------------ #
    #  READ
    # ------------------------------------------------------------------ #

    @staticmethod
    def fetch_all_schedules(class_id=None):
        """Mọi tiết (hoặc các tiết của lớp class_id), mới nhất trước, kèm teacher_name, class_name (trang Lịch học khớp
        tiết với giáo viên theo tên khi teacher_id là ID cũ); không kèm monitored_students cho gọn."""
        sessions = SessionRepository.get_all_sessions(class_id)
        teachers, classes = SessionRepository._build_lookup_maps()
        formatted = [
            {
                "id": item.get("id"),
                **json_value({k: v for k, v in item.items() if k != "monitored_students"}),
                **local_strings(item),
                "teacher_name": teachers.get(str(item.get("teacher_id") or "").strip())
                or item.get("teacher_name") or "Chưa phân công",
                "class_name": classes.get(str(item.get("class_id") or "").strip()) or item.get("class_name") or "",
            }
            for item in sessions
        ]
        formatted.sort(key=lambda x: str(x.get("session_date") or ""), reverse=True)
        return formatted

    @staticmethod
    def fetch_all_teachers():
        return [{"id": item.get("id"), **json_value(item)} for item in SessionRepository.get_all_teachers()]

    @staticmethod
    def fetch_all_rooms():
        return [{"id": item.get("id"), **json_value(item)} for item in SessionRepository.get_all_rooms()]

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
        Tạo tiết, hoặc nhiều tiết lặp lại theo tuần: repeat_count buổi, day_configs {thứ: {shift, period}}
        (thứ 1 = T2 ... 7 = CN). Bắt buộc: class_id, teacher_id, subject. Chặn (409) khi trùng lịch lớp, giáo viên
        hoặc phòng, kể cả giữa các tiết trong cùng đợt. monitored_students là sơ đồ ghế hiện tại của lớp, chốt lại
        lúc tiết bắt đầu.
        """
        class_id = data.get("class_id")
        teacher_id = data.get("teacher_id")
        subject = str(data.get("subject") or "").strip()

        if not class_id or not SessionRepository.get_class_exists(class_id):
            return {"success": False, "message": "Không tìm thấy lớp học.", "status": 404}
        if not teacher_id or not SessionRepository.get_teacher_exists(teacher_id):
            return {"success": False, "message": "Không tìm thấy giáo viên.", "status": 404}
        if not subject:
            return {"success": False, "message": "Môn học không được để trống.", "status": 400}
        try:
            day_configs = {int(day): config or {} for day, config in (data.get("day_configs") or {}).items()}
            # repeat_weeks (form Lịch học): số tuần, mỗi tuần một buổi cho mỗi thứ đã chọn; không có thì repeat_count buổi
            if data.get("repeat_weeks") is not None:
                repeat_count = max(1, int(data["repeat_weeks"])) * max(1, len(day_configs))
            else:
                repeat_count = max(1, int(data.get("repeat_count", 1)))
        except (AttributeError, TypeError, ValueError):
            return {"success": False, "message": "Số buổi hoặc ngày học không hợp lệ.", "status": 400}
        if not all(1 <= day <= 7 and isinstance(config, dict) for day, config in day_configs.items()):
            return {"success": False, "message": "Ngày học trong tuần không hợp lệ.", "status": 400}

        start_date_str = str(data.get("session_date") or "")[:10]
        start_date = datetime.strptime(start_date_str, "%Y-%m-%d") if _valid_date(start_date_str) else datetime.now()
        selected_days = sorted(day_configs) or [start_date.weekday() + 1]
        default_shift = data.get("session_type") or data.get("morning_or_afternoon") or "morning"

        class_data = db.collection("classes").document(class_id).get().to_dict() or {}
        # App phụ huynh/giáo viên xem lịch theo map monitored_students: ghi sơ đồ hiện tại, chốt lại lúc tiết bắt đầu
        roster = monitoring_service.roster_map(class_data)
        room = str(data.get("room") or class_data.get("room") or "").strip()
        existing = SessionRepository.get_related_sessions(class_id, teacher_id, room)

        sessions_to_create = []
        week_offset = 0
        while len(sessions_to_create) < repeat_count:
            for target_day in selected_days:
                if len(sessions_to_create) >= repeat_count:
                    break
                # Python weekday: T2 = 0 ... CN = 6; thứ đã qua trong tuần đầu thì sang tuần sau
                days_ahead = (target_day - 1 - start_date.weekday()) % 7
                session_date = (start_date + timedelta(days=days_ahead + week_offset * 7)).strftime("%Y-%m-%d")

                config = day_configs.get(target_day, {})
                shift = config.get("shift") or default_shift
                try:
                    period = int(config.get("period") or data.get("period") or 1)
                except (TypeError, ValueError):
                    return {"success": False, "message": "Tiết học không hợp lệ.", "status": 400}
                times = _slot_times(
                    shift, period,
                    config.get("start_time") or data.get("start_time"),
                    config.get("end_time") or data.get("end_time"),
                )
                if times is None:
                    return {"success": False, "message": "Buổi, tiết hoặc giờ học không hợp lệ.", "status": 400}

                payload = {
                    "class_id": class_id,
                    "teacher_id": teacher_id,
                    "subject": subject,
                    **lesson_timestamps(session_date, times[0], times[1]),  # Timestamp giờ Việt Nam
                    "session_type": shift,
                    "period": period,
                    "room": room,
                    "class_attention_score": 0.0,
                    "note": str(data.get("note") or ""),
                    "monitored_students": roster,
                }
                _, conflict_msg = SessionRepository.check_schedule_conflict(
                    class_id=class_id,
                    session_date=session_date,
                    period=period,
                    session_type=shift,
                    start_time=times[0],
                    end_time=times[1],
                    teacher_id=teacher_id,
                    room=room,
                    sessions=existing,
                )
                if conflict_msg:
                    return {"success": False, "message": conflict_msg, "status": 409}
                existing.append(payload)  # các tiết sau trong cùng đợt cũng không được trùng tiết này
                sessions_to_create.append(payload)
            week_offset += 1

        created_ids = SessionRepository.create_batch_sessions(
            sessions_to_create, student_ids=monitoring_service.seat_assignments(class_data).values()
        )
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
        """Sửa thông tin tiết (partial update). Trạng thái chỉ đổi qua update_session_status; đổi tiết/buổi mà không
        nhập giờ thì giờ theo tiết mới."""
        _, doc = SessionRepository.get_session_by_id(session_id)
        if not doc.exists:
            return {"success": False, "message": "Không tìm thấy buổi học."}, 404
        existing_data = doc.to_dict() or {}
        update_data = {field: data[field] for field in EDITABLE_FIELDS if field in data}
        if not update_data:
            return {"success": False, "message": "Không có trường nào để cập nhật."}, 400

        if "subject" in update_data:
            update_data["subject"] = str(update_data["subject"] or "").strip()
            if not update_data["subject"]:
                return {"success": False, "message": "Môn học không được để trống."}, 400
        if "session_date" in update_data and not _valid_date(update_data["session_date"]):
            return {"success": False, "message": "Ngày học không hợp lệ (YYYY-MM-DD)."}, 400
        if "teacher_id" in update_data:
            update_data["teacher_id"] = str(update_data["teacher_id"] or "").strip()
            if not update_data["teacher_id"] or not SessionRepository.get_teacher_exists(update_data["teacher_id"]):
                return {"success": False, "message": "Không tìm thấy giáo viên."}, 404

        # Ngày giờ đang lưu là Timestamp: đổi sang chuỗi giờ Việt Nam trước khi ghép giờ mới (không thì chỉ sửa giờ kết
        # thúc làm giờ bắt đầu thành giờ UTC)
        merged = {**existing_data, **local_strings(existing_data), **update_data}
        slot_changed = any(key in update_data for key in ("period", "session_type", "start_time", "end_time"))
        if slot_changed:
            times_given = "start_time" in update_data or "end_time" in update_data
            times = _slot_times(
                merged.get("session_type") or "morning",
                merged.get("period"),
                merged.get("start_time") if times_given else None,
                merged.get("end_time") if times_given else None,
            )
            if times is None:
                return {"success": False, "message": "Buổi, tiết hoặc giờ học không hợp lệ."}, 400
            update_data["start_time"], update_data["end_time"] = times
            merged.update(update_data)

        if slot_changed or any(key in update_data for key in ("session_date", "teacher_id", "room")):
            _, conflict_msg = SessionRepository.check_schedule_conflict(
                class_id=merged.get("class_id"),
                session_date=merged.get("session_date"),
                period=merged.get("period"),
                session_type=merged.get("session_type") or "morning",
                start_time=merged.get("start_time"),
                end_time=merged.get("end_time"),
                teacher_id=merged.get("teacher_id"),
                room=merged.get("room"),
                exclude_session_id=session_id,
            )
            if conflict_msg:
                return {"success": False, "message": conflict_msg}, 409

        if any(key in update_data for key in ("session_date", "start_time", "end_time")):
            # Timestamp giờ Việt Nam; đổi ngày thì giờ bắt đầu, kết thúc chuyển theo ngày mới
            stamps = lesson_timestamps(merged.get("session_date"), merged.get("start_time"), merged.get("end_time"))
            if stamps is None:
                return {"success": False, "message": "Ngày học không hợp lệ (YYYY-MM-DD)."}, 400
            update_data.update({key: value for key, value in stamps.items() if value is not None})

        SessionRepository.update_session(session_id, update_data)
        return {"success": True, "message": "Cập nhật buổi học thành công."}, 200

    @staticmethod
    def update_session_status(session_id, new_status, valid_transitions=None, force=False):
        session_ref, session_doc = SessionRepository.get_session_by_id(session_id)
        if not session_doc.exists:
            return {"success": False, "message": "Không tìm thấy lịch học/phiên.", "status": 404}

        session = session_doc.to_dict() or {}
        current_status = session.get("status")
        if new_status not in (valid_transitions or VALID_TRANSITIONS).get(current_status, set()):
            return {"success": False, "message": "Chuyển trạng thái không hợp lệ.", "status": 409}

        update_data = {"status": new_status}
        starting = current_status == "scheduled" and new_status == "running"
        if starting:
            class_data, regions, problem = monitoring_service.check_start(session_id, session, force)
            if problem:
                message = monitoring_service.START_PROBLEMS[problem]
                return {"success": False, "code": problem, "message": message, "status": 409}
            monitoring_service.freeze_roster(session_id, class_data, session)
            update_data["started_at"] = server_timestamp()
            if class_data.get("camera_id"):  # camera của tiết theo sơ đồ đã chốt: camera của lớp lúc bắt đầu
                update_data["camera_id"] = class_data["camera_id"]
        elif new_status == "completed":
            # end_time là giờ kết thúc theo thời khóa biểu, giữ nguyên; job báo cáo chỉ đọc tiết reports_at null
            update_data["ended_at"] = server_timestamp()
            update_data["reports_at"] = None

        updated_doc = SessionRepository.update_status(session_ref, update_data)
        # Camera AI cùng máy chỉ biết tiết qua file edge-data/camera_sessions/{camera_id}.json (services/edge_store.py)
        if starting and update_data.get("camera_id"):
            size = monitoring_service.grid_size(class_data)
            edge_store.assign_session(update_data["camera_id"], session_id, session.get("class_id"), size, regions)
        elif not starting:
            monitoring_service.publish_status(session, session_id, new_status)
        if new_status == "completed":
            report_service.build_soon(session_id)  # job 10 phút/lần vẫn làm nếu server tắt giữa chừng
        return {"success": True, "data": {"id": updated_doc.id, **json_value(updated_doc.to_dict())}, "status": 200}

    @staticmethod
    def cancel_upcoming_session(session_id):
        """Hủy tiết chưa bắt đầu (nút Hủy lịch học): status scheduled và chưa tới giờ bắt đầu (không rõ giờ thì đến hết
        ngày học). Đổi trạng thái qua update_session_status như PUT .../status."""
        _, doc = SessionRepository.get_session_by_id(session_id)
        if not doc.exists:
            return {"success": False, "message": "Không tìm thấy buổi học."}, 404
        session = doc.to_dict() or {}
        if session.get("status") == "cancelled":
            return {"success": False, "message": "Buổi học này đã được hủy trước đó."}, 400
        if session.get("status") != "scheduled":
            return {"success": False, "message": "Chỉ có thể hủy các lịch học chưa bắt đầu."}, 400
        start_time = session.get("start_time") or period_times(session.get("session_type"), session.get("period"))[0]
        stamps = lesson_timestamps(session.get("session_date"), start_time, None)
        if stamps and datetime.now(VN_TZ) >= (stamps["start_time"] or stamps["session_date"] + timedelta(days=1)):
            return {"success": False, "message": "Lịch học đã bắt đầu hoặc đã kết thúc, không thể hủy."}, 400
        result = SessionService.update_session_status(session_id, "cancelled")
        if not result["success"]:
            return {"success": False, "message": result["message"]}, result["status"]
        return {"success": True, "message": "Đã hủy lịch học thành công."}, 200

    @staticmethod
    def finalize_session(session_id):
        """Tạo báo cáo và điền có mặt, điểm vào monitored_students ngay (job báo cáo tự làm sau mỗi 10 phút),
        khi tiết đã kết thúc và camera AI đã chốt kết quả."""
        count = report_service.build_session_reports(session_id)
        if count is None:
            return {"success": False, "message": "Tiết chưa kết thúc hoặc camera AI chưa chốt kết quả."}, 409
        return {"success": True, "message": "Đã tổng hợp điểm buổi học thành công.", "data": {"report_count": count}}, 200

    @staticmethod
    def update_seat_note(session_id, seat_id, note_content):
        """
        Cập nhật ghi chú cho một chỗ ngồi trong buổi học.
        Note nằm trong map ghế của tiết (session_seats) và bản của phụ huynh — KHÔNG ghi vào hồ sơ học sinh.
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
            return {"success": False, "message": "Không tìm thấy buổi học."}, 404
        return {"success": True, "message": "Đã cập nhật chỗ ngồi."}, 200
