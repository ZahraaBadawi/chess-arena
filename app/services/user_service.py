"""Accounts: registration, authentication, profile, avatar upload, statistics."""
from __future__ import annotations

import re
import secrets
from pathlib import Path

from flask import current_app
from sqlalchemy import func, or_
from werkzeug.security import check_password_hash, generate_password_hash

from app.config import data_dir
from app.extensions import db
from app.models import Game, PlayerRating, RatingHistory, User, UserProfile, UserSettings
from app.models.rating import CATEGORIES, DEFAULT_RATING
from app.models.user import PIECE_SETS, THEMES

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,24}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DUMMY_HASH = generate_password_hash("timing-equalizer-not-a-real-password")
RESERVED = {"admin", "administrator", "system", "root", "moderator", "guest", "computer", "stockfish"}


class AccountError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def validate_password(password: str) -> None:
    if not password or len(password) < 8 or len(password) > 128:
        raise AccountError("password_length")
    if not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        raise AccountError("password_weak")


def register(username: str, email: str, password: str, language: str = "ar") -> User:
    username = (username or "").strip()
    email = (email or "").strip().lower()
    if not USERNAME_RE.match(username):
        raise AccountError("username_invalid")
    if username.lower() in RESERVED:
        raise AccountError("username_taken")
    if not EMAIL_RE.match(email) or len(email) > 120:
        raise AccountError("email_invalid")
    validate_password(password)
    if User.query.filter(func.lower(User.username) == username.lower()).first():
        raise AccountError("username_taken")
    if User.query.filter_by(email=email).first():
        raise AccountError("email_taken")
    user = User(username=username, email=email)
    user.set_password(password)
    user.profile = UserProfile(display_name=username)
    user.settings = UserSettings(language=language if language in ("ar", "en") else "ar")
    db.session.add(user)
    db.session.flush()
    for cat in CATEGORIES:
        db.session.add(PlayerRating(user_id=user.id, category=cat, rating=DEFAULT_RATING,
                                    peak_rating=DEFAULT_RATING, games=0, wins=0, losses=0, draws=0))
    db.session.commit()
    return user


def authenticate(login: str, password: str) -> User:
    login = (login or "").strip()
    user = User.query.filter(or_(func.lower(User.username) == login.lower(), User.email == login.lower())).first()
    # Always run a hash check to keep timing similar for unknown users.
    if user is None:
        check_password_hash(_DUMMY_HASH, password or "")
        raise AccountError("invalid_credentials")
    if not user.check_password(password or ""):
        raise AccountError("invalid_credentials")
    if user.is_banned:
        raise AccountError("account_banned")
    return user


def change_password(user: User, current: str, new: str) -> None:
    if not user.check_password(current or ""):
        raise AccountError("wrong_password")
    validate_password(new)
    user.set_password(new)
    user.token_version += 1  # revoke API tokens
    db.session.commit()


def update_profile(user: User, display_name: str | None, bio: str | None, country: str | None) -> None:
    profile = user.profile or UserProfile(user_id=user.id)
    if display_name is not None:
        display_name = display_name.strip()[:40]
        if display_name and len(display_name) < 2:
            raise AccountError("display_name_invalid")
        profile.display_name = display_name or user.username
    if bio is not None:
        profile.bio = bio.strip()[:300]
    if country is not None:
        profile.country = country.strip()[:60]
    user.profile = profile
    db.session.commit()


def ensure_settings(user: User) -> UserSettings:
    if user.settings is None:
        user.settings = UserSettings()
        db.session.commit()
    return user.settings


def update_settings(user: User, data: dict) -> UserSettings:
    s = ensure_settings(user)
    choices = {"language": ("ar", "en"), "theme": THEMES, "piece_set": PIECE_SETS, "color_mode": ("dark", "light")}
    for key, allowed in choices.items():
        if key in data and data[key] in allowed:
            setattr(s, key, data[key])
    for key in ("sound_enabled", "show_coordinates", "show_legal_moves", "auto_flip_local", "reduced_motion"):
        if key in data:
            setattr(s, key, bool(data[key]) and data[key] not in ("0", "false", "off"))
    db.session.commit()
    return s


def avatar_dir() -> Path:
    path = data_dir() / "avatars"
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_avatar(user: User, file_storage) -> str:
    """
    Secure upload: check extension + size, then RE-ENCODE the image with Pillow.
    إعادة ترميز الصورة تحذف أي محتوى مخفي داخلها، واسم الملف عشوائي (لا نستخدم اسم المستخدم للملف).
    """
    from PIL import Image, UnidentifiedImageError

    filename = (file_storage.filename or "").lower()
    ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in current_app.config["ALLOWED_AVATAR_EXTENSIONS"]:
        raise AccountError("avatar_type")
    try:
        img = Image.open(file_storage.stream)
        img.verify()
        file_storage.stream.seek(0)
        img = Image.open(file_storage.stream).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AccountError("avatar_invalid") from exc
    if img.width > 4000 or img.height > 4000:
        raise AccountError("avatar_invalid")
    side = min(img.width, img.height)
    left, top = (img.width - side) // 2, (img.height - side) // 2
    img = img.crop((left, top, left + side, top + side)).resize((256, 256))
    name = f"{secrets.token_hex(12)}.webp"
    img.save(avatar_dir() / name, "WEBP", quality=85)
    profile = user.profile or UserProfile(user_id=user.id)
    old = profile.avatar_filename
    profile.avatar_filename = name
    user.profile = profile
    db.session.commit()
    if old:
        try:
            (avatar_dir() / old).unlink(missing_ok=True)
        except OSError:
            pass
    return name


def user_stats(user: User) -> dict:
    finished = Game.query.filter(Game.status == "finished", or_(Game.white_id == user.id, Game.black_id == user.id))
    online = finished.filter(Game.mode == "online")
    wins = online.filter(or_((Game.white_id == user.id) & (Game.result == "1-0"),
                             (Game.black_id == user.id) & (Game.result == "0-1"))).count()
    draws = online.filter(Game.result == "1/2-1/2").count()
    total = online.count()
    losses = total - wins - draws
    ratings = {r.category: r.to_dict() for r in user.ratings}
    best = max([r.peak_rating for r in user.ratings] or [DEFAULT_RATING])
    history = (RatingHistory.query.filter_by(user_id=user.id).order_by(RatingHistory.created_at).limit(300).all())
    computer = finished.filter(Game.mode == "computer").count()
    return {
        "online": {"games": total, "wins": wins, "losses": losses, "draws": draws,
                   "win_rate": round(100 * wins / total, 1) if total else 0.0},
        "computer_games": computer,
        "local_games": finished.filter(Game.mode == "local").count(),
        "ratings": ratings,
        "best_rating": best,
        "history": [{"category": h.category, "rating": h.new_rating, "date": h.created_at.isoformat()} for h in history],
    }


def recent_games(user_id: int, limit: int = 10) -> list[Game]:
    return (Game.query.filter(or_(Game.white_id == user_id, Game.black_id == user_id),
                              Game.status.in_(["finished", "aborted", "active"]))
            .order_by(Game.created_at.desc()).limit(limit).all())
