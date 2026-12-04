"""All models are imported here so SQLAlchemy / Flask-Migrate can discover the 18 tables."""
from app.models.game import Game, GameInvite, GameMove, GameRoom, MatchmakingQueue, Message  # noqa: F401
from app.models.rating import Achievement, PlayerRating, RatingHistory, UserAchievement  # noqa: F401
from app.models.user import (  # noqa: F401
    AuditLog, BlockedUser, Friendship, Notification, Report, User, UserProfile, UserSettings,
)
