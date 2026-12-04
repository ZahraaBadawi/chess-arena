"""Socket helpers: authentication guard and per-user event rate limiting."""
from __future__ import annotations

from functools import wraps

from flask import request
from flask_login import current_user
from flask_socketio import emit

from app.services.chat_filter import RateLimiter
from app.utils.i18n import translate

_event_limiter = RateLimiter(limit=40, window=5.0)


def emit_error(code: str, event: str = "error_message", **extra) -> None:
    payload = {"code": code, "message": translate(code)}
    payload.update(extra)
    emit(event, payload, to=request.sid)


def authenticated(handler):
    """Reject events from anonymous or banned users, and throttle floods."""
    @wraps(handler)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or current_user.is_banned:
            emit_error("unauthorized")
            return None
        if not _event_limiter.allow(current_user.id):
            emit_error("rate_limited")
            return None
        data = args[0] if args else {}
        if data is not None and not isinstance(data, dict):
            emit_error("bad_request")
            return None
        return handler(data or {})
    return wrapper
