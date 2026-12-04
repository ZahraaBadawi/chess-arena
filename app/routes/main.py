"""Public pages: landing, rules, settings, desktop download, PWA files, desktop helpers."""
import json
from pathlib import Path

from flask import (Blueprint, abort, current_app, redirect, render_template, request, send_from_directory,
                   url_for)
from flask_login import current_user

from app.extensions import limiter

main_bp = Blueprint("main", __name__)
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@main_bp.route("/")
def index():
    from app.models import Game, User
    stats = {"players": User.query.count(), "online": User.query.filter_by(is_online=True).count(),
             "games": Game.query.filter_by(status="finished").count()}
    return render_template("main/landing.html", stats=stats)


@main_bp.route("/rules")
def rules():
    return render_template("main/rules.html")


@main_bp.route("/settings")
def settings():
    from app.services.ai_service import engines_info
    return render_template("main/settings.html", engines=engines_info())


@main_bp.route("/download")
def download():
    return render_template("main/download.html")


@main_bp.route("/offline")
def offline():
    """PWA offline fallback: a fully client-side local chess board (no user data)."""
    return render_template("main/offline.html")


@main_bp.route("/api-docs")
def api_docs():
    return render_template("main/api_docs.html")


# ------------------------------------------------------------------ PWA (served from root for full scope)
@main_bp.route("/manifest.webmanifest")
@limiter.exempt
def manifest():
    resp = send_from_directory(STATIC_DIR, "manifest.webmanifest", mimetype="application/manifest+json")
    return resp


@main_bp.route("/service-worker.js")
@limiter.exempt
def service_worker():
    resp = send_from_directory(STATIC_DIR / "js", "service-worker.js", mimetype="application/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


# ------------------------------------------------------------------ desktop-only helpers (localhost)
def _desktop_only():
    if not current_app.config.get("DESKTOP_MODE") or request.remote_addr not in ("127.0.0.1", "::1"):
        abort(404)


def _desktop_settings_path() -> Path:
    from app.config import data_dir
    return data_dir() / "desktop_settings.json"


def read_desktop_settings() -> dict:
    path = _desktop_settings_path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@main_bp.route("/desktop/settings", methods=["GET", "POST"])
def desktop_settings():
    _desktop_only()
    settings = read_desktop_settings()
    message = None
    if request.method == "POST":
        url = (request.form.get("server_url") or "").strip().rstrip("/")
        if url and not (url.startswith("https://") or url.startswith("http://")):
            message = "invalid_url"
        else:
            settings["server_url"] = url or current_app.config["DEFAULT_SERVER_URL"]
            _desktop_settings_path().write_text(json.dumps(settings, indent=2), encoding="utf-8")
            message = "saved"
    return render_template("main/desktop_settings.html", settings=settings, message=message,
                           default_url=current_app.config["DEFAULT_SERVER_URL"])


@main_bp.route("/desktop/go-online")
def desktop_go_online():
    """Checks connectivity to the central server before leaving the local app."""
    _desktop_only()
    import urllib.request
    url = read_desktop_settings().get("server_url") or current_app.config["DEFAULT_SERVER_URL"]
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=4) as r:  # noqa: S310 (configured https URL)
            ok = r.status == 200
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        return render_template("main/desktop_offline.html", server_url=url)
    return redirect(url)


@main_bp.app_context_processor
def desktop_ctx():
    return {"is_logged_in": current_user.is_authenticated}


@main_bp.route("/home")
def home_redirect():
    return redirect(url_for("main.index"))
