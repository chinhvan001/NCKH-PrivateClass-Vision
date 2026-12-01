"""Đưa dữ liệu Firestore về sơ đồ đã chốt (camera-ai/docs/backend_scoring_and_schema_proposal.md, phần 2).
Chạy từ thư mục backend/:

    python -m jobs.migrate_schema           # chỉ in các thay đổi sẽ làm (mặc định)
    python -m jobs.migrate_schema --apply   # ghi thật; sao lưu trước: python -m jobs.backup_firestore

Chạy lại bao nhiêu lần cũng được: dữ liệu đã đúng thì không còn thay đổi nào. Không xóa collection cũ
(classes2, students2 trước khi đổi tên ngày 27/11/2026, enrollments, monitoring_sessions, classrooms) và không tự
xóa dữ liệu cá nhân:
những mục cần nhóm quyết định chỉ được liệt kê. Kết quả in ra chỉ có ID document và tên field, không có giá trị.

Map ghế monitored_students rời document tiết sang session_seats/{tiết} (phụ huynh đọc document tiết, không được thấy
bạn cùng lớp); có mặt và ghi chú của từng học sinh chép vào bản của phụ huynh students/{hs}/reports/{tiết} với tiết
đã học hoặc ghế có ghi chú. class_attention_score (cả lớp) vẫn ở tiết (docs/database_erd.md trong camera-ai).
"""

import argparse
from datetime import datetime

from firebase_admin import firestore
from firebase_config import db
from repositories.session_repository import lesson_timestamps
from routes.test_helpers import birthday_text
from services.monitoring_service import (
    EMPTY_STUDENT_IDS,
    MONITORED_STUDENTS,
    SCHOOL_TZ,
    SEATS,
    clean_seat,
    parent_record,
    seat_document,
    trusted_student_ids,
)

DELETE = firestore.DELETE_FIELD
LEGACY_SESSION_FIELDS = ("aggregated_evaluation", "day_of_week")
LESSON_TIME_FIELDS = ("session_date", "start_time", "end_time")
LEGACY_COLLECTIONS = ("classes2", "students2", "enrollments", "monitoring_sessions", "classrooms")
# Camera AI ghi Firestore trước khi chuyển sang edge-data/ (04/11): dữ liệu thử (điểm theo ghế, không tên), không ai
# đọc nữa: xóa. session_results của camera AI có expire_at; bản job báo cáo ghi cho app thì không.
STALE_EDGE_COLLECTIONS = ("edge_nodes", "session_evaluations", "session_windows")
PLACEHOLDER_IDS = ("null", "None", "undefined")  # chuỗi giữ chỗ thay cho "chưa có"
ENDED_STATUSES = ("completed", "ended", "finished", "done", "closed")  # như FirestoreParsers.endedStatuses của app


def documents(collection):
    return {doc.id: doc.to_dict() or {} for doc in db.collection(collection).stream()}


