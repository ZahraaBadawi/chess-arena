"""
User-related models.
جداول: users, user_profiles, user_settings, friendships, blocked_users,
notifications, reports, audit_logs
"""
from __future__ import annotations

import json

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.utils.helpers import utcnow

ROLE_PLAYER = "player"
ROLE_MODERATOR = "moderator"
ROLE_ADMIN = "admin"
ROLES = (ROLE_PLAYER, ROLE_MODERATOR, ROLE_ADMIN)
ROLE_LEVEL = {ROLE_PLAYER: 1, ROLE_MODERATOR: 2, ROLE_ADMIN: 3}
# "Guest" is not stored: it is any anonymous visitor (current_user.is_anonymous).


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(24), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(16), nullable=False, default=ROLE_PLAYER, index=True)
    is_banned = db.Column(db.Boolean, nullable=False, default=False)
    ban_reason = db.Column(db.String(255))
    is_online = db.Column(db.Boolean, nullable=False, default=False, index=True)
    token_version = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    last_seen = db.Column(db.DateTime, default=utcnow)

    profile = db.relationship("UserProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    settings = db.relationship("UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan")
    ratings = db.relationship("PlayerRating", back_populates="user", cascade="all, delete-orphan", lazy="selectin")

    # ---- passwords (werkzeug uses scrypt by default — a slow, salted hash) ----
    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    # ---- roles ----
    def has_role(self, role: str) -> bool:
        return ROLE_LEVEL.get(self.role, 0) >= ROLE_LEVEL.get(role, 99)

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    @property
    def is_moderator(self) -> bool:
        return self.has_role(ROLE_MODERATOR)

    @property
    def is_active(self) -> bool:  # Flask-Login: banned users cannot log in
        return not self.is_banned

    @property
    def display_name(self) -> str:
        if self.profile and self.profile.display_name:
            return self.profile.display_name
        return self.username

    @property
    def avatar_url(self) -> str:
        if self.profile and self.profile.avatar_filename:
            return f"/media/avatars/{self.profile.avatar_filename}"
        return "/static/images/default-avatar.svg"

    def rating_for(self, category: str) -> int:
        for r in self.ratings:
            if r.category == category:
                return r.rating
        return 1200

    def to_public_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "avatar_url": self.avatar_url,
            "is_online": self.is_online,
            "role": self.role,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "ratings": {r.category: r.rating for r in self.ratings},
        }

    def __repr__(self) -> str:
        return f"<User {self.username}>"


class UserProfile(db.Model):
    __tablename__ = "user_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    display_name = db.Column(db.String(40))
    bio = db.Column(db.String(300))
    country = db.Column(db.String(60))
    avatar_filename = db.Column(db.String(80))
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="profile")


THEMES = ("luxury", "wooden", "emerald", "neon")
PIECE_SETS = ("classic", "modern")


class UserSettings(db.Model):
    __tablename__ = "user_settings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    language = db.Column(db.String(5), nullable=False, default="ar")
    theme = db.Column(db.String(16), nullable=False, default="luxury")
    piece_set = db.Column(db.String(16), nullable=False, default="classic")
    color_mode = db.Column(db.String(8), nullable=False, default="dark")
    sound_enabled = db.Column(db.Boolean, nullable=False, default=True)
    show_coordinates = db.Column(db.Boolean, nullable=False, default=True)
    show_legal_moves = db.Column(db.Boolean, nullable=False, default=True)
    auto_flip_local = db.Column(db.Boolean, nullable=False, default=False)
    reduced_motion = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="settings")

    FIELDS = ("language", "theme", "piece_set", "color_mode", "sound_enabled", "show_coordinates",
              "show_legal_moves", "auto_flip_local", "reduced_motion")

    def to_dict(self) -> dict:
        return {f: getattr(self, f) for f in self.FIELDS}


class Friendship(db.Model):
    __tablename__ = "friendships"
    __table_args__ = (db.UniqueConstraint("requester_id", "addressee_id", name="uq_friendship_pair"),)

    id = db.Column(db.Integer, primary_key=True)
    requester_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    addressee_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = db.Column(db.String(12), nullable=False, default="pending")  # pending | accepted
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    responded_at = db.Column(db.DateTime)

    requester = db.relationship("User", foreign_keys=[requester_id])
    addressee = db.relationship("User", foreign_keys=[addressee_id])


class BlockedUser(db.Model):
    __tablename__ = "blocked_users"
    __table_args__ = (db.UniqueConstraint("blocker_id", "blocked_id", name="uq_block_pair"),)

    id = db.Column(db.Integer, primary_key=True)
    blocker_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    blocked_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    blocked = db.relationship("User", foreign_keys=[blocked_id])


class Notification(db.Model):
    """
    الإشعار يُخزَّن كنوع + معاملات (JSON) وليس كنص جاهز،
    لكي تتم ترجمته عند العرض حسب لغة المستخدم.
    """
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = db.Column(db.String(40), nullable=False)
    payload = db.Column(db.Text, nullable=False, default="{}")
    link = db.Column(db.String(200))
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    @property
    def data(self) -> dict:
        try:
            return json.loads(self.payload or "{}")
        except ValueError:
            return {}


class Report(db.Model):
    __tablename__ = "reports"

    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    reported_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    reason = db.Column(db.String(40), nullable=False)  # cheating | abuse | spam | other
    details = db.Column(db.String(500))
    game_id = db.Column(db.Integer, db.ForeignKey("games.id", ondelete="SET NULL"))
    message_id = db.Column(db.Integer, db.ForeignKey("messages.id", ondelete="SET NULL"))
    status = db.Column(db.String(12), nullable=False, default="open", index=True)  # open|resolved|dismissed
    handled_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    resolution_note = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    resolved_at = db.Column(db.DateTime)

    reporter = db.relationship("User", foreign_keys=[reporter_id])
    reported = db.relationship("User", foreign_keys=[reported_id])
    handled_by = db.relationship("User", foreign_keys=[handled_by_id])
    message = db.relationship("Message")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(60), nullable=False, index=True)
    target_type = db.Column(db.String(30))
    target_id = db.Column(db.Integer)
    details = db.Column(db.String(500))
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    actor = db.relationship("User", foreign_keys=[actor_id])
