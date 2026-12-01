"""Cai dat camera AI (src/config/local_schema.py): schema chat, mac dinh, lich, config tung camera."""

import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from src.config import SETTINGS_VERSION, EdgeSettings, LocalConfigError


def valid_settings():
    """Cai dat hop le cho test (lich thu 2-3, 07:00-17:00); test va backend/tests sua roi dua vao camera_config."""
    return {
        "schema_version": SETTINGS_VERSION,
        "sampling": {"capture_fps": 10, "inference_every_n_frames": 2},
        "thresholds": {
            "pose_confidence": 0.2,
            "iou_threshold": 0.5,
            "image_size": 960,
            "tile_size": 960,
            "tile_overlap": 0.2,
            "max_detections": 100,
            "conversation_duration_sec": 3,
            "conversation_max_distance_px": 260,
            "back_turn_duration_sec": 2,
            "back_turn_max_face_visibility": 0.2,
        },
        "schedule": {
            "timezone": "Asia/Ho_Chi_Minh",
            "windows": [{"days": ["mon", "tue"], "start": "07:00", "end": "17:00"}],
        },
        "privacy": {"frame_buffer_size": 1, "allow_persistent_output": False, "retention_days": 365},
    }


def camera_config(data=None, camera_id="CAM-1", angle_type="frontal"):
    """Config edge node cua camera ``camera_id`` tu cai dat ``data`` (mac dinh valid_settings())."""
    return EdgeSettings.from_dict(data or valid_settings()).for_camera(camera_id, angle_type)


def test_camera_config_takes_its_source_from_the_web_and_the_rest_from_the_settings():
    config = camera_config()
    assert (config.camera.camera_id, config.camera.angle_type) == ("CAM-1", "frontal")
    capture = config.to_capture_config("0")
    assert (capture.source, capture.target_fps, capture.live_video) == (0, 10, False)
    source = "rtsp://admin:pw@10.0.0.5:554/stream1"
    assert config.to_capture_config(source).source == source
    with pytest.raises(LocalConfigError, match="web admin"):
        config.to_capture_config(None)  # camera chua duoc them tren web


def test_a_video_file_as_camera_source_plays_in_real_time(tmp_path):
    config = camera_config()
    video = tmp_path / "lesson.mp4"
    video.write_bytes(b"")
    assert config.to_capture_config(str(video)).live_video  # camera gia lap: nhu --video
    assert not config.to_capture_config("rtsp://10.0.0.5:554/stream1").live_video
    assert not config.to_capture_config(str(tmp_path / "missing.mp4")).live_video


@pytest.mark.parametrize(
    "section, key, value",
    [
        ("privacy", "allow_persistent_output", True),
        ("privacy", "frame_buffer_size", 5),
        ("privacy", "retention_days", 0),
        ("privacy", "student_map", {"A1": "SV001"}),
        ("thresholds", "rtsp_url", "rtsp://user:password@camera/stream"),
        ("sampling", "capture_fps", 0),
    ],
)
def test_rejects_unknown_fields_and_privacy_policy_violations(section, key, value):
    data = valid_settings()
    data[section][key] = value
    with pytest.raises(LocalConfigError):
        EdgeSettings.from_dict(data)


@pytest.mark.parametrize("camera_id, angle_type", [("CAM-1", "side"), ("cameras/CAM-1", "frontal"), (" ", "frontal")])
def test_rejects_a_camera_name_or_angle_that_cannot_be_used(camera_id, angle_type):
    with pytest.raises(LocalConfigError):
        EdgeSettings.default().for_camera(camera_id, angle_type)


def test_example_settings_file_is_the_default():
    settings = EdgeSettings.from_json_file(Path(__file__).parents[1] / "config" / "settings.example.json")
    assert settings == EdgeSettings.default()
    assert settings.schedule.allows(datetime(2026, 10, 31, 9, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")))  # thu 7


def test_old_per_camera_config_file_is_rejected_with_a_hint(tmp_path):
    path = tmp_path / "local_pipeline.json"
    path.write_text(json.dumps({**valid_settings(), "schema_version": 2, "camera": {}}), encoding="utf-8")
    with pytest.raises(LocalConfigError, match="web admin"):
        EdgeSettings.from_json_file(path)
    with pytest.raises(LocalConfigError, match="camera"):  # camera chi them tren web
        EdgeSettings.from_dict({**valid_settings(), "camera": {"camera_id": "CAM-1"}})


@pytest.mark.parametrize(
    "moment, allowed",
    [
        (datetime(2026, 10, 5, 7, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")), True),  # thu 2, mo cua so
        (datetime(2026, 10, 5, 16, 59, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")), True),
        (datetime(2026, 10, 5, 17, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")), False),  # end khong tinh
        (datetime(2026, 10, 7, 9, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")), False),  # thu 4 khong co lich
        (datetime(2026, 10, 5, 1, 0, tzinfo=timezone.utc), True),  # 08:00 gio Viet Nam
        (datetime(2026, 10, 5, 11, 0, tzinfo=timezone.utc), False),  # 18:00 gio Viet Nam
    ],
)
def test_schedule_allows_only_configured_local_windows(moment, allowed):
    assert camera_config().schedule.allows(moment) is allowed


def test_rejects_unknown_timezone():
    data = valid_settings()
    data["schedule"]["timezone"] = "Asia/Hanoi_Typo"
    with pytest.raises(LocalConfigError, match="timezone"):
        EdgeSettings.from_dict(data)
