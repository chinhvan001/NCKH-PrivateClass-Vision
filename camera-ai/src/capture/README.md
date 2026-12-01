# Module `capture/`

Reads frames from a camera for the edge node.

| File | Content |
| --- | --- |
| `config.py` | `CaptureConfig`: source, target FPS, `live_video`, reconnect backoff |
| `camera_capture.py` | `CameraCapture`: opens the source, reads at the target FPS, reconnects; `redact_source` |
| `frame_buffer.py` | `FrameBuffer`: bounded and thread-safe, drops the oldest frame when full |
| `capture_worker.py` | `CaptureWorker`: runs `CameraCapture` on a background thread into a `FrameBuffer` |

The edge node builds the `CaptureConfig` from the camera's address on the web admin (`LocalPipelineConfig.to_capture_config`), or from `--video`.

```python
from src.capture import CaptureConfig, CaptureWorker
from src.privacy import dispose_frame

worker = CaptureWorker(CaptureConfig("rtsp://...", target_fps=3))  # keeps one frame in RAM
worker.start()  # raises CameraOpenError at once if the camera cannot be opened
try:
    frame = worker.buffer.get(timeout=1.0)  # newest frame, or None
    if frame is not None:
        try:
            ...  # inference
        finally:
            dispose_frame(frame)
finally:
    worker.stop()
```

## Sources

| Source | How it is read |
| --- | --- |
| Network camera (`rtsp://`, `http://`) | Every frame the camera sends is grabbed, and only the first one due is decoded. A network camera streams at its own rate whether anyone reads or not, so sleeping between reads would let frames pile up in FFmpeg's buffer and lag tens of seconds behind. Opening and reading give up after 10 s (`STREAM_TIMEOUT_MS`) instead of OpenCV's ~90 s. |
| Video file with `live_video` (`--video`, or a file path as a camera's address on the web) | Played by the wall clock like a camera: frames that fell behind are skipped, and the file loops at the end. |
| Video file without `live_video`, or a webcam index | Read frame by frame (`run_pipeline`, tests). |

Network cameras and `live_video` ask FFmpeg for hardware decoding (D3D11VA on Windows, VAAPI on Linux) when it is available. Set `CAMERA_HW_DECODE=0` in `.env` to turn it off if a driver misbehaves.

## Failures

- A camera that cannot be opened raises `CameraOpenError` from `open()` and `CaptureWorker.start()`. The edge node then reports the camera as unavailable and retries later.
- A read failure mid-stream does not raise: the frame is `None`, and the camera is reopened after a backoff of 2 s that doubles up to 30 s. After 10 failures in a row, an error is logged once.
- `CaptureWorker.stop()` interrupts the backoff, so a stopped worker never reopens the camera outside a session. Only the worker thread releases the camera, because `VideoCapture` is not thread-safe.

## Privacy

- Frames live in RAM only. The buffer holds one frame by default (`privacy.frame_buffer_size`). Frames it drops or clears are zeroed (`dispose_frame`), and the consumer disposes the frames it takes once inference is done.
- Camera URLs carry credentials, so logs and errors show only `redact_source(source)` (`rtsp://***@host/...`).

Tests: `tests/test_camera_capture.py`, `tests/test_capture_worker.py`, `tests/test_frame_buffer.py`.
