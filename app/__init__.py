"""
CHESS ARENA — Flask Application Factory.

نمط Application Factory: الدالة create_app() تبني تطبيقاً جديداً بإعدادات محددة.
هذا يسمح بإنشاء نسخة للاختبارات، ونسخة للتطوير، ونسخة للإنتاج، ونسخة لتطبيق الديسكتوب
من نفس الكود. (الاستيرادات داخل الدالة عمداً حتى تبقى الوحدات البحتة قابلة للاستيراد والاختبار.)
"""
from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

try:  # .env support (python-dotenv). Optional: environment variables also work without it.
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass


def _fix_mimetypes() -> None:
    """
    Windows reads MIME types from the registry, where ".js" is often registered as "text/plain".
    Together with the "X-Content-Type-Options: nosniff" header the browser then REFUSES to run the
    JavaScript files (empty board, dead buttons). Register the correct types explicitly.
    """
    import mimetypes
    for ext, kind in ((".js", "application/javascript"), (".mjs", "application/javascript"),
                      (".css", "text/css"), (".svg", "image/svg+xml"), (".json", "application/json"),
                      (".webmanifest", "application/manifest+json"), (".wav", "audio/wav"),
                      (".png", "image/png"), (".ico", "image/x-icon"), (".woff2", "font/woff2")):
        mimetypes.add_type(kind, ext)


def _socketio_client_available() -> bool:
    """The Socket.IO browser client is downloaded by setup (scripts/fetch_vendor.py) into static/vendor."""
    from pathlib import Path
    return (Path(__file__).resolve().parent / "static" / "vendor" / "socket.io.min.js").exists()


