"""
Repositories: reusable read queries (Repository Pattern).
الهدف: تجميع استعلامات القراءة المتكررة في مكان واحد بدلاً من تكرارها في المسارات والـ API.
"""
from __future__ import annotations

from sqlalchemy import func, or_

from app.models import Game, User


class UserRepository:
    @staticmethod
    def by_username(username: str) -> User | None:
        return User.query.filter(func.lower(User.username) == (username or "").lower()).first()

    @staticmethod
    def online(exclude_id: int | None = None, limit: int = 100) -> list[User]:
        q = User.query.filter(User.is_online.is_(True), User.is_banned.is_(False))
        if exclude_id:
            q = q.filter(User.id != exclude_id)
        return q.order_by(User.username).limit(limit).all()

    @staticmethod
    def search(term: str, limit: int = 20) -> list[User]:
        term = (term or "").strip()
        if len(term) < 2:
            return []
        like = f"%{term.replace('%', '').replace('_', '')}%"
        return User.query.filter(User.username.ilike(like), User.is_banned.is_(False)).limit(limit).all()

    @staticmethod
    def paginate(page: int, per_page: int, term: str = ""):
        q = User.query
        if term:
            q = q.filter(or_(User.username.ilike(f"%{term}%"), User.email.ilike(f"%{term}%")))
        return q.order_by(User.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)


class GameRepository:
    @staticmethod
    def history(user_id: int, page: int = 1, per_page: int = 20, mode: str | None = None):
        q = Game.query.filter(or_(Game.white_id == user_id, Game.black_id == user_id),
                              Game.status.in_(["finished", "aborted"]))
        if mode in ("online", "computer", "local"):
            q = q.filter(Game.mode == mode)
        return q.order_by(Game.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)

    @staticmethod
    def by_public_id(public_id: str) -> Game | None:
        return Game.query.filter_by(public_id=public_id).first()

    @staticmethod
    def active_count() -> int:
        return Game.query.filter_by(status="active", mode="online").count()
