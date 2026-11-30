"""Trang camera: URL RTSP (có mật khẩu) admin nhập không lên Firestore, chỉ nằm trong file
edge-data/cameras/{camera}.json trên máy chạy cả web và camera AI, và API không bao giờ trả về; tình trạng camera
lấy từ heartbeat camera AI ghi (edge-data/edge_nodes/{camera_id}.json)."""

import os
import stat
from datetime import datetime, timedelta, timezone

import pytest

from routes import camera_routes
from services import monitoring_service

NOW = datetime(2026, 10, 5, 2, 0, tzinfo=timezone.utc)
SECRET_URL = "rtsp://admin:matkhau@192.168.1.103:554/stream"
CONFIG = "cameras/Camera 201.json"


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(monitoring_service, "utc_now", lambda: NOW)


def heartbeat(edge_files, camera_id, *, age_sec):
    edge_files.write(f"edge_nodes/{camera_id}.json", {
        "online": True,
        "status": "monitoring",
        "session_id": "s1",
        "fps": 4.8,
        "camera_ok": True,
        "last_frame_at": NOW,
        "updated_at": NOW - timedelta(seconds=age_sec),
    })


CAMERA = {
    "room_name": "P201",
    "camera_name": "Camera 201",
    "class_id": "c1",
    "ip_address": "192.168.1.103",
    "rtsp_port": "554",
    "stream_path": "/Streaming/Channels/101",
    "username": "admin",
    "password": "m@t:khau/#1",
}


URL = "/api/admin/cameras/Camera%20201"


def test_rtsp_url_of_an_added_camera_lives_only_in_a_file_on_this_machine(client, db, admin, edge_files):
    db.document("classes/c1").set({"class_name": "11B2"})
    db.document("camera_configs/Camera 201").set({"source": SECRET_URL})  # camera từng thêm khi URL nằm trên Firestore
    db.document("cameras/p202").set({  # dữ liệu mẫu theo sơ đồ cũ, còn rtsp_url
        "camera_name": "Camera P202",
        "room_name": "P202",
        "ip_address": "192.168.1.104",
        "rtsp_port": "554",
        "rtsp_url": SECRET_URL,
    })
    created = client.post("/api/admin/cameras", json={**CAMERA, "rtsp_url": SECRET_URL}, headers=admin)
    assert created.status_code == 201, created.get_json()
    assert "khau" not in created.get_data(as_text=True)

    # Mật khẩu mã hóa %: @ : / # không làm camera AI đọc sai host hay lọt vào log của nó
    source = "rtsp://admin:m%40t%3Akhau%2F%231@192.168.1.103:554/Streaming/Channels/101"
    assert edge_files.read(CONFIG) == {"angle_type": "frontal", "source": source}
    if os.name == "posix":  # chỉ chủ tài khoản đọc được; Windows bỏ qua mode, dùng ACL (camera-ai/src/sync/README.md)
        assert stat.S_IMODE((edge_files.root / CONFIG).stat().st_mode) == 0o600
    assert "t%3Akhau" not in str(db.docs) and "t:khau" not in str(db.docs)  # không lên Firestore
    assert "camera_configs/Camera 201" not in db.docs  # mật khẩu cũ trên Firestore bị xóa
    camera = db.docs["cameras/Camera 201"]
    assert (camera["camera_name"], camera["room_name"], camera["ip_address"], camera["rtsp_port"]) == (
        "Camera 201",
        "P201",
        "192.168.1.103",
        "554",
    )
    assert "rtsp_url" not in camera and db.docs["classes/c1"]["camera_id"] == "Camera 201"

    listed = client.get("/api/admin/cameras", headers=admin)
    assert listed.status_code == 200
    assert "khau" not in listed.get_data(as_text=True) and "matkhau" not in listed.get_data(as_text=True)
    assert all("rtsp_url" not in doc for path, doc in db.docs.items() if path.startswith("cameras/"))
    cameras = {camera["camera_id"]: camera for camera in listed.get_json()["cameras"]}
    assert (cameras["Camera 201"]["configured"], cameras["Camera 201"]["class_name"]) == (True, "11B2")
    assert cameras["Camera 201"]["angle_type"] == "frontal"  # mặc định: camera phía trước lớp
    assert (cameras["p202"]["name"], cameras["p202"]["configured"]) == ("Camera P202", False)

    assert client.delete(URL, headers=admin).status_code == 200
    assert edge_files.read(CONFIG) is None and "cameras/Camera 201" not in db.docs
    assert "camera_id" not in db.docs["classes/c1"]  # camera AI dừng edge node của camera trong 30 giây
    assert client.delete(URL, headers=admin).status_code == 404

    for url in ("/api/admin/cameras/test-connection", "/api/admin/cameras/p201/configure"):
        assert client.post(url, json={"rtsp_url": "file:///etc/passwd"}, headers=admin).status_code in (404, 405)
        assert client.put(url, json={}, headers=admin).status_code in (404, 405)


