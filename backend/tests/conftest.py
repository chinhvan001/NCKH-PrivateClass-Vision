"""Backend chạy trên FakeFirestore của camera-ai: không cần firebase_admin thật, credential hay mạng.

firebase_admin và dotenv luôn được thay bằng module giả trước khi import backend, kể cả khi máy có
SDK thật, để test không bao giờ ghi vào project Firebase thật.
"""

import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
camera_ai_paths = [
    str(ROOT / "camera-ai"),
    str(ROOT / "camera-ai" / "tests"),
    str(ROOT.parent / "camera-ai"),
    str(ROOT.parent / "camera-ai" / "tests"),
    str(ROOT.parent / "Test" / "camera-ai"),
    str(ROOT.parent / "Test" / "camera-ai" / "tests"),
    str(ROOT.parent / "camera-ai-view" / "camera-ai"),
    str(ROOT.parent / "camera-ai-view" / "camera-ai" / "tests"),
]
sys.path[:0] = [str(ROOT / "backend"), *camera_ai_paths]

import fake_firestore  # noqa: E402

DB = fake_firestore.FakeFirestore()
TOKENS = {}  # Firebase ID token -> token đã giải mã
AUTH_USERS = {}  # Fake Firebase Auth users: email/uid -> FakeAuthUser


class UserNotFoundError(Exception):
    pass


class FakeAuthUser:
    def __init__(self, uid, email, display_name=None, custom_claims=None, disabled=False):
        self.uid = uid
        self.email = email
        self.display_name = display_name
        self.custom_claims = custom_claims or {}
        self.disabled = disabled


def _verify_id_token(token):
    if token not in TOKENS:
        raise ValueError("Invalid ID token.")
    return TOKENS[token]


def _get_user_by_email(email):
    em = str(email).lower().strip()
    if em in AUTH_USERS:
        return AUTH_USERS[em]
    raise UserNotFoundError(f"User with email {email} not found")


def _create_user(**kwargs):
    email = kwargs.get("email", "").lower().strip()
    uid = kwargs.get("uid") or f"auth_{len(AUTH_USERS) + 1}"
    user = FakeAuthUser(uid=uid, email=email, display_name=kwargs.get("display_name"))
    AUTH_USERS[email] = user
    AUTH_USERS[uid] = user
    return user


def _set_custom_user_claims(uid, claims):
    if uid in AUTH_USERS:
        AUTH_USERS[uid].custom_claims = claims


def _generate_password_reset_link(email):
    return f"https://identitytoolkit.googleapis.com/resetPassword?email={email}"


def _update_user(uid, **kwargs):
    if uid in AUTH_USERS:
        user = AUTH_USERS[uid]
        if "disabled" in kwargs:
            user.disabled = kwargs["disabled"]
        return user
    return None


def _delete_user(uid):
    user = AUTH_USERS.pop(uid, None)
    if user and user.email in AUTH_USERS:
        AUTH_USERS.pop(user.email, None)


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
_firebase_admin.auth = _module(
    "firebase_admin.auth",
    verify_id_token=_verify_id_token,
    get_user_by_email=_get_user_by_email,
    create_user=_create_user,
    set_custom_user_claims=_set_custom_user_claims,
    generate_password_reset_link=_generate_password_reset_link,
    update_user=_update_user,
    delete_user=_delete_user,
    UserNotFoundError=UserNotFoundError,
)
_module("dotenv", load_dotenv=lambda *args, **kwargs: None)


@pytest.fixture
def db():
    DB.__init__()  # giữ nguyên object: các module backend đã giữ tham chiếu tới nó
    TOKENS.clear()
    AUTH_USERS.clear()
    from utils.cache import app_cache
    app_cache.clear()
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
