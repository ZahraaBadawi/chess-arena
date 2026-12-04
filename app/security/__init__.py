"""
Security helpers: role decorators, security headers (CSP), API token auth.
"""
from __future__ import annotations

from functools import wraps

from flask import abort, current_app, jsonify, request
from flask_login import current_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

TOKEN_MAX_AGE = 60 * 60 * 24 * 30


def role_required(role: str):
    """Decorator for HTML routes: 401 → login page, insufficient role → 403."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return current_app.login_manager.unauthorized()
            if not current_user.has_role(role):
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return decorator


def api_role_required(role: str):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return jsonify(success=False, error={"code": "unauthorized", "message": "Login required"}), 401
            if not current_user.has_role(role):
                return jsonify(success=False, error={"code": "forbidden", "message": "Forbidden"}), 403
            return view(*args, **kwargs)
        return wrapper
    return decorator


# ---------------------------------------------------------------- API bearer tokens (for future mobile clients)
def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="chess-arena-api")


def issue_token(user) -> str:
    return _serializer().dumps({"uid": user.id, "v": user.token_version})


def user_from_token(token: str):
    from app.extensions import db
    from app.models import User
    try:
        data = _serializer().loads(token, max_age=TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("uid"))
    if user is None or user.token_version != data.get("v") or user.is_banned:
        return None
    return user


# ---------------------------------------------------------------- headers
def apply_security_headers(response):
    """Content-Security-Policy and friends. No external origins are needed (all assets are local)."""
    csp = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
           "script-src 'self'; connect-src 'self' ws: wss:; font-src 'self' data:; object-src 'none'; "
           "base-uri 'self'; frame-ancestors 'none'; form-action 'self'; manifest-src 'self'; worker-src 'self'")
    response.headers.setdefault("Content-Security-Policy", csp)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if current_app.config.get("FORCE_HTTPS"):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.path.startswith("/api/") or request.path.startswith("/auth/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response