def test_camera_form_rejects_injected_urls_and_a_second_camera_per_name_class_or_room(client, db, admin, edge_files):
    db.document("classes/c1").set({"class_name": "11B2"})
    db.document("classes/c2").set({"class_name": "11B3"})
    for bad, status in (
        ({"ip_address": "evil@192.168.1.103"}, 400),  # chèn user:pass@ hay host khác vào URL
        ({"ip_address": "192.168.1.103/x"}, 400),
        ({"rtsp_port": "70000"}, 400),
        ({"stream_path": "/a b"}, 400),
        ({"camera_name": "a/b"}, 400),
        ({"camera_name": "..\\a"}, 400),  # tên camera là tên file trên máy: không thoát khỏi edge-data/
        ({"camera_name": "Cam:1"}, 400),
        ({"camera_name": "CON"}, 400),
        ({"class_id": ""}, 400),
        ({"class_id": "missing"}, 404),
        ({"room_name": ""}, 400),
    ):
        assert client.post("/api/admin/cameras", json={**CAMERA, **bad}, headers=admin).status_code == status, bad
    assert not any(path.startswith("cameras/") for path in db.docs) and edge_files.files() == []
    assert "camera_id" not in db.docs["classes/c1"]

    assert client.post("/api/admin/cameras", json=CAMERA, headers=admin).status_code == 201
    for duplicate in (
        {"room_name": "P202"},  # tên camera đã dùng
        {"camera_name": "Camera 202", "room_name": "P202"},  # 2 camera AI cùng ghi kết quả tiết của lớp c1
        {"camera_name": "Camera 202", "class_id": "c2"},  # phòng P201 đã có camera
    ):
        assert client.post("/api/admin/cameras", json={**CAMERA, **duplicate}, headers=admin).status_code == 409


