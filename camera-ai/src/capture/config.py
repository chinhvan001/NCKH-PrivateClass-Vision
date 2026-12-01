"""Cau hinh doc camera."""

from dataclasses import dataclass
from typing import Union


@dataclass
class CaptureConfig:
    """``source``: chi so webcam, URL camera mang (``rtsp://...``) hoac duong dan file video."""

    source: Union[int, str] = 0
    target_fps: float = 15.0
    # File video dong vai camera (``--video``, camera gia lap): chay theo dong ho du doc cham, het file thi phat lai.
    # Tat: doc file lan luot tung frame (run_pipeline, test).
    live_video: bool = False
    # Doc loi: cho reconnect_initial_delay giay roi mo lai, moi lan nhan reconnect_backoff_factor, toi da max_delay.
    reconnect_initial_delay: float = 2.0
    reconnect_max_delay: float = 30.0
    reconnect_backoff_factor: float = 2.0
    max_consecutive_failures_before_alert: int = 10
