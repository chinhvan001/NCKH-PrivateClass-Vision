"""Tu tin hieu tu the tung frame ra su kien keo dai cho 1 ghe: lam muot, moc "nhin thang"/"ngoi thang" cua ghe,
nguong va thoi gian duy tri.

Moi nguong thoi gian tinh theo timestamp thuc (giay), khong theo so frame: FPS xu ly thap va dao dong.
"""

import logging
import statistics
from collections import deque
from dataclasses import dataclass
from typing import Deque, List, Optional, Tuple

logger = logging.getLogger("camera_ai.engagement")


@dataclass
class PostureThresholds:
    """Nguong tu the. So lieu va cach chon: docs/calibration.md (SCB-Dataset va clip lop that).

    head_drop_ratio_threshold: head_drop_ratio duoi muc nay la cui xuong ban (doc/viet), chua phai buon ngu.
        Ngoi thang ~0.6, doc ~0.3, viet ~0.1. Dung khi ghe chua co moc nhin thang.
    slumped_head_ratio_threshold: gục (buon ngu) khi ty so duoi muc nay (mui ngang hoac duoi vai), hoac khi cui
        dau kem than lech qua torso_deviation_threshold_deg.
    desk_head_drop / desk_ear_rise: cui xuong ban so voi tu the nhin thang cua chinh ghe (FrontalBaseline): ty so
        cui dau giam it nhat desk_head_drop, hoac tai cao hon mat them it nhat desk_ear_rise.
    head_turn_ratio_threshold: |huong dau - huong dau luc nhin thang| tu muc nay la quay dau (cham clip).
    torso_deviation_threshold_deg: than lech khoi goc ngoi thang cua ghe qua muc nay la slumping.
    sustained_duration_sec: dieu kien phai duy tri lien tuc chung nay moi la su kien ("head drop > 5s").
    """

    head_drop_ratio_threshold: float = 0.4
    torso_deviation_threshold_deg: float = 15.0
    sustained_duration_sec: float = 5.0
    slumped_head_ratio_threshold: float = 0.0
    desk_head_drop: float = 0.12
    desk_ear_rise: float = 0.06
    head_turn_ratio_threshold: float = 0.18


@dataclass(frozen=True)
class FrontalPose:
    """Tu the "nhin thang" cua 1 ghe: huong dau, ty so cui dau, do cao tai-mat (None: chua do duoc)."""

    turn: float
    head_ratio: Optional[float]
    ear_eye: Optional[float]


def is_head_down(
    head_drop_ratio: Optional[float],
    ear_eye_offset: Optional[float],
    frontal: Optional[FrontalPose],
    thresholds: PostureThresholds,
) -> Optional[bool]:
    """Cui xuong ban o frame nay? So voi tu the nhin thang cua ghe neu da co, khong thi so ty so voi nguong tuyet
    doi. None: thieu keypoint, khong ket luan."""
    if frontal is None or frontal.head_ratio is None:
        return None if head_drop_ratio is None else head_drop_ratio < thresholds.head_drop_ratio_threshold
    checks = []
    if head_drop_ratio is not None:
        checks.append(head_drop_ratio - frontal.head_ratio < -thresholds.desk_head_drop)
    if ear_eye_offset is not None and frontal.ear_eye is not None:
        checks.append(ear_eye_offset - frontal.ear_eye < -thresholds.desk_ear_rise)
    return any(checks) if checks else None


def is_slumped_over(
    head_drop_ratio: Optional[float], torso_deviation_deg: Optional[float], thresholds: PostureThresholds
) -> bool:
    """Gục (buon ngu): mui ngang/thap hon vai, hoac dau cui kem than lech qua nguong. Cui nhe la doc/viet."""
    if head_drop_ratio is None:
        return False
    if head_drop_ratio < thresholds.slumped_head_ratio_threshold:
        return True
    return (
        head_drop_ratio < thresholds.head_drop_ratio_threshold
        and torso_deviation_deg is not None
        and abs(torso_deviation_deg) > thresholds.torso_deviation_threshold_deg
    )


class FrontalBaseline:
    """Tu the "nhin thang" cua 1 ghe: trung vi cac khung gan day co khoang cach 2 mat (so voi vai) thuoc 25% lon
    nhat, vi dau huong thang camera thi 2 mat cach xa nhat. Goc camera lam ghe o ria trong nhu dang quay/cui du
    nhin thang; trung vi moi khung thi bi keo ve tu the hoc sinh hay ngoi nhat. Chua du ``min_samples`` khung: None.

    ponytail: tinh lai moi ``refresh_every`` mau (sort toi da ``max_samples``); doi sang cau truc gia tang neu so
    ghe x FPS lon hon nhieu so voi 40 ghe x 5 Hz."""

    def __init__(self, max_samples: int = 1500, min_samples: int = 25, refresh_every: int = 25):
        if max_samples < min_samples or min_samples < 4 or refresh_every < 1:
            raise ValueError("FrontalBaseline: can 4 <= min_samples <= max_samples va refresh_every >= 1.")
        self._samples: Deque[Tuple[float, Optional[float], Optional[float], Optional[float]]] = deque(
            maxlen=max_samples
        )
        self._min_samples = min_samples
        self._refresh_every = refresh_every
        self._since_refresh = 0
        self._value: Optional[FrontalPose] = None

    def add(
        self,
        eye_distance: Optional[float],
        head_turn: Optional[float],
        head_drop_ratio: Optional[float],
        ear_eye_offset: Optional[float],
    ) -> Optional[FrontalPose]:
        if eye_distance is not None:
            self._samples.append((eye_distance, head_turn, head_drop_ratio, ear_eye_offset))
            self._since_refresh += 1
            full = len(self._samples) >= self._min_samples
            if full and (self._since_refresh >= self._refresh_every or len(self._samples) == self._min_samples):
                self._refresh()
        return self.value

    def _refresh(self) -> None:
        cut = statistics.quantiles([sample[0] for sample in self._samples], n=4)[2]
        top = [sample for sample in self._samples if sample[0] >= cut]

        def median(index: int) -> Optional[float]:
            values = [sample[index] for sample in top if sample[index] is not None]
            return statistics.median(values) if values else None

        self._value = FrontalPose(turn=median(1) or 0.0, head_ratio=median(2), ear_eye=median(3))
        self._since_refresh = 0

    @property
    def value(self) -> Optional[FrontalPose]:
        return self._value if len(self._samples) >= self._min_samples else None


