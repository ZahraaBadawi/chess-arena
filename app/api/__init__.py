"""
REST API v1 — /api/v1/
Consistent JSON envelope:
    success → {"success": true,  "data": ..., "meta": {...}}
    error   → {"success": false, "error": {"code": "...", "message": "..."}}

Authentication: browser session cookie (+ X-CSRFToken header for unsafe methods)
                or "Authorization: Bearer <token>" from POST /api/v1/auth/token (future mobile apps).
"""
from flask import Blueprint, request
from flask_wtf.csrf import CSRFError, validate_csrf
from wtforms.validators import ValidationError

from app.api.helpers import error

api_bp = Blueprint("api", __name__)


@api_bp.before_request
def api_csrf_check():
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    from flask import current_app
    if not current_app.config.get("WTF_CSRF_ENABLED", True):
        return None
    if request.headers.get("Authorization", "").startswith("Bearer "):
        return None  # token clients are not vulnerable to CSRF (no ambient cookie credentials)
    try:
        validate_csrf(request.headers.get("X-CSRFToken", ""))
    except (ValidationError, CSRFError):
        return error("csrf_failed", 400)
    return None


@api_bp.after_request
def api_vary(response):
    response.headers["Vary"] = "Cookie, Authorization"
    return response


from app.api import ai, auth, chess_api, games, social, users  # noqa: E402,F401
