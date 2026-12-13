"""API giám sát và báo cáo của web admin trên hợp đồng với edge node (camera-ai/docs/web_admin_integration.md):
bắt đầu, tạm dừng, kết thúc tiết; xem trực tiếp; xử lý cảnh báo; báo cáo theo học sinh. Edge node chạy cùng máy,
trao đổi qua file trong edge-data/ (fixture edge_files)."""

from datetime import datetime, timedelta, timezone

import pytest

from conftest import TOKENS
from services import monitoring_service

NOW = datetime(2026, 10, 5, 2, 0, tzinfo=timezone.utc)
HEARTBEAT = "edge_nodes/CAM-1.json"


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(monitoring_service, "utc_now", lambda: NOW)


@pytest.fixture
def heartbeat(edge_files):
    """Ghi heartbeat của edge node CAM-1 như camera AI ghi (camera-ai/src/sync/local_store.py)."""

    def write(age_sec=5, **fields):
        data = {"online": True, "status": "idle", "session_id": None, "fps": 0.0, "camera_ok": None}
        data["last_frame_at"] = None
        edge_files.write(HEARTBEAT, {**data, "updated_at": NOW - timedelta(seconds=age_sec), **fields})

    return write


def seed(db, heartbeat=None, *, edge_age_sec=5):
    """Lớp 2x2 có An ngồi S01, ô ghế đã vẽ cho camera CAM-1 của lớp, tiết s1 đã lên lịch, edge node của lớp gửi
    heartbeat edge_age_sec giây trước."""
    db.document("seat_regions/CAM-1").set(
        {"class_id": "c1", "image_width": 1280, "image_height": 720, "seats": {"S01": [0, 0, 400, 400]}}
    )
    db.document("classes/c1").set({
        "class_name": "11B2",
        "camera_id": "CAM-1",
        "row_count": 2,
        "column_count": 2,
        "seat_map": {
            "S01": {"seat_id": "S01", "row": 1, "column": 1, "student_id": "st1", "status": "occupied"},
            "S02": {"seat_id": "S02", "row": 1, "column": 2, "student_id": None, "status": "empty"},
        },
    })
    db.document("students/st1").set({"full_name": "Nguyễn Văn An", "parent_phone": "0900000000"})
    db.document("sessions/s1").set(
        {"class_id": "c1", "teacher_id": "t1", "subject": "Toán", "end_time": "07:45", "status": "scheduled"}
    )
    if heartbeat is not None:
        heartbeat(edge_age_sec)


def set_status(client, headers, status, session_id="s1", **extra):
    return client.put(f"/api/admin/schedules/{session_id}/status", json={"status": status, **extra}, headers=headers)


@pytest.mark.parametrize("method, url", [
    ("get", "/api/admin/dashboard-stats"),
    ("get", "/api/v1/evaluations/classes-overview"),
    ("get", "/api/v1/evaluations/classes/c1/details"),
    ("get", "/api/v1/students"),
    ("delete", "/api/v1/students/st1"),
    ("get", "/api/admin/schedules/s1/monitoring"),
    ("get", "/api/admin/schedules/s1/seats"),
    ("put", "/api/admin/schedules/s1/alerts/a1"),
    ("put", "/api/admin/schedules/s1/status"),
    ("get", "/api/v1/reports"),
    ("post", "/api/v1/reports"),
    ("put", "/api/v1/students/st1/reports/r1"),
    ("delete", "/api/v1/students/st1/reports/r1"),
])
def test_monitoring_and_report_endpoints_need_an_admin(client, db, method, url):
    seed(db)
    TOKENS["teacher-token"] = {"uid": "t1"}  # đăng nhập được nhưng không có admins/t1
    assert getattr(client, method)(url).status_code == 401
    assert getattr(client, method)(url, headers={"Authorization": "Bearer teacher-token"}).status_code == 403
    assert client.options(url).status_code == 200  # preflight CORS không cần token
    assert "is_active" not in db.docs["students/st1"]


