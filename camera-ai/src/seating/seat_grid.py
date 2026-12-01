"""O ghe tren khung hinh cua 1 camera.

Edge node lay o ghe admin ve tren trang Quan ly camera, giao kem tiet (config/class_layout.py); demo doc file JSON
(``SeatGrid.from_json_file``). Grid gan voi 1 cach lap camera: camera dich chuyen thi phai ve lai.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple, Union


@dataclass
class Seat:
    """``seat_id`` chi la vi tri trong phong (vd "S01"), khong gan voi hoc sinh. ``region``: o (x1, y1, x2, y2),
    chi nguoi co vi tri vai nam trong o moi duoc gan vao ghe; None: chi dung tam ghe."""

    seat_id: str
    center_x: float
    center_y: float
    region: Optional[Tuple[float, float, float, float]] = None

    def contains(self, x: float, y: float) -> bool:
        if self.region is None:
            return True
        x1, y1, x2, y2 = self.region
        return x1 <= x <= x2 and y1 <= y <= y2


class SeatGridError(ValueError):
    """Grid khong hop le: file sai dinh dang, thieu truong, trung seat_id."""


@dataclass
class SeatGrid:
    """``image_size``: (rong, cao) cua anh dung de ve o ghe; None: toa do da theo dung khung hinh xu ly."""

    seats: List[Seat]
    image_size: Optional[Tuple[int, int]] = None

    def __post_init__(self):
        seat_ids = [s.seat_id for s in self.seats]
        if len(seat_ids) != len(set(seat_ids)):
            duplicates = {sid for sid in seat_ids if seat_ids.count(sid) > 1}
            raise SeatGridError(f"seat_id bi trung lap trong SeatGrid: {duplicates}")

    @classmethod
    def from_json_file(cls, path: Union[str, Path]) -> "SeatGrid":
        """File ``{"seats": [{"seat_id": "A1", "center_x": 120, "center_y": 340}, ...]}``."""
        file_path = Path(path)
        if not file_path.exists():
            raise SeatGridError(f"Khong tim thay file o ghe '{file_path}'.")
        try:
            raw = json.loads(file_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise SeatGridError(f"File '{file_path}' khong phai JSON hop le: {e}") from e
        return cls.from_dict(raw, source=f"File '{file_path}'")

    @classmethod
    def from_dict(cls, raw: object, *, source: str = "SeatGrid") -> "SeatGrid":
        if not isinstance(raw, dict) or not isinstance(raw.get("seats"), list):
            raise SeatGridError(f"{source} thieu truong 'seats' (danh sach).")
        seats = []
        for i, item in enumerate(raw["seats"]):
            missing = {"seat_id", "center_x", "center_y"} - set(item.keys())
            if missing:
                raise SeatGridError(f"Phan tu thu {i} trong 'seats' thieu truong bat buoc: {missing}")
            seats.append(Seat(str(item["seat_id"]), float(item["center_x"]), float(item["center_y"])))
        return cls(seats=seats)

    def find_nearest_seat(self, x: float, y: float) -> Optional[Seat]:
        """Ghe co tam gan (x, y) nhat trong cac ghe co o chua diem do; None neu khong co."""
        seats = [s for s in self.seats if s.contains(x, y)]
        if not seats:
            return None
        return min(seats, key=lambda s: _distance(s.center_x, s.center_y, x, y))

    def fit_to(self, width: int, height: int) -> None:
        """Doi toa do sang khung hinh (width, height) khi anh dung de ve co do phan giai khac (cung goc camera)."""
        if self.image_size is None or self.image_size == (width, height):
            return
        sx, sy = width / self.image_size[0], height / self.image_size[1]
        self.seats = [
            Seat(
                s.seat_id,
                s.center_x * sx,
                s.center_y * sy,
                None if s.region is None else (s.region[0] * sx, s.region[1] * sy, s.region[2] * sx, s.region[3] * sy),
            )
            for s in self.seats
        ]
        self.image_size = (width, height)

    def get_seat(self, seat_id: str) -> Optional[Seat]:
        return next((s for s in self.seats if s.seat_id == seat_id), None)

    def distance_to(self, seat: Seat, x: float, y: float) -> float:
        return _distance(seat.center_x, seat.center_y, x, y)


def _distance(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x1 - x2, y1 - y2)