def test_editing_a_camera_keeps_its_stream_path_and_account_unless_retyped_or_moved(client, db, admin, edge_files):
    for class_id, name in (("c1", "11B2"), ("c2", "11B3"), ("c3", "12A1")):
        db.document(f"classes/{class_id}").set({"class_name": name})
    assert client.post("/api/admin/cameras", json=CAMERA, headers=admin).status_code == 201
    other = {**CAMERA, "room_name": "P202", "camera_name": "Camera 202", "class_id": "c3"}
    assert client.post("/api/admin/cameras", json=other, headers=admin).status_code == 201
    url = URL

    edit = {"class_id": "c2", "ip_address": "192.168.1.103", "rtsp_port": "554", "username": "", "password": ""}
    edited = client.put(url, json={**edit, "stream_path": ""}, headers=admin)
    assert edited.status_code == 200, edited.get_json()
    assert "khau" not in edited.get_data(as_text=True)
    kept = "rtsp://admin:m%40t%3Akhau%2F%231@192.168.1.103:554/Streaming/Channels/101"
    assert edge_files.read(CONFIG)["source"] == kept
    # Lớp cũ bỏ camera, lớp mới nhận camera: mỗi camera theo dõi đúng một lớp
    assert ("camera_id" not in db.docs["classes/c1"], db.docs["classes/c2"]["camera_id"]) == (True, "Camera 201")

    # Đổi IP hoặc cổng mà để trống tài khoản: tài khoản đã lưu không được gửi tới máy khác
    for moved in ({"ip_address": "192.168.1.120"}, {"rtsp_port": "8554"}):
        assert client.put(url, json={**edit, **moved}, headers=admin).status_code == 400, moved
    assert edge_files.read(CONFIG)["source"] == kept

    # Nhập tài khoản hoặc mật khẩu: thay cả hai; đường dẫn có ?query (Dahua) được giữ khi để trống lần sau
    edit = {**edit, "ip_address": "192.168.1.120", "rtsp_port": "8554"}
    retyped = {**edit, "stream_path": "/cam/realmonitor?channel=1&subtype=0", "username": "xem", "password": "p@ss"}
    assert client.put(url, json=retyped, headers=admin).status_code == 200
    assert client.put(url, json=edit, headers=admin).status_code == 200
    expected = "rtsp://xem:p%40ss@192.168.1.120:8554/cam/realmonitor?channel=1&subtype=0"
    assert edge_files.read(CONFIG)["source"] == expected
    camera = db.docs["cameras/Camera 201"]
    assert (camera["room_name"], camera["ip_address"], camera["rtsp_port"]) == ("P201", "192.168.1.120", "8554")

    # Góc đặt camera: để trống thì giữ góc đã lưu; lớp đang có tiết thì không đổi góc (camera AI sẽ chạy lại)
    assert client.put(url, json={**edit, "angle_type": "top_down"}, headers=admin).status_code == 200
    assert client.put(url, json=edit, headers=admin).status_code == 200
    assert db.docs["cameras/Camera 201"]["angle_type"] == edge_files.read(CONFIG)["angle_type"] == "top_down"
    db.document("sessions/s1").set({"class_id": "c2", "status": "running"})
    assert client.put(url, json={**edit, "angle_type": "frontal"}, headers=admin).status_code == 409
    assert client.put(url, json=edit, headers=admin).status_code == 200  # không đổi góc: vẫn sửa được
    assert db.docs["cameras/Camera 201"]["angle_type"] == "top_down"

    for bad, status in (
        ({"class_id": "c3"}, 409),  # lớp của Camera 202
        ({"class_id": "missing"}, 404),
        ({"class_id": ""}, 400),
        ({"ip_address": "evil@192.168.1.103"}, 400),
        ({"rtsp_port": "0"}, 400),
        ({"angle_type": "side"}, 400),
    ):
        assert client.put(url, json={**edit, **bad}, headers=admin).status_code == status, bad
    assert edge_files.read(CONFIG)["source"] == expected
    assert client.put("/api/admin/cameras/missing", json=edit, headers=admin).status_code == 404
    assert client.put(url, json=edit).status_code == 401


def test_a_camera_saved_while_urls_were_on_firestore_moves_its_url_to_this_machine(client, db, admin, edge_files):
    db.document("classes/c1").set({"class_name": "11B2", "camera_id": "Camera 201"})
    db.document("cameras/Camera 201").set({"camera_name": "Camera 201", "room_name": "P201", "angle_type": "top_down"})
    db.document("camera_configs/Camera 201").set({"source": SECRET_URL, "updated_by": "admin-1"})

    edit = {"class_id": "c1", "ip_address": "192.168.1.103", "rtsp_port": "554", "stream_path": "", "username": ""}
    assert client.put(URL, json=edit, headers=admin).status_code == 200  # không phải nhập lại mật khẩu
    assert edge_files.read(CONFIG) == {"angle_type": "top_down", "source": SECRET_URL}
    assert "camera_configs/Camera 201" not in db.docs  # mật khẩu không còn trên Firestore


class FakeLiveCamera:
    """LiveCamera giả: trả lần lượt các JPEG cho trước, rồi None (camera mất hình)."""

    def __init__(self, frames, on_frame=None):
        self.frames, self.on_frame, self.closed = list(frames), on_frame, False

    def frame_jpeg(self):
        if self.on_frame:
            self.on_frame()
        return self.frames.pop(0) if self.frames else None

    def close(self):
        self.closed = True


