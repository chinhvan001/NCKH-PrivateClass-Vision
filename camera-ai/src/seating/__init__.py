"""Ghe theo vi tri, khong theo danh tinh: o ghe tren khung hinh (SeatGrid) va gan khung xuong vao ghe (SeatTracker).
seat_id chi la vi tri trong phong, khong gan voi hoc sinh nao."""

from .seat_grid import Seat, SeatGrid, SeatGridError
from .seat_tracker import SeatAssignment, SeatTracker, shoulder_midpoint

__all__ = ["Seat", "SeatAssignment", "SeatGrid", "SeatGridError", "SeatTracker", "shoulder_midpoint"]
