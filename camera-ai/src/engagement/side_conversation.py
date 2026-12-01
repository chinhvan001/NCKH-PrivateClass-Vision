"""Canh bao noi chuyen rieng: 2 ghe gan nhau cung quay mat ve phia nhau mot luc.

Chi la dau hieu can quan sat: video khong co tieng, khong phan biet duoc noi chuyen voi quay sang nghe hay dua do.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Tuple

from src.detection.pose_detector import PersonPose
from src.engagement.posture import DEFAULT_HEAD_TURN_RATIO, compute_head_turn_ratio, shoulder_center


@dataclass(frozen=True)
class SideConversationEvent:
    """Canh bao cho mot cap ghe, da vuot nguong duy tri thoi gian."""

    first_seat_id: str
    second_seat_id: str
    duration_sec: float


@dataclass
class _PairState:
    active_since: float
    last_seen: float


class SideConversationDetector:
    """Cap ghe cach nhau toi da ``max_pair_distance`` pixel, ca 2 mui lech ve phia nguoi kia so voi trung diem vai,
    duy tri ``min_duration_sec``. Thieu keypoint mat/vai thi bo qua cap do."""

    def __init__(
        self,
        max_pair_distance: float = 260.0,
        min_head_turn_ratio: float = DEFAULT_HEAD_TURN_RATIO,
        min_duration_sec: float = 3.0,
        max_gap_sec: float = 2.0,
    ) -> None:
        # max_gap_sec: mat hanh vi chung nay van cung 1 dot; 2 s (nhu AlertManager) chiu duoc 1 frame hut o 1 FPS
        if max_pair_distance <= 0 or min_duration_sec <= 0 or max_gap_sec < 0:
            raise ValueError("Nguong khoang cach/thoi gian khong hop le.")
        if not 0 <= min_head_turn_ratio <= 1:
            raise ValueError("min_head_turn_ratio phai nam trong [0, 1].")
        self.max_pair_distance = max_pair_distance
        self.min_head_turn_ratio = min_head_turn_ratio
        self.min_duration_sec = min_duration_sec
        self.max_gap_sec = max_gap_sec
        self._states: Dict[Tuple[str, str], _PairState] = {}

    def update(
        self,
        timestamp: float,
        people_by_seat: Mapping[str, PersonPose],
        turn_baselines: Optional[Mapping[str, float]] = None,
    ) -> List[SideConversationEvent]:
        """Cac cap da duy tri du lau o frame nay. Moi nguoi chi ghep voi 1 nguoi gan nhat, de hoc sinh ngoi giua 2 ban
        khong tao 2 canh bao cung luc. ``turn_baselines``: huong dau luc nhin thang cua tung ghe
        (posture_monitor.FrontalBaseline), thieu ghe thi lay 0."""
        baselines = turn_baselines or {}
        candidates = []
        items = sorted(people_by_seat.items())
        for index, (first_id, first) in enumerate(items):
            first_center = shoulder_center(first)
            if first_center is None:
                continue
            for second_id, second in items[index + 1 :]:
                second_center = shoulder_center(second)
                if second_center is None:
                    continue
                distance = math.dist(first_center, second_center)
                if distance > self.max_pair_distance:
                    continue
                first_turn = self._relative_turn(first_id, first, baselines)
                second_turn = self._relative_turn(second_id, second, baselines)
                if self._faces_toward_each_other(first_turn, first_center, second_turn, second_center):
                    candidates.append((distance, (first_id, second_id)))

        active_pairs = set()
        occupied = set()
        for _, pair in sorted(candidates):
            if pair[0] in occupied or pair[1] in occupied:
                continue
            active_pairs.add(pair)
            occupied.update(pair)

        events = []
        for pair in active_pairs:
            state = self._states.get(pair)
            if state is None:
                state = _PairState(active_since=timestamp, last_seen=timestamp)
                self._states[pair] = state
            else:
                state.last_seen = timestamp
            duration = timestamp - state.active_since
            if duration >= self.min_duration_sec:
                events.append(SideConversationEvent(*pair, duration_sec=duration))

        # Cap vang mat qua max_gap_sec: dot moi phai tich luy lai tu dau.
        self._states = {
            pair: state
            for pair, state in self._states.items()
            if pair in active_pairs or timestamp - state.last_seen <= self.max_gap_sec
        }
        return sorted(events, key=lambda event: (event.first_seat_id, event.second_seat_id))

    @staticmethod
    def _relative_turn(seat_id: str, person: PersonPose, baselines: Mapping[str, float]) -> Optional[float]:
        """Huong dau so voi huong dau thuong ngay cua ghe (am = trai, duong = phai)."""
        turn = compute_head_turn_ratio(person)
        return None if turn is None else turn - baselines.get(seat_id, 0.0)

    def _faces_toward_each_other(
        self,
        first_turn: Optional[float],
        first_center: Tuple[float, float],
        second_turn: Optional[float],
        second_center: Tuple[float, float],
    ) -> bool:
        if first_turn is None or second_turn is None:
            return False
        direction = 1 if second_center[0] > first_center[0] else -1
        return (
            first_turn * direction >= self.min_head_turn_ratio and second_turn * direction <= -self.min_head_turn_ratio
        )