def plan():
    """(thay đổi, cần xem xét): thay đổi là [(mô tả, hàm ghi)] theo đúng thứ tự phải ghi."""
    changes, review = [], []

    def change(description, write):
        changes.append((description, write))

    # Camera: trang camera cũ ghi classrooms, sơ đồ đã chốt dùng cameras/{camera_id}
    cameras = documents("cameras")
    for room_id, room in documents("classrooms").items():
        camera_id = str(room.get("camera_name") or "").strip()
        if camera_id and "/" not in camera_id and camera_id not in cameras:
            camera = {
                "camera_name": camera_id,
                "room_name": room.get("classroom_name", ""),
                "ip_address": room.get("ip_address", ""),
                "rtsp_port": str(room.get("rtsp_port") or ""),
            }
            cameras[camera_id] = camera
            change(f"cameras/{camera_id}: tạo từ classrooms/{room_id}", lambda c=camera_id, d=camera: _set("cameras", c, d))
    for camera_id, camera in cameras.items():
        fix = {"rtsp_url": DELETE} if "rtsp_url" in camera else {}  # URL kèm mật khẩu: chỉ ở camera_configs
        name = camera.get("camera_name")
        if isinstance(name, str) and name != name.strip():
            fix["camera_name"] = name.strip()
        if fix:
            change(f"cameras/{camera_id}: {', '.join(sorted(fix))}", lambda c=camera_id, f=fix: _update("cameras", c, f))

    # Lớp của camera: camera_configs/{camera}.class_id -> classes/{lớp}.camera_id
    classes = documents("classes")
    for camera_id, config in documents("camera_configs").items():
        class_id = config.get("class_id")
        if class_id is None:
            continue
        linked = classes.get(class_id, {}).get("camera_id")
        if class_id not in classes or linked not in (None, "", camera_id):
            review.append(f"camera_configs/{camera_id}.class_id: lớp {class_id} không tồn tại hoặc đã gắn camera khác")
            continue
        if linked != camera_id:
            classes[class_id]["camera_id"] = camera_id
            change(
                f"classes/{class_id}.camera_id = {camera_id}",
                lambda c=class_id, v=camera_id: _update("classes", c, {"camera_id": v}),
            )
        change(f"camera_configs/{camera_id}: bỏ class_id", lambda c=camera_id: _update("camera_configs", c, {"class_id": DELETE}))

    for class_id, data in classes.items():
        if "seatmap" in data:  # field rác cạnh seat_map
            change(f"classes/{class_id}: bỏ seatmap", lambda c=class_id: _update("classes", c, {"seatmap": DELETE}))
        if not data.get("class_name") or not (data.get("row_count") and data.get("column_count")):
            review.append(f"classes/{class_id}: thiếu class_name hoặc row_count/column_count (sửa hoặc xóa lớp)")

    # Tiết: bỏ field cũ; ngày giờ dạng Timestamp giờ Việt Nam như web ghi từ 27/11/2026 (chuỗi "YYYY-MM-DD"/"HH:MM"
    # của bản web cũ được đổi)
    sessions = documents("sessions")
    for session_id, session in sessions.items():
        fix = {name: DELETE for name in LEGACY_SESSION_FIELDS if name in session}
        if any(isinstance(session.get(name), str) and session[name].strip() for name in LESSON_TIME_FIELDS):
            stamps = lesson_timestamps(*(session.get(name) for name in LESSON_TIME_FIELDS))
            if stamps is None:
                review.append(f"sessions/{session_id}: session_date không đọc được, chưa đổi sang Timestamp")
            else:
                fix.update({name: value for name, value in stamps.items()
                            if value is not None and not isinstance(session.get(name), datetime)})
        if session.get("status") == "completed" and "reports_at" not in session:
            fix["reports_at"] = None  # job báo cáo chỉ đọc tiết reports_at null (như web ghi lúc kết thúc)
        if fix:
            change(f"sessions/{session_id}: {', '.join(sorted(fix))}", lambda s=session_id, f=fix: _update("sessions", s, f))

    # Map ghế trong document tiết -> session_seats/{s}; bản của phụ huynh cho tiết đã học (như
    # FirestoreParsers.sessionHeld của app) hoặc ghế có ghi chú; rồi gỡ map khỏi tiết
    # student_ids: Rules chỉ cho giáo viên ghi bản của học sinh trong tiết; lấy từ bản chốt hoặc seat_map của lớp, không
    # từ map ghế (giáo viên sửa được)
    seat_docs = documents(SEATS)
    for session_id, seat_doc in seat_docs.items():
        fix = {}
        expected = sorted(trusted_student_ids(session_id, sessions.get(session_id, {})))
        if seat_doc.get("student_ids") != expected:
            fix["student_ids"] = expected
        seats = seat_doc.get("monitored_students")
        if isinstance(seats, dict):  # ghế trống chỉ giữ vị trí (không "null", điểm 0, vắng mặt)
            cleaned = {seat: clean_seat(entry) for seat, entry in seats.items()}
            if cleaned != seats:
                fix["monitored_students"] = cleaned
        if fix:
            change(f"{SEATS}/{session_id}: {', '.join(sorted(fix))}",
                   lambda s=session_id, f=fix: _update(SEATS, s, f))
    for session_id, session in sessions.items():
        seats = session.get("monitored_students")
        if "monitored_students" not in session:
            continue
        seats = seats if isinstance(seats, dict) else {}
        members = trusted_student_ids(session_id, session)
        if session_id not in seat_docs:
            change(f"{SEATS}/{session_id}: từ sessions/{session_id}.monitored_students",
                   lambda s=session_id, d=seat_document(seats, members): _set(SEATS, s, d))
        held = str(session.get("status") or "").lower() in ENDED_STATUSES or any(
            session.get(name) is not None for name in ("started_at", "present_student", "reports_at")
        )
        for entry in seats.values():
            student_id = entry.get("student_id") if isinstance(entry, dict) else None
            if student_id not in members or not (held or str(entry.get("note") or "").strip()):
                continue
            record = parent_record(session_id, session, entry)
            change(f"students/{student_id}/reports/{session_id}: có mặt, điểm, ghi chú từ map của tiết",
                   lambda p=f"students/{student_id}/reports", s=session_id, d=record: _merge(p, s, d))
        change(f"sessions/{session_id}: bỏ monitored_students (đã chuyển sang {SEATS})",
               lambda s=session_id: _update("sessions", s, {"monitored_students": DELETE}))

    # Bản chốt ghế kiểu cũ: session_rosters/{s} -> sessions/{s}/monitored_students/{ghế}
    for session_id, frozen in documents("session_rosters").items():
        seat_map = classes.get(frozen.get("class_id"), {}).get("seat_map") or {}
        for seat, student_id in (frozen.get("seats") or {}).items():
            place = seat_map.get(seat) or {}
            data = {"student_id": student_id, "row": place.get("row"), "column": place.get("column")}
            change(
                f"sessions/{session_id}/{MONITORED_STUDENTS}/{seat}: từ session_rosters",
                lambda s=session_id, k=seat, d=data: _set(f"sessions/{s}/{MONITORED_STUDENTS}", k, d),
            )
        marker = {key: frozen[key] for key in ("reports_at", "report_count") if key in frozen}
        if marker and session_id in sessions:
            change(f"sessions/{session_id}: {', '.join(sorted(marker))} từ session_rosters",
                   lambda s=session_id, m=marker: _update("sessions", s, m))
        change(f"session_rosters/{session_id}: xóa (đã chuyển)", lambda s=session_id: _delete("session_rosters", s))

    # Field rác: tên field là email (teachers), e-mail trùng email (parents). Ghi lại cả document vì tên
    # field có ký tự đặc biệt không cập nhật riêng được bằng update().
    for teacher_id, teacher in documents("teachers").items():
        junk = [key for key in teacher if "@" in key]
        if junk:
            clean = {key: value for key, value in teacher.items() if key not in junk}
            change(f"teachers/{teacher_id}: bỏ {len(junk)} field đặt tên bằng email",
                   lambda t=teacher_id, d=clean: _set("teachers", t, d))
    for parent_id, parent in documents("parents").items():
        if "e-mail" in parent:
            clean = {key: value for key, value in parent.items() if key != "e-mail"}
            clean["email"] = parent.get("email") or parent["e-mail"]
            change(f"parents/{parent_id}: gộp e-mail vào email", lambda p=parent_id, d=clean: _set("parents", p, d))

    # Ngày sinh "YYYY-MM-DD" (ngày lịch): web từng ghi Timestamp 00:00 giờ Việt Nam
    for collection in ("teachers", "parents"):
        for doc_id, data in documents(collection).items():
            if isinstance(data.get("birthday"), datetime):
                change(f"{collection}/{doc_id}: birthday",
                       lambda c=collection, d=doc_id, v=birthday_text(data["birthday"]): _update(c, d, {"birthday": v}))

    for student_id, student in documents("students").items():
        fix = {}
        active = student.get("is_active")
        if isinstance(active, str) and active != "paused":  # 'paused': web lưu cho học sinh Tạm nghỉ
            if active.strip().lower() in ("true", "false"):
                fix["is_active"] = active.strip().lower() == "true"
            else:
                review.append(f"students/{student_id}: is_active là chuỗi không rõ nghĩa")
        if isinstance(student.get("birthday"), datetime):  # ngày sinh "YYYY-MM-DD" (ngày lịch, không giờ)
            fix["birthday"] = birthday_text(student["birthday"])
        if student.get("parent_id") in PLACEHOLDER_IDS:  # chưa liên kết phụ huynh
            fix["parent_id"] = ""
        if fix:
            change(f"students/{student_id}: {', '.join(sorted(fix))}",
                   lambda s=student_id, f=fix: _update("students", s, f))
    for name in LEGACY_COLLECTIONS:
        count = len(list(db.collection(name).select([]).stream()))
        if count:
            review.append(f"{name}: {count} document cũ (nhóm quyết định giữ hay xóa)")
    for name in STALE_EDGE_COLLECTIONS:
        for doc_id in [doc.id for doc in db.collection(name).select([]).stream()]:
            change(f"{name}/{doc_id}: xóa (dữ liệu thử của camera AI)", lambda n=name, d=doc_id: _delete(n, d))
    for result_id, result in documents("session_results").items():
        if "expire_at" in result:
            change(f"session_results/{result_id}: xóa (bản camera AI ghi trước edge-data/)",
                   lambda r=result_id: _delete("session_results", r))
    return changes, review


