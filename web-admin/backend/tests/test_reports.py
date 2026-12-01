"""Job báo cáo phụ huynh (jobs/parent_reports.py), xóa tiết cùng dữ liệu camera AI, và đánh dấu tiết bị
gián đoạn trong báo cáo lớp."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from jobs import parent_reports
from services import edge_store, monitoring_service, report_service

NOW = datetime(2026, 10, 5, 2, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(monitoring_service, "utc_now", lambda: NOW)


def finished_session(db, session_id, *, monitoring_status="completed", ended_ago=timedelta(minutes=5), **extra):
    """Tiết của lớp c1 (An S01, Bình S02) đã kết thúc, kèm dữ liệu camera AI như edge node ghi."""
    db.document(f"sessions/{session_id}").set({
        "class_id": "c1",
        "teacher_id": "t1",
        "subject": "Toán",
        "session_date": "2026-10-05",
        "start_time": "07:00",
        "end_time": "07:45",
        "status": "completed",
        "started_at": NOW - timedelta(minutes=50),
        "ended_at": NOW - ended_ago,
        "reports_at": None,  # web ghi lúc kết thúc: job báo cáo còn phải tạo
        **extra,
    })
    for seat, student_id, column in (("S01", "an", 1), ("S02", "binh", 2)):  # bản chốt lúc tiết bắt đầu
        db.document(f"sessions/{session_id}/monitored_students/{seat}").set(
            {"student_id": student_id, "row": 1, "column": column}
        )
    if monitoring_status is None:
        return  # camera AI không giám sát tiết này
    edge_store.write_session_file(
        session_id,
        "result.json",
        {"session_id": session_id, "camera_id": "CAM-1", "captured_at": NOW, "monitoring_status": monitoring_status},
    )
    evaluations = {
        seat: {
            "session_id": session_id,
            "seat_id": seat,
            "captured_at": NOW,
            "concentration": score,
            "avg_concentration": score,
            "distraction": 2 if seat == "S01" else 0,
            "observed_sec": observed,
        }
        for seat, score, observed in (("S01", 90, 2400), ("S02", 55, 40), ("S03", 70, 1800))
    }
    edge_store.write_session_file(session_id, "evaluations.json", evaluations)
    with (edge_store.ROOT / "sessions" / session_id / "alerts.jsonl").open("a", encoding="utf-8") as alerts:
        for index in range(2):  # An cúi đầu 2 lần
            alert = {"id": f"a{index}", "session_id": session_id, "seat_id": "S01", "type": "head_drop"}
            alerts.write(json.dumps({**alert, "start_sec": 60.0 * index, "duration_sec": 6.0}) + "\n")


@pytest.fixture
def school(db):
    db.document("classes/c1").set({"class_name": "11B2", "row_count": 2, "column_count": 2, "seat_map": {}})
    for student_id, name in (("an", "Nguyễn Văn An"), ("binh", "Trần Thị Bình")):
        db.document(f"students/{student_id}").set({"full_name": name, "parent_id": f"parent-{student_id}"})
    return db


def test_the_job_writes_a_record_per_seated_student_with_scores_for_those_seen_only_once(school, capsys):
    finished_session(school, "s1")
    parent_reports.main([])
    assert "1 tiết (1 học sinh)" in capsys.readouterr().out

    report = school.docs["students/an/reports/s1"]
    assert {key: report[key] for key in report if key not in ("created_at", "updated_at")} == {
        "session_id": "s1",
        "class_id": "c1",
        "is_present": True,
        "is_attention": True,
        "attention_score": 90,
        "class_name": "11B2",
        "subject": "Toán",
        "session_date": "2026-10-05",
        "start_time": "07:00",
        "end_time": "07:45",
        "avg_concentration": 90,
        "level": "good",
        "observed_min": 40,
        "alerts": {"head_drop": 2, "back_turn": 0, "side_conversation": 0},
        "partial": False,
    }
    assert "seat_id" not in report and "binh" not in str(report)
    binh = school.docs["students/binh/reports/s1"]  # quan sát 40 s: không đủ để có điểm, phụ huynh thấy vắng
    assert (binh["is_present"], binh["attention_score"]) == (False, None) and "avg_concentration" not in binh
    session = school.docs["sessions/s1"]
    assert session["report_count"] == 1 and isinstance(session["reports_at"], datetime)
    assert session["present_student"] == 1  # thẻ tiết của app giáo viên: map ghế không còn trong document tiết
    assert school.docs["session_seats/s1"]["monitored_students"]["S02"]["is_present"] is False
    assert school.docs["sessions/s1/monitored_students/S02"]["student_id"] == "binh"

    evaluations = edge_store.session_file("s1", "evaluations.json")
    evaluations["S01"]["avg_concentration"] = 10
    edge_store.write_session_file("s1", "evaluations.json", evaluations)
    assert report_service.build_pending_reports() == {}  # đã có báo cáo: không tạo lại
    assert school.docs["students/an/reports/s1"]["avg_concentration"] == 90


def test_the_job_ends_sessions_left_running_30_minutes_past_their_timetable_end(school, capsys, edge_files):
    # NOW là 09:00 giờ Việt Nam ngày 2026-10-05
    for session_id, date, end, status in (
        ("forgot", "2026-10-05", "08:25", "running"),  # quá 35 phút: camera đang quay lớp sau giờ học
        ("yesterday", "2026-10-04", "16:30", "paused"),
        ("grace", "2026-10-05", "08:40", "running"),  # mới quá 20 phút
        ("undated", None, "07:45", "running"),  # thiếu ngày: không đoán
    ):
        school.document(f"sessions/{session_id}").set(
            {"class_id": "c1", "status": status, "end_time": end, **({"session_date": date} if date else {})}
        )
    vn = timezone(timedelta(hours=7))
    for session_id, end in (("stamped", datetime(2026, 10, 5, 8, 20, tzinfo=vn)), ("stamped_grace", datetime(2026, 10, 5, 8, 45, tzinfo=vn))):
        school.document(f"sessions/{session_id}").set({  # web ghi ngày giờ dạng Timestamp từ 27/11
            "class_id": "c1", "status": "running", "session_date": datetime(2026, 10, 5, tzinfo=vn), "end_time": end,
        })
    school.document("sessions/forgot").update({"camera_id": "CAM-1"})
    edge_files.write("camera_sessions/CAM-1.json", {"session_id": "forgot", "status": "running"})
    parent_reports.main([])
    assert "Đã tự kết thúc 3 tiết" in capsys.readouterr().out
    ids = ("forgot", "yesterday", "grace", "undated", "stamped", "stamped_grace")
    statuses = {sid: school.docs[f"sessions/{sid}"]["status"] for sid in ids}
    assert statuses == {"forgot": "completed", "yesterday": "completed", "grace": "running", "undated": "running",
                        "stamped": "completed", "stamped_grace": "running"}
    assert isinstance(school.docs["sessions/forgot"]["ended_at"], datetime)
    assert edge_files.read("camera_sessions/CAM-1.json")["status"] == "completed"  # camera AI tắt camera


def test_interrupted_sessions_are_marked_partial_and_unfinished_results_are_waited_for(school):
    finished_session(school, "cut", monitoring_status="incomplete")
    finished_session(school, "waiting", monitoring_status="running")  # edge node chưa chốt
    finished_session(school, "dead", monitoring_status="running", ended_ago=timedelta(hours=2))  # edge node đã chết
    finished_session(school, "old", ended_ago=timedelta(days=8))  # job tắt lâu ngày: vẫn tạo khi chạy lại
    finished_session(school, "nodata", monitoring_status=None)
    school.document("sessions/live").set({"class_id": "c1", "status": "running"})  # chưa kết thúc: không đọc

    school.reads.clear()
    assert report_service.build_pending_reports() == {"cut": 1, "dead": 1, "old": 1, "nodata": 0}
    assert not any(doc.get("status") == "running" for doc in school.reads)  # chỉ đọc tiết còn chờ báo cáo
    assert school.docs["students/an/reports/cut"]["partial"] is True
    assert school.docs["students/an/reports/dead"]["partial"] is True
    assert "students/an/reports/waiting" not in school.docs
    assert school.docs["sessions/waiting"]["reports_at"] is None  # còn chờ camera AI: lượt sau xét lại

    assert report_service.build_session_reports("waiting", force=True) == 1  # --session: không chờ nữa
    assert school.docs["students/an/reports/waiting"]["partial"] is True
    school.document("sessions/live").set({"class_id": "c1", "status": "running"})
    assert report_service.build_session_reports("live", force=True) is None


def test_reports_are_built_as_soon_as_the_camera_ai_finalizes(school):
    finished_session(school, "s1", monitoring_status="running")  # vừa kết thúc, edge node chưa chốt
    assert report_service.build_when_final("s1", wait_sec=0) is None  # hết chờ: để job làm
    assert "students/an/reports/s1" not in school.docs
    edge_store.write_session_file(
        "s1", "result.json", {"session_id": "s1", "camera_id": "CAM-1", "captured_at": NOW, "monitoring_status": "completed"}
    )
    assert report_service.build_when_final("s1", wait_sec=0) == 1  # An có điểm; Bình chỉ thấy 40 s
    assert school.docs["students/an/reports/s1"]["attention_score"] is not None
    assert school.docs["sessions/s1"]["reports_at"] is not None


def test_a_session_the_camera_ai_never_saw_marks_nobody_absent(school):
    """Camera hỏng hoặc edge node tắt suốt tiết: không có dữ liệu thì không biết ai vắng. Trước đây cả lớp thành
    is_present False và phụ huynh nào cũng nhận thông báo vắng."""
    roster = {"S01": {"student_id": "an", "is_present": True, "attention_score": None}}
    finished_session(school, "nodata", monitoring_status=None)
    school.document("session_seats/nodata").set({"monitored_students": roster})
    assert report_service.build_pending_reports() == {"nodata": 0}
    assert school.docs["session_seats/nodata"]["monitored_students"] == roster
    assert "students/an/reports/nodata" not in school.docs
    assert "session_results/nodata" not in school.docs
    assert report_service.build_pending_reports() == {}  # đã xét: không quét lại mỗi lượt


def test_a_session_where_the_camera_ai_saw_nobody_long_enough_marks_nobody_absent(school):
    """Camera hỏng ngay đầu tiết hoặc bấm Bắt đầu rồi Kết thúc nhầm: có kết quả nhưng không ghế nào đủ
    MIN_OBSERVED_SEC, như không có dữ liệu (trước đây cả lớp thành vắng)."""
    roster = {"S01": {"student_id": "an", "is_present": True, "attention_score": None}}
    finished_session(school, "short")
    school.document("session_seats/short").set({"monitored_students": roster})
    evaluations = json.loads((edge_store.ROOT / "sessions" / "short" / "evaluations.json").read_text(encoding="utf-8"))
    edge_store.write_session_file("short", "evaluations.json", {
        seat: {**evaluation, "observed_sec": 20} for seat, evaluation in evaluations.items()
    })
    assert report_service.build_pending_reports() == {"short": 0}
    assert school.docs["session_seats/short"]["monitored_students"] == roster
    assert "students/an/reports/short" not in school.docs


def test_a_session_without_a_frozen_roster_uses_the_class_seat_map(school):
    finished_session(school, "s1")
    for seat in ("S01", "S02"):
        school.document(f"sessions/s1/monitored_students/{seat}").delete()
    school.document("classes/c1").update({"seat_map": {"S01": {"row": 1, "column": 1, "student_id": "binh"}}})
    assert report_service.build_session_reports("s1") == 1
    assert school.docs["students/binh/reports/s1"]["avg_concentration"] == 90
    # Chốt sơ đồ dùng cho báo cáo, để tạo lại báo cáo sau này vẫn như cũ
    assert school.docs["sessions/s1/monitored_students/S01"] == {"student_id": "binh", "row": 1, "column": 1}


def test_a_student_the_teacher_wrote_into_the_seat_map_gets_no_record(school):
    """Giáo viên sửa được map ghế (Rules); student_ids và bản của phụ huynh chỉ theo bản chốt của backend, kể cả khi
    admin sửa ghi chú ghế đó trên web (Admin SDK không chịu Rules)."""
    finished_session(school, "s1")
    school.document("students/chi").set({"full_name": "Chi", "parent_id": "parent-chi"})
    school.document("session_seats/s1").set({"monitored_students": {"S03": {"student_id": "chi", "note": ""}}})
    assert report_service.build_session_reports("s1") == 1
    assert school.docs["session_seats/s1"]["student_ids"] == ["an", "binh"]
    seats = monitoring_service.seats_of("s1")
    seats["S03"]["note"] = "Sửa trên web"
    monitoring_service.save_seats("s1", school.docs["sessions/s1"], seats, changed=["S03"])
    assert "students/chi/reports/s1" not in school.docs
    assert school.docs["session_seats/s1"]["student_ids"] == ["an", "binh"]


def test_a_session_without_a_frozen_roster_keeps_the_teacher_s_attendance(school):
    """Chốt lại sơ đồ làm mới map ghế; điểm danh giáo viên đã lưu trên app vẫn được dùng (không thành có mặt)."""
    finished_session(school, "s1", present_student=0)
    for seat in ("S01", "S02"):
        school.document(f"sessions/s1/monitored_students/{seat}").delete()
    school.document("classes/c1").update({"seat_map": {"S01": {"row": 1, "column": 1, "student_id": "an"}}})
    school.document("session_seats/s1").set({"monitored_students": {"S01": {"student_id": "an", "is_present": False, "note": "Ốm"}}})
    assert report_service.build_session_reports("s1") == 0  # vắng theo giáo viên: không có điểm
    record = school.docs["students/an/reports/s1"]
    assert (record["is_present"], record["note"]) == (False, "Ốm") and "avg_concentration" not in record
    assert school.docs["session_seats/s1"]["monitored_students"]["S01"]["is_present"] is False


def test_class_report_lists_each_session_with_its_data_status(client, school, admin):
    finished_session(school, "full")
    finished_session(school, "cut", monitoring_status="incomplete", session_date="2026-10-06")
    finished_session(school, "waiting", monitoring_status="running", session_date="2026-10-07")
    school.document("sessions/now").set({"class_id": "c1", "status": "running", "session_date": "2026-10-08"})
    school.document("sessions/later").set({"class_id": "c1", "status": "scheduled", "session_date": "2026-10-09"})

    detail = client.get("/api/v1/evaluations/classes/c1/details", headers=admin).get_json()["data"]
    assert [(row["id"], row["data_status"], row["seats"], row["attention"]) for row in detail["sessions"]] == [
        ("now", "live", 0, None),
        ("waiting", "pending", 2, 81.4),  # (90 * 2400 + 70 * 1800) / 4200; S02 quan sát 40 s bị bỏ
        ("cut", "partial", 2, 81.4),
        ("full", "complete", 2, 81.4),
    ]


def owned(path, session_id):
    """Document thuộc về tiết: sessions/{s} và roster, báo cáo của nó."""
    return path.rsplit("/", 1)[-1] == session_id or f"/{session_id}/" in path


def test_deleting_a_session_removes_everything_it_owns(client, school, admin, edge_files):
    finished_session(school, "s1")
    finished_session(school, "s2")
    report_service.build_pending_reports()
    school.document("sessions/live").set({"class_id": "c1", "status": "paused"})
    # tiết, 2 ghế trong monitored_students, map ghế (session_seats), bản của An và Bình, session_results cho app; trên
    # máy: kết quả, đánh giá, cảnh báo của camera AI
    assert len([path for path in school.docs if owned(path, "s1")]) == 7
    assert [path for path in edge_files.files() if "/s1/" in path] == [
        "sessions/s1/alerts.jsonl",
        "sessions/s1/evaluations.json",
        "sessions/s1/result.json",
    ]
    keep = {path for path in school.docs if not owned(path, "s1")}

    assert client.delete("/api/admin/schedules/live", headers=admin).status_code == 409
    assert client.delete("/api/admin/schedules/x", headers=admin).status_code == 404
    assert client.delete("/api/admin/schedules/s1").status_code == 401
    assert client.delete("/api/admin/schedules/s1", headers=admin).status_code == 200

    assert set(school.docs) == keep
    assert [path for path in edge_files.files() if "/s1/" in path] == []
    assert len(edge_files.files()) == 3  # dữ liệu của s2 còn nguyên


def test_the_scheduled_job_writes_its_result_to_a_log_file(school, tmp_path, monkeypatch):
    """Task Scheduler chạy pythonw (không có console): --log ghi kết quả vào file."""
    import sys

    monkeypatch.setattr(sys, "stdout", sys.stdout)  # job đổi sys.stdout/sys.stderr: trả lại sau test
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    finished_session(school, "s1")
    log = tmp_path / "logs" / "parent_reports.log"
    parent_reports.main(["--log", str(log)])
    sys.stdout.close()
    assert "Đã tạo báo cáo cho 1 tiết (1 học sinh)." in log.read_text(encoding="utf-8")
