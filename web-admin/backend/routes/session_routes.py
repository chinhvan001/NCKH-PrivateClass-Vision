"""
Session Routes – Presentation Layer
Các endpoint RESTful cho quản lý Sessions, giám sát bằng camera AI và ghi chú chỗ ngồi (monitored_students).

Endpoints (đều cần admin):
  GET    /api/admin/schedules                              – Danh sách sessions
  POST   /api/admin/schedules                              – Tạo mới (kể cả lặp lại), chặn trùng lịch
  GET    /api/admin/schedules/<session_id>                 – Chi tiết session + monitored_students
  PUT    /api/admin/schedules/<session_id>                 – Sửa thông tin session (không đổi trạng thái)
  DELETE /api/admin/schedules/<session_id>                 – Xóa session cùng dữ liệu camera AI
  POST   /api/admin/schedules/<session_id>/cancel          – Hủy tiết chưa tới giờ bắt đầu (cancelled)
  PUT    /api/admin/schedules/<session_id>/status          – Đổi trạng thái (bắt đầu/tạm dừng/kết thúc giám sát)
  POST   /api/admin/schedules/<session_id>/finalize        – Tổng hợp điểm ngay khi camera AI đã chốt
  GET    /api/admin/schedules/<session_id>/monitoring      – Giám sát trực tiếp
  GET    /api/admin/schedules/<session_id>/seats           – Sơ đồ ghế của tiết kèm tên học sinh
  PUT    /api/admin/schedules/<session_id>/seats/<seat_id>/note – Ghi chú chỗ ngồi
  PUT    /api/admin/schedules/<session_id>/seats/<seat_id> – Cập nhật một ghế của monitored_students
  PUT    /api/admin/schedules/<session_id>/alerts/<alert_id> – Xử lý cảnh báo
  GET    /api/admin/teachers, /api/admin/rooms             – Danh sách cho dropdown
"""

from flask import Blueprint, jsonify
from services import monitoring_service
from services.session_service import ALLOWED_STATUSES, VALID_TRANSITIONS, SessionService
from routes.test_helpers import get_json_body, require_admin, required_string

session_bp = Blueprint("session_bp", __name__)


def error(message, status=400):
    return jsonify({"success": False, "message": message}), status


@session_bp.route("/api/admin/schedules", methods=["GET"])
def get_schedules():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = SessionService.fetch_all_schedules()
        return jsonify({"success": True, "data": data}), 200
    except Exception as exc:
        print("Get schedules error:", exc)
        return error("Không thể lấy danh sách lịch học.", 500)


@session_bp.route("/api/admin/teachers", methods=["GET"])
def get_teachers():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = SessionService.fetch_all_teachers()
        return jsonify({"success": True, "data": data}), 200
    except Exception:
        return error("Không thể lấy danh sách giáo viên.", 500)


@session_bp.route("/api/admin/rooms", methods=["GET"])
def get_rooms():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = SessionService.fetch_all_rooms()
        return jsonify({"success": True, "data": data}), 200
    except Exception:
        return error("Không thể lấy danh sách phòng học.", 500)


@session_bp.route("/api/admin/schedules", methods=["POST"])
def create_schedule():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    data = get_json_body()

    for field in ("class_id", "teacher_id", "subject"):
        _, msg = required_string(data, field)
        if msg:
            return error(msg)

    result = SessionService.create_new_session(data)
    if not result["success"]:
        return error(result["message"], result["status"])
    return jsonify(result), result["status"]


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
        return error("Không thể lấy chi tiết buổi học.", 500)


