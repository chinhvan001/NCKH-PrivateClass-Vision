"""
Session Repository – Data Access Layer
Chịu trách nhiệm đọc/ghi collection `sessions` và subcollection `monitored_students`.
Quy ước tên:
  - Collection: `sessions`
  - Map chỗ ngồi: `monitored_students` (map/dict lưu trong document session)
  - Trường thời gian: `created_at`, `updated_at`
  - Trường loại tiết: `session_type` (cũ `seson_type` được đọc tương thích ngược)
"""

from datetime import datetime, timezone, timedelta
from firebase_admin import firestore
from routes.test_helpers import db, server_timestamp
from utils.timestamp_utils import format_date_iso, format_time_hm, to_firestore_timestamp

VN_TZ = timezone(timedelta(hours=7))

# Khung giờ chuẩn theo tiết học (giờ bắt đầu - kết thúc tính bằng phút từ 00:00)
PERIOD_TIME_RANGES = {
    "morning": {
        1: (7 * 60, 7 * 60 + 45),       # 07:00 - 07:45
        2: (7 * 60 + 50, 8 * 60 + 35),  # 07:50 - 08:35
        3: (8 * 60 + 45, 9 * 60 + 30),  # 08:45 - 09:30
        4: (9 * 60 + 40, 10 * 60 + 25), # 09:40 - 10:25
        5: (10 * 60 + 30, 11 * 60 + 15),# 10:30 - 11:15
    },
    "afternoon": {
        1: (13 * 60, 13 * 60 + 45),       # 13:00 - 13:45
        2: (13 * 60 + 50, 14 * 60 + 35),  # 13:50 - 14:35
        3: (14 * 60 + 45, 15 * 60 + 30),  # 14:45 - 15:30
        4: (15 * 60 + 35, 16 * 60 + 20),  # 15:35 - 16:20
        5: (16 * 60 + 25, 17 * 60 + 10),  # 16:25 - 17:10
    },
    "evening": {
        1: (18 * 60, 18 * 60 + 45),       # 18:00 - 18:45
        2: (18 * 60 + 50, 19 * 60 + 35),  # 18:50 - 19:35
        3: (19 * 60 + 40, 20 * 60 + 25),  # 19:40 - 20:25
    }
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
    def get_all_sessions():
        """Trả về danh sách tóm tắt tất cả sessions (kèm teacher_name & class_name)."""
        try:
            teachers_map, classes_map = SessionRepository._build_lookup_maps()
            sessions = []
            for doc in db.collection("sessions").stream():
                data = doc.to_dict() or {}
                summary = SessionRepository._format_session_summary(
                    doc.id,
                    data,
                    teachers_map=teachers_map,
                    classes_map=classes_map,
                )
                sessions.append(summary)
            return sessions
        except Exception as e:
            print(f"Error fetching sessions: {e}")
            return []

    @staticmethod
    def get_session_by_id(session_id):
        """Trả về (doc_ref, doc) của một session cụ thể."""
        try:
            doc_ref = db.collection("sessions").document(session_id)
            doc = doc_ref.get()
            return doc_ref, doc
        except Exception as e:
            print(f"Error getting session {session_id}: {e}")
            return None, None

    @staticmethod
    def get_session_detail(session_id):
        """
        Trả về chi tiết đầy đủ của session, bao gồm monitored_students map.
        Hỗ trợ tương thích ngược: đọc cả `monitored_students` lẫn tên cũ.
        """
        try:
            doc = db.collection("sessions").document(session_id).get()
            if not doc.exists:
                return None
            data = doc.to_dict() or {}
            return SessionRepository._format_session_detail(session_id, data)
        except Exception as e:
            print(f"Error fetching session detail {session_id}: {e}")
            return None

    @staticmethod
    def get_sessions_by_class(class_id):
        """Lấy danh sách sessions thuộc một lớp cụ thể (kèm teacher_name & class_name)."""
        try:
            teachers_map, classes_map = SessionRepository._build_lookup_maps()
            sessions = []
            for doc in db.collection("sessions").where("class_id", "==", class_id).stream():
                data = doc.to_dict() or {}
                sessions.append(
                    SessionRepository._format_session_summary(
                        doc.id,
                        data,
                        teachers_map=teachers_map,
                        classes_map=classes_map,
                    )
                )
            return sessions
        except Exception as e:
            print(f"Error fetching sessions for class {class_id}: {e}")
            return []

    @staticmethod
    def get_all_classes():
        try:
            return [
                {"id": doc.id, **(doc.to_dict() or {})}
                for doc in db.collection("classes").stream()
            ]
        except Exception as e:
            print(f"Error fetching classes: {e}")
            return []

    @staticmethod
    def get_all_teachers():
        """Chỉ query collection `teachers` theo schema chuẩn."""
        teachers = []
        try:
            for doc in db.collection("teachers").stream():
                data = doc.to_dict() or {}
                teachers.append({
                    "id": doc.id,
                    "name": data.get("name") or data.get("full_name") or data.get("email") or doc.id,
                    "subject": data.get("subject") or "",
                    "email": data.get("email") or "",
                })
        except Exception as e:
            print(f"Error fetching teachers: {e}")
        return teachers

    @staticmethod
    def get_all_rooms():
        """Tổng hợp danh sách phòng từ sessions và classes."""
        rooms_set = set()
        try:
            for doc in db.collection("sessions").stream():
                room = (doc.to_dict() or {}).get("room")
                if room:
                    rooms_set.add(room)
            for doc in db.collection("classes").stream():
                data = doc.to_dict() or {}
                room = data.get("room") or data.get("name")
                if room:
                    rooms_set.add(room)
        except Exception:
            pass
        if not rooms_set:
            rooms_set = {"301", "302", "303", "401", "402", "Lab 1", "Lab 2"}
        return [{"id": r, "name": r} for r in sorted(rooms_set)]

    # ------------------------------------------------------------------ #
    #  SCHEDULE CONFLICT CHECK & SEATMAP INITIALIZATION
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
    def check_schedule_conflict(
        class_id,
        session_date,
        period=None,
        session_type="morning",
        start_time="",
        end_time="",
        teacher_id=None,
        room=None,
        exclude_session_id=None
    ):
        """
        Kiểm tra trong collection `sessions` xem có xảy ra trùng lịch hay không:
          1. Trùng lớp học (class_id)
          2. Trùng giáo viên (teacher_id)
          3. Trùng phòng học (room)
        So sánh theo session_date và period / session_type, hoặc giao nhau giữa start_time và end_time,
        bỏ qua các session đã hủy nếu có trạng thái `cancelled`.
        Nếu ĐÃ CÓ: trả về (conflict_dict, error_message).
        Nếu CHƯA CÓ: trả về (None, None).
        """
        try:
            cand_date = _normalize_date_str(session_date)
            cand_period = _normalize_period(period)
            cand_shift = _normalize_shift(session_type)
            cand_start_m = _parse_time_minutes(start_time)
            cand_end_m = _parse_time_minutes(end_time)

            if (cand_start_m is None or cand_end_m is None) and cand_period is not None:
                shift_table = PERIOD_TIME_RANGES.get(cand_shift, {})
                if cand_period in shift_table:
                    cand_start_m, cand_end_m = shift_table[cand_period]

            # 1. KIỂM TRA TRÙNG LỚP HỌC (class_id)
            if class_id:
                for doc in db.collection("sessions").where("class_id", "==", class_id).stream():
                    if exclude_session_id and doc.id == exclude_session_id:
                        continue

                    sdata = doc.to_dict() or {}
                    if _is_session_time_conflict(cand_date, cand_period, cand_shift, cand_start_m, cand_end_m, sdata):
                        class_name = SessionRepository.get_class_name(class_id)
                        subject = sdata.get("subject") or "chưa rõ"
                        teacher_name = SessionRepository.get_teacher_name(sdata.get("teacher_id"))
                        error_msg = f"Lớp {class_name} đã có môn học {subject} do giáo viên {teacher_name} dạy"
                        return sdata, error_msg

            # 2. KIỂM TRA TRÙNG GIÁO VIÊN (teacher_id)
            if teacher_id:
                for doc in db.collection("sessions").where("teacher_id", "==", teacher_id).stream():
                    if exclude_session_id and doc.id == exclude_session_id:
                        continue

                    sdata = doc.to_dict() or {}
                    if sdata.get("class_id") == class_id:
                        continue  # Đã bắt ở kiểm tra trùng lớp phía trên

                    if _is_session_time_conflict(cand_date, cand_period, cand_shift, cand_start_m, cand_end_m, sdata):
                        teacher_name = SessionRepository.get_teacher_name(teacher_id)
                        target_class = SessionRepository.get_class_name(sdata.get("class_id"))
                        subject = sdata.get("subject") or "chưa rõ"
                        error_msg = f"Giáo viên {teacher_name} đã có lịch dạy môn {subject} tại lớp {target_class} vào khung giờ này"
                        return sdata, error_msg

            # 3. KIỂM TRA TRÙNG PHÒNG HỌC (room)
            clean_room = str(room or "").strip()
            if clean_room:
                for doc in db.collection("sessions").where("room", "==", clean_room).stream():
                    if exclude_session_id and doc.id == exclude_session_id:
                        continue

                    sdata = doc.to_dict() or {}
                    if sdata.get("class_id") == class_id:
                        continue  # Đã bắt ở kiểm tra trùng lớp phía trên

                    if _is_session_time_conflict(cand_date, cand_period, cand_shift, cand_start_m, cand_end_m, sdata):
                        target_class = SessionRepository.get_class_name(sdata.get("class_id"))
                        subject = sdata.get("subject") or "chưa rõ"
                        teacher_name = SessionRepository.get_teacher_name(sdata.get("teacher_id"))
                        error_msg = f"Phòng học {clean_room} đã được xếp cho lớp {target_class} học môn {subject} do giáo viên {teacher_name} dạy vào khung giờ này"
                        return sdata, error_msg

            return None, None
        except Exception as e:
            print(f"Error checking schedule conflict: {e}")
            return None, None

    @staticmethod
    def build_monitored_students_from_class(class_id):
        """
        Tra cứu thông tin lớp (`class_id`), danh sách học sinh thuộc lớp
        (`class_members` / `students`) và cấu hình sơ đồ ghế (`seat_map` / `seatmap`).
        Khởi tạo đầy đủ map `monitored_students` với các key ghế S01, S02, ...
        và các trường con:
          - student_id: ID học sinh hoặc "null" nếu ghế trống
          - row: số hàng (int)
          - column: số cột (int)
          - attention_score: 0.0 (float)
          - is_attention: False (bool)
          - is_present: False (bool)
          - note: "" (str)
        Trả về: (monitored_students, class_info)
        """
        monitored_students = {}
        class_info = {}
        try:
            c_doc = db.collection("classes").document(class_id).get()
            if c_doc.exists:
                class_info = c_doc.to_dict() or {}
        except Exception as e:
            print(f"Error fetching class {class_id}: {e}")

        seat_map = class_info.get("seat_map")
        if not isinstance(seat_map, dict):
            seat_map = class_info.get("seatmap")
        if not isinstance(seat_map, dict):
            seat_map = {}

        row_count = int(class_info.get("row_count") or 5)
        column_count = int(class_info.get("column_count") or 8)
        total_seats = row_count * column_count

        def _sort_seat_key(k):
            try:
                return int(k[1:]) if k.startswith("S") else 9999
            except Exception:
                return 9999

        target_keys = set(seat_map.keys())
        for idx in range(1, total_seats + 1):
            target_keys.add(f"S{idx:02d}")

        sorted_seat_keys = sorted(target_keys, key=_sort_seat_key)

        for seat_id in sorted_seat_keys:
            seat_info = seat_map.get(seat_id, {}) if isinstance(seat_map.get(seat_id), dict) else {}
            idx_val = _sort_seat_key(seat_id)
            default_row = ((idx_val - 1) // column_count + 1) if idx_val < 9999 else 1
            default_col = ((idx_val - 1) % column_count + 1) if idx_val < 9999 else 1

            row = int(seat_info.get("row") or default_row)
            col = int(seat_info.get("column") or default_col)
            raw_student_id = seat_info.get("student_id")
            if not raw_student_id or str(raw_student_id).strip() in ("", "None", "null"):
                student_id = "null"
            else:
                student_id = str(raw_student_id).strip()

            monitored_students[seat_id] = {
                "student_id": student_id,
                "row": row,
                "column": col,
                "attention_score": 0.0,
                "is_attention": False,
                "is_present": False,
                "note": ""
            }

        # Nếu toàn bộ ghế trống, kiểm tra thêm trong class_members
        all_empty = all(s.get("student_id") == "null" for s in monitored_students.values())
        if all_empty:
            try:
                cm_docs = db.collection("class_members").where("class_id", "==", class_id).stream()
                assign_idx = 1
                for cm in cm_docs:
                    cdata = cm.to_dict() or {}
                    if cdata.get("status") in ("inactive", "cancelled"):
                        continue
                    sid = cdata.get("student_id")
                    if sid and assign_idx <= total_seats:
                        s_key = f"S{assign_idx:02d}"
                        if s_key in monitored_students:
                            monitored_students[s_key]["student_id"] = str(sid).strip()
                        assign_idx += 1
            except Exception:
                pass

        return monitored_students, class_info

    # ------------------------------------------------------------------ #
    #  FINALIZE SESSION ON END
    # ------------------------------------------------------------------ #

    @staticmethod
    def finalize_session_on_end(session_id):
        """
        Tính toán và tổng hợp điểm khi buổi học kết thúc:
        - is_present và note của từng học sinh trong monitored_students do giáo viên quản lý:
          GIỮ NGUYÊN HOÀN TOÀN, không tự ghi đè.
        - Lấy điểm tập trung / chú ý từ session_evaluations (hoặc attention_score hiện có).
        - Cập nhật attention_score và is_attention (>= 50.0) cho các học sinh có ghế.
        - Tính class_attention_score trung bình của lớp.
        - Cập nhật lại session trong Firestore để mobile app đọc trực tiếp.
        """
        try:
            s_ref = db.collection("sessions").document(session_id)
            s_doc = s_ref.get()
            if not s_doc.exists:
                return False, "Không tìm thấy session"
            s_data = s_doc.to_dict() or {}
            mon = SessionRepository._get_monitored_map(s_data)

            # Thu thập đánh giá từ session_evaluations
            eval_map = {}
            try:
                for edoc in db.collection("session_evaluations").where("session_id", "==", session_id).stream():
                    edata = edoc.to_dict() or {}
                    seat = edata.get("seat_id")
                    if seat:
                        eval_map[seat] = edata
            except Exception:
                pass

            # Thử lấy trực tiếp {session_id}_{seat_id} nếu chưa có
            for seat_id in mon.keys():
                if seat_id not in eval_map:
                    try:
                        edoc = db.collection("session_evaluations").document(f"{session_id}_{seat_id}").get()
                        if edoc.exists:
                            eval_map[seat_id] = edoc.to_dict() or {}
                    except Exception:
                        pass

            # Cập nhật monitored_students
            for seat_id, seat_info in mon.items():
                if not isinstance(seat_info, dict):
                    seat_info = {}
                    mon[seat_id] = seat_info

                student_id = seat_info.get("student_id")
                is_empty = not student_id or str(student_id).strip() in ("", "None", "null")

                if is_empty:
                    seat_info["attention_score"] = 0.0
                    seat_info["is_attention"] = False
                    continue

                # Lấy điểm chú ý
                score_val = None
                if seat_id in eval_map:
                    ed = eval_map[seat_id]
                    score_val = ed.get("avg_concentration")
                    if score_val is None:
                        score_val = ed.get("concentration")

                if score_val is None:
                    score_val = seat_info.get("attention_score", 0.0)

                try:
                    num_score = float(score_val) if score_val is not None else 0.0
                except (ValueError, TypeError):
                    num_score = 0.0

                num_score = max(0.0, min(100.0, num_score))
                seat_info["attention_score"] = round(num_score, 1)
                # Ngưỡng quy ước chú ý: điểm >= 50.0
                seat_info["is_attention"] = bool(num_score >= 50.0)
                # is_present và note tuyệt đối giữ nguyên!

            # Tính class_attention_score trung bình
            present_scores = [
                seat["attention_score"]
                for seat in mon.values()
                if isinstance(seat, dict)
                and seat.get("is_present") is True
                and str(seat.get("student_id", "")).strip() not in ("", "None", "null")
            ]

            if present_scores:
                avg_score = sum(present_scores) / len(present_scores)
            else:
                # Nếu chưa điểm danh is_present, tính trên toàn bộ học sinh có ghế
                occupied_scores = [
                    seat["attention_score"]
                    for seat in mon.values()
                    if isinstance(seat, dict)
                    and str(seat.get("student_id", "")).strip() not in ("", "None", "null")
                ]
                avg_score = sum(occupied_scores) / len(occupied_scores) if occupied_scores else 0.0

            class_attention_score = round(avg_score, 1)

            update_data = {
                "class_attention_score": class_attention_score,
                "monitored_students": mon,
                "updated_at": server_timestamp()
            }
            s_ref.update(update_data)
            return True, update_data
        except Exception as e:
            print(f"Error finalizing session {session_id}: {e}")
            return False, str(e)

    # ------------------------------------------------------------------ #
    #  CREATE
    # ------------------------------------------------------------------ #

    @staticmethod
    def create_batch_sessions(sessions_payloads):
        """
        Tạo nhiều sessions theo batch. Mỗi payload phải chứa đầy đủ fields.
        Tự động gán `created_at`, `updated_at`, `status = "scheduled"`.
        """
        try:
            batch = db.batch()
            created_ids = []
            ts = server_timestamp()
            for payload in sessions_payloads:
                doc_ref = db.collection("sessions").document()
                payload.setdefault("status", "scheduled")
                payload.setdefault("note", "")
                payload.setdefault("camera_id", "")
                payload.setdefault("class_attention_score", 0.0)
                payload.setdefault("monitored_students", {})
                payload.pop("day_of_week", None)
                if "session_type" not in payload and "seson_type" in payload:
                    payload["session_type"] = payload.pop("seson_type")
                payload.setdefault("session_type", "morning")

                # Chuẩn hóa session_date, start_time, end_time sang Firestore Timestamp
                raw_sdate = payload.get("session_date")
                sdate_ts = to_firestore_timestamp(raw_sdate)
                if sdate_ts is not None:
                    payload["session_date"] = sdate_ts
                start_ts = to_firestore_timestamp(payload.get("start_time"), base_date=sdate_ts or raw_sdate)
                end_ts = to_firestore_timestamp(payload.get("end_time"), base_date=sdate_ts or raw_sdate)
                payload["start_time"] = start_ts
                payload["end_time"] = end_ts

                payload["created_at"] = ts
                payload["updated_at"] = ts
                batch.set(doc_ref, payload)
                created_ids.append(doc_ref.id)
            batch.commit()
            return created_ids
        except Exception as e:
            print(f"Error creating batch sessions: {e}")
            return []

    # ------------------------------------------------------------------ #
    #  UPDATE
    # ------------------------------------------------------------------ #

    @staticmethod
    def update_session_status(session_id, new_status):
        """Cập nhật trạng thái (status) của session."""
        try:
            db.collection("sessions").document(session_id).update({
                "status": new_status,
                "updated_at": server_timestamp()
            })
            return True
        except Exception as e:
            print(f"Error updating session status {session_id}: {e}")
            return False

    @staticmethod
    def update_session(session_id, update_data):
        """
        Partial-update một session. Tự động set updated_at.
        Không cho phép sửa trực tiếp monitored_students qua hàm này.
        """
        try:
            update_data.pop("monitored_students", None)
            update_data.pop("created_at", None)
            if "seson_type" in update_data:
                update_data["session_type"] = update_data.pop("seson_type")
            base_sdate = update_data.get("session_date")
            if "session_date" in update_data:
                sdate_ts = to_firestore_timestamp(update_data["session_date"])
                if sdate_ts is not None:
                    update_data["session_date"] = sdate_ts
                    base_sdate = sdate_ts
            if "start_time" in update_data or "end_time" in update_data:
                if not base_sdate:
                    cur = db.collection("sessions").document(session_id).get().to_dict() or {}
                    base_sdate = cur.get("session_date")
                if "start_time" in update_data:
                    st_ts = to_firestore_timestamp(update_data["start_time"], base_date=base_sdate)
                    if st_ts is not None:
                        update_data["start_time"] = st_ts
                if "end_time" in update_data:
                    et_ts = to_firestore_timestamp(update_data["end_time"], base_date=base_sdate)
                    if et_ts is not None:
                        update_data["end_time"] = et_ts
            update_data["updated_at"] = server_timestamp()
            db.collection("sessions").document(session_id).update(update_data)
            return True
        except Exception as e:
            print(f"Error updating session {session_id}: {e}")
            return False

    @staticmethod
    def update_seat_note(session_id, seat_id, note_content):
        """
        Cập nhật ghi chú (`note`) cho một chỗ ngồi cụ thể trong monitored_students.
        Ghi note theo seat — không ghi note vào học sinh.
        """
        try:
            s_ref = db.collection("sessions").document(session_id)
            s_doc = s_ref.get()
            if not s_doc.exists:
                return False, "Session không tồn tại"
            data = s_doc.to_dict() or {}
            mon = SessionRepository._get_monitored_map(data)
            if seat_id not in mon:
                return False, f"Chỗ ngồi {seat_id} không tồn tại trong session này"
            if isinstance(mon[seat_id], dict):
                mon[seat_id]["note"] = str(note_content).strip()
            else:
                mon[seat_id] = {"note": str(note_content).strip()}
            s_ref.update({
                "monitored_students": mon,
                "updated_at": server_timestamp()
            })
            return True, None
        except Exception as e:
            print(f"Error updating seat note {session_id}/{seat_id}: {e}")
            return False, str(e)

    @staticmethod
    def upsert_monitored_student(session_id, seat_id, seat_data):
        """
        Ghi hoặc cập nhật thông tin một ghế trong monitored_students.
        seat_data: dict chứa student_id, row, column, is_present, is_attention, attention_score, note
        """
        try:
            s_ref = db.collection("sessions").document(session_id)
            s_doc = s_ref.get()
            if not s_doc.exists:
                return False
            mon = SessionRepository._get_monitored_map(s_doc.to_dict() or {})
            existing = mon.get(seat_id, {})
            if isinstance(existing, dict):
                existing.update(seat_data)
            else:
                existing = seat_data
            mon[seat_id] = existing
            s_ref.update({
                "monitored_students": mon,
                "updated_at": server_timestamp()
            })
            return True
        except Exception as e:
            print(f"Error upserting monitored_student {session_id}/{seat_id}: {e}")
            return False

    # ------------------------------------------------------------------ #
    #  DELETE
    # ------------------------------------------------------------------ #

    @staticmethod
    def delete_session(session_id):
        """
        Xóa session và dữ liệu con:
          - alerts (subcollection)
          - monitored_students đã chốt (subcollection nếu có)
          - session_results liên quan
        """
        try:
            s_ref = db.collection("sessions").document(session_id)
            s_doc = s_ref.get()
            if not s_doc.exists:
                return "not_found"
            s_data = s_doc.to_dict() or {}
            if s_data.get("status") in ("running", "in_progress", "paused"):
                return "live"

            # Xóa subcollections: alerts, monitored_students
            for sub_name in ("alerts", "monitored_students"):
                sub_col = s_ref.collection(sub_name)
                for sub_doc in sub_col.stream():
                    ref = getattr(sub_doc, "reference", None) or sub_col.document(sub_doc.id)
                    ref.delete()

            # Xóa session_results liên quan
            try:
                for r_doc in db.collection("session_results").where("session_id", "==", session_id).stream():
                    r_ref = getattr(r_doc, "reference", None) or db.collection("session_results").document(r_doc.id)
                    r_ref.delete()
            except Exception:
                pass

            # Xóa session_evaluations liên quan
            try:
                for edoc in db.collection("session_evaluations").where("session_id", "==", session_id).stream():
                    eref = getattr(edoc, "reference", None) or db.collection("session_evaluations").document(edoc.id)
                    eref.delete()
            except Exception:
                pass

            # Dọn dẹp student reports và session_evaluations theo tiền tố doc id (hỗ trợ cả fake_firestore)
            try:
                if hasattr(db, "docs"):
                    for d_path in list(db.docs.keys()):
                        if d_path.startswith(f"session_evaluations/{session_id}_"):
                            db.collection("session_evaluations").document(d_path.split("/")[-1]).delete()
                        elif d_path.endswith(f"/reports/{session_id}") or f"/reports/{session_id}_" in d_path:
                            parts = d_path.split("/")
                            if len(parts) >= 4:
                                db.collection(parts[0]).document(parts[1]).collection(parts[2]).document(parts[3]).delete()
            except Exception:
                pass

            s_ref.delete()
            return None
        except Exception as e:
            print(f"Error deleting session {session_id}: {e}")
            return str(e)

    # ------------------------------------------------------------------ #
    #  EXISTENCE CHECKS
    # ------------------------------------------------------------------ #

    @staticmethod
    def get_class_exists(class_id):
        try:
            return db.collection("classes").document(class_id).get().exists
        except Exception:
            return False

    @staticmethod
    def get_teacher_exists(teacher_id):
        try:
            return db.collection("teachers").document(teacher_id).get().exists
        except Exception:
            return False

    # ------------------------------------------------------------------ #
    #  PRIVATE HELPERS
    # ------------------------------------------------------------------ #

    @staticmethod
    def _get_monitored_map(session_data):
        mon = session_data.get("monitored_students")
        if not isinstance(mon, dict):
            mon = session_data.get("mnoitored_student")
        if not isinstance(mon, dict):
            mon = {}
        return dict(mon)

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

    @staticmethod
    def _format_session_summary(session_id, data, teachers_map=None, classes_map=None):
        session_type = (
            data.get("session_type")
            or data.get("seson_type")
            or ""
        )
        t_id = str(data.get("teacher_id") or "").strip()
        c_id = str(data.get("class_id") or "").strip()

        if teachers_map is not None:
            teacher_name = teachers_map.get(t_id) or data.get("teacher_name") or "Chưa phân công"
        else:
            teacher_name = data.get("teacher_name") or (
                SessionRepository.get_teacher_name(t_id) if t_id else "Chưa phân công"
            )

        if classes_map is not None:
            class_name = classes_map.get(c_id) or data.get("class_name") or ""
        else:
            class_name = data.get("class_name") or ""

        return {
            "id": session_id,
            "class_id": c_id,
            "class_name": class_name,
            "teacher_id": t_id,
            "teacher_name": teacher_name,
            "camera_id": data.get("camera_id", ""),
            "subject": data.get("subject", ""),
            "session_date": format_date_iso(data.get("session_date")),
            "start_time": format_time_hm(data.get("start_time")),
            "end_time": format_time_hm(data.get("end_time")),
            "period": data.get("period"),
            "session_type": session_type,
            "room": data.get("room", ""),
            "status": data.get("status", "scheduled"),
            "class_attention_score": data.get("class_attention_score", 0.0),
            "note": data.get("note", ""),
            "seat_count": len(SessionRepository._get_monitored_map(data)),
        }

    @staticmethod
    def _format_session_detail(session_id, data):
        summary = SessionRepository._format_session_summary(session_id, data)
        mon = SessionRepository._get_monitored_map(data)
        seats = {
            seat_id: SessionRepository._format_seat(seat_id, seat_info)
            for seat_id, seat_info in mon.items()
        }
        summary["monitored_students"] = seats
        summary["class_attention_score"] = data.get("class_attention_score", 0.0)
        summary["created_at"] = _serialize_timestamp(data.get("created_at"))
        summary["updated_at"] = _serialize_timestamp(data.get("updated_at"))
        return summary


# ------------------------------------------------------------------ #
#  Module-level helpers
# ------------------------------------------------------------------ #

def _serialize_timestamp(value):
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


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
    ex_start_m = _parse_time_minutes(sdata.get("start_time"))
    ex_end_m = _parse_time_minutes(sdata.get("end_time"))

    if (ex_start_m is None or ex_end_m is None) and ex_period is not None:
        shift_table = PERIOD_TIME_RANGES.get(ex_shift, {})
        if ex_period in shift_table:
            ex_start_m, ex_end_m = shift_table[ex_period]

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
