"""
Game-related models.
جداول: games, game_moves, game_rooms, game_invites, matchmaking_queue, messages
"""
from __future__ import annotations

from app.extensions import db
from app.utils.helpers import new_public_id, utcnow

STATUS_WAITING = "waiting"
STATUS_ACTIVE = "active"
STATUS_FINISHED = "finished"
STATUS_ABORTED = "aborted"

MODE_ONLINE = "online"
MODE_COMPUTER = "computer"
MODE_LOCAL = "local"


class Game(db.Model):
    __tablename__ = "games"

    id = db.Column(db.Integer, primary_key=True)
    public_id = db.Column(db.String(32), unique=True, nullable=False, index=True, default=new_public_id)
    mode = db.Column(db.String(12), nullable=False, default=MODE_ONLINE, index=True)
    white_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    black_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    rated = db.Column(db.Boolean, nullable=False, default=False)
    time_control = db.Column(db.String(16), nullable=False, default="unlimited")
    initial_seconds = db.Column(db.Integer)  # None = unlimited
    increment_seconds = db.Column(db.Integer, nullable=False, default=0)
    white_time_ms = db.Column(db.Integer)
    black_time_ms = db.Column(db.Integer)
    last_move_at = db.Column(db.DateTime)

    status = db.Column(db.String(12), nullable=False, default=STATUS_ACTIVE, index=True)
    result = db.Column(db.String(8), nullable=False, default="*")  # 1-0 | 0-1 | 1/2-1/2 | *
    termination = db.Column(db.String(24))
    initial_fen = db.Column(db.String(100), nullable=False,
                            default="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    fen = db.Column(db.String(100), nullable=False,
                    default="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    move_count = db.Column(db.Integer, nullable=False, default=0)
    pgn = db.Column(db.Text)

    draw_offer_by_id = db.Column(db.Integer)
    rematch_offer_by_id = db.Column(db.Integer)
    rematch_game_id = db.Column(db.Integer)
    rating_applied = db.Column(db.Boolean, nullable=False, default=False)
    white_rating_before = db.Column(db.Integer)
    black_rating_before = db.Column(db.Integer)
    white_rating_change = db.Column(db.Integer)
    black_rating_change = db.Column(db.Integer)

    ai_engine = db.Column(db.String(12))
    ai_level = db.Column(db.String(16))
    room_id = db.Column(db.Integer, db.ForeignKey("game_rooms.id", ondelete="SET NULL"))

    # Optimistic locking: SQLAlchemy increments this on every UPDATE and raises
    # StaleDataError if another request changed the row meanwhile.
    # القفل التفاؤلي: يمنع تنفيذ حركتين متزامنتين على نفس المباراة.
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)

    white = db.relationship("User", foreign_keys=[white_id])
    black = db.relationship("User", foreign_keys=[black_id])
    moves = db.relationship("GameMove", back_populates="game", order_by="GameMove.ply",
                            cascade="all, delete-orphan", lazy="selectin")

    def color_of(self, user_id: int | None) -> str | None:
        if user_id is None:
            return None
        if user_id == self.white_id:
            return "white"
        if user_id == self.black_id:
            return "black"
        return None

    def opponent_id(self, user_id: int) -> int | None:
        if user_id == self.white_id:
            return self.black_id
        if user_id == self.black_id:
            return self.white_id
        return None

    def is_player(self, user_id: int | None) -> bool:
        return user_id is not None and user_id in (self.white_id, self.black_id)

    def winner_id(self) -> int | None:
        if self.result == "1-0":
            return self.white_id
        if self.result == "0-1":
            return self.black_id
        return None

    def summary(self) -> dict:
        return {
            "id": self.public_id,
            "mode": self.mode,
            "white": self.white.username if self.white else (f"AI ({self.ai_level})" if self.mode == MODE_COMPUTER else None),
            "black": self.black.username if self.black else (f"AI ({self.ai_level})" if self.mode == MODE_COMPUTER else None),
            "rated": self.rated,
            "time_control": self.time_control,
            "status": self.status,
            "result": self.result,
            "termination": self.termination,
            "move_count": self.move_count,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "white_rating_change": self.white_rating_change,
            "black_rating_change": self.black_rating_change,
        }


class GameMove(db.Model):
    __tablename__ = "game_moves"
    __table_args__ = (db.UniqueConstraint("game_id", "ply", name="uq_game_ply"),)

    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(db.Integer, db.ForeignKey("games.id", ondelete="CASCADE"), nullable=False, index=True)
    ply = db.Column(db.Integer, nullable=False)  # 1-based half-move number
    uci = db.Column(db.String(5), nullable=False)
    san = db.Column(db.String(10), nullable=False)
    fen_after = db.Column(db.String(100), nullable=False)
    white_time_ms = db.Column(db.Integer)
    black_time_ms = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    game = db.relationship("Game", back_populates="moves")


class GameRoom(db.Model):
    __tablename__ = "game_rooms"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(8), unique=True, nullable=False, index=True)
    host_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    guest_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    time_control = db.Column(db.String(16), nullable=False, default="5+0")
    rated = db.Column(db.Boolean, nullable=False, default=False)
    host_color = db.Column(db.String(8), nullable=False, default="random")
    status = db.Column(db.String(10), nullable=False, default="open", index=True)  # open|playing|closed
    game_id = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    expires_at = db.Column(db.DateTime)

    host = db.relationship("User", foreign_keys=[host_id])
    guest = db.relationship("User", foreign_keys=[guest_id])


class GameInvite(db.Model):
    __tablename__ = "game_invites"

    id = db.Column(db.Integer, primary_key=True)
    from_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    to_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    time_control = db.Column(db.String(16), nullable=False, default="5+0")
    rated = db.Column(db.Boolean, nullable=False, default=False)
    color = db.Column(db.String(8), nullable=False, default="random")
    status = db.Column(db.String(10), nullable=False, default="pending", index=True)
    game_id = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    sender = db.relationship("User", foreign_keys=[from_id])
    recipient = db.relationship("User", foreign_keys=[to_id])


class MatchmakingQueue(db.Model):
    __tablename__ = "matchmaking_queue"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    time_control = db.Column(db.String(16), nullable=False, index=True)
    rated = db.Column(db.Boolean, nullable=False, default=True)
    rating = db.Column(db.Integer, nullable=False, default=1200)
    joined_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User")


class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(db.Integer, db.ForeignKey("games.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    body = db.Column(db.String(300), nullable=False)
    is_flagged = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    sender = db.relationship("User")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "sender": self.sender.username if self.sender else "?",
            "sender_id": self.sender_id,
            "body": self.body,
            "created_at": self.created_at.isoformat(),
        }
