"""Auth endpoints."""
from flask_login import current_user, login_user, logout_user

from app.api import api_bp
from app.api.helpers import api_login_required, error, json_body, ok, require_fields
from app.extensions import db, limiter
from app.security import issue_token
from app.services.user_service import AccountError, authenticate, change_password, register


def _me():
    data = current_user.to_public_dict()
    data["email"] = current_user.email
    data["settings"] = current_user.settings.to_dict() if current_user.settings else None
    return data


@api_bp.post("/auth/register")
@limiter.limit("5 per minute")
def api_register():
    data = json_body()
    missing = require_fields(data, "username", "email", "password")
    if missing:
        return error("missing_fields", 422, details=missing)
    try:
        user = register(data["username"], data["email"], data["password"], data.get("language", "ar"))
    except AccountError as exc:
        return error(exc.code, 409 if exc.code.endswith("_taken") else 422)
    login_user(user)
    return ok(_me(), 201)


@api_bp.post("/auth/login")
@limiter.limit("10 per minute")
def api_login():
    data = json_body()
    try:
        user = authenticate(data.get("login", ""), data.get("password", ""))
    except AccountError as exc:
        return error(exc.code, 403 if exc.code == "account_banned" else 401)
    login_user(user, remember=bool(data.get("remember")))
    return ok(_me())


@api_bp.post("/auth/token")
@limiter.limit("10 per minute")
def api_token():
    """Bearer token for non-browser clients (e.g. a future Flutter app)."""
    data = json_body()
    try:
        user = authenticate(data.get("login", ""), data.get("password", ""))
    except AccountError as exc:
        return error(exc.code, 401)
    return ok({"token": issue_token(user), "token_type": "Bearer", "expires_in": 60 * 60 * 24 * 30})


@api_bp.post("/auth/logout")
@api_login_required
def api_logout():
    current_user.is_online = False
    db.session.commit()
    logout_user()
    return ok({"logged_out": True})


@api_bp.get("/auth/me")
@api_login_required
def api_me():
    return ok(_me())


@api_bp.post("/auth/change-password")
@api_login_required
@limiter.limit("5 per minute")
def api_change_password():
    data = json_body()
    try:
        change_password(current_user, data.get("current_password", ""), data.get("new_password", ""))
    except AccountError as exc:
        return error(exc.code, 422)
    return ok({"changed": True})
