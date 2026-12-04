import time
from datetime import datetime, timezone
from threading import Lock
from routes.test_helpers import SCHOOL_TZ, db, json_value
from repositories.class_repository import ClassRepository
from services.monitoring_service import MAX_GRID_SIDE
from utils.cache import app_cache
from utils.timestamp_utils import format_date_iso

DEFAULT_ROW_COUNT = 2
DEFAULT_COLUMN_COUNT = 2
ALLOWED_CLASS_STATUS = {"active", "inactive"}

class ClassService:
    _classes_cache = {}
    _cache_lock = Lock()
    _CACHE_TTL = 60  # seconds

    @classmethod
    def _invalidate_classes_cache(cls):
        with cls._cache_lock:
            cls._classes_cache.clear()
        app_cache.invalidate("dashboard:summary", "students:overview")

    @staticmethod
    def build_empty_seat_map(row_count, column_count):
        """
        Khởi tạo ma trận sơ đồ chỗ ngồi chuẩn (S01..S{rows*cols}) đúng cấu trúc Firestore:
        {
          "S01": {"column": 1, "row": 1, "seat_id": "S01", "status": "empty", "student_id": None, "updated_at": Timestamp},
          ...
        }
        """
        now = datetime.now(timezone.utc)
        seat_map = {}
        for row in range(1, row_count + 1):
            for column in range(1, column_count + 1):
                seat_id = f"S{(row - 1) * column_count + column:02d}"
                seat_map[seat_id] = {
                    "column": column,
                    "row": row,
                    "seat_id": seat_id,
                    "status": "empty",
                    "student_id": None,
                    "updated_at": now,
                }
        return seat_map

    @staticmethod
    def positive_int(value, field_name):
        # Camera AI (edge node) chỉ nhận sơ đồ tối đa MAX_GRID_SIDE hàng/cột.
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_GRID_SIDE:
            return None, f"{field_name} phải là số nguyên từ 1 đến {MAX_GRID_SIDE}."
        return value, None

    @staticmethod
    def get_vietnamese_sort_key(name):
        """Tách tên tiếng Việt để sắp xếp theo tên gọi (First name)."""
        if not name:
            return ""
        parts = str(name).strip().split()
        return parts[-1].lower() if parts else ""

    @staticmethod
    def seat_stats_for_class(seat_map, row_count, column_count):
        capacity = row_count * column_count
        occupied_count = 0

        for seat_id, seat in seat_map.items():
            student_id = seat.get("student_id")
            if student_id and str(student_id).strip() not in ["", "None", "null", "undefined"]:
                occupied_count += 1

        empty_count = max(0, capacity - occupied_count)

        return {
            "seat_capacity": capacity,
            "empty_seat_count": empty_count,
            "occupied_seat_count": occupied_count,
        }

    @classmethod
    def format_class_data(cls, data, class_id=None):
        if not data:
            data = {}
        cid = class_id or data.get("id")

        c_data = dict(data)
        c_data.setdefault("row_count", DEFAULT_ROW_COUNT)
        c_data.setdefault("column_count", DEFAULT_COLUMN_COUNT)
        c_data.setdefault("room", "")
        c_data.setdefault("camera_id", "")

        row_count, row_error = cls.positive_int(c_data.get("row_count"), "row_count")
        column_count, column_error = cls.positive_int(c_data.get("column_count"), "column_count")
        if row_error or column_error:
            row_count = DEFAULT_ROW_COUNT
            column_count = DEFAULT_COLUMN_COUNT

        seat_map = c_data.get("seat_map", {})
        stats = cls.seat_stats_for_class(seat_map, row_count, column_count)

        teacher_id = c_data.get("teacher_id")
        teacher_name = ClassRepository.get_teacher_name(teacher_id)

        return {
            "id": cid,
            **json_value(c_data),
            **stats,
            "teacher_name": teacher_name,
        }

    @staticmethod
    def format_student_data(student_id, student, member):
        birthday = format_date_iso(student.get("birthday"))

        return {
            "student_id": student_id,
            "student_code": student.get("student_code", "N/A"),
            "full_name": student.get("full_name", ""),
            "gender": student.get("gender", "Chưa rõ"),
            "parent_phone": student.get("parent_phone") or student.get("parent_phonenumber", ""),
            "parent_id": student.get("parent_id"),
            "class_id": student.get("class_id", ""),
            "status": member.get("status", "active"),
            "birthday": birthday,
            "note": student.get("note", "")
        }

    @staticmethod
    def format_seat_data(seat_id, seat_info, column_count):
        student_name = ""
        student_id = seat_info.get("student_id")

        row = seat_info.get("row")
        col = seat_info.get("column")

        if not row or not col:
            try:
                num = int(seat_id.replace("S", ""))
                row = (num - 1) // column_count + 1
                col = (num - 1) % column_count + 1
            except Exception:
                row, col = 1, 1

        if student_id:
            student_data = ClassRepository.get_student_by_id(student_id)
            if student_data:
                student_name = student_data.get("full_name", "")

        return {
            "id": seat_id,
            **json_value(seat_info),
            "seat_id": seat_id,
            "row": row,
            "column": col,
            "student_name": student_name,
        }

    @classmethod
    def ensure_class_seats(cls, class_id, data):
        """Đảm bảo lớp học có đầy đủ sơ đồ ghế ngồi. Trả về dict dữ liệu cập nhật."""
        c_data = dict(data)
        row_count = c_data.get("row_count", DEFAULT_ROW_COUNT)
        column_count = c_data.get("column_count", DEFAULT_COLUMN_COUNT)

        row_count, row_error = cls.positive_int(row_count, "row_count")
        column_count, column_error = cls.positive_int(column_count, "column_count")
        if row_error or column_error:
            raise ValueError(row_error or column_error)

        seat_map = dict(c_data.get("seat_map", {}))
        changed = False

        now = datetime.now(timezone.utc)
        for row in range(1, row_count + 1):
            for column in range(1, column_count + 1):
                seat_id = f"S{(row - 1) * column_count + column:02d}"
                if seat_id not in seat_map:
                    seat_map[seat_id] = {
                        "column": column,
                        "row": row,
                        "seat_id": seat_id,
                        "status": "empty",
                        "student_id": None,
                        "updated_at": now,
                    }
                    changed = True

        if changed:
            ClassRepository.update_seat_map(class_id, seat_map)
            # Đọc lại bản đã lưu: SERVER_TIMESTAMP trong seat_map mới không trả về JSON được.
            c_data = ClassRepository.get_class_by_id(class_id)[1] or {}

        return c_data

    @classmethod
    def resize_class_seats(cls, class_id, current_data, new_row_count, new_column_count):
        """
        Khi thay đổi kích thước lớp học (sau khi admin xác nhận cảnh báo):
        khởi tạo lại toàn bộ ma trận sơ đồ chỗ ngồi mới (S01..S{rows*cols}) trống.
        """
        new_seat_map = cls.build_empty_seat_map(new_row_count, new_column_count)
        ClassRepository.update_seat_map(class_id, new_seat_map)
        return new_seat_map

    @classmethod
    def get_classes(cls, filters):
        cache_key = tuple(sorted((k, str(v)) for k, v in (filters or {}).items() if v))
        current_time = time.time()
        with cls._cache_lock:
            cached = cls._classes_cache.get(cache_key)
            if cached and current_time < cached[1]:
                return {"success": True, "data": cached[0]}, 200

        try:
            raw_classes = ClassRepository.get_classes(filters)
            classes = []
            for doc_id, data in raw_classes:
                updated_data = cls.ensure_class_seats(doc_id, data)
                classes.append(cls.format_class_data(updated_data, doc_id))

            classes.sort(key=lambda item: item.get("class_name", ""))

            with cls._cache_lock:
                cls._classes_cache[cache_key] = (classes, current_time + cls._CACHE_TTL)

            return {"success": True, "data": classes}, 200
        except Exception as exc:
            print("Get classes error:", exc)
            return {"success": False, "message": "Không thể lấy danh sách lớp học."}, 500

    @staticmethod
    def _normalize_room_key(value):
        """Chuẩn hóa tên phòng để khớp linh hoạt (vd: 'P301', '301', 'Phòng 301')."""
        s = str(value or "").strip().lower()
        for prefix in ("phòng ", "phong ", "p"):
            if s.startswith(prefix) and len(s) > len(prefix):
                s = s[len(prefix):].strip()
                break
        return s

    @classmethod
    def _resolve_room_and_camera(cls, room, camera_id):
        """
        Tự động liên kết giữa room và camera_id dựa trên collection `cameras` (`room_name`).
        - Nếu có camera_id: lấy room_name từ camera (nếu room đang trống).
        - Nếu có room mà chưa có camera_id: tìm camera có room_name khớp để tự gắn camera_id.
        """
        room_str = str(room or "").strip()
        cam_id_str = str(camera_id or "").strip()

        if not room_str and not cam_id_str:
            return "", ""

        try:
            cameras = ClassRepository.get_all_cameras()
        except Exception:
            return room_str, cam_id_str

        if cam_id_str:
            for cam in cameras:
                if cam.get("id") == cam_id_str:
                    cam_room = str(
                        cam.get("room_name")
                        or cam.get("classroom_name")
                        or cam.get("class_name")
                        or ""
                    ).strip()
                    if not room_str and cam_room:
                        room_str = cam_room
                    break

        if room_str and not cam_id_str:
            room_lower = room_str.lower()
            room_norm = cls._normalize_room_key(room_str)
            matched_cam = None
            for cam in cameras:
                cam_room = str(
                    cam.get("room_name")
                    or cam.get("classroom_name")
                    or cam.get("class_name")
                    or ""
                ).strip()
                if not cam_room:
                    continue
                if cam_room.lower() == room_lower:
                    matched_cam = cam
                    break
                if matched_cam is None and cls._normalize_room_key(cam_room) == room_norm:
                    matched_cam = cam
            if matched_cam:
                cam_id_str = matched_cam.get("id", "")

        return room_str, cam_id_str

    @classmethod
    def create_class(cls, data):
        values = {}
        for field in ("class_name", "teacher_id", "school_year"):
            val = data.get(field)
            if not isinstance(val, str) or not val.strip():
                return {"success": False, "message": f"{field} là bắt buộc."}, 400
            values[field] = val.strip()

        values["subject"] = str(data.get("subject", "")).strip()
        resolved_room, resolved_camera_id = cls._resolve_room_and_camera(
            data.get("room", ""),
            data.get("camera_id", ""),
        )
        values["room"] = resolved_room
        values["camera_id"] = resolved_camera_id

        row_count, message = cls.positive_int(data.get("row_count", DEFAULT_ROW_COUNT), "row_count")
        if message:
            return {"success": False, "message": message}, 400

        column_count, message = cls.positive_int(data.get("column_count", DEFAULT_COLUMN_COUNT), "column_count")
        if message:
            return {"success": False, "message": message}, 400

        if not ClassRepository.teacher_exists(values["teacher_id"]):
            return {"success": False, "message": "Không tìm thấy giáo viên."}, 404

        if ClassRepository.find_by_name(values["class_name"]):
            return {"success": False, "message": "Tên lớp học này đã tồn tại."}, 409

        try:
            seat_map = cls.build_empty_seat_map(row_count, column_count)
            class_payload = {
                **values,
                "row_count": row_count,
                "column_count": column_count,
                "status": "active",
                "seat_map": seat_map,
            }

            class_id, created_data = ClassRepository.create_class(class_payload)
            cls._invalidate_classes_cache()

            return {"success": True, "data": cls.format_class_data(created_data, class_id)}, 201
        except Exception as exc:
            print("Create class error:", exc)
            return {"success": False, "message": "Không thể tạo lớp học mới."}, 500

    @classmethod
    def get_class_detail(cls, class_id):
        ref, class_data = ClassRepository.get_class_by_id(class_id)
        if not class_data:
            return {"success": False, "message": "Không tìm thấy lớp học."}, 404

        try:
            updated_data = cls.ensure_class_seats(class_id, class_data)
            return {"success": True, "data": cls.format_class_data(updated_data, class_id)}, 200
        except ValueError as exc:
            return {"success": False, "message": str(exc)}, 409

    @classmethod
    def delete_class(cls, class_id):
        ref, class_data = ClassRepository.get_class_by_id(class_id)
        if not class_data:
            return {"success": False, "message": "Không tìm thấy lớp học."}, 404

        ClassRepository.soft_delete_class(class_id)
        cls._invalidate_classes_cache()
        return {"success": True, "message": "Vô hiệu hóa lớp học thành công."}, 200

    @classmethod
    def update_class(cls, class_id, data):
        ref, current_data = ClassRepository.get_class_by_id(class_id)
        if not current_data:
            return {"success": False, "message": "Không tìm thấy lớp học."}, 404

        update_data = {}
        for field in {"class_name", "teacher_id", "school_year", "status"}:
            if field not in data:
                continue
            value = data[field]
            if field == "status":
                if value not in ALLOWED_CLASS_STATUS:
                    return {"success": False, "message": "status không hợp lệ."}, 400
            elif not isinstance(value, str) or not value.strip():
                return {"success": False, "message": f"{field} phải là chuỗi không rỗng."}, 400
            update_data[field] = value.strip() if isinstance(value, str) else value

        if "room" in data or "camera_id" in data:
            raw_room = data.get("room") if "room" in data else current_data.get("room", "")
            raw_cam = data.get("camera_id") if "camera_id" in data else current_data.get("camera_id", "")
            resolved_room, resolved_camera_id = cls._resolve_room_and_camera(raw_room, raw_cam)
            update_data["room"] = resolved_room
            update_data["camera_id"] = resolved_camera_id

        old_row_count = current_data.get("row_count", DEFAULT_ROW_COUNT)
        old_column_count = current_data.get("column_count", DEFAULT_COLUMN_COUNT)
        new_row_count = old_row_count
        new_column_count = old_column_count

        if "row_count" in data:
            new_row_count, message = cls.positive_int(data["row_count"], "row_count")
            if message:
                return {"success": False, "message": message}, 400
            update_data["row_count"] = new_row_count

        if "column_count" in data:
            new_column_count, message = cls.positive_int(data["column_count"], "column_count")
            if message:
                return {"success": False, "message": message}, 400
            update_data["column_count"] = new_column_count

        if "teacher_id" in update_data:
            if not ClassRepository.teacher_exists(update_data["teacher_id"]):
                return {"success": False, "message": "Không tìm thấy giáo viên."}, 404

        if not update_data:
            return {"success": False, "message": "Không có dữ liệu cần cập nhật."}, 400

        try:
            dimensions_changed = (
                new_row_count != old_row_count or new_column_count != old_column_count
            )
            if dimensions_changed:
                cls.resize_class_seats(
                    class_id,
                    current_data,
                    new_row_count,
                    new_column_count,
                )

            updated_doc = ClassRepository.update_class(class_id, update_data)
            cls._invalidate_classes_cache()
            return {"success": True, "data": cls.format_class_data(updated_doc, class_id)}, 200
        except ValueError as exc:
            return {"success": False, "message": str(exc)}, 409
        except Exception as exc:
            print("Update class error:", exc)
            return {"success": False, "message": "Không thể cập nhật lớp học."}, 500

    @classmethod
    def get_class_students(cls, class_id):
        ref, class_data = ClassRepository.get_class_by_id(class_id)
        if not class_data:
            return {"success": False, "message": "Không tìm thấy lớp học."}, 404

        result = []
        student_ids_added = set()

        # Học sinh của lớp: students.class_id (trừ học sinh đã thôi học), rồi class_members cũ, rồi học sinh đang ngồi
        # trong seat_map
        for student_id, student in ClassRepository.get_class_students(class_id):
            if student.get("is_active") is False or student.get("status") == "Đã thôi học":
                continue
            result.append(cls.format_student_data(student_id, student, {"status": "active"}))
            student_ids_added.add(student_id)

        members = ClassRepository.get_class_members(class_id)
        for member in members:
            if member.get("status") != "active":
                continue
            student_id = member.get("student_id")
            if student_id in student_ids_added:
                continue
            if student_id and str(student_id).strip() not in ["", "None", "null", "undefined"]:
                student = ClassRepository.get_student_by_id(student_id)
                if student and not student.get("class_id"):  # dữ liệu cũ: học sinh chưa có class_id
                    result.append(cls.format_student_data(student_id, student, member))
                    student_ids_added.add(student_id)

        # 3. Đảm bảo mọi học sinh đã có trong seat_map cũng nằm trong danh sách
        seat_map = class_data.get("seat_map", {})
        for s_id, s_info in seat_map.items():
            student_id = s_info.get("student_id")
            if student_id and str(student_id).strip() not in ["", "None", "null", "undefined"]:
                if student_id not in student_ids_added:
                    student = ClassRepository.get_student_by_id(student_id)
                    if student and not student.get("class_id"):  # ghế cũ của học sinh lớp khác: bỏ qua
                        mock_member = {"status": "active"}
                        result.append(cls.format_student_data(student_id, student, mock_member))
                        student_ids_added.add(student_id)

        result.sort(key=lambda item: cls.get_vietnamese_sort_key(item.get("full_name", "")))
        return {"success": True, "data": result}, 200

    @classmethod
    def get_class_seats(cls, class_id):
        ref, class_data = ClassRepository.get_class_by_id(class_id)
        if not class_data:
            return {"success": False, "message": "Không tìm thấy lớp học."}, 404

        try:
            updated_data = cls.ensure_class_seats(class_id, class_data)
            seat_map = updated_data.get("seat_map", {})
            column_count = updated_data.get("column_count", DEFAULT_COLUMN_COUNT)

            seats = [cls.format_seat_data(s_id, s_info, column_count) for s_id, s_info in seat_map.items()]
            seats.sort(key=lambda item: (item.get("row", 0), item.get("column", 0)))

            return {"success": True, "data": seats}, 200
        except ValueError as exc:
            return {"success": False, "message": str(exc)}, 409
        except Exception as exc:
            print("Get class seats error:", exc)
            return {"success": False, "message": "Không thể lấy sơ đồ chỗ ngồi."}, 500

    @classmethod
    def update_seat(cls, class_id, seat_id, student_id):
        ref, class_data = ClassRepository.get_class_by_id(class_id)
        if not class_data:
            return {"success": False, "message": "Không tìm thấy lớp học."}, 404

        seat_map = class_data.get("seat_map", {})
        if seat_id not in seat_map:
            return {"success": False, "message": "Không tìm thấy vị trí ghế ngồi."}, 404

        now = datetime.now(timezone.utc)
        if student_id:
            # Lớp của học sinh là students.class_id; seat_map chỉ là chỗ ngồi trong lớp đó
            student_doc = db.collection("students").document(student_id).get()
            if not student_doc.exists:
                return {"success": False, "message": "Không tìm thấy học sinh."}, 404
            member_of = (student_doc.to_dict() or {}).get("class_id")
            if member_of and member_of != class_id:
                return {
                    "success": False,
                    "message": "Học sinh thuộc lớp khác: đổi lớp ở trang Học sinh trước khi xếp chỗ.",
                }, 409
            if not member_of:  # học sinh chưa có lớp: xếp chỗ là cho vào lớp này
                db.collection("students").document(student_id).update({"class_id": class_id})
                ClassRepository.invalidate_student_cache(student_id)
            for sid, s_info in seat_map.items():
                if s_info.get("student_id") == student_id and sid != seat_id:
                    s_info["student_id"] = None
                    s_info["status"] = "empty"
                    s_info["updated_at"] = now
            status = "occupied"
        else:
            status = "empty"

        seat_map[seat_id]["student_id"] = student_id
        seat_map[seat_id]["status"] = status
        seat_map[seat_id]["updated_at"] = now

        try:
            ClassRepository.update_seat_map(class_id, seat_map)
            cls._invalidate_classes_cache()
            return {"success": True, "message": "Cập nhật chỗ ngồi thành công."}, 200
        except Exception as exc:
            print("Update seat error:", exc)
            return {"success": False, "message": "Không thể cập nhật chỗ ngồi."}, 500

    @classmethod
    def get_class_sessions(cls, class_id, target_date=None):
        """Các tiết trong ngày target_date ("YYYY-MM-DD", mặc định hôm nay giờ Việt Nam) của lớp, trừ tiết đã hủy."""
        from services.session_service import SessionService  # session_service import gián tiếp file này

        _, class_data = ClassRepository.get_class_by_id(class_id)
        if not class_data:
            return {"success": False, "message": "Không tìm thấy lớp học."}, 404

        date_str = str(target_date or "").strip()[:10] or datetime.now(SCHOOL_TZ).strftime("%Y-%m-%d")
        day_sessions = [
            s for s in SessionService.fetch_all_schedules(class_id)
            if str(s.get("session_date") or "")[:10] == date_str
            and str(s.get("status") or "").lower() not in ("cancelled", "cancel", "da_huy")
        ]

        shift_order = {"morning": 0, "afternoon": 1, "evening": 2}
        day_sessions.sort(
            key=lambda s: (
                shift_order.get(str(s.get("session_type") or "morning").lower(), 0),
                int(s.get("period") or 0),
                str(s.get("start_time") or ""),
            )
        )
        return {"success": True, "date": date_str, "data": day_sessions}, 200
