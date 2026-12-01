"""Bo dem frame giua capture va xu ly: day thi bo frame CU NHAT (drop-oldest).

Video thoi gian thuc can frame moi nhat, khong can du 100% frame: hang doi chan (block) se bat capture cho theo
buoc xu ly cham nhat va do tre tich luy mai.
"""

import logging
import queue
import threading
from typing import Optional

from .camera_capture import Frame
from src.privacy import dispose_frame

logger = logging.getLogger("camera_ai.capture.buffer")


class FrameBuffer:
    """Thread-safe, co gioi han, khong bao gio block khi put."""

    def __init__(self, maxsize: int = 5):
        if maxsize < 1:
            raise ValueError("maxsize phai >= 1")
        self._queue: "queue.Queue[Frame]" = queue.Queue(maxsize=maxsize)
        self._dropped_count = 0
        self._lock = threading.Lock()

    def put(self, frame: Frame) -> None:
        """Them frame; buffer day thi bo (va xoa pixel) frame cu nhat."""
        try:
            self._queue.put_nowait(frame)
            return
        except queue.Full:
            pass
        try:
            dispose_frame(self._queue.get_nowait())
            with self._lock:
                self._dropped_count += 1
        except queue.Empty:
            pass  # thread khac vua lay het
        try:
            self._queue.put_nowait(frame)
        except queue.Full:  # producer khac vua chen vao: bo frame nay
            dispose_frame(frame)
            with self._lock:
                self._dropped_count += 1
            logger.debug("Bo qua 1 khung hinh do race condition khi buffer day.")

    def get(self, timeout: Optional[float] = None) -> Optional[Frame]:
        """Frame tiep theo, None neu het ``timeout`` ma chua co."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def qsize(self) -> int:
        return self._queue.qsize()

    def clear(self) -> None:
        """Bo moi frame dang cho va xoa pixel cua chung. Frame consumer da lay ra thi consumer tu dispose."""
        while True:
            try:
                frame = self._queue.get_nowait()
            except queue.Empty:
                return
            dispose_frame(frame)

    @property
    def dropped_count(self) -> int:
        """So frame bi bo do buffer day: tang deu nghia la xu ly khong kip target_fps."""
        with self._lock:
            return self._dropped_count
