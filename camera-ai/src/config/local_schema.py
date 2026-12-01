"""Cai dat chung cua camera AI tren may (``EdgeSettings``) va config edge node tung camera (``LocalPipelineConfig``).

Camera, lop, nguon camera (URL RTSP), goc camera va o ghe admin dat tren web admin. Cai dat chung (lay mau, nguong
nhan dien, lich cho phep mo camera, luu tru) mac dinh la ``DEFAULT_SETTINGS``, doi bang file JSON ``schema_version`` 3
(``python -m src.main --settings``). Schema tu choi moi truong la, nen khong chua duoc ten hay ma hoc sinh, URL RTSP.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
from typing import Any, Optional, Union
from zoneinfo import ZoneInfo

from src.capture.config import CaptureConfig

SETTINGS_VERSION = 3
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")  # thu tu cua datetime.weekday()
CAMERA_ANGLE_TYPES = ("frontal", "top_down")
_SETTINGS_SECTIONS = {"schema_version", "sampling", "thresholds", "schedule", "privacy"}
# Lich: thu 2 den thu 7, rong hon tiet 1 sang (07:00) va tiet 5 chieu (17:25) cua web. Nhan dien: imgsz 1280, khong
# chia o (docs/calibration.md). 3 frame/giay, suy luan moi frame: 5 camera chay du tren RTX 3050 Laptop
# (docs/edge_node.md). Can it frame hon thi ha capture_fps, dung tang inference_every_n_frames.
DEFAULT_SETTINGS = {
    "sampling": {"capture_fps": 3, "inference_every_n_frames": 1},
    "thresholds": {
        "pose_confidence": 0.2,
        "iou_threshold": 0.5,
        "image_size": 1280,
        "tile_size": None,
        "tile_overlap": 0.2,
        "max_detections": 100,
        "conversation_duration_sec": 3,
        "conversation_max_distance_px": 260,
        "back_turn_duration_sec": 2,
        "back_turn_max_face_visibility": 0.2,
    },
    "schedule": {
        "timezone": "Asia/Ho_Chi_Minh",
        "windows": [{"days": ["mon", "tue", "wed", "thu", "fri", "sat"], "start": "06:30", "end": "18:00"}],
    },
    "privacy": {"frame_buffer_size": 1, "allow_persistent_output": False, "retention_days": 365},
}


class LocalConfigError(ValueError):
    """Cai dat sai schema, thieu truong, hoac vi pham chinh sach privacy."""


@dataclass(frozen=True)
class CameraConfig:
    camera_id: str  # ten camera tren web, vd "Camera 201"; ten file edge-data/edge_nodes/{camera_id}.json
    angle_type: str  # frontal | top_down; back-turn chi chay voi frontal


@dataclass(frozen=True)
class SamplingConfig:
    capture_fps: float
    inference_every_n_frames: int


@dataclass(frozen=True)
class ThresholdConfig:
    pose_confidence: float
    iou_threshold: float
    image_size: int
    tile_size: Optional[int]
    tile_overlap: float
    max_detections: int
    conversation_duration_sec: float
    conversation_max_distance_px: float
    back_turn_duration_sec: float
    back_turn_max_face_visibility: float


@dataclass(frozen=True)
class ProcessingWindow:
    days: tuple[str, ...]
    start: str
    end: str


@dataclass(frozen=True)
class ScheduleConfig:
    timezone: str
    windows: tuple[ProcessingWindow, ...]

    def allows(self, moment: datetime) -> bool:
        """``moment`` (co tzinfo) co nam trong 1 cua so xu ly, theo gio dia phuong cua lop."""
        local = moment.astimezone(ZoneInfo(self.timezone))
        day, clock = _WEEKDAYS[local.weekday()], local.time()
        return any(
            day in window.days and time.fromisoformat(window.start) <= clock < time.fromisoformat(window.end)
            for window in self.windows
        )


@dataclass(frozen=True)
class PrivacyConfig:
    frame_buffer_size: int
    allow_persistent_output: bool
    retention_days: int  # du lieu tiet trong edge-data/ cu hon chung nay ngay bi xoa (sync.prune_sessions)


@dataclass(frozen=True)
class LocalPipelineConfig:
    """Config cua edge node mot camera (``EdgeSettings.for_camera``)."""

    camera: CameraConfig
    sampling: SamplingConfig
    thresholds: ThresholdConfig
    schedule: ScheduleConfig
    privacy: PrivacyConfig

    def to_capture_config(self, source: Optional[str]) -> CaptureConfig:
        """Config capture tu nguon camera admin nhap tren web (``sync.camera_source``, doc lai moi lan mo camera).
        Duong dan file video tren may: camera gia lap, phat theo thoi gian thuc va lap lai nhu ``--video``."""
        if not source:
            raise LocalConfigError(
                f"Camera {self.camera.camera_id!r} chua duoc them tren web admin (trang Quan ly camera)."
            )
        try:
            capture_source: Union[int, str] = int(source)  # chi so webcam
        except ValueError:
            capture_source = source
        return CaptureConfig(
            source=capture_source,
            target_fps=self.sampling.capture_fps,
            live_video=isinstance(capture_source, str) and "://" not in source and os.path.isfile(source),
        )


@dataclass(frozen=True)
class EdgeSettings:
    """Cai dat chung cua camera AI tren may, moi camera dung chung."""

    sampling: SamplingConfig
    thresholds: ThresholdConfig
    schedule: ScheduleConfig
    privacy: PrivacyConfig

    @classmethod
    def default(cls) -> "EdgeSettings":
        return cls.from_dict({"schema_version": SETTINGS_VERSION, **DEFAULT_SETTINGS})

    @classmethod
    def from_json_file(cls, path: Union[str, Path]) -> "EdgeSettings":
        file_path = Path(path)
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise LocalConfigError(f"Khong tim thay file cai dat: {file_path}") from error
        except json.JSONDecodeError as error:
            raise LocalConfigError(f"File cai dat JSON khong hop le: {error}") from error
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: Any) -> "EdgeSettings":
        if not isinstance(data, dict):
            raise LocalConfigError("File cai dat phai la JSON object.")
        if data.get("schema_version") == 2:  # config tung camera cu: camera, lop va o ghe nay dat tren web
            raise LocalConfigError(
                "Config theo tung camera (schema_version 2) khong con dung: camera, lop va o ghe them tren web "
                "admin. Chi giu sampling, thresholds, schedule, privacy voi schema_version 3, hoac bo --settings."
            )
        _object(data, "root", _SETTINGS_SECTIONS)
        if data["schema_version"] != SETTINGS_VERSION:
            raise LocalConfigError(f"schema_version phai la {SETTINGS_VERSION}.")
        return cls(
            sampling=_parse_sampling(data["sampling"]),
            thresholds=_parse_thresholds(data["thresholds"]),
            schedule=_parse_schedule(data["schedule"]),
            privacy=_parse_privacy(data["privacy"]),
        )

    def for_camera(self, camera_id: str, angle_type: str) -> LocalPipelineConfig:
        """Edge node cua 1 camera admin them tren web: lop, nguon camera va o ghe doc tu web luc chay."""
        if not isinstance(camera_id, str) or not camera_id.strip() or any(char in camera_id for char in "/\\"):
            raise LocalConfigError("camera_id la ten file: chuoi khong rong, khong chua '/' hay '\\'.")
        if angle_type not in CAMERA_ANGLE_TYPES:
            raise LocalConfigError("Goc camera chi duoc la frontal hoac top_down.")
        return LocalPipelineConfig(
            CameraConfig(camera_id, angle_type), self.sampling, self.thresholds, self.schedule, self.privacy
        )


def _object(value: Any, path: str, keys: set[str]) -> dict:
    """Object co dung cac truong ``keys``: thieu hay thua deu loi."""
    if not isinstance(value, dict):
        raise LocalConfigError(f"{path} phai la object.")
    if extra := set(value) - keys:
        raise LocalConfigError(f"{path} co truong khong duoc phep: {sorted(extra)}")
    if missing := keys - set(value):
        raise LocalConfigError(f"{path} thieu truong bat buoc: {sorted(missing)}")
    return value


def _unit(value: Any, path: str, *, allow_zero: bool = False) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise LocalConfigError(f"{path} phai la so.")
    value = float(value)
    if not (0 <= value <= 1 if allow_zero else 0 < value <= 1):
        raise LocalConfigError(f"{path} phai nam trong {'[0, 1]' if allow_zero else '(0, 1]'}.")
    return value


def _parse_sampling(value: Any) -> SamplingConfig:
    data = _object(value, "sampling", {"capture_fps", "inference_every_n_frames"})
    if not isinstance(data["capture_fps"], (int, float)) or data["capture_fps"] <= 0:
        raise LocalConfigError("sampling.capture_fps phai > 0.")
    if not isinstance(data["inference_every_n_frames"], int) or data["inference_every_n_frames"] < 1:
        raise LocalConfigError("sampling.inference_every_n_frames phai la so nguyen >= 1.")
    return SamplingConfig(float(data["capture_fps"]), data["inference_every_n_frames"])


def _parse_thresholds(value: Any) -> ThresholdConfig:
    data = _object(value, "thresholds", set(DEFAULT_SETTINGS["thresholds"]))
    for key in ("image_size", "max_detections"):
        if not isinstance(data[key], int) or data[key] <= 0:
            raise LocalConfigError(f"thresholds.{key} phai la so nguyen duong.")
    if data["tile_size"] is not None and (not isinstance(data["tile_size"], int) or data["tile_size"] <= 0):
        raise LocalConfigError("thresholds.tile_size phai la so nguyen duong hoac null.")
    for key in ("conversation_duration_sec", "conversation_max_distance_px", "back_turn_duration_sec"):
        if not isinstance(data[key], (int, float)) or data[key] <= 0:
            raise LocalConfigError(f"thresholds.{key} phai > 0.")
    return ThresholdConfig(
        _unit(data["pose_confidence"], "thresholds.pose_confidence"),
        _unit(data["iou_threshold"], "thresholds.iou_threshold"),
        data["image_size"],
        data["tile_size"],
        _unit(data["tile_overlap"], "thresholds.tile_overlap", allow_zero=True),
        data["max_detections"],
        float(data["conversation_duration_sec"]),
        float(data["conversation_max_distance_px"]),
        float(data["back_turn_duration_sec"]),
        _unit(data["back_turn_max_face_visibility"], "thresholds.back_turn_max_face_visibility", allow_zero=True),
    )


def _parse_schedule(value: Any) -> ScheduleConfig:
    data = _object(value, "schedule", {"timezone", "windows"})
    if not isinstance(data["timezone"], str) or not data["timezone"].strip():
        raise LocalConfigError("schedule.timezone phai la chuoi khong rong.")
    try:
        ZoneInfo(data["timezone"])
    except (KeyError, ValueError) as error:  # ZoneInfoNotFoundError la KeyError
        raise LocalConfigError(f"schedule.timezone khong phai ten IANA hop le: {data['timezone']!r}") from error
    if not isinstance(data["windows"], list) or not data["windows"]:
        raise LocalConfigError("schedule.windows phai la danh sach khong rong.")
    windows = []
    for index, item in enumerate(data["windows"]):
        window = _object(item, f"schedule.windows[{index}]", {"days", "start", "end"})
        if not isinstance(window["days"], list) or not window["days"] or set(window["days"]) - set(_WEEKDAYS):
            raise LocalConfigError(f"schedule.windows[{index}].days phai dung mon..sun.")
        try:
            start, end = time.fromisoformat(window["start"]), time.fromisoformat(window["end"])
        except (TypeError, ValueError) as error:
            raise LocalConfigError(f"schedule.windows[{index}] start/end phai dang HH:MM.") from error
        if start >= end:
            raise LocalConfigError("Lich qua dem chua duoc ho tro; end phai sau start.")
        windows.append(ProcessingWindow(tuple(window["days"]), window["start"], window["end"]))
    return ScheduleConfig(data["timezone"], tuple(windows))


def _parse_privacy(value: Any) -> PrivacyConfig:
    data = _object(value, "privacy", {"frame_buffer_size", "allow_persistent_output", "retention_days"})
    if data["frame_buffer_size"] != 1:
        raise LocalConfigError("privacy.frame_buffer_size phai la 1 de chi giu mot frame trong RAM.")
    if data["allow_persistent_output"] is not False:
        raise LocalConfigError("privacy.allow_persistent_output phai la false trong config production.")
    retention = data["retention_days"]
    if not isinstance(retention, int) or isinstance(retention, bool) or retention < 1:
        raise LocalConfigError("privacy.retention_days phai la so nguyen >= 1.")
    return PrivacyConfig(frame_buffer_size=1, allow_persistent_output=False, retention_days=retention)
