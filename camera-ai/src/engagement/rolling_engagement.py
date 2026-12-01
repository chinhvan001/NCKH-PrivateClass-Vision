"""Diem tap trung cua 1 ghe chi trong ``window_sec`` giay gan nhat (``concentration`` tren man hinh truc tiep).

Cong thuc nhu SeatEngagementTracker (tu dau phien, cho bao cao cuoi buoi); hai tracker chay song song doc lap.
"""

import logging
from dataclasses import dataclass
from typing import List, Optional

from src.engagement.engagement_score import (
    DEFAULT_SLUMP_CREDIT,
    EngagementScore,
    classify_posture_state,
    compute_score_from_durations,
)

logger = logging.getLogger("camera_ai.engagement")

# 2 lan quan sat cach nhau hon chung nay: hoc sinh roi cho hoac bi che lau. Khoang trong do khong thuoc trang thai
# nao, thay vi gan het cho trang thai thay duoc sau no.
DEFAULT_MAX_GAP_SEC = 30.0


@dataclass
class _Segment:
    start: float
    end: float
    state: str  # normal | slumping | head_drop

    @property
    def duration(self) -> float:
        return self.end - self.start


class RollingSeatEngagementTracker:
    def __init__(
        self,
        seat_id: str,
        window_sec: float = 300.0,
        slump_credit: float = DEFAULT_SLUMP_CREDIT,
        max_gap_sec: float = DEFAULT_MAX_GAP_SEC,
    ):
        self._seat_id = seat_id
        self._window_sec = window_sec
        self._slump_credit = slump_credit
        self._max_gap_sec = max_gap_sec
        self._segments: List[_Segment] = []
        self._last_timestamp: Optional[float] = None

    def update(
        self,
        timestamp: float,
        is_head_drop_event: bool,
        is_slumping_event: bool,
        hand_activity: Optional[bool] = None,
        is_slumped_over: Optional[bool] = None,
    ) -> None:
        """Cung dau vao voi SeatEngagementTracker.update()."""
        current_state = classify_posture_state(is_head_drop_event, is_slumping_event, hand_activity, is_slumped_over)
        if self._last_timestamp is not None:
            elapsed = timestamp - self._last_timestamp
            if elapsed > self._max_gap_sec:
                logger.debug(
                    "Seat '%s': khoang trong %.1fs (> %.1fs) khong tinh diem.",
                    self._seat_id,
                    elapsed,
                    self._max_gap_sec,
                )
            elif elapsed > 0:
                self._segments.append(_Segment(self._last_timestamp, timestamp, current_state))
        self._last_timestamp = timestamp
        self._prune_old_segments(timestamp)

    def _prune_old_segments(self, now: float) -> None:
        """Bo segment nam ngoai cua so [now - window_sec, now], cat bot segment nam vat qua mep."""
        cutoff = now - self._window_sec
        self._segments = [
            _Segment(max(seg.start, cutoff), seg.end, seg.state) for seg in self._segments if seg.end > cutoff
        ]

    def compute_score(self) -> EngagementScore:
        """Diem va so dot tinh tren cac segment con trong cua so."""
        time_by_state = {"normal": 0.0, "slumping": 0.0, "head_drop": 0.0}
        counts = {"slumping": 0, "head_drop": 0}
        previous_state = None
        for seg in self._segments:
            time_by_state[seg.state] += seg.duration
            if seg.state in counts and seg.state != previous_state:
                counts[seg.state] += 1
            previous_state = seg.state
        return EngagementScore(
            seat_id=self._seat_id,
            score=compute_score_from_durations(
                time_by_state["normal"], time_by_state["slumping"], time_by_state["head_drop"], self._slump_credit
            ),
            time_normal=time_by_state["normal"],
            time_slumping=time_by_state["slumping"],
            time_head_drop=time_by_state["head_drop"],
            head_drop_count=counts["head_drop"],
            slumping_count=counts["slumping"],
        )