@session_bp.route("/api/admin/schedules/<session_id>", methods=["PUT"])
def update_schedule(session_id):
    """Sửa thông tin session (partial update). Trạng thái đổi qua .../status, ghế qua .../seats/<seat_id>."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    data = get_json_body()
    if not data:
        return error("Body không hợp lệ hoặc rỗng.")
    try:
        result, status_code = SessionService.update_session(session_id, data)
        return jsonify(result), status_code
    except Exception as exc:
        print("Update schedule error:", exc)
        return error("Không thể cập nhật buổi học.", 500)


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
        return error("Không thể hủy lịch học.", 500)


@session_bp.route("/api/admin/schedules/<session_id>/status", methods=["PUT"])
def update_status(session_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    data = get_json_body()
    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        return error("Trạng thái không hợp lệ.")

    # force: bắt đầu dù camera AI offline (lỗi có code "edge_offline")
    result = SessionService.update_session_status(
        session_id, status, VALID_TRANSITIONS, force=data.get("force") is True
    )
    return jsonify(result), result["status"]


@session_bp.route("/api/admin/schedules/<session_id>/finalize", methods=["POST"])
def finalize_schedule(session_id):
    """Tạo báo cáo và điền điểm chú ý ngay, không chờ job báo cáo (tiết đã kết thúc, camera AI đã chốt)."""
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result, status_code = SessionService.finalize_session(session_id)
        return jsonify(result), status_code
    except Exception as exc:
        print("Finalize schedule error:", exc)
        return error("Không thể tổng hợp điểm buổi học.", 500)


@session_bp.route("/api/admin/schedules/<session_id>", methods=["DELETE"])
def delete_schedule(session_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    problem = monitoring_service.delete_session(session_id)
    if problem == "not_found":
        return error("Không tìm thấy lịch học/phiên.", 404)
    if problem == "live":
        return error("Tiết đang được giám sát. Hãy kết thúc tiết trước khi xóa.", 409)
    return jsonify({"success": True}), 200


@session_bp.route("/api/admin/schedules/<session_id>/monitoring", methods=["GET"])
def get_monitoring(session_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    data = monitoring_service.live_view(session_id)
    if data is None:
        return error("Không tìm thấy lịch học/phiên.", 404)
    return jsonify({"success": True, "data": data}), 200


@session_bp.route("/api/admin/schedules/<session_id>/seats", methods=["GET"])
def get_session_seats(session_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    data = monitoring_service.seat_plan(session_id)
    if data is None:
        return error("Không tìm thấy lịch học/phiên.", 404)
    return jsonify({"success": True, "data": data}), 200


@session_bp.route("/api/admin/schedules/<session_id>/seats/<seat_id>/note", methods=["PUT"])
def update_seat_note(session_id, seat_id):
    """
    Cập nhật ghi chú (`note`) cho một chỗ ngồi trong buổi học.
    Body: { "note": "Nội dung ghi chú" }
    Note được lưu tại: session_seats/{session_id}.monitored_students[seat_id].note, và bản của phụ huynh
    students/{student_id}/reports/{session_id}. KHÔNG ghi vào hồ sơ học sinh.
    """
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    note_content = get_json_body().get("note", "")
    try:
        result, status_code = SessionService.update_seat_note(session_id, seat_id, note_content)
        return jsonify(result), status_code
    except Exception as exc:
        print("Update seat note error:", exc)
        return error("Không thể cập nhật ghi chú chỗ ngồi.", 500)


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
        return error("Body không hợp lệ hoặc rỗng.")
    try:
        result, status_code = SessionService.upsert_monitored_student(session_id, seat_id, body)
        return jsonify(result), status_code
    except Exception as exc:
        print("Update seat error:", exc)
        return error("Không thể cập nhật chỗ ngồi.", 500)


@session_bp.route("/api/admin/schedules/<session_id>/alerts/<alert_id>", methods=["PUT"])
def update_alert(session_id, alert_id):
    uid, auth_error = require_admin()
    if auth_error:
        return auth_error
    status = get_json_body().get("status")
    if status not in monitoring_service.ALERT_STATUSES:
        return error("Trạng thái cảnh báo không hợp lệ.")
    if not monitoring_service.handle_alert(session_id, alert_id, status, uid):
        return error("Không tìm thấy cảnh báo.", 404)
    return jsonify({"success": True}), 200
