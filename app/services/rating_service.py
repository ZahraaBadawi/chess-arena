"""
Applies ELO changes to the database exactly once per game.
يُستدعى فقط من game_service.finish_game داخل نفس المعاملة (transaction)،
ويتحقق من العلم rating_applied لمنع الاحتساب المزدوج.
"""
from __future__ import annotations

from app.extensions import db
from app.models import Game, PlayerRating, RatingHistory
from app.models.rating import DEFAULT_RATING
from app.services.clock import rating_category
from app.services.elo import k_factor, new_ratings, score_from_result


def get_or_create_rating(user_id: int, category: str) -> PlayerRating:
    rating = PlayerRating.query.filter_by(user_id=user_id, category=category).first()
    if rating is None:
        rating = PlayerRating(user_id=user_id, category=category, rating=DEFAULT_RATING,
                              peak_rating=DEFAULT_RATING, games=0, wins=0, losses=0, draws=0)
        db.session.add(rating)
        db.session.flush()
    return rating


def _record(rating: PlayerRating, score: float) -> None:
    rating.games += 1
    if score == 1:
        rating.wins += 1
    elif score == 0:
        rating.losses += 1
    else:
        rating.draws += 1


def apply_game_result(game: Game) -> dict | None:
    """Update ratings & stats. Returns rating changes or None when nothing was applied."""
    if game.rating_applied or game.mode != "online" or not game.white_id or not game.black_id:
        return None
    white_score = score_from_result(game.result)
    category = rating_category(game.initial_seconds, game.increment_seconds)
    if white_score is None or category is None:
        return None

    white = get_or_create_rating(game.white_id, category)
    black = get_or_create_rating(game.black_id, category)
    game.rating_applied = True  # set first: the same transaction commits both or neither

    if not game.rated:
        # Casual games: count statistics only, ratings unchanged.
        _record(white, white_score)
        _record(black, 1 - white_score)
        return None

    old_w, old_b = white.rating, black.rating
    new_w, new_b = new_ratings(old_w, old_b, white_score,
                               k_factor(white.games, old_w), k_factor(black.games, old_b))
    for rating, old, new, score in ((white, old_w, new_w, white_score), (black, old_b, new_b, 1 - white_score)):
        rating.rating = new
        rating.peak_rating = max(rating.peak_rating, new)
        _record(rating, score)
        db.session.add(RatingHistory(user_id=rating.user_id, category=category, game_id=game.id,
                                     old_rating=old, new_rating=new))
    game.white_rating_before, game.black_rating_before = old_w, old_b
    game.white_rating_change, game.black_rating_change = new_w - old_w, new_b - old_b
    return {"category": category, "white": {"old": old_w, "new": new_w}, "black": {"old": old_b, "new": new_b}}


def leaderboard(category: str, page: int = 1, per_page: int = 25):
    from app.models import User
    return (PlayerRating.query.join(User, User.id == PlayerRating.user_id)
            .filter(PlayerRating.category == category, PlayerRating.games > 0, User.is_banned.is_(False))
            .order_by(PlayerRating.rating.desc(), PlayerRating.games.desc())
            .paginate(page=page, per_page=per_page, error_out=False))
