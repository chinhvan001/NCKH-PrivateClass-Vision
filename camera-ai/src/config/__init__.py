"""Cai dat cua camera AI va so do ghe cua tiet."""

from .class_layout import ClassLayoutError, seat_id, session_seat_grid
from .local_schema import (
    CAMERA_ANGLE_TYPES,
    DEFAULT_SETTINGS,
    SETTINGS_VERSION,
    EdgeSettings,
    LocalConfigError,
    LocalPipelineConfig,
)

__all__ = [
    "CAMERA_ANGLE_TYPES",
    "ClassLayoutError",
    "DEFAULT_SETTINGS",
    "EdgeSettings",
    "LocalConfigError",
    "LocalPipelineConfig",
    "SETTINGS_VERSION",
    "seat_id",
    "session_seat_grid",
]
