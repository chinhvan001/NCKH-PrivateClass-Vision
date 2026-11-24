"""Job chạy theo lịch hoặc chạy tay từ thư mục backend/ (python -m jobs.<tên>)."""

import sys


def utf8_output():
    """Ghi tiếng Việt được vào file log: Task Scheduler/cron chuyển đầu ra vào file thì Windows dùng bảng mã của máy
    (cp1252) và print() tiếng Việt lỗi UnicodeEncodeError, làm job dừng giữa chừng."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