class RollingSmoother:
    """Trung binh cac mau trong ``window_sec`` giay gan nhat: 1 frame keypoint nhieu khong lam sai nguong."""

    def __init__(self, window_sec: float = 3.0):
        self._window_sec = window_sec
        self._samples: List[Tuple[float, float]] = []  # (timestamp, value)

    def add(self, timestamp: float, value: Optional[float]) -> Optional[float]:
        """Them mau (None: frame khong tinh duoc, bo qua); None khi cua so khong con mau nao."""
        if value is not None:
            self._samples.append((timestamp, value))
        cutoff = timestamp - self._window_sec
        self._samples = [(t, v) for t, v in self._samples if t >= cutoff]
        return statistics.mean(v for _, v in self._samples) if self._samples else None


class BaselineEstablisher:
    """Goc than "ngoi thang" cua 1 ghe: trung vi goc than trong ``calibration_duration_sec`` giay dau, roi giu nguyen
    ca phien (hoc sinh ngoi co dinh)."""

    def __init__(self, calibration_duration_sec: float = 5.0):
        self._calibration_duration_sec = calibration_duration_sec
        self._start_time: Optional[float] = None
        self._samples: List[float] = []
        self._baseline: Optional[float] = None

    def add_sample(self, timestamp: float, torso_angle: Optional[float]) -> None:
        """Them mau trong giai doan calibration; da chot baseline thi bo qua."""
        if self._baseline is not None:
            return
        if self._start_time is None:
            self._start_time = timestamp
        if torso_angle is not None:
            self._samples.append(torso_angle)
        if timestamp - self._start_time >= self._calibration_duration_sec:
            self._finalize()

    def _finalize(self) -> None:
        if self._samples:
            self._baseline = statistics.median(self._samples)
            return
        # Hong bi che suot giai doan calibration: coi nhu than thang, khong cho mau khong bao gio toi.
        self._baseline = 0.0
        logger.warning(
            "Khong thu duoc mau goc than nao trong %.1fs calibration (hong bi che?): dung baseline 0.0.",
            self._calibration_duration_sec,
        )

    @property
    def is_ready(self) -> bool:
        return self._baseline is not None

    @property
    def baseline_angle(self) -> Optional[float]:
        return self._baseline


_FROM_RATIO = object()  # PostureMonitor.update: khong truyen head_down thi so head_drop_ratio voi nguong tuyet doi


class PostureMonitor:
    """1 ghe: cui dau / than lech da duy tri lien tuc qua ``sustained_duration_sec`` chua.

    Mau thieu (None) khong reset va cung khong noi dai dot dang dem: chi mot lan doc XAC NHAN het dieu kien moi
    reset, vi mat keypoint 1-2 frame la binh thuong."""

    def __init__(self, thresholds: Optional[PostureThresholds] = None):
        self._thresholds = thresholds or PostureThresholds()
        self._head_drop_start: Optional[float] = None
        self._slump_start: Optional[float] = None

    def update(
        self,
        timestamp: float,
        head_drop_ratio: Optional[float],
        torso_deviation_deg: Optional[float],
        head_down: object = _FROM_RATIO,
    ) -> Tuple[bool, bool]:
        """Tra ve (is_head_drop_event, is_slumping_event): dieu kien da duy tri du lau tinh den ``timestamp``.

        head_down: cui dau o mau nay da quyet dinh san (EngagementEngine: is_head_down so voi tu the nhin thang);
        None = thieu du lieu."""
        if head_down is _FROM_RATIO:
            head_down = (
                None if head_drop_ratio is None else head_drop_ratio < self._thresholds.head_drop_ratio_threshold
            )
        is_head_drop_event = self._update_condition(timestamp, head_down, is_active=bool, state_attr="_head_drop_start")
        is_slumping_event = self._update_condition(
            timestamp,
            torso_deviation_deg,
            is_active=lambda v: abs(v) > self._thresholds.torso_deviation_threshold_deg,
            state_attr="_slump_start",
        )
        return is_head_drop_event, is_slumping_event

    def _update_condition(self, timestamp, value, is_active, state_attr: str) -> bool:
        start_time = getattr(self, state_attr)
        if value is None:
            pass  # thieu du lieu: giu nguyen
        elif is_active(value):
            if start_time is None:
                start_time = timestamp
                setattr(self, state_attr, start_time)
        else:
            start_time = None
            setattr(self, state_attr, None)
        return start_time is not None and timestamp - start_time >= self._thresholds.sustained_duration_sec

    @property
    def head_drop_since(self) -> Optional[float]:
        """Luc bat dau dot cui dau dang duy tri (None neu khong co)."""
        return self._head_drop_start
