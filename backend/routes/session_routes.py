"""
Session Routes – Presentation Layer
Các endpoint RESTful cho quản lý Sessions và ghi chú chỗ ngồi (monitored_students).

Endpoints:
  GET    /api/admin/schedules                          – Danh sách sessions
  POST   /api/admin/schedules                          – Tạo mới (kể cả lặp lại)
  GET    /api/admin/schedules/<session_id>             – Chi tiết session + monitored_students
  PUT    /api/admin/schedules/<session_id>             – Cập nhật thông tin session
  DELETE /api/admin/schedules/<session_id>             – Xóa session
  PUT    /api/admin/schedules/<session_id>/status      – Cập nhật trạng thái
  PUT    /api/admin/schedules/<session_id>/seats/<seat_id>/note   – Cập nhật ghi chú chỗ ngồi
  PUT    /api/admin/schedules/<session_id>/seats/<seat_id>        – Cập nhật thông tin một ghế

  GET    /api/admin/teachers  – Danh sách giáo viên (dùng cho dropdown)
  GET    /api/admin/rooms     – Danh sách phòng học (dùng cho dropdown)
"""

from flask import Blueprint, jsonify
from services.session_service import SessionService, ALLOWED_STATUSES
from routes.test_helpers import get_json_body, require_admin, required_string

session_bp = Blueprint("session_bp", __name__)


def _error(message, status=400):
    return jsonify({"success": False, "message": message}), status


# ------------------------------------------------------------------ #
#  DROPDOWN HELPERS
# ------------------------------------------------------------------ #

@session_bp.route("/api/admin/teachers", methods=["GET"])
def get_teachers():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = SessionService.fetch_all_teachers()
        return jsonify({"success": True, "data": data}), 200
    except Exception as exc:
        return _error("Không thể lấy danh sách giáo viên.", 500)


@session_bp.route("/api/admin/rooms", methods=["GET"])
def get_rooms():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = SessionService.fetch_all_rooms()
        return jsonify({"success": True, "data": data}), 200
    except Exception as exc:
        return _error("Không thể lấy danh sách phòng học.", 500)


# ------------------------------------------------------------------ #
#  SESSION CRUD
# ------------------------------------------------------------------ #

@session_bp.route("/api/admin/schedules", methods=["GET"])
def get_schedules():
    """Danh sách tóm tắt tất cả sessions (không kèm monitored_students để gọn payload)."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = SessionService.fetch_all_schedules()
        return jsonify({"success": True, "data": data}), 200
    except Exception as exc:
        print("Get schedules error:", exc)
        return _error("Không thể lấy danh sách lịch học.", 500)


@session_bp.route("/api/admin/schedules", methods=["POST"])
def create_schedule():
    """
    Tạo mới session. Hỗ trợ tạo nhiều sessions lặp lại (repeat_count + day_configs).
    Body bắt buộc: class_id, teacher_id, subject.
    """
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    data = get_json_body()

    class_id, msg = required_string(data, "class_id")
    if msg:
        return _error(msg)
    teacher_id, msg = required_string(data, "teacher_id")
    if msg:
        return _error(msg)
    subject, msg = required_string(data, "subject")
    if msg:
        return _error(msg)

    result = SessionService.create_new_session(data)
    if not result.get("success"):
        return _error(result.get("message", "Tạo thất bại."), result.get("status", 400))
    return jsonify(result), result.get("status", 201)


@session_bp.route("/api/admin/schedules/<session_id>", methods=["GET"])
def get_schedule_detail(session_id):
    """Chi tiết đầy đủ session kèm monitored_students (danh sách ghế và ghi chú)."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result, status_code = SessionService.get_session_detail(session_id)
        return jsonify(result), status_code
    except Exception as exc:
        print("Get schedule detail error:", exc)
        return _error("Không thể lấy chi tiết buổi học.", 500)


