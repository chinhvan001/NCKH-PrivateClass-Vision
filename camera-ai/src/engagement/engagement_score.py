"""Diem tap trung 0-100 cua 1 ghe tu thoi gian o 3 trang thai tu the.

normal tinh du, slumping tinh mot phan (``slump_credit``), head_drop (buon ngu) khong tinh:
diem = 100 * (1 - ty le head_drop - (1 - slump_credit) * ty le slumping).
"""

from dataclasses import dataclass
from typing import Optional

DEFAULT_SLUMP_CREDIT = 0.5


def classify_posture_state(
    is_head_drop_event: bool,
    is_slumping_event: bool,
    hand_activity: Optional[bool] = None,
    is_slumped_over: Optional[bool] = None,
) -> str:
    """Trang thai tu the cua 1 lan quan sat: "normal", "slumping" hoac "head_drop".

    Cui dau keo dai (``is_head_drop_event``):
    - biet ``is_slumped_over`` (EngagementEngine luon truyen): gục han la head_drop; cui nhe la doc/viet, tay cu dong
      la normal, con lai slumping. Tay khong doi duoc ket luan gục: keypoint rung o nguoi gục doc thanh tay cu dong.
    - khong biet: tay yen la head_drop, tay cu dong la normal, khong ro tay la slumping (khong phat oan).
    Khong cui dau: slumping neu than lech keo dai, khong thi normal.
    """
    if is_head_drop_event and is_slumped_over is not None:
        if is_slumped_over:
            return "head_drop"
        return "normal" if hand_activity is True else "slumping"
    if is_head_drop_event:
        if hand_activity is True:
            return "normal"
        if hand_activity is False:
            return "head_drop"
        return "slumping"
    if is_slumping_event:
        return "slumping"
    return "normal"


def compute_score_from_durations(
    time_normal: float,
    time_slumping: float,
    time_head_drop: float,
    slump_credit: float = DEFAULT_SLUMP_CREDIT,
) -> Optional[float]:
    """Diem theo cong thuc o dau file; None khi tong thoi gian bang 0."""
    time_total = time_normal + time_slumping + time_head_drop
    if time_total <= 0:
        return None
    ratio_slumping = time_slumping / time_total
    ratio_head_drop = time_head_drop / time_total
    raw_score = 100 * (1 - ratio_head_drop - (1 - slump_credit) * ratio_slumping)
    return max(0.0, min(100.0, raw_score))


@dataclass
class EngagementScore:
    """``score`` None: ghe chua co du lieu (khac 0: co du lieu va rat kem). ``*_count``: so lan bat dau 1 dot, chi
    so phu khong vao cong thuc."""

    seat_id: str
    score: Optional[float]
    time_normal: float
    time_slumping: float
    time_head_drop: float
    head_drop_count: int
    slumping_count: int

    @property
    def time_total(self) -> float:
        return self.time_normal + self.time_slumping + self.time_head_drop


class SeatEngagementTracker:
    """Diem 1 ghe tu dau phien (bao cao cuoi buoi); diem cua so gan day: RollingSeatEngagementTracker."""

    def __init__(self, seat_id: str, slump_credit: float = DEFAULT_SLUMP_CREDIT):
        self._seat_id = seat_id
        self._slump_credit = slump_credit
        self._time_normal = 0.0
        self._time_slumping = 0.0
        self._time_head_drop = 0.0
        self._head_drop_count = 0
        self._slumping_count = 0
        self._last_timestamp: Optional[float] = None
        self._last_state: Optional[str] = None

    def update(
        self,
        timestamp: float,
        is_head_drop_event: bool,
        is_slumping_event: bool,
        hand_activity: Optional[bool] = None,
        is_slumped_over: Optional[bool] = None,
    ) -> None:
        """1 lan quan sat (tham so: ``classify_posture_state``). Khoang tu lan truoc toi nay tinh vao trang thai VUA
        quan sat: frame moi xac nhan trang thai do dung suot khoang vua qua."""
        current_state = classify_posture_state(is_head_drop_event, is_slumping_event, hand_activity, is_slumped_over)
        if self._last_timestamp is not None and timestamp > self._last_timestamp:
            elapsed = timestamp - self._last_timestamp
            if current_state == "head_drop":
                self._time_head_drop += elapsed
            elif current_state == "slumping":
                self._time_slumping += elapsed
            else:
                self._time_normal += elapsed
        if current_state == "head_drop" and self._last_state != "head_drop":
            self._head_drop_count += 1
        if current_state == "slumping" and self._last_state != "slumping":
            self._slumping_count += 1
        self._last_timestamp = timestamp
        self._last_state = current_state

    def compute_score(self) -> EngagementScore:
        return EngagementScore(
            seat_id=self._seat_id,
            score=compute_score_from_durations(
                self._time_normal, self._time_slumping, self._time_head_drop, self._slump_credit
            ),
            time_normal=self._time_normal,
            time_slumping=self._time_slumping,
            time_head_drop=self._time_head_drop,
            head_drop_count=self._head_drop_count,
            slumping_count=self._slumping_count,
        )
