"""
Application configuration.
إعدادات التطبيق: تُقرأ كل القيم الحساسة من متغيرات البيئة (.env) ولا تُكتب داخل الكود.

ثلاث بيئات:
- DevelopmentConfig : تطوير محلي + SQLite
- TestingConfig     : اختبارات Pytest (قاعدة بيانات في الذاكرة)
- ProductionConfig  : الإنتاج (PostgreSQL + HTTPS + Cookies آمنة)
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def data_dir() -> Path:
    """مجلد البيانات: instance/ افتراضياً، أو مجلد المستخدم في تطبيق الديسكتوب."""
    custom = os.environ.get("CHESS_ARENA_DATA_DIR")
    path = Path(custom) if custom else BASE_DIR / "instance"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        return f"sqlite:///{(data_dir() / 'chess_arena.db').as_posix()}"
    # Heroku-style URLs use "postgres://", SQLAlchemy 2 requires "postgresql://"
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def _secret_key() -> str:
    """
    في التطوير: إذا لم يُحدد SECRET_KEY نولّد مفتاحاً ونحفظه داخل مجلد البيانات
    حتى لا تُفقد الجلسات عند كل إعادة تشغيل. في الإنتاج يجب تحديده إلزامياً.
    """
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    key_file = data_dir() / ".secret_key"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


class Config:
    APP_NAME = "Chess Arena"
    APP_VERSION = "1.0.0"

    SECRET_KEY = None  # يُملأ في create_app
    SQLALCHEMY_DATABASE_URI = None
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Sessions & cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24 * 14

    # CSRF (Flask-WTF)
    WTF_CSRF_TIME_LIMIT = None

    # Uploads (avatars)
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024  # 2 MB
    ALLOWED_AVATAR_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Localization
    LANGUAGES = ["ar", "en"]
    DEFAULT_LANGUAGE = "ar"

    # Rate limiting (Flask-Limiter)
    RATELIMIT_ENABLED = True
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True

    # Socket.IO
    SOCKETIO_MESSAGE_QUEUE = os.environ.get("SOCKETIO_MESSAGE_QUEUE") or None
    CORS_ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]

    # Chess / AI
    STOCKFISH_PATH = os.environ.get("STOCKFISH_PATH", "")
    AI_MAX_THINK_SECONDS = float(os.environ.get("AI_MAX_THINK_SECONDS", "5"))
    AI_MAX_CONCURRENT = int(os.environ.get("AI_MAX_CONCURRENT", "2"))
    RECONNECT_GRACE_SECONDS = int(os.environ.get("RECONNECT_GRACE_SECONDS", "60"))
    MATCHMAKING_BASE_WINDOW = 150
    CHAT_MAX_LENGTH = 200

    # Database bootstrap: create tables automatically (dev/desktop). In production use migrations.
    AUTO_CREATE_DB = _bool("AUTO_CREATE_DB", True)
    DESKTOP_MODE = _bool("DESKTOP_MODE", False)
    DEFAULT_SERVER_URL = os.environ.get("CHESS_ARENA_SERVER_URL", "https://chess.example.com")
    DESKTOP_DOWNLOAD_URL = os.environ.get("DESKTOP_DOWNLOAD_URL", "")  # e.g. a GitHub Releases page

    # Security headers
    FORCE_HTTPS = False
    # Behind Nginx: trust X-Forwarded-* so rate limits and logs see the real client IP.
    TRUST_PROXY = _bool("TRUST_PROXY", False)


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "testing-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    AI_MAX_THINK_SECONDS = 2.0
    RECONNECT_GRACE_SECONDS = 3600  # abandonment is tested through the service directly
    AUTO_CREATE_DB = True


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    FORCE_HTTPS = True
    TRUST_PROXY = _bool("TRUST_PROXY", True)
    AUTO_CREATE_DB = _bool("AUTO_CREATE_DB", False)


CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def resolve_config(name: str | None):
    name = name or os.environ.get("FLASK_ENV_NAME") or os.environ.get("APP_ENV") or "development"
    cfg = CONFIGS.get(name, DevelopmentConfig)
    if cfg.SECRET_KEY is None:
        if name == "production" and not os.environ.get("SECRET_KEY"):
            raise RuntimeError("SECRET_KEY must be set in production (see .env.example)")
        cfg.SECRET_KEY = _secret_key()
    if cfg.SQLALCHEMY_DATABASE_URI is None:
        cfg.SQLALCHEMY_DATABASE_URI = _database_url()
    return cfg
