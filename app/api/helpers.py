"""Response helpers, pagination and JSON validation shared by all API modules."""
from __future__ import annotations

from functools import wraps

from flask import jsonify, request
from flask_login import current_user

from app.utils.i18n import translate


def ok(data=None, status: int = 200, meta: dict | None = None):
    body = {"success": True, "data": data}
    if meta:
        body["meta"] = meta
    return jsonify(body), status


def error(code: str, status: int = 400, details=None, **params):
    body = {"success": False, "error": {"code": code, "message": translate(code, **params)}}
    if details:
        body["error"]["details"] = details
    return jsonify(body), status


def json_body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def require_fields(data: dict, *fields: str):
    missing = [f for f in fields if data.get(f) in (None, "")]
    return missing


def pagination_args(default: int = 20, maximum: int = 50) -> tuple[int, int]:
    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(maximum, max(1, int(request.args.get("per_page", default))))
    except ValueError:
        page, per_page = 1, default
    return page, per_page


def paginated(pagination, items: list):
    return ok(items, meta={"page": pagination.page, "per_page": pagination.per_page,
                           "total": pagination.total, "pages": pagination.pages})


def api_login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return error("unauthorized", 401)
        return view(*args, **kwargs)
    return wrapper
