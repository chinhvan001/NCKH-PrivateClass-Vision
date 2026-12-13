"""Bản trực tiếp cho app giáo viên: session_live/{tiết} chép từ kết quả camera AI ghi trên máy."""

import json
from datetime import datetime, timedelta, timezone

from services import edge_store, live_sync, monitoring_service

T0 = datetime(2026, 11, 28, 15, 20, tzinfo=timezone.utc)


def edge_result(session_id, at, monitoring_status="running"):
    edge_store.write_session_file(session_id, "result.json", {
        "session_id": session_id,
        "camera_id": "CAM-1",
        "captured_at": at,
        "monitoring_status": monitoring_status,
        "result_map": {
            "S01": {"concentration": 92, "interaction": 0, "status": "focused"},
            "S02": {"concentration": 40, "interaction": 2, "status": "drowsy"},
        },
    })


def order(camera_id, session_id, status):
    edge_store.write(edge_store.ROOT / "camera_sessions" / f"{camera_id}.json", {"session_id": session_id, "status": status})


def test_live_results_reach_only_the_lesson_s_teacher_document_and_stop_after_the_final_one(db, edge_files):
    db.document("sessions/s1").set({"class_id": "c1", "teacher_id": "t1", "status": "running"})
    order("CAM-1", "s1", "running")
    edge_result("s1", T0)
    (edge_store.ROOT / "sessions" / "s1" / "alerts.jsonl").write_text(
        json.dumps({"id": "a1", "session_id": "s1", "seat_id": "S02", "type": "head_drop", "start_sec": 60.0,
                    "duration_sec": 6.0}) + "\n", encoding="utf-8")
    sync = live_sync.LiveSync()

    assert sync.step() == 1
    live = db.docs["session_live/s1"]
    assert live["teacher_id"] == "t1" and live["session_status"] == "running"
    assert live["seats"] == {"S01": {"status": "focused", "concentration": 92, "avg_concentration": None},
                             "S02": {"status": "drowsy", "concentration": 40, "avg_concentration": None}}
    assert "student_id" not in json.dumps(live, default=str)  # app ghép ghế với học sinh qua map ghế của tiết
    assert live["alerts"][0]["type"] == "head_drop" and live["alert_count"] == 1

    assert sync.step() == 0  # camera AI chưa ghi kết quả mới: không ghi lại
    edge_result("s1", T0 + timedelta(seconds=30))
    assert sync.step() == 1

    order("CAM-1", "s1", "completed")  # web kết thúc tiết, camera AI chốt
    edge_result("s1", T0 + timedelta(seconds=40), monitoring_status="completed")
    assert sync.step() == 1
    assert db.docs["session_live/s1"]["session_status"] == "completed"
    assert sync.step() == 0


def test_history_keeps_every_result_across_a_restart_and_seats_carry_the_whole_lesson_score(db, edge_files):
    db.document("sessions/s1").set({"class_id": "c1", "teacher_id": "t1", "status": "running"})
    order("CAM-1", "s1", "running")
    edge_store.write_session_file("s1", "result.json", {"captured_at": T0, "monitoring_status": "running", "result_map": {}})
    sync = live_sync.LiveSync()
    assert sync.step() == 1
    assert db.docs["session_live/s1"]["history"] == []  # đầu tiết camera AI chưa thấy ai

    first, second = T0 + timedelta(seconds=30), T0 + timedelta(seconds=60)
    edge_result("s1", first)
    sync.step()
    order("CAM-1", "s1", "paused")  # đổi trạng thái, cùng kết quả: không thêm mốc
    sync.step()
    order("CAM-1", "s1", "running")
    edge_result("s1", second)
    window = {"run": "0" * 8, "seq": 0, "start_sec": 0, "end_sec": 30, "captured_at": second.isoformat(), "seats": {
        "S02": {"normal_sec": 15, "slumping_sec": 0, "head_drop_sec": 5, "last_seen_sec": 30, "last_state": "head_drop"}}}
    (edge_store.ROOT / "sessions" / "s1" / "windows.jsonl").write_text(json.dumps(window) + "\n", encoding="utf-8")
    live_sync.LiveSync().step()  # backend khởi động lại giữa tiết

    live = db.docs["session_live/s1"]
    assert live["history"] == [
        {"at": at, "focused": ["S01"], "drowsy": ["S02"], "scores": {"S01": 92, "S02": 40}} for at in (first, second)
    ]  # điểm từng mốc: biểu đồ tập trung của từng em trên app giáo viên
    assert live["seats"]["S02"]["avg_concentration"] == 75 and live["seats"]["S02"]["concentration"] == 40


def test_lessons_never_seen_live_are_not_copied_after_a_restart(db, edge_files):
    db.document("sessions/old").set({"class_id": "c1", "teacher_id": "t1", "status": "completed"})
    order("CAM-1", "old", "completed")
    edge_result("old", T0, monitoring_status="completed")
    assert live_sync.LiveSync().step() == 0
    assert "session_live/old" not in db.docs


def test_deleting_a_lesson_deletes_its_live_document(db, edge_files):
    db.document("sessions/s1").set({"class_id": "c1", "teacher_id": "t1", "status": "completed"})
    db.document("session_live/s1").set({"teacher_id": "t1"})
    assert monitoring_service.delete_session("s1") is None
    assert "session_live/s1" not in db.docs