def test_live_view_has_the_snapshot_limits_and_works_during_a_lesson(client, db, admin, monkeypatch, edge_files):
    monkeypatch.delenv("CAMERA_SNAPSHOT", raising=False)
    monkeypatch.setattr(camera_routes, "LIVE_FPS", 1000)  # test không phải chờ nhịp 5 khung/giây
    db.document("classes/c1").set({"class_name": "11B2"})
    assert client.post("/api/admin/cameras", json=CAMERA, headers=admin).status_code == 201
    url = f"{URL}/live"
    cameras, opened = [], []

    def open_live(frames):
        def opener(source):
            opened.append(source)
            cameras.append(FakeLiveCamera(frames))
            return cameras[-1]
        return opener

    monkeypatch.setattr(camera_routes, "open_live", open_live([b"\xff\xd8one", b"\xff\xd8two"]))
    assert client.get(url, headers=admin).status_code == 404 and opened == []  # tắt mặc định

    monkeypatch.setenv("CAMERA_SNAPSHOT", "1")
    assert client.get(url).status_code == 401
    live = client.get(url, headers=admin)
    assert (live.status_code, live.mimetype, live.headers["Cache-Control"]) == (200, "multipart/x-mixed-replace", "no-store")
    part = b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: 5\r\n\r\n"
    assert live.data == part + b"\xff\xd8one\r\n" + part + b"\xff\xd8two\r\n"
    assert cameras[-1].closed  # camera mất hình: luồng dừng, camera đóng
    assert opened == [edge_files.read(CONFIG)["source"]]

    # Trong giờ học vẫn xem được (trưởng nhóm quyết định 30/11/2026, checklist §3.14)
    db.document("sessions/s1").set({"class_id": "c1", "status": "running"})
    monkeypatch.setattr(camera_routes, "open_live", open_live([b"\xff\xd8one"] * 3))
    live = client.get(url, headers=admin)
    assert live.status_code == 200 and live.data.count(b"--frame") == 3 and cameras[-1].closed

    monkeypatch.setattr(camera_routes, "open_live", lambda source: None)
    assert client.get(url, headers=admin).status_code == 502  # không mở được camera


def test_camera_snapshot_is_off_by_default_and_admin_only(
    client, db, admin, monkeypatch, edge_files
):
    monkeypatch.delenv("CAMERA_SNAPSHOT", raising=False)
    db.document("classes/c1").set({"class_name": "11B2"})
    assert client.post("/api/admin/cameras", json=CAMERA, headers=admin).status_code == 201
    url = f"{URL}/snapshot"
    opened = []
    monkeypatch.setattr(camera_routes, "grab_jpeg", lambda source: opened.append(source) or b"\xff\xd8jpeg")

    def listed():
        return client.get("/api/admin/cameras", headers=admin).get_json()["cameras"][0]["snapshot"]

    assert client.get(url, headers=admin).status_code == 404 and listed() is False and opened == []

    monkeypatch.setenv("CAMERA_SNAPSHOT", "1")
    assert listed() is True
    assert client.get(url).status_code == 401
    shot = client.get(url, headers=admin)
    assert (shot.status_code, shot.mimetype, shot.data) == (200, "image/jpeg", b"\xff\xd8jpeg")
    assert shot.headers["Cache-Control"] == "no-store"
    assert opened == [edge_files.read(CONFIG)["source"]]
    assert client.get("/api/admin/cameras/missing/snapshot", headers=admin).status_code == 404

    db.document("sessions/s1").set({"class_id": "c1", "status": "paused"})
    assert client.get(url, headers=admin).status_code == 200 and len(opened) == 2  # trong giờ học vẫn xem được

    db.document("sessions/s1").set({"class_id": "c1", "status": "completed"})
    monkeypatch.setattr(camera_routes, "grab_jpeg", lambda source: None)
    failed = client.get(url, headers=admin)
    assert failed.status_code == 502 and "khau" not in failed.get_data(as_text=True)


