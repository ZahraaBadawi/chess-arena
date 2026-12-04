"""
Rating & achievements models.
جداول: player_ratings, rating_history, achievements, user_achievements
"""
from app.extensions import db
from app.utils.helpers import utcnow

CATEGORIES = ("bullet", "blitz", "rapid", "classical")
DEFAULT_RATING = 1200


class PlayerRating(db.Model):
    __tablename__ = "player_ratings"
    __table_args__ = (db.UniqueConstraint("user_id", "category", name="uq_rating_user_category"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = db.Column(db.String(12), nullable=False, index=True)
    rating = db.Column(db.Integer, nullable=False, default=DEFAULT_RATING, index=True)
    peak_rating = db.Column(db.Integer, nullable=False, default=DEFAULT_RATING)
    games = db.Column(db.Integer, nullable=False, default=0)
    wins = db.Column(db.Integer, nullable=False, default=0)
    losses = db.Column(db.Integer, nullable=False, default=0)
    draws = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="ratings")

    def to_dict(self) -> dict:
        win_rate = round(100 * self.wins / self.games, 1) if self.games else 0.0
        return {"category": self.category, "rating": self.rating, "peak": self.peak_rating,
                "games": self.games, "wins": self.wins, "losses": self.losses, "draws": self.draws,
                "win_rate": win_rate}


class RatingHistory(db.Model):
    __tablename__ = "rating_history"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = db.Column(db.String(12), nullable=False)
    game_id = db.Column(db.Integer, db.ForeignKey("games.id", ondelete="SET NULL"))
    old_rating = db.Column(db.Integer, nullable=False)
    new_rating = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


class Achievement(db.Model):
    __tablename__ = "achievements"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    name_ar = db.Column(db.String(80), nullable=False)
    name_en = db.Column(db.String(80), nullable=False)
    description_ar = db.Column(db.String(200), nullable=False)
    description_en = db.Column(db.String(200), nullable=False)
    icon = db.Column(db.String(16), nullable=False, default="trophy")
    condition_type = db.Column(db.String(30), nullable=False)  # games_played | wins | rating | ai_win | streak
    threshold = db.Column(db.Integer, nullable=False, default=1)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    def name(self, lang: str) -> str:
        return self.name_ar if lang == "ar" else self.name_en

    def description(self, lang: str) -> str:
        return self.description_ar if lang == "ar" else self.description_en


class UserAchievement(db.Model):
    __tablename__ = "user_achievements"
    __table_args__ = (db.UniqueConstraint("user_id", "achievement_id", name="uq_user_achievement"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    achievement_id = db.Column(db.Integer, db.ForeignKey("achievements.id", ondelete="CASCADE"), nullable=False)
    unlocked_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    achievement = db.relationship("Achievement")
