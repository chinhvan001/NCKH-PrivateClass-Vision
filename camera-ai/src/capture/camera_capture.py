"""Doc khung hinh tu camera theo FPS muc tieu, tu ket noi lai khi camera mat tam thoi."""

import logging
import os
import re
import threading
import time
from typing import Iterator, NamedTuple, Optional

import cv2

from .config import CaptureConfig

logger = logging.getLogger("camera_ai.capture")

# OpenCV mac dinh cho camera mang khong tra loi toi ~90 s, bang moc web coi edge node offline.
STREAM_TIMEOUT_MS = 10000
# Camera mang va video thay camera giai ma MOI frame cua nguon, ke ca frame bo qua: 5 camera giai ma bang CPU ton hon
# ca suy luan. Giai ma phan cung (D3D11VA tren Windows, VAAPI tren Linux) neu co; CAMERA_HW_DECODE=0 de tat.
HW_DECODE = os.environ.get("CAMERA_HW_DECODE", "1") != "0"


def redact_source(source) -> str:
    """An user:password trong URL camera truoc khi dua vao log/thong bao loi. An toi @ cuoi cung: mat khau co
    / @ # chua ma hoa van bi an."""
    return re.sub(r"(://).*@", r"\1***@", str(source), flags=re.DOTALL)


def _is_stream(source) -> bool:
    """Camera mang (rtsp://, http://...), khac chi so webcam va file video."""
    return isinstance(source, str) and "://" in source


class Frame(NamedTuple):
    image: "cv2.Mat"  # BGR
    timestamp: float  # wall-clock luc doc
    frame_index: int


class CameraOpenError(RuntimeError):
    """Khong mo duoc camera luc khoi tao. Mat ket noi giua chung thi read() tu ket noi lai, khong nem loi."""