def test_camera_status_comes_from_the_edge_heartbeat(client, db, admin, edge_files):
    seat_map = {"S01": {"student_id": "hs-an-01"}}
    db.document("classes/c1").set({"class_name": "11B2", "camera_id": "Camera 201", "seat_map": seat_map})
    for room in ("201", "202", "203"):
        db.document(f"cameras/Camera {room}").set({"room_name": f"P{room}", "camera_name": f"Camera {room}"})
    heartbeat(edge_files, "Camera 201", age_sec=5)
    heartbeat(edge_files, "Camera 202", age_sec=91)  # quá 90 s không gửi (heartbeat 30 s/lần): offline
    heartbeat(edge_files, "Camera 9", age_sec=1)  # heartbeat cũ của camera đã xóa trên web

    response = client.get("/api/admin/cameras", headers=admin)
    cameras = {camera["name"]: camera for camera in response.get_json()["cameras"]}
    assert cameras["Camera 201"]["status"] == "online"
    assert cameras["Camera 201"]["edge"]["class_name"] == "11B2"
    assert cameras["Camera 201"]["edge"]["status"] == "monitoring"
    assert (cameras["Camera 202"]["status"], cameras["Camera 202"]["edge"]["online"]) == ("offline", False)
    assert (cameras["Camera 203"]["status"], cameras["Camera 203"]["edge"]) == ("offline", None)
    assert "Camera 9" not in cameras  # camera AI chỉ chạy camera thêm trên web: heartbeat lẻ không thành camera
    assert "hs-an-01" not in str(cameras)  # sơ đồ ghế không đi kèm


def test_classroom_routes_drop_rtsp_urls(client, db, admin):
    created = client.post(
        "/api/admin/classrooms", json={"classroom_name": "P301", "rtsp_url": SECRET_URL}, headers=admin
    ).get_json()["classroom"]
    assert "rtsp_url" not in created and "rtsp_url" not in db.docs[f"classrooms/{created['id']}"]

    db.document("classrooms/p302").set({"classroom_name": "P302", "rtsp_url": SECRET_URL})
    updated = client.put("/api/admin/classrooms/p302", json={"camera_name": "Camera 302"}, headers=admin)
    assert updated.status_code == 200
    assert "rtsp_url" not in updated.get_json()["classroom"]
    assert "rtsp_url" not in db.docs["classrooms/p302"]


def test_admin_draws_seat_regions_for_a_camera(client, db, admin):
    db.document("classes/c1").set({"class_name": "11B2", "row_count": 2, "column_count": 3})
    body = {
        "class_id": "c1",
        "image_width": 1280,
        "image_height": 720,
        "seats": {"S01": [10, 20, 110.04, 220], "S06": [900, 400, 1000, 600]},
    }
    assert client.get("/api/admin/seat-regions/CAM-1", headers=admin).get_json()["seat_regions"] is None
    saved = client.put("/api/admin/seat-regions/CAM-1", json=body, headers=admin)
    assert saved.status_code == 200, saved.get_json()
    stored = db.docs["seat_regions/CAM-1"]
    assert stored["seats"] == {"S01": [10.0, 20.0, 110.0, 220.0], "S06": [900.0, 400.0, 1000.0, 600.0]}
    assert (stored["class_id"], stored["image_width"], stored["updated_by"]) == ("c1", 1280, "admin-1")
    assert client.get("/api/admin/seat-regions/CAM-1", headers=admin).get_json()["seat_regions"]["seats"] == stored[
        "seats"
    ]

    for bad in (
        {**body, "seats": {"S07": [0, 0, 10, 10]}},  # lớp 2x3 không có S07
        {**body, "seats": {"S01": [110, 20, 10, 220]}},  # x1 > x2
        {**body, "seats": {"S01": [0, 0, 1300, 10]}},  # ra ngoài ảnh
        {**body, "seats": {"S01": [0, 0, True, 10]}},
        {**body, "image_width": 0},
        {**body, "class_id": "missing"},
    ):
        assert client.put("/api/admin/seat-regions/CAM-1", json=bad, headers=admin).status_code == 400
    assert db.docs["seat_regions/CAM-1"]["seats"] == stored["seats"]

    # Xóa hết ô: camera AI quay về 4 ghế góc trong cấu hình của nó
    assert client.put("/api/admin/seat-regions/CAM-1", json={**body, "seats": {}}, headers=admin).status_code == 200
    assert "seat_regions/CAM-1" not in db.docs
    assert client.get("/api/admin/seat-regions/CAM-1").status_code == 401