def test_a_new_class_gets_the_seat_ids_the_edge_node_uses_on_first_load(client, db, admin):
    db.document("classes/c9").set({"class_name": "10A1", "row_count": 2, "column_count": 3, "seat_map": {}})
    response = client.get("/api/admin/classes/c9/seats", headers=admin)
    assert response.status_code == 200
    seats = [(seat["seat_id"], seat["row"], seat["column"]) for seat in response.get_json()["data"]]
    assert seats == [
        (monitoring_service.seat_id(row, column, 3), row, column) for row in (1, 2) for column in (1, 2, 3)
    ]
    assert seats[0][0] == "S01" and seats[-1][0] == "S06"


def test_start_freezes_the_seat_plan_and_completion_keeps_the_timetable(client, db, admin, heartbeat, edge_files):
    seed(db, heartbeat)
    response = set_status(client, admin, "running")
    assert response.status_code == 200, response.get_json()
    session = db.docs["sessions/s1"]
    assert session["status"] == "running" and isinstance(session["started_at"], datetime)
    assert session["camera_id"] == "CAM-1"  # camera của lớp lúc bắt đầu, theo sơ đồ đã chốt
    # monitored_student của sơ đồ đã chốt: subcollection cho web, và map ghế ở session_seats cho app giáo viên (không
    # trong document tiết: phụ huynh đọc được document tiết). Camera AI không đọc Firestore, chỉ nhận file bên dưới
    assert db.docs["sessions/s1/monitored_students/S01"] == {"student_id": "st1", "row": 1, "column": 1}
    assert [path for path in db.docs if "/monitored_students/" in path] == ["sessions/s1/monitored_students/S01"]
    assert db.docs["session_seats/s1"]["monitored_students"]["S01"]["student_id"] == "st1"
    assert "monitored_students" not in session
    # Tiết giao cho camera AI cùng máy: sơ đồ và ô ghế chốt lúc bắt đầu, không có mã học sinh
    order = edge_files.read("camera_sessions/CAM-1.json")
    assert order == {
        "session_id": "s1",
        "status": "running",
        "class_id": "c1",
        "row_count": 2,
        "column_count": 2,
        "seat_regions": {"image_width": 1280, "image_height": 720, "seats": {"S01": [0, 0, 400, 400]}},
    }

    # Đổi chỗ sau khi tiết bắt đầu: sơ đồ của tiết vẫn theo bản chốt
    seat_map = db.docs["classes/c1"]["seat_map"]
    db.document("classes/c1").update({"seat_map": {**seat_map, "S01": {**seat_map["S01"], "student_id": None}}})
    plan = client.get("/api/admin/schedules/s1/seats", headers=admin).get_json()["data"]
    assert (plan["row_count"], plan["column_count"]) == (2, 2)
    assert [(s["seat_id"], s["row"], s["column"], s["student_name"]) for s in plan["seats"]] == [
        ("S01", 1, 1, "Nguyễn Văn An"),
        ("S02", 1, 2, ""),
        ("S03", 2, 1, ""),
        ("S04", 2, 2, ""),
    ]

    assert set_status(client, admin, "paused").status_code == 200
    assert edge_files.read("camera_sessions/CAM-1.json")["status"] == "paused"
    assert set_status(client, admin, "running").status_code == 200  # tiếp tục: không kiểm tra lại
    assert db.docs["sessions/s1"]["started_at"] == session["started_at"]
    assert set_status(client, admin, "completed").status_code == 200
    assert edge_files.read("camera_sessions/CAM-1.json") == {**order, "status": "completed"}
    session = db.docs["sessions/s1"]
    assert session["status"] == "completed" and isinstance(session["ended_at"], datetime)
    assert session["end_time"] == "07:45"
    assert set_status(client, admin, "running").status_code == 409