def create_app(config_name: str | None = None):
    from flask import Flask, jsonify, request, send_from_directory, session
    from flask_login import current_user

    from app.config import data_dir, resolve_config
    from app.extensions import csrf, db, limiter, login_manager, migrate, socketio
    from app.security import apply_security_headers, user_from_token
    from app.utils.helpers import utcnow
    from app.utils.i18n import get_locale, text_direction, translate

    _fix_mimetypes()
    app = Flask(__name__, instance_path=str(data_dir()), instance_relative_config=False)
    app.config.from_object(resolve_config(config_name))
    if app.config.get("TRUST_PROXY"):
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # ---------------------------------------------------------------- extensions
    db.init_app(app)
    migrate.init_app(app, db, directory=os.path.join(os.path.dirname(os.path.dirname(__file__)), "migrations"))
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = None
    csrf.init_app(app)
    limiter.init_app(app)
    # Import the Socket.IO handlers BEFORE init_app: Flask-SocketIO keeps them in a list and attaches them
    # to every server it creates (important when several apps are created, e.g. in tests).
    from app import sockets  # noqa: F401
    origins = app.config["CORS_ALLOWED_ORIGINS"] or None  # None = same origin only
    socketio.init_app(app, async_mode="threading", cors_allowed_origins=origins,
                      message_queue=app.config["SOCKETIO_MESSAGE_QUEUE"], manage_session=False,
                      ping_interval=20, ping_timeout=30, max_http_buffer_size=64_000)

    from app import models  # noqa: F401  (register tables)
    from app.models import User

    @login_manager.user_loader
    def load_user(user_id: str):
        user = db.session.get(User, int(user_id))
        return user if user and not user.is_banned else None

    @login_manager.request_loader
    def load_user_from_request(req):
        auth = req.headers.get("Authorization", "")
        if auth.startswith("Bearer ") and req.path.startswith("/api/"):
            return user_from_token(auth[7:].strip())
        return None

    @login_manager.unauthorized_handler
    def unauthorized():
        from flask import redirect, url_for
        if request.path.startswith("/api/"):
            return jsonify(success=False, error={"code": "unauthorized", "message": translate("login_required")}), 401
        return redirect(url_for("auth.login", next=request.full_path))

    # ---------------------------------------------------------------- blueprints
    from app.api import api_bp
    from app.routes.admin import admin_bp
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.errors import register_error_handlers
    from app.routes.main import main_bp
    from app.routes.play import play_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(play_bp, url_prefix="/play")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(api_bp, url_prefix="/api/v1")
    csrf.exempt(api_bp)  # the API checks CSRF itself (cookie sessions) and allows Bearer tokens
    register_error_handlers(app)

    # ---------------------------------------------------------------- request hooks
    @app.before_request
    def touch_last_seen():
        if current_user.is_authenticated:
            now = utcnow()
            if not current_user.last_seen or (now - current_user.last_seen).total_seconds() > 120:
                current_user.last_seen = now
                db.session.commit()

    app.after_request(apply_security_headers)
    # Globals are visible inside imported macros too (context variables are not).
    app.jinja_env.globals.update(_=translate, t=translate)

    @app.context_processor
    def inject_globals():
        lang = get_locale()
        settings = None
        if current_user.is_authenticated and current_user.settings:
            settings = current_user.settings.to_dict()
        else:
            settings = {
                "theme": request.cookies.get("theme", "luxury"),
                "piece_set": request.cookies.get("piece_set", "classic"),
                "color_mode": request.cookies.get("color_mode", "dark"),
                "sound_enabled": request.cookies.get("sound_enabled", "1") == "1",
                "show_coordinates": True, "show_legal_moves": True, "auto_flip_local": False,
                "reduced_motion": request.cookies.get("reduced_motion", "0") == "1", "language": lang,
            }
        unread = 0
        if current_user.is_authenticated:
            from app.services.notification_service import unread_count
            unread = unread_count(current_user.id)
        from app.utils.i18n import load_catalog
        return {
            "_": translate, "t": translate, "current_lang": lang, "text_dir": text_direction(lang),
            "i18n_catalog": load_catalog(lang),
            "socketio_client_available": _socketio_client_available(),
            "ui": settings, "unread_notifications": unread, "app_version": app.config["APP_VERSION"],
            "desktop_mode": app.config["DESKTOP_MODE"],
        }

    @app.route("/lang/<code>")
    def set_language(code):
        from flask import redirect
        from app.utils.helpers import is_safe_redirect
        if code not in app.config["LANGUAGES"]:
            code = app.config["DEFAULT_LANGUAGE"]
        session["lang"] = code
        if current_user.is_authenticated:
            from app.services.user_service import update_settings
            update_settings(current_user, {"language": code})
        target = request.referrer if is_safe_redirect(request.referrer) else "/"
        resp = redirect(target)
        resp.set_cookie("lang", code, max_age=60 * 60 * 24 * 365, samesite="Lax")
        return resp

    @app.route("/media/avatars/<path:filename>")
    def avatar_file(filename):
        from app.services.user_service import avatar_dir
        return send_from_directory(avatar_dir(), filename, max_age=86400)

    @app.route("/health")
    @limiter.exempt
    def health():
        from sqlalchemy import text
        try:
            db.session.execute(text("SELECT 1"))
            db_ok = True
        except Exception:  # noqa: BLE001
            db_ok = False
        return jsonify(status="ok" if db_ok else "degraded", database=db_ok,
                       version=app.config["APP_VERSION"]), (200 if db_ok else 503)

    # ---------------------------------------------------------------- CLI
    from app.cli import register_cli
    register_cli(app)

    # ---------------------------------------------------------------- logging
    if not app.testing:
        log_dir = data_dir() / "logs"
        log_dir.mkdir(exist_ok=True)
        handler = RotatingFileHandler(log_dir / "chess_arena.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
        handler.setLevel(logging.INFO)
        app.logger.addHandler(handler)
        app.logger.setLevel(logging.INFO)

    # ---------------------------------------------------------------- database bootstrap
    if app.config["AUTO_CREATE_DB"]:
        with app.app_context():
            db.create_all()
            from app.services.achievement_service import ensure_defaults
            ensure_defaults()
            # Online flags are meaningless after a restart.
            User.query.filter_by(is_online=True).update({"is_online": False})
            db.session.commit()

    return app
