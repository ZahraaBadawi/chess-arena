"""Error pages (HTML for the site, JSON for /api)."""
from flask import jsonify, render_template, request
from flask_wtf.csrf import CSRFError

from app.utils.i18n import translate


def _wants_json() -> bool:
    return request.path.startswith("/api/")


def register_error_handlers(app):
    def render(code: int, key: str):
        if _wants_json():
            return jsonify(success=False, error={"code": key, "message": translate(key)}), code
        template = f"errors/{code}.html" if code in (403, 404, 500) else "errors/500.html"
        return render_template(template, code=code), code

    @app.errorhandler(400)
    def bad_request(_e):
        return render(400, "bad_request")

    @app.errorhandler(CSRFError)
    def csrf_error(_e):
        if _wants_json():
            return jsonify(success=False, error={"code": "csrf_failed", "message": translate("csrf_failed")}), 400
        return render_template("errors/403.html", code=400, csrf=True), 400

    @app.errorhandler(403)
    def forbidden(_e):
        return render(403, "forbidden")

    @app.errorhandler(404)
    def not_found(_e):
        return render(404, "not_found")

    @app.errorhandler(413)
    def too_large(_e):
        return jsonify(success=False, error={"code": "file_too_large", "message": translate("file_too_large")}), 413

    @app.errorhandler(429)
    def too_many(_e):
        if _wants_json():
            return jsonify(success=False, error={"code": "rate_limited", "message": translate("rate_limited")}), 429
        return render_template("errors/403.html", code=429, rate_limited=True), 429

    @app.errorhandler(500)
    def server_error(_e):
        from app.extensions import db
        db.session.rollback()
        return render(500, "server_error")