def test_recurring_lessons_keep_their_timetable_times(client, db, admin):
    """Lịch lặp theo thứ trong tuần: mỗi tiết có giờ theo tiết (tự kết thúc tiết bị quên cần end_time)."""
    seed(db)
    db.document("teachers/t1").set({"full_name": "Cô Lan"})
    body = {
        "class_id": "c1",
        "teacher_id": "t1",
        "subject": "Toán",
        "session_date": "2026-11-02",  # thứ Hai
        "repeat_count": 3,
        "room": "301",
        "day_configs": {"1": {"shift": "morning", "period": 2}, "3": {"shift": "afternoon", "period": 1}},
    }
    response = client.post("/api/admin/schedules", json=body, headers=admin)
    assert response.status_code == 201, response.get_json()
    created = [data for path, data in db.docs.items() if path.count("/") == 1 and path.startswith("sessions/")]
    created = [data for data in created if data.get("created_at")]  # bỏ tiết s1 của seed
    vn = timezone(timedelta(hours=7))

    def at(day, hour=0, minute=0):
        return datetime(2026, 11, day, hour, minute, tzinfo=vn)

    # Ngày giờ lưu dạng Timestamp giờ Việt Nam (session_date là 00:00 của ngày học), như web ghi từ 27/11/2026
    assert sorted((s["session_date"], s["start_time"], s["end_time"], s["status"]) for s in created) == [
        (at(2), at(2, 7, 55), at(2, 8, 40), "scheduled"),  # thứ Hai, sáng tiết 2
        (at(4), at(4, 13, 0), at(4, 13, 45), "scheduled"),  # thứ Tư, chiều tiết 1
        (at(9), at(9, 7, 55), at(9, 8, 40), "scheduled"),
    ]
    assert not any("day_of_week" in session for session in created)  # field cũ, sơ đồ đã chốt bỏ
    listed = client.get("/api/admin/schedules", headers=admin).get_json()["data"]
    assert sorted((s["session_date"], s["start_time"], s["end_time"]) for s in listed if s["id"] != "s1") == [
        ("2026-11-02", "07:55", "08:40"),  # web vẫn nhận chuỗi giờ Việt Nam
        ("2026-11-04", "13:00", "13:45"),
        ("2026-11-09", "07:55", "08:40"),
    ]

    # Đổi ngày: giờ bắt đầu, kết thúc chuyển theo ngày mới; đổi giờ: cùng ngày
    first = next(path.split("/")[1] for path, data in db.docs.items() if data.get("start_time") == at(2, 7, 55))
    assert client.put(f"/api/admin/schedules/{first}", json={"session_date": "2026-11-03"}, headers=admin).status_code == 200
    assert client.put(f"/api/admin/schedules/{first}", json={"start_time": "09:00", "end_time": "09:45"}, headers=admin).status_code == 200
    moved = db.docs[f"sessions/{first}"]
    assert (moved["session_date"], moved["start_time"], moved["end_time"]) == (at(3), at(3, 9, 0), at(3, 9, 45))
    # Chỉ sửa giờ kết thúc (vd tiết kết thúc sớm): giờ bắt đầu giữ đúng giờ Việt Nam, không thành giờ UTC.
    # Firestore thật trả Timestamp theo UTC
    for key in ("session_date", "start_time", "end_time"):
        db.docs[f"sessions/{first}"][key] = db.docs[f"sessions/{first}"][key].astimezone(timezone.utc)
    assert client.put(f"/api/admin/schedules/{first}", json={"end_time": "09:30"}, headers=admin).status_code == 200
    moved = db.docs[f"sessions/{first}"]
    assert (moved["start_time"], moved["end_time"]) == (at(3, 9, 0), at(3, 9, 30))