@session_bp.route("/api/admin/schedules/<session_id>", methods=["PUT"])
def update_schedule(session_id):
    """Cập nhật thông tin session (partial update). Không cập nhật monitored_students qua đây."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    data = get_json_body()
    if not data:
        return _error("Body không hợp lệ hoặc rỗng.")
    try:
        result, status_code = SessionService.update_session(session_id, data)
        return jsonify(result), status_code
    except Exception as exc:
        print("Update schedule error:", exc)
        return _error("Không thể cập nhật buổi học.", 500)


@session_bp.route("/api/admin/schedules/<session_id>", methods=["DELETE"])
def delete_schedule(session_id):
    """Xóa session. Không cho xóa session đang chạy (status running/in_progress)."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result, status_code = SessionService.delete_session(session_id)
        return jsonify(result), status_code
    except Exception as exc:
        print("Delete schedule error:", exc)
        return _error("Không thể xóa buổi học.", 500)


@session_bp.route("/api/admin/schedules/<session_id>/cancel", methods=["POST", "PUT"])
def cancel_schedule(session_id):
    """Hủy lịch học chưa bắt đầu (chuyển status sang cancelled)."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result, status_code = SessionService.cancel_upcoming_session(session_id)
        return jsonify(result), status_code
    except Exception as exc:
        print("Cancel schedule error:", exc)
        return _error("Không thể hủy lịch học.", 500)


@session_bp.route("/api/admin/schedules/<session_id>/status", methods=["PUT"])
def update_status(session_id):
    """Cập nhật trạng thái session. Kiểm tra chuyển trạng thái hợp lệ."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    body = get_json_body()
    new_status = body.get("status")
    if not new_status:
        return _error("Thiếu trường 'status'.")
    if new_status not in ALLOWED_STATUSES:
        return _error(
            f"Trạng thái '{new_status}' không hợp lệ. "
            f"Chấp nhận: {sorted(ALLOWED_STATUSES)}."
        )
    result = SessionService.update_session_status(session_id, new_status)
    if not result.get("success"):
        return _error(result.get("message", "Cập nhật thất bại."), result.get("status", 400))
    return jsonify(result), result.get("status", 200)


@session_bp.route("/api/admin/schedules/<session_id>/finalize", methods=["POST"])
def finalize_schedule(session_id):
    """Tính toán và chốt điểm số chú ý khi kết thúc buổi học."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result, status_code = SessionService.finalize_session(session_id)
        return jsonify(result), status_code
    except Exception as exc:
        print("Finalize schedule error:", exc)
        return _error("Không thể tổng hợp điểm buổi học.", 500)


# ------------------------------------------------------------------ #
#  SEAT (monitored_students) MANAGEMENT
# ------------------------------------------------------------------ #

@session_bp.route("/api/admin/schedules/<session_id>/seats/<seat_id>/note", methods=["PUT"])
def update_seat_note(session_id, seat_id):
    """
    Cập nhật ghi chú (`note`) cho một chỗ ngồi trong buổi học.
    Body: { "note": "Nội dung ghi chú" }
    Note được lưu tại: sessions/{session_id}.monitored_students[seat_id].note
    KHÔNG ghi vào hồ sơ học sinh.
    """
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    body = get_json_body()
    note_content = body.get("note", "")
    try:
        result, status_code = SessionService.update_seat_note(session_id, seat_id, note_content)
        return jsonify(result), status_code
    except Exception as exc:
        print("Update seat note error:", exc)
        return _error("Không thể cập nhật ghi chú chỗ ngồi.", 500)


@session_bp.route("/api/admin/schedules/<session_id>/seats/<seat_id>", methods=["PUT"])
def update_seat(session_id, seat_id):
    """
    Cập nhật thông tin một ghế trong monitored_students.
    Body có thể gồm: student_id, row, column, is_present, is_attention, attention_score, note.
    """
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    body = get_json_body()
    if not body:
        return _error("Body không hợp lệ hoặc rỗng.")
    try:
        result, status_code = SessionService.upsert_monitored_student(session_id, seat_id, body)
        return jsonify(result), status_code
    except Exception as exc:
        print("Update seat error:", exc)
        return _error("Không thể cập nhật chỗ ngồi.", 500)
