"""Logging cua camera AI: goi ``setup_logging()`` 1 lan o entry point; module con chi dung
``logging.getLogger("camera_ai.<module>")`` va ke thua handler cua logger "camera_ai"."""

import logging
import logging.handlers
import os
from pathlib import Path

DEFAULT_LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "camera-ai.log"
LOG_FORMAT = "%(asctime)s [%(levelname)-8s] %(threadName)s %(name)s: %(message)s"  # thread = ten camera
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def setup_logging(
    level: str | None = None,
    log_file: Path | None = None,
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 5,
    console: bool = True,
) -> None:
    """Ghi log ra terminal va file xoay vong (``max_bytes`` x ``backup_count``: tien trinh chay nhieu tuan).
    ``level`` mac dinh lay tu bien moi truong LOG_LEVEL, khong co thi INFO. Goi lai lan sau khong lam gi."""
    global _configured
    if _configured:
        return

    resolved_level = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    resolved_log_file = Path(log_file) if log_file else DEFAULT_LOG_FILE
    resolved_log_file.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    app_logger = logging.getLogger("camera_ai")
    app_logger.setLevel(resolved_level)
    app_logger.propagate = False  # khong in trung neu thu vien khac cau hinh root logger

    file_handler = logging.handlers.RotatingFileHandler(
        resolved_log_file, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    app_logger.addHandler(file_handler)
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        app_logger.addHandler(console_handler)

    _configured = True
    app_logger.info("Da cau hinh logging: level=%s, file=%s", resolved_level, resolved_log_file)