@pytest.mark.parametrize("change, code", [
    (lambda db, heartbeat, root: db.document("classes/c1").update({"row_count": 0}), "no_seat_plan"),
    (lambda db, heartbeat, root: db.document("classes/c1").update({"column_count": 51}), "no_seat_plan"),
    (lambda db, heartbeat, root: db.document("classes/c1").delete(), "no_seat_plan"),
    (lambda db, heartbeat, root: heartbeat(91), "edge_offline"),  # quá EDGE_STALE_SEC
    (lambda db, heartbeat, root: heartbeat(online=False), "edge_offline"),
    (lambda db, heartbeat, root: (root / HEARTBEAT).unlink(), "edge_offline"),
    (lambda db, heartbeat, root: db.document("sessions/s0").set({"class_id": "c1", "status": "paused"}), "class_busy"),
    (lambda db, heartbeat, root: db.document("seat_regions/CAM-1").delete(), "no_seat_regions"),
    # ô ghế vẽ cho lớp cũ của camera
    (lambda db, heartbeat, root: db.document("seat_regions/CAM-1").update({"class_id": "c9"}), "no_seat_regions"),
])
def test_start_is_refused_with_a_reason(client, db, admin, heartbeat, edge_files, change, code):
    seed(db, heartbeat)
    change(db, heartbeat, edge_files.root)
    response = set_status(client, admin, "running")
    assert response.status_code == 409
    assert response.get_json()["code"] == code
    assert db.docs["sessions/s1"]["status"] == "scheduled"
    assert not any("/monitored_students/" in path for path in db.docs)
    assert edge_files.read("camera_sessions/CAM-1.json") is None  # camera AI không nhận tiết


def test_force_starts_without_an_online_edge_node_but_never_without_a_seat_plan(client, db, admin, edge_files):
    seed(db, edge_age_sec=None)
    db.document("seat_regions/CAM-1").delete()
    assert set_status(client, admin, "running", force=True).get_json()["code"] == "no_seat_regions"
    seed(db, edge_age_sec=None)
    assert set_status(client, admin, "running", force=True).status_code == 200
    assert edge_files.read("camera_sessions/CAM-1.json")["status"] == "running"  # camera AI nhận tiết khi chạy lại
    db.document("sessions/s2").set({"class_id": "c2", "status": "scheduled"})
    assert set_status(client, admin, "running", session_id="s2", force=True).get_json()["code"] == "no_seat_plan"


def test_live_view_and_dashboard_show_the_edge_output_and_alerts_can_be_handled(
    client, db, admin, heartbeat, edge_files
):
    seed(db, heartbeat)
    set_status(client, admin, "running")
    # Các file edge node ghi (camera-ai/src/privacy/session_output.py, alert_event.py, sync/local_store.py)
    heartbeat(status="monitoring", session_id="s1", fps=4.5, camera_ok=True)
    edge_files.write("sessions/s1/result.json", {
        "session_id": "s1",
        "camera_id": "CAM-1",
        "captured_at": NOW,
        "monitoring_status": "running",
        "result_map": {"S01": {"concentration": 40, "interaction": 0, "status": "drowsy"}},
    })
    alert = {"session_id": "s1", "seat_id": "S01", "type": "head_drop", "duration_sec": 8.0}
    edge_files.append("sessions/s1/alerts.jsonl", *[{"id": f"a{i}", **alert, "start_sec": i * 10.0} for i in range(25)])

    data = client.get("/api/admin/schedules/s1/monitoring", headers=admin).get_json()["data"]
    assert data["session"]["status"] == "running"
    assert (data["edge"]["camera_id"], data["edge"]["online"], data["edge"]["status"]) == ("CAM-1", True, "monitoring")
    assert data["result"]["result_map"]["S01"] == {"concentration": 40, "interaction": 0, "status": "drowsy"}
    assert data["result"]["captured_at"] == NOW.isoformat()
    assert data["history"] == []  # live_sync chưa chép mốc nào
    assert [alert["id"] for alert in data["alerts"]] == [f"a{i}" for i in range(24, 4, -1)]  # 20 cảnh báo mới nhất
    # Các mốc 30 s: cùng lịch sử app giáo viên đọc ở session_live
    db.document("session_live/s1").set({"history": [{"at": NOW, "drowsy": ["S01"], "scores": {"S01": 40}}]})
    history = client.get("/api/admin/schedules/s1/monitoring", headers=admin).get_json()["data"]["history"]
    assert history == [{"at": NOW.isoformat(), "drowsy": ["S01"], "scores": {"S01": 40}}]

    def handle(alert_id, status):
        return client.put(f"/api/admin/schedules/s1/alerts/{alert_id}", json={"status": status}, headers=admin)

    assert handle("a24", "acknowledged").status_code == 200
    alert = client.get("/api/admin/schedules/s1/monitoring", headers=admin).get_json()["data"]["alerts"][0]
    assert (alert["id"], alert["status"], alert["handled_by"]) == ("a24", "acknowledged", "admin-1")
    assert alert["handled_at"] == NOW.isoformat()
    assert len(edge_files.lines("sessions/s1/alerts.jsonl")) == 25  # file của camera AI giữ nguyên
    assert handle("a24", "open").status_code == 400
    assert handle("x", "dismissed").status_code == 404
    assert client.get("/api/admin/schedules/x/monitoring", headers=admin).status_code == 404

    dashboard = client.get("/api/admin/dashboard-stats", headers=admin).get_json()
    assert dashboard["active_sessions"] == [
        {"id": "s1", "class_name": "11B2", "teacher": "Giáo viên", "students": 1, "status": "Đang giám sát"}
    ]
    assert [(a["title"], a["description"], a["handled"]) for a in dashboard["alerts"][:2]] == [
        ("Cúi đầu kéo dài", "11B2 · ghế S01 · phút 5", True),
        ("Cúi đầu kéo dài", "11B2 · ghế S01 · phút 4", False),
    ]
    assert dashboard["system_status"]["monitoring"] == "1/1 camera AI trực tuyến"
    assert [a["title"] for a in dashboard["activities"]] == ["Bắt đầu giám sát"]


