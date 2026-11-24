"""
camera_capture.py -- Module capture/ cho camera-ai

Chiu trach nhiem doc khung hinh tu camera lop hoc, ap dung cau hinh FPS/do phan
giai, va tu dong ket noi lai khi camera bi ngat tam thoi. Day la lop nen tang
cho pipeline capture -> detection -> engagement -> privacy -> sync.

Tham chieu: UC-CAM-01 (UC Specification) va US-CAM-01 (User Stories) mo ta day
du Acceptance Criteria ma module nay can dap ung.

Luu y pham vi (Sprint 2, task 1): module nay CHI phu trach doc camera + throttle
FPS + tu ket noi lai. Buffer/queue giua capture va detection la task rieng
(Sprint 2, task 2) va se bao boc generator frames() o duoi day.
"""

import logging
import os
import re
import threading
import time
from typing import Iterator, NamedTuple, Optional

import cv2

from .config import CaptureConfig

logger = logging.getLogger("camera_ai.capture")

# Camera mang khong tra loi: OpenCV mac dinh cho toi ~90 s (do tren Windows), toi moc web
# coi edge node la offline (heartbeat cu hon 90 s) trong khi vong lap chinh bi chan o open().
STREAM_TIMEOUT_MS = 10000
# Camera mang va video thay camera giai ma MOI frame cua nguon (ca frame bi bo qua de giu thoi gian thuc): giai ma bang
# CPU 5 camera chiem nhieu CPU hon ca suy luan. Giai ma phan cung (D3D11VA tren Windows: NVDEC/Quick Sync; VAAPI tren
# Linux) neu co, khong thi OpenCV tu dung phan mem. CAMERA_HW_DECODE=0 de tat khi driver loi.
HW_DECODE = os.environ.get("CAMERA_HW_DECODE", "1") != "0"


def redact_source(source) -> str:
    """An user:password trong URL camera (rtsp://user:pass@host/...) truoc khi
    dua vao log/thong bao loi -- log duoc ghi ra dia (logs/camera-ai.log). An toi @
    cuoi cung: mat khau nhap tay co / @ # chua ma hoa % van bi an (an thua con hon lot)."""
    return re.sub(r"(://).*@", r"\1***@", str(source), flags=re.DOTALL)


def _is_stream(source) -> bool:
    """Camera mang (rtsp://, http://...), khac chi so webcam va file video."""
    return isinstance(source, str) and "://" in source


class Frame(NamedTuple):
    """Mot khung hinh da doc duoc, kem metadata can thiet cho cac buoc xu ly sau."""

    image: "cv2.Mat"
    timestamp: float
    frame_index: int


class CameraOpenError(RuntimeError):
    """Nem ra khi khong the mo duoc camera voi nguon da cau hinh (loi khoi tao).

    Khac voi mat ket noi giua chung trong luc chay (duoc tu xu ly ben trong
    read(), khong nem exception ra ngoai -- xem _handle_read_failure()).
    """


