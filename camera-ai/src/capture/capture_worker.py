"""Doc camera tren thread nen vao FrameBuffer: vong lap xu ly khong bi chan boi toc do camera."""

import logging
import threading
from typing import Optional

from .camera_capture import STREAM_TIMEOUT_MS, CameraCapture
from .config import CaptureConfig
from .frame_buffer import FrameBuffer

logger = logging.getLogger("camera_ai.capture.worker")


class CaptureWorker:
    """``start()`` mo camera ngay (CameraOpenError nem ra o day) roi doc tren thread nen; ``buffer.get()`` lay
    frame moi nhat; ``stop()`` dung thread. Mac dinh buffer chi giu 1 frame trong RAM."""

    def __init__(self, config: CaptureConfig, buffer_size: int = 1):
        self.buffer = FrameBuffer(maxsize=buffer_size)
        self._stop_event = threading.Event()
        self._cam = CameraCapture(config, self._stop_event)
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._cam.open()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="capture-worker", daemon=True)
        self._thread.start()
        logger.info("Da khoi dong capture worker (thread nen).")

    def stop(self, timeout: float = 5.0) -> None:
        """Dung thread; thread tu giai phong camera khi thoat. Goi nhieu lan hoac truoc start() deu an toan."""
        self._stop_event.set()
        if self._thread is None:
            self._cam.close()
        else:
            self._thread.join(timeout=timeout)
            if self._thread.is_alive():
                logger.warning(
                    "Capture worker khong dung kip trong %.1fs (camera mang dang khong tra loi, "
                    "toi da %ds); thread se tu giai phong camera khi thoat.",
                    timeout,
                    STREAM_TIMEOUT_MS // 1000,
                )
            self._thread = None
        self.buffer.clear()
        logger.info("Da dung capture worker; %d frame bi bo do buffer day.", self.buffer.dropped_count)

    @property
    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _run(self) -> None:
        try:
            for frame in self._cam.frames():
                if self._stop_event.is_set():
                    break
                self.buffer.put(frame)
        except Exception:
            logger.exception("Capture worker gap loi khong mong doi, thread nen dung lai.")
        finally:
            # Chi thread nay dong camera: VideoCapture khong thread-safe, release() tu thread khac trong luc
            # read() con cho camera mang co the lam crash process.
            self._cam.close()
