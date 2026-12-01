"""Tay cu dong (viet, lat trang) hay de yen, tu do bien thien vi tri co tay trong ``window_sec`` giay gan nhat
chia do rong vai. Cui dau ma tay cu dong la dang doc/viet, khong phai mat tap trung."""

import math
import statistics
from collections import deque
from typing import Deque, Optional, Tuple

from src.engagement.posture import confident, shoulder_width

DEFAULT_MOVEMENT_THRESHOLD_RATIO = 0.15  # do lech chuan vi tri co tay >= 15% do rong vai: tay dang cu dong


class HandActivityMonitor:
    """1 instance cho moi ghe. ``update()``: True tay cu dong, False tay yen, None chua du ``min_samples`` mau co
    co tay va vai trong cua so."""

    def __init__(
        self,
        window_sec: float = 4.0,
        movement_threshold_ratio: float = DEFAULT_MOVEMENT_THRESHOLD_RATIO,
        min_samples: int = 3,
    ):
        self._window_sec = window_sec
        self._movement_threshold_ratio = movement_threshold_ratio
        self._min_samples = min_samples
        self._samples: Deque[Tuple[float, float, float, float]] = deque()  # (timestamp, x, y, do rong vai)

    def update(self, timestamp: float, person) -> Optional[bool]:
        wrists = [kp for kp in (person.get_keypoint("left_wrist"), person.get_keypoint("right_wrist")) if confident(kp)]
        scale = shoulder_width(person)
        if wrists and scale is not None:
            x = statistics.mean(kp[0] for kp in wrists)
            y = statistics.mean(kp[1] for kp in wrists)
            self._samples.append((timestamp, x, y, scale))

        cutoff = timestamp - self._window_sec
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()
        if len(self._samples) < self._min_samples:
            return None

        spread = math.hypot(
            statistics.pstdev([sample[1] for sample in self._samples]),
            statistics.pstdev([sample[2] for sample in self._samples]),
        )
        return spread / statistics.mean(sample[3] for sample in self._samples) >= self._movement_threshold_ratio