class CameraCapture:
    """Doc khung hinh tu camera theo FPS/do phan giai da cau hinh, tu dong ket
    noi lai khi camera bi ngat tam thoi.

    Cach dung co ban:

        config = CaptureConfig.from_env()
        with CameraCapture(config) as cam:
            for frame in cam.frames():
                ...  # xu ly frame.image (numpy array, BGR)
    """

    def __init__(self, config: CaptureConfig, stop_event: Optional[threading.Event] = None):
        self._config = config
        # CaptureWorker.stop() dat event nay: frames() dung va reconnect khong mo lai camera.
        self._stop = stop_event or threading.Event()
        self._cap: Optional[cv2.VideoCapture] = None
        self._frame_index = 0
        self._consecutive_failures = 0
        self._is_open = False
        self._video_start = 0.0  # live_video: luc phat frame dau cua luot hien tai

    # ------------------------------------------------------------------
    # Vong doi (lifecycle)
    # ------------------------------------------------------------------

    def open(self) -> None:
        """Mo ket noi camera va ap dung cau hinh do phan giai.

        Nem CameraOpenError neu khong mo duoc camera ngay tu dau.
        """
        logger.info("Dang mo camera voi source=%s", redact_source(self._config.source))
        self._cap = self._new_capture()
        self._apply_resolution()

        if not self._cap.isOpened():
            self._cap = None
            raise CameraOpenError(
                f"Khong mo duoc camera voi source={redact_source(self._config.source)}. "
                "Kiem tra lai nguon camera (URL RTSP, mat khau, IP hoac chi so webcam), quyen truy cap "
                "camera, hoac camera co dang bi ung dung khac chiem dung khong."
            )

        self._is_open = True
        self._consecutive_failures = 0
        actual_w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        logger.info(
            "Camera da mo thanh cong. Do phan giai thuc te: %dx%d, FPS muc tieu: %.1f",
            actual_w,
            actual_h,
            self._config.target_fps,
        )
        if self._config.width and (actual_w, actual_h) != (self._config.width, self._config.height):
            logger.warning(
                "Camera gui %dx%d thay vi %dx%d da cau hinh: camera IP giu do phan giai cai trong "
                "camera, doi o do (khoang 1280x720).",
                actual_w,
                actual_h,
                self._config.width,
                self._config.height,
            )

    def close(self) -> None:
        """Giai phong camera. An toan khi goi nhieu lan hoac khi camera chua mo."""
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self._is_open = False
        logger.info("Da giai phong camera.")

    def __enter__(self) -> "CameraCapture":
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @property
    def is_open(self) -> bool:
        return self._is_open

    # ------------------------------------------------------------------
    # Doc khung hinh
    # ------------------------------------------------------------------

    def read(self) -> Optional[Frame]:
        """Doc mot khung hinh don le. Tra ve None neu doc that bai (da tu dong
        thu ket noi lai ben trong ham nay theo co che backoff).

        Khong throttle theo FPS o day -- dung frames() cho vong lap co throttle.
        """
        if self._cap is None:
            raise RuntimeError("Camera chua duoc mo. Goi open() truoc, hoac dung cau truc 'with'.")
        return self._to_frame(*self._cap.read())

    def _read_due(self, due: float) -> Optional[Frame]:
        """read() cho camera mang: grab() bo moi frame toi truoc ``due``, chi doi sang
        anh BGR (retrieve) frame dau tien toi han."""
        if self._cap is None:
            raise RuntimeError("Camera chua duoc mo. Goi open() truoc, hoac dung cau truc 'with'.")
        while self._cap.grab():
            if time.time() >= due:
                return self._to_frame(*self._cap.retrieve())
        return self._handle_read_failure()

    def _read_video(self) -> Optional[Frame]:
        """read() cho file video dong vai camera (live_video): camera van quay khi khong ai doc, nen
        grab() bo cac frame da qua theo dong ho roi doc frame toi han; het file thi phat lai tu dau.
        None khi frame tiep theo chua toi han (target_fps cao hon FPS cua video)."""
        if self._cap is None:
            raise RuntimeError("Camera chua duoc mo. Goi open() truoc, hoac dung cau truc 'with'.")
        position = int(self._cap.get(cv2.CAP_PROP_POS_FRAMES))
        if position == 0:  # vua mo hoac vua quay lai dau
            self._video_start = time.monotonic()
        due = int((time.monotonic() - self._video_start) * (self._cap.get(cv2.CAP_PROP_FPS) or 25.0))
        if due < position:
            return None
        for _ in range(due - position):
            if not self._cap.grab():
                break
        ret, image = self._cap.read()
        if not ret and position > 0:  # het file
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self._video_start = time.monotonic()
            ret, image = self._cap.read()
        return self._to_frame(ret, image)

    def _to_frame(self, ret: bool, image) -> Optional[Frame]:
        if not ret or image is None:
            return self._handle_read_failure()

        self._consecutive_failures = 0
        self._frame_index += 1
        return Frame(image=image, timestamp=time.time(), frame_index=self._frame_index)

    def frames(self) -> Iterator[Frame]:
        """Generator doc khung hinh lien tuc, tu throttle theo target_fps da cau hinh,
        dung khi stop_event duoc dat.

        Day la cach dung chinh cho vong lap xu ly (module detection/ se lap qua
        generator nay, hoac buffer/queue cua task tiep theo se bao boc no).

        Camera mang phat theo FPS cua no du co ai doc hay khong: neu ngu giua hai lan
        doc nhu voi file/webcam, frame don trong buffer FFmpeg/socket va frame doc duoc
        tre dan (vai giay toi vai chuc giay). Nen voi camera mang, doc het moi frame toi
        va chi giu frame toi han (_read_due).
        """
        frame_interval = 1.0 / self._config.target_fps if self._config.target_fps > 0 else 0.0
        next_read_time = time.time()

        while not self._stop.is_set():
            stream = _is_stream(self._config.source)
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
                # Xu ly cham hon frame_interval -- khong ngu, tranh don tich luy do tre.
                next_read_time = time.time()
            elif not stream:
                time.sleep(sleep_for)

    # ------------------------------------------------------------------
    # Xu ly mat ket noi & tu ket noi lai (UC-CAM-01, luong phu / luong ngoai le)
    # ------------------------------------------------------------------

    def _handle_read_failure(self) -> Optional[Frame]:
        self._consecutive_failures += 1
        logger.warning("Doc khung hinh that bai (lan thu %d lien tiep).", self._consecutive_failures)

        if self._consecutive_failures == self._config.max_consecutive_failures_before_alert:
            logger.error(
                "Camera mat ket noi keo dai (%d lan doc lien tiep that bai). "
                "Can lop goi ben ngoai xu ly canh bao (xem UC-CAM-08, chua trien "
                "khai trong module capture/ nay).",
                self._consecutive_failures,
            )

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
        self._apply_resolution()

        if self._cap.isOpened():
            logger.info("Ket noi lai camera thanh cong.")
            self._consecutive_failures = 0
        else:
            logger.warning("Ket noi lai camera chua thanh cong, se thu lai o lan doc tiep theo.")

    # ------------------------------------------------------------------
    # Cau hinh dong (module config/ o Sprint 7 se goi apply_config khi Admin
    # doi cau hinh tu xa -- UC-CAM-05)
    # ------------------------------------------------------------------

    def apply_config(self, new_config: CaptureConfig) -> None:
        """Ap dung cau hinh moi ma khong can tao lai doi tuong CameraCapture.

        Neu nguon camera (source) thay doi, camera se duoc mo lai. Neu chi FPS/do
        phan giai thay doi, ap dung truc tiep len ket noi hien tai.
        """
        source_changed = new_config.source != self._config.source
        self._config = new_config

        if source_changed and self._is_open:
            logger.info("CAMERA_SOURCE thay doi -- mo lai camera voi nguon moi.")
            self.close()
            self.open()
        elif self._is_open:
            self._apply_resolution()
            logger.info(
                "Da ap dung cau hinh moi: fps=%.1f, resolution=%sx%s",
                new_config.target_fps,
                new_config.width,
                new_config.height,
            )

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

    def _apply_resolution(self) -> None:
        if self._cap is None:
            return
        if self._config.width:
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._config.width)
        if self._config.height:
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._config.height)


if __name__ == "__main__":
    # Chay truc tiep file nay de kiem tra nhanh module capture/:
    #     python -m src.capture.camera_capture
    # Khong thay the cho unit test chinh thuc (task rieng o Sprint 2).
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    cfg = CaptureConfig.from_env()
    with CameraCapture(cfg) as cam:
        print("Nhan Ctrl+C de dung.")
        start = time.time()
        count = 0
        try:
            for frame in cam.frames():
                count += 1
                if count % 30 == 0:
                    elapsed = time.time() - start
                    print(f"Da doc {count} khung hinh, FPS trung binh: {count / elapsed:.1f}")
        except KeyboardInterrupt:
            print(f"\nDung lai. Tong cong doc duoc {count} khung hinh.")
