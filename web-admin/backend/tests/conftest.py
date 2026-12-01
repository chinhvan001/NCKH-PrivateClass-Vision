"""Backend chạy trên FakeFirestore (fake_firestore.py): không cần firebase_admin thật, credential hay mạng.

firebase_admin và dotenv luôn được thay bằng module giả trước khi import backend, kể cả khi máy có
SDK thật, để test không bao giờ ghi vào project Firebase thật.
"""

import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]  # gốc repo
sys.path[:0] = [str(ROOT / "web-admin" / "backend"), str(ROOT / "camera-ai"), str(ROOT / "camera-ai" / "tests")]

import fake_firestore  # noqa: E402

DB = fake_firestore.FakeFirestore()
TOKENS = {}  # Firebase ID token -> token đã giải mã


def _verify_id_token(token):
    if token not in TOKENS:
        raise ValueError("Invalid ID token.")
    return TOKENS[token]


def _module(name, **attributes):
    module = types.ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module
    return module


_firebase_admin = _module("firebase_admin", get_app=lambda *args: None, initialize_app=lambda *args, **kwargs: None)
_firebase_admin.firestore = _module(
    "firebase_admin.firestore",
    client=lambda app=None: DB,
    SERVER_TIMESTAMP=fake_firestore.SERVER_TIMESTAMP,
    DELETE_FIELD=fake_firestore.DELETE_FIELD,
    Query=types.SimpleNamespace(ASCENDING="ASCENDING", DESCENDING="DESCENDING"),
)
_firebase_admin.credentials = _module("firebase_admin.credentials", Certificate=lambda path: None)
AUTH_USERS = {}  # email -> uid của Firebase Auth giả
AUTH_CLAIMS = {}  # uid -> custom claims (vai trò teacher/parent do utils.account_auth gán)
AUTH_DISABLED = {}  # uid -> disabled theo lần update_user gần nhất


class _UserNotFoundError(Exception):
    pass


def _user(email):
    uid = AUTH_USERS[email]
    return types.SimpleNamespace(uid=uid, email=email, custom_claims=AUTH_CLAIMS.get(uid))


def _get_user_by_email(email):
    if email not in AUTH_USERS:
        raise _UserNotFoundError(email)
    return _user(email)


def _create_user(email, **attributes):
    AUTH_USERS[email] = "uid-" + email.split("@")[0]
    return _user(email)


def _set_custom_user_claims(uid, claims):
    AUTH_CLAIMS[uid] = claims


def _update_user(uid, **attributes):
    if "disabled" in attributes:
        AUTH_DISABLED[uid] = attributes["disabled"]


def _delete_user(uid):
    for email in [email for email, value in AUTH_USERS.items() if value == uid]:
        del AUTH_USERS[email]
    AUTH_CLAIMS.pop(uid, None)


_firebase_admin.auth = _module(
    "firebase_admin.auth",
    verify_id_token=_verify_id_token,
    get_user_by_email=_get_user_by_email,
    create_user=_create_user,
    set_custom_user_claims=_set_custom_user_claims,
    delete_user=_delete_user,
    update_user=_update_user,
    UserNotFoundError=_UserNotFoundError,
)
_module("dotenv", load_dotenv=lambda *args, **kwargs: None)


class EdgeFiles:
    """Thư mục edge-data/ chung với camera AI của một test: ghi file như camera AI ghi, đọc lại như web."""

    def __init__(self, root):
        self.root = root

    def write(self, path, data):
        from services import edge_store

        edge_store.write(self.root / path, data)

    def append(self, path, *rows):
        from services import edge_store

        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        with (self.root / path).open("a", encoding="utf-8") as file:
            for row in rows:
                file.write(json.dumps(row, default=edge_store._json_default) + "\n")

    def read(self, path):
        from services import edge_store

        return edge_store.read(self.root / path)

    def lines(self, path):
        from services import edge_store

        return edge_store.read_lines(self.root / path)

    def files(self):
        return sorted(path.relative_to(self.root).as_posix() for path in self.root.rglob("*") if path.is_file())


@pytest.fixture(autouse=True)
def no_report_threads(monkeypatch):
    """Kết thúc tiết tạo báo cáo trên thread nền: tắt trong test (test gọi build_when_final trực tiếp)."""
    from services import report_service

    monkeypatch.setattr(report_service, "build_soon", lambda session_id: None)


@pytest.fixture(autouse=True)
def edge_files(tmp_path, monkeypatch):
    from services import edge_store

    monkeypatch.setattr(edge_store, "ROOT", tmp_path / "edge-data")
    return EdgeFiles(edge_store.ROOT)


@pytest.fixture
def db():
    DB.__init__()  # giữ nguyên object: các module backend đã giữ tham chiếu tới nó
    TOKENS.clear()
    AUTH_USERS.clear()
    AUTH_CLAIMS.clear()
    AUTH_DISABLED.clear()
    from utils.cache import app_cache

    app_cache.clear()  # danh sách cache 60 giây: test sau không thấy dữ liệu của test trước
    return DB


@pytest.fixture
def client(db):
    from app import app

    app.testing = True
    return app.test_client()


@pytest.fixture
def admin(db):
    """Header Authorization của admin admins/admin-1 đã đăng nhập."""
    db.document("admins/admin-1").set({"email": "admin@example.com", "is_active": True})
    TOKENS["admin-token"] = {"uid": "admin-1"}
    return {"Authorization": "Bearer admin-token"}
