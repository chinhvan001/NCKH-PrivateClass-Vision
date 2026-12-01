"""Canh bao quay lung: thay ro vai nhung khong thay mat mot luc. Chi dung voi camera frontal.

Khung xuong 2D khong phan biet duoc quay lung voi mat bi tay hay nguoi khac che: day la dau hieu can quan sat.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional

from src.detection.pose_detector import PersonPose
from src.engagement.posture import compute_face_visibility_score, shoulder_center


@dataclass(frozen=True)
class BackTurnEvent:
    seat_id: str
    duration_sec: float
    face_visibility: float


@dataclass
class _SeatState:
    active_since: float
    last_seen: float


class BackTurnDetector:
    """Ghe co ``face_visibility`` (posture.compute_face_visibility_score) <= ``max_face_visibility`` trong khi thay
    2 vai, duy tri ``min_duration_sec``."""

    def __init__(
        self,
        max_face_visibility: float = 0.20,
        min_duration_sec: float = 2.0,
        max_gap_sec: float = 2.0,
    ) -> None:
        # max_gap_sec: mat hanh vi chung nay van cung 1 dot; 2 s (nhu AlertManager) chiu duoc 1 frame hut o 1 FPS
        if not 0 <= max_face_visibility <= 1 or min_duration_sec <= 0 or max_gap_sec < 0:
            raise ValueError("Nguong BackTurnDetector khong hop le.")
        self.max_face_visibility = max_face_visibility
        self.min_duration_sec = min_duration_sec
        self.max_gap_sec = max_gap_sec
        self._states: Dict[str, _SeatState] = {}

    def update(self, timestamp: float, people_by_seat: Mapping[str, PersonPose]) -> List[BackTurnEvent]:
        events = []
        active_seats = set()
        for seat_id, person in people_by_seat.items():
            visibility = self._face_visibility_if_shoulders_visible(person)
            if visibility is None or visibility > self.max_face_visibility:
                continue
            active_seats.add(seat_id)
            state = self._states.get(seat_id)
            if state is None:
                state = _SeatState(active_since=timestamp, last_seen=timestamp)
                self._states[seat_id] = state
            else:
                state.last_seen = timestamp
            duration = timestamp - state.active_since
            if duration >= self.min_duration_sec:
                events.append(BackTurnEvent(seat_id, duration, visibility))

        self._states = {
            seat_id: state
            for seat_id, state in self._states.items()
            if seat_id in active_seats or timestamp - state.last_seen <= self.max_gap_sec
        }
        return sorted(events, key=lambda event: event.seat_id)

    @staticmethod
    def _face_visibility_if_shoulders_visible(person: PersonPose) -> Optional[float]:
        if shoulder_center(person) is None:
            return None
        visibility = compute_face_visibility_score(person)
        return 0.0 if visibility is None else visibility