def _set(collection, doc_id, data):
    db.collection(collection).document(doc_id).set(data)


def _update(collection, doc_id, data):
    db.collection(collection).document(doc_id).update(data)


def _merge(collection, doc_id, data):
    """Ghi thêm field, giữ các field khác (bản của phụ huynh đã có điểm do job báo cáo ghi)."""
    ref = db.collection(collection).document(doc_id)
    ref.set({**(ref.get().to_dict() or {}), **data})


def _delete(collection, doc_id):
    db.collection(collection).document(doc_id).delete()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Đưa dữ liệu Firestore về sơ đồ đã chốt.")
    parser.add_argument("--apply", action="store_true", help="ghi thật (mặc định chỉ in kế hoạch)")
    args = parser.parse_args(argv)

    changes, review = plan()
    print(f"{len(changes)} thay đổi{'' if args.apply else ' (chưa ghi)'}:")
    for description, write in changes:
        print(f"  - {description}")
        if args.apply:
            write()
    print(f"{len(review)} mục cần nhóm quyết định (không tự sửa):")
    for item in review:
        print(f"  - {item}")
    if changes and not args.apply:
        print("Chạy lại với --apply để ghi. Sao lưu trước: python -m jobs.backup_firestore")


if __name__ == "__main__":
    from jobs import utf8_output

    utf8_output()
    main()
