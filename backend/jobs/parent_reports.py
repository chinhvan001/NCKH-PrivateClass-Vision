"""Job tạo báo cáo phụ huynh (UC03) sau mỗi tiết học, và tự kết thúc tiết giáo viên quên bấm Kết thúc
(quá 30 phút sau giờ kết thúc). Chạy từ thư mục backend/:

    python -m jobs.parent_reports               # 1 lượt; đặt lịch 10 phút/lần (Task Scheduler, cron)
    python -m jobs.parent_reports --every 600   # tự lặp 10 phút/lần
    python -m jobs.parent_reports --session ID  # tạo lại báo cáo của một tiết, không chờ camera AI chốt

Task Scheduler (Windows) chạy pythonw.exe -m jobs.parent_reports --log logs/parent_reports.log 10 phút/lần:
pythonw không mở cửa sổ console, --log ghi kết quả và lỗi vào file (thư mục logs/ không đưa lên git).

Cần cùng cấu hình Firebase với backend (serviceAccountKey.json hoặc FIREBASE_SERVICE_ACCOUNT trong .env).
"""

import argparse
import sys
import time
import warnings
from pathlib import Path

from services import monitoring_service, report_service


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tạo báo cáo phụ huynh cho các tiết đã kết thúc.")
    parser.add_argument("--every", type=int, default=0, metavar="GIÂY", help="lặp lại sau mỗi chừng này giây")
    parser.add_argument("--session", metavar="ID", help="chỉ tạo (lại) báo cáo của tiết này")
    parser.add_argument("--log", metavar="FILE", help="ghi thêm kết quả và lỗi vào file này (chạy bằng pythonw)")
    args = parser.parse_args(argv)
    if args.log:  # mở suốt lượt chạy: lỗi (traceback) cũng vào file
        Path(args.log).parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(args.log, "a", encoding="utf-8", buffering=1)
        # thư viện Firestore nhắc where(field, op, value) mỗi lượt: không để lẫn vào log 10 phút/lần
        warnings.filterwarnings("ignore", message="Detected filter using positional arguments")
        print(time.strftime("%Y-%m-%d %H:%M:%S"), end=" ")

    if args.session:
        count = report_service.build_session_reports(args.session, force=True)
        print(f"Tiết {args.session}: " + ("chưa kết thúc." if count is None else f"{count} báo cáo."))
        return
    while True:
        closed = monitoring_service.close_forgotten_sessions()
        if closed:
            print(f"Đã tự kết thúc {len(closed)} tiết quên bấm Kết thúc: {', '.join(closed)}.", flush=True)
        built = report_service.build_pending_reports()
        print(f"Đã tạo báo cáo cho {len(built)} tiết ({sum(built.values())} học sinh).", flush=True)
        if args.every <= 0:
            return
        time.sleep(args.every)


if __name__ == "__main__":
    from jobs import utf8_output

    utf8_output()
    main()
