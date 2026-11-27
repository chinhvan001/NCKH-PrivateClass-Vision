"""Vong doi edge node theo phien giam sat (UC02, UC04), chay boi ``python -m src.main``.

``run()`` doc lai tiet hien tai cua camera (file web admin ghi, ``src/sync``) moi ``SESSION_POLL_SEC``
va chi luu ``{session_id: state}`` (``on_sessions``). Moi quyet dinh nam trong ``step()``: bat/tat
CaptureWorker theo trang thai phien va lich trong config, xu ly frame, heartbeat, ket qua phien.
Camera chi mo khi phien ``active`` va dang trong cua so lich.

Ket qua theo dong ho phien (giay da giam sat): ket qua phien va 1 window (thoi gian moi ghe o tung
trang thai tu the, de backend web tinh diem) moi ``RESULT_INTERVAL_SEC``, tong hop tung ghe moi
``EVALUATION_INTERVAL_SEC`` va lan cuoi khi het phien; record tung ghe khong roi edge.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from src.capture import CameraOpenError, CaptureWorker, Frame
from src.config import ClassLayoutError, LocalPipelineConfig
from src.engagement.back_turn import BackTurnDetector
from src.engagement.side_conversation import SideConversationDetector
from src.pipeline.alert_manager import AlertManager
from src.pipeline.engagement_pipeline import EngagementEngine, PoseProvider, process_frame
from src.privacy import (
    AlertEvent,
    SeatEvaluation,
    SeatResult,
    SeatWindow,
    SessionResult,
    SessionWindow,
    dispose_frame,
)
from src.seating import SeatGrid, SeatGridError
from src.sync import EdgeHeartbeat, LocalSink

logger = logging.getLogger("camera_ai.runtime")

LIVE_STATES = ("active", "paused")
MAX_FRAME_GAP_SEC = 5.0  # pause/mat camera chi lam dong ho phien tien toi da chung nay
CAMERA_TIMEOUT_SEC = 5.0  # khong co frame lau hon -> camera tam khong kha dung
CAMERA_RETRY_SEC = 10.0
LAYOUT_RETRY_SEC = 10.0  # chua nap duoc so do lop -> thu lai sau
SESSION_POLL_SEC = 1.0  # web bat dau/tam dung/ket thuc tiet: edge phan ung trong chung nay
# Ghi it de 5 camera tren 1 may nhe hon: web xem truc tiep moi 30 s, coi edge offline sau 90 s khong heartbeat
# (backend/services/monitoring_service.py EDGE_STALE_SEC). Canh bao van ghi ngay khi xay ra.
RESULT_INTERVAL_SEC = 30.0
EVALUATION_INTERVAL_SEC = 300.0
HEARTBEAT_INTERVAL_SEC = 30.0


@dataclass
class _Session:
    session_id: str
    grid: SeatGrid
    engine: EngagementEngine
    alerts: AlertManager
    resumed: bool  # phien da co ket qua tu lan chay truoc -> so lieu chi la mot phan
    clock_sec: float = 0.0  # giay da giam sat; pause va mat camera khong tinh (MAX_FRAME_GAP_SEC)
    last_frame_ts: float | None = None
    result_at: float = 0.0  # clock_sec lan ghi ket qua phien gan nhat
    evaluation_at: float = 0.0
    distraction: Counter = field(default_factory=Counter)  # seat_id -> so alert
    interaction: Counter = field(default_factory=Counter)  # seat_id -> so alert side_conversation
    run: str = field(default_factory=lambda: uuid.uuid4().hex[:8])  # dong ho phien chay lai tu 0 moi run
    window_seq: int = 0
    window_alerts: defaultdict = field(default_factory=lambda: defaultdict(Counter))  # seat_id -> loai -> so


class EdgeRuntime:
    """``seat_grid(session_id)`` nap so do ghe cua tiet (``config.session_seat_grid``), goi luc
    bat dau phien va chot cho ca phien. ``capture_factory`` tao CaptureWorker moi moi lan bat
    camera; nem ``CameraOpenError`` thi camera tam khong kha dung. ``now``/``monotonic`` duoc thay
    trong test."""

    def __init__(
        self,
        config: LocalPipelineConfig,
        pose_provider: PoseProvider,
        seat_grid: Callable[[str], SeatGrid],
        sink: LocalSink,
        capture_factory: Callable[[], CaptureWorker],
        *,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        monotonic: Callable[[], float] = time.monotonic,
        heartbeat_interval_sec: float = HEARTBEAT_INTERVAL_SEC,
        poll_sec: float = 0.5,
    ) -> None:
        self._config = config
        self._pose = pose_provider
        self._seat_grid = seat_grid
        self._sink = sink
        self._capture_factory = capture_factory
        self._now = now
        self._mono = monotonic
        self._heartbeat_interval_sec = heartbeat_interval_sec
        self._poll_sec = poll_sec
        self._states: dict[str, Any] = {}
        self._session: _Session | None = None
        self._worker: CaptureWorker | None = None
        self._in_schedule = False
        self._camera_ok: bool | None = None
        self._camera_retry_at = 0.0
        self._last_frame_mono = 0.0
        self._last_frame_at: datetime | None = None
        self._frames_seen = 0
        self._frames_processed = 0  # tu heartbeat truoc, de tinh fps
        self._heartbeat_status: str | None = None
        self._heartbeat_mono = monotonic()
        self._layout_failed = False  # co phien song nhung chua nap duoc so do lop
        self._layout_retry_at = 0.0

    def on_sessions(self, states: dict[str, Any]) -> None:
        """Trang thai moi nhat cua cac phien cua camera: ``{session_id: state}``."""
        self._states = dict(states)

    def step(self) -> None:
        """1 vong: dong bo phien -> bat/tat camera -> xu ly toi da 1 frame -> heartbeat."""
        states = self._states
        if self._session and states.get(self._session.session_id) not in LIVE_STATES:
            # "ended": giao vien ket thuc. Document bi xoa/trang thai la: phien dut ngang (UC04).
            self._end_session("completed" if states.get(self._session.session_id) == "ended" else "incomplete")
        if self._session is None:
            live = sorted(session_id for session_id, state in states.items() if state in LIVE_STATES)
            if not live:
                self._layout_failed = False
            elif self._mono() >= self._layout_retry_at:
                # ponytail: nhieu phien song trong 1 lop la loi phia app; lay id nho nhat cho on dinh
                self._start_session(live[0])

        self._in_schedule = self._config.schedule.allows(self._now())
        capture = self._session is not None and states.get(self._session.session_id) == "active" and self._in_schedule
        if self._worker is not None and not (capture and self._worker.is_alive):
            if capture:  # thread capture chet bat thuong: tat roi thu lai sau
                self._camera_ok, self._camera_retry_at = False, self._mono() + CAMERA_RETRY_SEC
            self._stop_capture()
        if capture and self._worker is None and self._mono() >= self._camera_retry_at:
            self._start_capture()
        if self._session is not None and self._session.alerts.active != capture:
            (self._session.alerts.resume if capture else self._session.alerts.pause)()

        if self._worker is None:
            time.sleep(self._poll_sec)
        else:
            frame = self._worker.buffer.get(timeout=self._poll_sec)
            if frame is not None:
                self._on_frame(frame)
            self._camera_ok = self._mono() - self._last_frame_mono < CAMERA_TIMEOUT_SEC
        self._heartbeat()

    def run(self, sessions: Callable[[], dict[str, Any]], should_stop: Callable[[], bool] = lambda: False) -> None:
        """Vong lap chinh. ``sessions()`` tra ``{session_id: state}`` cua camera, doc lai moi
        ``SESSION_POLL_SEC``; doc loi (file sua tay hong) thi giu trang thai cuoi cung biet duoc."""
        poll_at, failed = 0.0, False
        try:
            while not should_stop():
                if self._mono() >= poll_at:
                    poll_at = self._mono() + SESSION_POLL_SEC
                    try:
                        self.on_sessions(sessions())
                        failed = False
                    except (OSError, ValueError) as error:
                        if not failed:
                            logger.warning(
                                "Khong doc duoc tiet cua camera (%s), giu trang thai cu.", type(error).__name__
                            )
                        failed = True
                self.step()
        finally:
            self.close()

    def close(self) -> None:
        """Tat edge node: phien dang chay bi danh dau incomplete, heartbeat bao offline."""
        if self._session is not None:
            self._end_session("incomplete")
        self._heartbeat(online=False)

    def _start_session(self, session_id: str) -> None:
        try:
            grid = self._seat_grid(session_id)
        except (ClassLayoutError, SeatGridError) as error:  # message khong chua du lieu lop
            self._layout_failed, self._layout_retry_at = True, self._mono() + LAYOUT_RETRY_SEC
            logger.warning(
                "Chua nap duoc so do lop cho phien %s: %s Thu lai sau %.0fs.", session_id, error, LAYOUT_RETRY_SEC
            )
            return
        self._layout_failed = False
        thresholds = self._config.thresholds
        engine = EngagementEngine(
            grid,
            back_turn_detector=(
                BackTurnDetector(
                    max_face_visibility=thresholds.back_turn_max_face_visibility,
                    min_duration_sec=thresholds.back_turn_duration_sec,
                )
                if self._config.camera.angle_type == "frontal"
                else None
            ),
            side_conversation_detector=SideConversationDetector(
                max_pair_distance=thresholds.conversation_max_distance_px,
                min_duration_sec=thresholds.conversation_duration_sec,
            ),
        )
        resumed = self._sink.result_exists(session_id)
        self._session = _Session(session_id, grid, engine, AlertManager(session_id), resumed)
        self._publish_result(self._session, "running")
        logger.info("Bat dau phien %s%s.", session_id, " (tiep tuc sau gian doan)" if resumed else "")

    def _end_session(self, status: str) -> None:
        session, self._session = self._session, None
        if self._worker is not None:
            self._stop_capture()
        if session.resumed:
            status = "incomplete"
        self._publish_window(session, status)
        self._publish_evaluations(session)
        self._publish_result(session, status)
        logger.info("Ket thuc phien %s: %s.", session.session_id, status)

    def _publish_result(self, session: _Session, monitoring_status: str) -> None:
        seats = tuple(
            SeatResult(state.seat_id, state.concentration, session.interaction[state.seat_id], state.status)
            for state in session.engine.seat_states(session.clock_sec)
        )
        self._sink.set_result(
            SessionResult(session.session_id, self._config.camera.camera_id, self._now(), monitoring_status, seats)
        )
        session.result_at = session.clock_sec

    def _publish_evaluations(self, session: _Session) -> None:
        now = self._now()
        self._sink.set_evaluations(
            SeatEvaluation(
                session.session_id,
                state.seat_id,
                now,
                state.concentration,
                state.avg_concentration,
                session.distraction[state.seat_id],
                state.observed_sec,
            )
            for state in session.engine.seat_states(session.clock_sec)
        )
        session.evaluation_at = session.clock_sec

    def _publish_window(self, session: _Session, monitoring_status: str) -> None:
        """Thoi gian moi ghe o tung trang thai tu the tu window truoc, cho backend web tinh diem."""
        seats = tuple(
            SeatWindow(
                state.seat_id,
                state.seconds["normal"],
                state.seconds["slumping"],
                state.seconds["head_drop"],
                state.last_seen,
                state.last_state,
                state.last_behaviour,
                dict(session.window_alerts.pop(state.seat_id, {})),
            )
            for state in session.engine.take_window(session.clock_sec)
        )
        self._sink.add_window(
            SessionWindow(
                session.session_id,
                self._config.camera.camera_id,
                session.run,
                session.window_seq,
                session.result_at,  # window ghi cung luc voi ket qua phien, ke ca lan ghi dau luc bat dau phien
                session.clock_sec,
                self._now(),
                monitoring_status,
                seats,
            )
        )
        session.window_seq += 1

    def _on_alert(self, session: _Session, alert: AlertEvent) -> None:
        session.distraction[alert.seat_id] += 1
        if alert.type == "side_conversation":
            session.interaction[alert.seat_id] += 1
        session.window_alerts[alert.seat_id][alert.type] += 1
        self._sink.add_alert(alert)

    def _start_capture(self) -> None:
        try:
            worker = self._capture_factory()  # nguon camera tren web: chua them camera hoac file loi
            worker.start()
        except CameraOpenError as error:  # message da an credential (redact_source)
            self._camera_ok, self._camera_retry_at = False, self._mono() + CAMERA_RETRY_SEC
            logger.warning("%s Thu lai sau %.0fs.", error, CAMERA_RETRY_SEC)
            return
        self._worker, self._last_frame_mono = worker, self._mono()  # cho frame dau toi da CAMERA_TIMEOUT_SEC

    def _stop_capture(self) -> None:
        self._worker.stop()  # giai phong camera, xoa frame con trong buffer
        self._worker = None

    def _on_frame(self, frame: Frame) -> None:
        session = self._session
        self._last_frame_mono = self._mono()
        self._last_frame_at = datetime.fromtimestamp(frame.timestamp, timezone.utc)
        self._frames_seen += 1
        if (self._frames_seen - 1) % self._config.sampling.inference_every_n_frames:
            dispose_frame(frame)
            return
        if session.last_frame_ts is not None:
            session.clock_sec += min(max(frame.timestamp - session.last_frame_ts, 0.0), MAX_FRAME_GAP_SEC)
        session.last_frame_ts = frame.timestamp
        height, width = frame.image.shape[:2]
        session.grid.fit_to(width, height)  # o ghe ve tren anh chup co the khac do phan giai luong camera
        process_frame(
            frame,
            session.clock_sec,
            self._pose,
            session.engine,
            lambda record: None,  # record tung ghe chi dung noi bo; web nhan ket qua tong hop ben duoi
            session.alerts,
            lambda alert: self._on_alert(session, alert),
        )
        self._frames_processed += 1
        if session.clock_sec - session.result_at >= RESULT_INTERVAL_SEC:
            self._publish_window(session, "running")  # truoc _publish_result: window bat dau tu result_at
            self._publish_result(session, "running")
        if session.clock_sec - session.evaluation_at >= EVALUATION_INTERVAL_SEC:
            self._publish_evaluations(session)

    def _status(self) -> str:
        if self._session is None:
            return "unavailable" if self._layout_failed else "idle"
        if self._states.get(self._session.session_id) == "paused":
            return "paused"
        if not self._in_schedule:
            return "outside_schedule"
        return "monitoring" if self._worker is not None and self._camera_ok else "unavailable"

    def _heartbeat(self, online: bool = True) -> None:
        """Gui khi trang thai doi hoac moi ``heartbeat_interval_sec``."""
        now, status = self._mono(), self._status()
        elapsed = now - self._heartbeat_mono
        if online and status == self._heartbeat_status and elapsed < self._heartbeat_interval_sec:
            return
        self._sink.set_heartbeat(
            EdgeHeartbeat(
                online=online,
                status=status,
                session_id=self._session.session_id if self._session else None,
                fps=round(self._frames_processed / elapsed, 1) if elapsed > 0 else 0.0,
                camera_ok=self._camera_ok,
                last_frame_at=self._last_frame_at,
                updated_at=self._now(),
            )
        )
        self._heartbeat_status, self._heartbeat_mono, self._frames_processed = status, now, 0
