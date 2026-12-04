"""
Chạy thật trên máy ở trường: API và web admin đã build (web-admin/frontend/dist) trên cùng một cổng, bằng waitress
thay cho server dev của Flask (debug=True có debugger cho chạy code từ xa), kèm bản trực tiếp cho app giáo viên
(services/live_sync.py, ở app.py chỉ chạy trong chế độ debug).

    cd web-admin/frontend; npm run build
    cd ../backend; python serve.py        # WEB_HOST, WEB_PORT trong .env; mặc định 127.0.0.1:8000

Waitress chỉ nói HTTP. Máy khác vào qua HTTPS đặt phía trước, chuyển về 127.0.0.1:8000 (Caddy, Cloudflare Tunnel,
Tailscale Serve): mật khẩu, token đăng nhập và hình camera trực tiếp không đi dạng rõ trên mạng của trường. Caddy trong
mạng LAN của trường: deploy/README.md.
WEB_HOST=0.0.0.0 mở thẳng HTTP ra mạng, chỉ khi đã chấp nhận điều đó.

Phát triển vẫn dùng python app.py + npm run dev (Vite chuyển /api sang 127.0.0.1:5000).
"""

import os
import sys
from pathlib import Path

from flask import request, send_from_directory
from werkzeug.exceptions import NotFound

DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def web_admin(app, dist):
    """GET ngoài /api/: file trong dist, không có thì index.html (đường dẫn của React Router)."""

    @app.before_request
    def serve_web_admin():
        if request.method not in ("GET", "HEAD") or request.path.startswith("/api/"):
            return None
        try:
            # send_from_directory không cho ra ngoài dist (../)
            return send_from_directory(dist, request.path.lstrip("/") or "index.html")
        except NotFound:
            return send_from_directory(dist, "index.html")


def main():
    from waitress import serve  # chỉ máy chạy thật cần waitress

    from app import app  # nạp .env (firebase_config) trước khi đọc WEB_HOST, WEB_PORT
    from services import live_sync

    if not (DIST / "index.html").is_file():
        sys.exit(f"Chưa có {DIST / 'index.html'}: chạy npm run build trong web-admin/frontend trước.")
    web_admin(app, DIST)
    live_sync.start()
    host, port = os.getenv("WEB_HOST", "127.0.0.1"), int(os.getenv("WEB_PORT", "8000"))
    if host not in ("127.0.0.1", "localhost", "::1"):
        print(
            "CẢNH BÁO: HTTP không mã hóa trên mạng: mật khẩu, token đăng nhập và hình camera trực tiếp đi dạng rõ. "
            "Nên để WEB_HOST=127.0.0.1 và cho máy khác vào qua HTTPS (Caddy, Cloudflare Tunnel, Tailscale Serve).",
            flush=True,
        )
    print(f"EduTrack Vision: http://{host}:{port}", flush=True)  # ra ngay cả khi stdout ghi vào file log
    # Mỗi người xem camera trực tiếp giữ một thread tới 5 phút
    serve(app, host=host, port=port, threads=16)


if __name__ == "__main__":
    main()
