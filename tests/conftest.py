"""
Shared Pytest fixtures.

Tests that need the full stack (Flask extensions + python-chess) are skipped automatically when
those packages are not installed, so the pure-Python tests can always run.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("CHESS_ARENA_DATA_DIR", str(ROOT / "instance" / "test-data"))

STACK_MODULES = ("flask_sqlalchemy", "flask_socketio", "flask_login", "flask_wtf", "flask_limiter",
                 "flask_migrate", "chess", "PIL")
HAS_CHESS = importlib.util.find_spec("chess") is not None
HAS_STACK = all(importlib.util.find_spec(m) is not None for m in STACK_MODULES)

requires_chess = pytest.mark.skipif(not HAS_CHESS, reason="python-chess is not installed")
requires_stack = pytest.mark.skipif(not HAS_STACK, reason="Flask extensions / python-chess are not installed")


@pytest.fixture
def app():
    if not HAS_STACK:
        pytest.skip("Flask extensions are not installed")
    from app import create_app
    from app.extensions import db
    application = create_app("testing")
    with application.app_context():
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, username: str, password: str = "Passw0rd123", email: str | None = None):
    res = client.post("/api/v1/auth/register", json={"username": username, "email": email or f"{username}@test.dev",
                                                       "password": password})
    assert res.status_code == 201, res.get_json()
    return res.get_json()["data"]


@pytest.fixture
def make_user(app):
    """Create a user with its own logged-in test client. Returns (client, user_dict)."""
    def _make(username: str, role: str = "player"):
        c = app.test_client()
        data = register(c, username)
        if role != "player":
            from app.extensions import db
            from app.models import User
            user = db.session.get(User, data["id"])
            user.role = role
            db.session.commit()
        return c, data
    return _make


@pytest.fixture
def two_players(app, make_user):
    """Two independent players, each with an HTTP client and a Socket.IO client."""
    from app.extensions import socketio
    c1, u1 = make_user("alice")
    c2, u2 = make_user("bob")
    s1 = socketio.test_client(app, flask_test_client=c1)
    s2 = socketio.test_client(app, flask_test_client=c2)
    assert s1.is_connected() and s2.is_connected()
    yield {"c1": c1, "c2": c2, "u1": u1, "u2": u2, "s1": s1, "s2": s2}
    for s in (s1, s2):
        if s.is_connected():
            s.disconnect()


def events(socket_client, name: str) -> list:
    return [e["args"][0] if e["args"] else None for e in socket_client.get_received() if e["name"] == name]


def received(socket_client) -> list:
    return socket_client.get_received()