def test_reports_weight_by_observed_time_and_follow_each_sessions_roster(client, db, admin, edge_files):
    seed(db)
    db.document("students/st2").set({"full_name": "Trần Thị Bình"})
    # s1: An ở S01. s2: chốt khi Bình ngồi S01 và An chuyển sang S02.
    db.document("sessions/s1").update({"status": "completed"})
    db.document("sessions/s1/monitored_students/S01").set({"student_id": "st1", "row": 1, "column": 1})
    db.document("sessions/s2").set({"class_id": "c1", "subject": "Toán", "status": "completed"})
    db.document("sessions/s2/monitored_students/S01").set({"student_id": "st2", "row": 1, "column": 1})
    db.document("sessions/s2/monitored_students/S02").set({"student_id": "st1", "row": 1, "column": 2})

    def evaluations(session_id, *seats):
        edge_files.write(f"sessions/{session_id}/evaluations.json", {
            seat_id: {
                "session_id": session_id,
                "seat_id": seat_id,
                "captured_at": NOW,
                "concentration": score,
                "avg_concentration": score,
                "distraction": 0,
                "observed_sec": observed_sec,
            }
            for seat_id, score, observed_sec in seats
        })

    # s1: An 40 phút, người đi ngang qua S03 (không tính). s2: Bình; An 20 phút; S04 chưa xếp học sinh.
    evaluations("s1", ("S01", 90, 2400), ("S03", 20, 30))
    evaluations("s2", ("S01", 60, 2400), ("S02", 60, 1200), ("S04", 75, 600))

    detail = client.get("/api/v1/evaluations/classes/c1/details", headers=admin).get_json()["data"]
    assert (detail["class_name"], detail["subject"]) == ("11B2", "Toán")
    assert [(s["name"], s["attention_score"], s["status"]) for s in detail["students"]] == [
        ("Nguyễn Văn An", 80.0, "good"),  # (90 * 2400 + 60 * 1200) / 3600
        ("Trần Thị Bình", 60.0, "attention"),
        ("Ghế S04 (chưa xếp học sinh)", 75.0, "stable"),
    ]
    assert client.get("/api/v1/evaluations/classes/x/details", headers=admin).status_code == 404

    overview = client.get("/api/v1/evaluations/classes-overview", headers=admin).get_json()["data"]
    assert [(c["id"], c["name"], c["students"], c["attention"], c["status"]) for c in overview] == [
        ("c1", "11B2", 3, 71.7, "stable")
    ]

    concentration = client.get("/api/admin/dashboard-stats", headers=admin).get_json()["concentration"]
    assert concentration == {"high": 25.0, "medium": 25.0, "low": 50.0, "avg_score": 72.3, "has_data": True}
