"""Doc camera: CameraCapture (FPS muc tieu, tu ket noi lai), CaptureWorker chay nen vao FrameBuffer drop-oldest."""

from .camera_capture import CameraCapture, CameraOpenError, Frame
from .capture_worker import CaptureWorker
from .config import CaptureConfig
from .frame_buffer import FrameBuffer

__all__ = [
    "CameraCapture",
    "CameraOpenError",
    "Frame",
    "CaptureConfig",
    "FrameBuffer",
    "CaptureWorker",
]
