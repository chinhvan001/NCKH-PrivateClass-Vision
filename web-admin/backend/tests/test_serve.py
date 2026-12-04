"""serve.py: web admin đã build và API trên một cổng."""

from flask import Flask, jsonify

import serve


def test_web_admin_files_router_paths_and_api(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("app")
    (tmp_path / "assets" / "main.js").write_text("js")
    (tmp_path.parent / "secret.txt").write_text("secret")
    app = Flask(__name__)
    app.add_url_rule("/api/ping", "ping", lambda: jsonify(ok=True))
    serve.web_admin(app, tmp_path)
    client = app.test_client()

    assert client.get("/").data == b"app"
    assert client.get("/assets/main.js").data == b"js"
    assert client.get("/admin/classes").data == b"app"  # đường dẫn của React Router
    assert client.get("/../secret.txt").data == b"app"  # không ra ngoài dist
    assert client.get("/api/ping").json == {"ok": True}
    assert client.get("/api/missing").status_code == 404  # API thiếu vẫn là 404, không phải trang web
    assert client.post("/admin/classes").status_code == 404  # chỉ GET/HEAD trả trang web
