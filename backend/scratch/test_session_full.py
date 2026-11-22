"""
Test luồng Session: Create, Read (list + detail), Update, Delete, Seat note.
"""
import sys
sys.path.insert(0, 'backend')

from services.session_service import SessionService
from repositories.session_repository import SessionRepository, _serialize_timestamp

print("=" * 60)
print("TEST SESSION MODULE")
print("=" * 60)

passed = 0
failed = 0

def check(label, condition, detail=""):
    global passed, failed
    if condition:
        print(f"  PASS  {label}")
        passed += 1
    else:
        print(f"  FAIL  {label}" + (f" | {detail}" if detail else ""))
        failed += 1

# 1. fetch_all_schedules
print("\n[1] fetch_all_schedules")
try:
    sessions = SessionService.fetch_all_schedules()
    check("Returns list", isinstance(sessions, list))
    if sessions:
        s = sessions[0]
        required = ["id","class_id","teacher_id","subject","session_date","status","session_type"]
        for f in required:
            check(f"Has field '{f}'", f in s)
        check("No monitored_students in summary", "monitored_students" not in s)
except Exception as e:
    check("fetch_all_schedules no crash", False, str(e))

# 2. fetch_all_classes
print("\n[2] fetch_all_classes")
try:
    classes = SessionService.fetch_all_classes()
    check("Returns list", isinstance(classes, list))
except Exception as e:
    check("fetch_all_classes", False, str(e))

# 3. fetch_all_teachers (only teachers collection)
print("\n[3] fetch_all_teachers")
try:
    teachers = SessionService.fetch_all_teachers()
    check("Returns list", isinstance(teachers, list))
except Exception as e:
    check("fetch_all_teachers", False, str(e))

# 4. fetch_all_rooms
print("\n[4] fetch_all_rooms")
try:
    rooms = SessionService.fetch_all_rooms()
    check("Returns list", isinstance(rooms, list))
    check("Each room has id & name", all("id" in r and "name" in r for r in rooms))
except Exception as e:
    check("fetch_all_rooms", False, str(e))

# 5. create_new_session validation
print("\n[5] create_new_session – validation")
try:
    r = SessionService.create_new_session({"class_id": "", "teacher_id": "", "subject": ""})
    check("Rejects empty class_id", not r.get("success"))
except Exception as e:
    check("Validation no crash", False, str(e))

# 6. get_session_detail với ID không tồn tại
print("\n[6] get_session_detail – not found")
try:
    result, code = SessionService.get_session_detail("NONEXISTENT_SESSION_12345")
    check("Returns 404 for missing session", code == 404)
    check("success=False", not result.get("success"))
except Exception as e:
    check("get_session_detail not found", False, str(e))

# 7. delete_session với ID không tồn tại
print("\n[7] delete_session – not found")
try:
    result, code = SessionService.delete_session("NONEXISTENT_SESSION_99999")
    check("Returns 404", code == 404)
except Exception as e:
    check("delete_session not found", False, str(e))

# 8. update_session_status – invalid status
print("\n[8] update_session_status – invalid status")
try:
    r = SessionService.update_session_status("any_id", "INVALID_STATUS")
    check("Rejects invalid status", not r.get("success"))
except Exception as e:
    check("Invalid status no crash", False, str(e))

# 9. update_seat_note – missing seat_id
print("\n[9] update_seat_note – missing seat_id")
try:
    result, code = SessionService.update_seat_note("sid", "", "note text")
    check("Rejects empty seat_id", code == 400)
except Exception as e:
    check("update_seat_note missing seat", False, str(e))

# 10. upsert_monitored_student – boolean coercion
print("\n[10] upsert_monitored_student – field validation")
try:
    result, code = SessionService.upsert_monitored_student("sid", "", {"is_present": "yes"})
    check("Rejects empty seat_id", code == 400)
except Exception as e:
    check("upsert no seat_id", False, str(e))

# 11. _serialize_timestamp helper
print("\n[11] _serialize_timestamp")
from datetime import datetime
check("datetime to ISO", _serialize_timestamp(datetime(2024, 1, 15)) == "2024-01-15T00:00:00")
check("None stays None", _serialize_timestamp(None) is None)
check("string passthrough", _serialize_timestamp("2024-01-15") == "2024-01-15")

# 12. _get_monitored_map backward compat
print("\n[12] _get_monitored_map backward compat")
data_old = {"mnoitored_student": {"S01": {"student_id": "s1"}}}
mon = SessionRepository._get_monitored_map(data_old)
check("Reads old typo key 'mnoitored_student'", "S01" in mon)
data_new = {"monitored_students": {"S02": {"student_id": "s2"}}}
mon2 = SessionRepository._get_monitored_map(data_new)
check("Reads new key 'monitored_students'", "S02" in mon2)

# 13. _format_seat
print("\n[13] _format_seat")
seat = SessionRepository._format_seat("S01", {
    "student_id": "STU1", "row": 1, "column": 2,
    "is_present": True, "is_attention": False,
    "attention_score": 85.5, "note": "Chú ý tốt"
})
check("seat_id present", seat["seat_id"] == "S01")
check("is_present is bool", isinstance(seat["is_present"], bool))
check("note present", seat["note"] == "Chú ý tốt")
check("attention_score present", seat["attention_score"] == 85.5)

# 14. _format_session_summary – no monitored_students
print("\n[14] _format_session_summary")
data = {
    "class_id": "C1", "teacher_id": "T1", "subject": "Math",
    "session_date": "2024-01-15", "session_type": "morning",
    "period": 1, "room": "301", "status": "scheduled",
    "monitored_students": {"S01": {"student_id": "s1"}, "S02": {}}
}
summary = SessionRepository._format_session_summary("SID1", data)
check("Summary has session_type", summary.get("session_type") == "morning")
check("Summary has seat_count=2", summary.get("seat_count") == 2)
check("Summary NO monitored_students", "monitored_students" not in summary)

# 15. _format_session_detail – includes seats
print("\n[15] _format_session_detail")
detail = SessionRepository._format_session_detail("SID1", data)
check("Detail has monitored_students", "monitored_students" in detail)
check("Detail has S01 seat", "S01" in detail.get("monitored_students", {}))
check("S01.seat_id correct", detail["monitored_students"]["S01"]["seat_id"] == "S01")

print()
print("=" * 60)
print(f"TOTAL: {passed} PASSED, {failed} FAILED")
print("=" * 60)