class CameraCapture:
    """Dung voi ``with CameraCapture(config) as cam: for frame in cam.frames(): ...``."""

    def __init__(self, config: CaptureConfig, stop_event: Optional[threading.Event] = None):
        self._config = config
        # CaptureWorker.stop() dat event nay: frames() dung va reconnect khong mo lai camera.
        self._stop = stop_event or threading.Event()
        self._cap: Optional[cv2.VideoCapture] = None
        self._frame_index = 0
        self._consecutive_failures = 0
        self._video_start = 0.0  # live_video: luc phat frame dau cua luot hien tai

    def open(self) -> None:
        """Nem CameraOpenError neu khong mo duoc camera."""
        logger.info("Dang mo camera voi source=%s", redact_source(self._config.source))
        self._cap = self._new_capture()
        if not self._cap.isOpened():
            self._cap = None
            raise CameraOpenError(
                f"Khong mo duoc camera voi source={redact_source(self._config.source)}. "
                "Kiem tra lai nguon camera (URL RTSP, mat khau, IP hoac chi so webcam), quyen truy cap "
                "camera, hoac camera co dang bi ung dung khac chiem dung khong."
            )
        self._consecutive_failures = 0
        logger.info(
            "Camera da mo: %dx%d, FPS muc tieu %.1f.",
            int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            self._config.target_fps,
        )

    def close(self) -> None:
        """Giai phong camera. Goi nhieu lan hoac khi chua mo deu an toan."""
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        logger.info("Da giai phong camera.")

    def __enter__(self) -> "CameraCapture":
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @property
    def is_open(self) -> bool:
        return self._cap is not None

    def read(self) -> Optional[Frame]:
        """Doc 1 frame, khong throttle; None khi doc loi (da thu ket noi lai)."""
        return self._to_frame(*self._opened().read())

    def _read_due(self, due: float) -> Optional[Frame]:
        """Camera mang: grab() bo moi frame toi truoc ``due``, chi giai ma ra anh frame dau tien toi han."""
        cap = self._opened()
        while cap.grab():
            if time.time() >= due:
                return self._to_frame(*cap.retrieve())
        return self._handle_read_failure()

    def _read_video(self) -> Optional[Frame]:
        """File video dong vai camera: camera van quay khi khong ai doc, nen grab() bo cac frame da qua theo dong ho
        roi doc frame toi han; het file thi phat lai. None khi frame tiep theo chua toi han."""
        cap = self._opened()
        position = int(cap.get(cv2.CAP_PROP_POS_FRAMES))
        if position == 0:  # vua mo hoac vua quay lai dau
            self._video_start = time.monotonic()
        due = int((time.monotonic() - self._video_start) * (cap.get(cv2.CAP_PROP_FPS) or 25.0))
        if due < position:
            return None
        for _ in range(due - position):
            if not cap.grab():
                break
        ret, image = cap.read()
        if not ret and position > 0:  # het file
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self._video_start = time.monotonic()
            ret, image = cap.read()
        return self._to_frame(ret, image)

    def _opened(self) -> cv2.VideoCapture:
        if self._cap is None:
            raise RuntimeError("Camera chua duoc mo. Goi open() truoc, hoac dung cau truc 'with'.")
        return self._cap

    def _to_frame(self, ret: bool, image) -> Optional[Frame]:
        if not ret or image is None:
            return self._handle_read_failure()
        self._consecutive_failures = 0
        self._frame_index += 1
        return Frame(image=image, timestamp=time.time(), frame_index=self._frame_index)

    def frames(self) -> Iterator[Frame]:
        """Doc lien tuc theo ``target_fps`` toi khi stop_event duoc dat.

        Camera mang phat theo FPS cua no du co ai doc hay khong: ngu giua 2 lan doc thi frame don trong buffer
        FFmpeg va frame doc duoc tre dan vai chuc giay. Nen camera mang doc het moi frame toi, chi giu frame toi han.
        """
        frame_interval = 1.0 / self._config.target_fps if self._config.target_fps > 0 else 0.0
        next_read_time = time.time()
        stream = _is_stream(self._config.source)
        while not self._stop.is_set():
            if stream:
                frame = self._read_due(next_read_time)
            elif self._config.live_video:
                frame = self._read_video()
            else:
                frame = self.read()
            if frame is not None:
                yield frame

            next_read_time += frame_interval
            sleep_for = next_read_time - time.time()
            if sleep_for <= 0:
                next_read_time = time.time()  # xu ly cham hon frame_interval: khong don do tre
            elif not stream:
                time.sleep(sleep_for)

    def _handle_read_failure(self) -> Optional[Frame]:
        self._consecutive_failures += 1
        logger.warning("Doc khung hinh that bai (lan thu %d lien tiep).", self._consecutive_failures)
        if self._consecutive_failures == self._config.max_consecutive_failures_before_alert:
            logger.error("Camera mat ket noi keo dai (%d lan doc lien tiep that bai).", self._consecutive_failures)
        self._attempt_reconnect()
        return None

    def _attempt_reconnect(self) -> None:
        delay = min(
            self._config.reconnect_initial_delay
            * (self._config.reconnect_backoff_factor ** min(self._consecutive_failures - 1, 6)),
            self._config.reconnect_max_delay,
        )
        logger.info("Thu ket noi lai camera sau %.1fs...", delay)
        if self._stop.wait(delay):
            return  # worker da dung: khong mo lai camera ngoai phien
        if self._cap is not None:
            self._cap.release()
        self._cap = self._new_capture()
        if self._cap.isOpened():
            logger.info("Ket noi lai camera thanh cong.")
            self._consecutive_failures = 0
        else:
            logger.warning("Ket noi lai camera chua thanh cong, se thu lai o lan doc tiep theo.")

    def _new_capture(self) -> cv2.VideoCapture:
        decode = [cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_ANY] if HW_DECODE else []
        if _is_stream(self._config.source):
            timeouts = [
                cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                STREAM_TIMEOUT_MS,
                cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                STREAM_TIMEOUT_MS,
            ]
            return cv2.VideoCapture(self._config.source, cv2.CAP_FFMPEG, timeouts + decode)
        if self._config.live_video:
            return cv2.VideoCapture(self._config.source, cv2.CAP_FFMPEG, decode)
        return cv2.VideoCapture(self._config.source)  # webcam, file doc tung frame (run_pipeline, test)
