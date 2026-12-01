"""Gan moi nguoi (khung xuong) vao 1 ghe theo vi tri vai, giu seat_id on dinh qua cac frame.

Keypoint rung giua cac frame co the lam nguoi ngoi yen "nhay" qua lai giua 2 ghe gan nhau, nen nguoi o gan vi tri cu
cua 1 ghe dang theo doi giu ghe do; chi nguoi khong khop ghe nao moi tim ghe gan nhat. Ghe khong thay nguoi (cui thap,
bi che) van duoc giu toi ``max_missing_frames`` frame lien tiep.
"""

import logging
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from src.detection.pose_detector import PersonPose
from src.seating.seat_grid import SeatGrid

logger = logging.getLogger("camera_ai.seating")

MIN_SHOULDER_CONFIDENCE = 0.3


@dataclass
class SeatAssignment:
    seat_id: str
    person: PersonPose
    distance: float  # pixel tu vi tri vai den tam ghe


def shoulder_midpoint(person: PersonPose) -> Optional[Tuple[float, float]]:
    """Vi tri cua 1 nguoi: trung diem 2 vai, hoac vai con thay neu 1 vai bi che; None neu khong thay vai nao.
    Vai on dinh hon dau khi cui hay nga nguoi."""
    left, right = person.get_keypoint("left_shoulder"), person.get_keypoint("right_shoulder")
    left_ok = left is not None and left[2] >= MIN_SHOULDER_CONFIDENCE
    right_ok = right is not None and right[2] >= MIN_SHOULDER_CONFIDENCE
    if left_ok and right_ok:
        return ((left[0] + right[0]) / 2.0, (left[1] + right[1]) / 2.0)
    if left_ok:
        return (left[0], left[1])
    if right_ok:
        return (right[0], right[1])
    return None


@dataclass
class _SeatState:
    last_assignment: SeatAssignment
    last_position: Tuple[float, float]
    missing_count: int = 0


class SeatTracker:
    def __init__(
        self,
        grid: SeatGrid,
        max_missing_frames: int = 15,
        continuity_threshold: float = 40.0,
        max_distance: Optional[float] = None,
    ):
        """continuity_threshold (pixel): nguoi cach vi tri cu cua 1 ghe trong khoang nay la cung nguoi ngoi do; lon
        hon do rung cua keypoint, nho hon nua khoang cach 2 ghe ke nhau. max_distance: nguoi cach tam ghe gan nhat
        xa hon khong duoc gan (vd giao vien di lai)."""
        self._grid = grid
        self._max_missing_frames = max_missing_frames
        self._continuity_threshold = continuity_threshold
        self._max_distance = max_distance
        self._states: Dict[str, _SeatState] = {}

    def update(self, people: List[PersonPose]) -> Dict[str, SeatAssignment]:
        """Goi moi frame. Tra ve ``current_assignments``."""
        previous_states = dict(self._states)
        best_by_seat: Dict[str, Tuple[PersonPose, Tuple[float, float], float]] = {}
        for person in people:
            position = shoulder_midpoint(person)
            if position is None:
                continue
            seat_id, distance = self._choose_seat(*position, previous_states)
            if seat_id is None:
                continue
            current = best_by_seat.get(seat_id)
            if current is None or distance < current[2]:  # 2 nguoi cung chon 1 ghe: giu nguoi gan tam ghe hon
                best_by_seat[seat_id] = (person, position, distance)

        for seat_id, (person, position, distance) in best_by_seat.items():
            self._states[seat_id] = _SeatState(SeatAssignment(seat_id, person, distance), position)
        for seat_id, state in list(self._states.items()):
            if seat_id in best_by_seat:
                continue
            state.missing_count += 1
            if state.missing_count > self._max_missing_frames:
                logger.debug(
                    "Ghe '%s' khong thay nguoi %d frame lien tiep: coi la trong.", seat_id, state.missing_count
                )
                del self._states[seat_id]
        return self.current_assignments

    def _choose_seat(
        self, x: float, y: float, previous_states: Dict[str, _SeatState]
    ) -> Tuple[Optional[str], Optional[float]]:
        """Uu tien ghe dang theo doi co vi tri cu gan (x, y) nhat; khong khop thi ghe gan nhat chua (x, y)."""
        best_seat_id, best_distance_to_prev = None, None
        for seat_id, state in previous_states.items():
            distance = math.hypot(state.last_position[0] - x, state.last_position[1] - y)
            if best_distance_to_prev is None or distance < best_distance_to_prev:
                best_seat_id, best_distance_to_prev = seat_id, distance

        if best_seat_id is not None and best_distance_to_prev <= self._continuity_threshold:
            seat = self._grid.get_seat(best_seat_id)
            if seat is not None and seat.contains(x, y):  # ra khoi o cua ghe thi khong giu nua
                return best_seat_id, self._grid.distance_to(seat, x, y)

        nearest = self._grid.find_nearest_seat(x, y)
        if nearest is None:
            return None, None
        nearest_distance = self._grid.distance_to(nearest, x, y)
        if self._max_distance is not None and nearest_distance > self._max_distance:
            return None, None
        return nearest.seat_id, nearest_distance

    @property
    def current_assignments(self) -> Dict[str, SeatAssignment]:
        """Moi ghe dang theo doi, ke ca ghe bi che chua qua ``max_missing_frames`` (lan cuoi thay nguoi)."""
        return {seat_id: state.last_assignment for seat_id, state in self._states.items()}

    @property
    def fresh_assignments(self) -> Dict[str, SeatAssignment]:
        """Chi ghe thay nguoi o frame vua roi. Dung cho quan sat moi (tu the, co tay): dung lai pose cu cua ghe bi che
        se gia lap "ngoi yen tuyet doi"."""
        return {seat_id: state.last_assignment for seat_id, state in self._states.items() if state.missing_count == 0}
