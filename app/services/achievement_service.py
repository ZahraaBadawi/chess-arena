"""Achievements & badges: unlocked automatically after games."""
from __future__ import annotations

from sqlalchemy import func, or_

from app.extensions import db
from app.models import Achievement, Friendship, Game, PlayerRating, UserAchievement
from app.services.notification_service import notify

DEFAULT_ACHIEVEMENTS = [
    # code, name_ar, name_en, desc_ar, desc_en, icon, condition, threshold
    ("first_game", "البداية", "First Move", "العب أول مباراة أونلاين", "Play your first online game", "pawn", "games_played", 1),
    ("ten_games", "لاعب نشيط", "Regular", "العب 10 مباريات أونلاين", "Play 10 online games", "knight", "games_played", 10),
    ("fifty_games", "محارب الرقعة", "Board Warrior", "العب 50 مباراة أونلاين", "Play 50 online games", "rook", "games_played", 50),
    ("first_win", "الانتصار الأول", "First Victory", "اربح أول مباراة أونلاين", "Win your first online game", "trophy", "wins", 1),
    ("ten_wins", "منتصر", "Conqueror", "اربح 10 مباريات أونلاين", "Win 10 online games", "crown", "wins", 10),
    ("rating_1400", "صاعد", "Rising Star", "اوصل لتصنيف 1400", "Reach a 1400 rating", "star", "rating", 1400),
    ("rating_1600", "خبير", "Expert", "اوصل لتصنيف 1600", "Reach a 1600 rating", "gem", "rating", 1600),
    ("ai_slayer", "قاهر الآلة", "Machine Slayer", "اهزم الحاسوب بمستوى متقدم أو خبير", "Beat the computer on Advanced or Expert", "bolt", "ai_win", 1),
    ("social", "اجتماعي", "Social Player", "أضف أول صديق", "Add your first friend", "heart", "friends", 1),
]


def ensure_defaults() -> None:
    existing = {a.code for a in Achievement.query.all()}
    for code, nar, nen, dar, den, icon, cond, thr in DEFAULT_ACHIEVEMENTS:
        if code not in existing:
            db.session.add(Achievement(code=code, name_ar=nar, name_en=nen, description_ar=dar,
                                       description_en=den, icon=icon, condition_type=cond, threshold=thr))
    db.session.commit()


def _metric(user_id: int, condition: str) -> int:
    finished = Game.query.filter(Game.status == "finished", Game.mode == "online",
                                 or_(Game.white_id == user_id, Game.black_id == user_id))
    if condition == "games_played":
        return finished.count()
    if condition == "wins":
        return finished.filter(or_((Game.white_id == user_id) & (Game.result == "1-0"),
                                   (Game.black_id == user_id) & (Game.result == "0-1"))).count()
    if condition == "rating":
        return db.session.query(func.max(PlayerRating.peak_rating)).filter_by(user_id=user_id).scalar() or 0
    if condition == "ai_win":
        return Game.query.filter(Game.mode == "computer", Game.ai_level.in_(["advanced", "expert"]),
                                 or_((Game.white_id == user_id) & (Game.result == "1-0"),
                                     (Game.black_id == user_id) & (Game.result == "0-1"))).count()
    if condition == "friends":
        return Friendship.query.filter(Friendship.status == "accepted",
                                       or_(Friendship.requester_id == user_id,
                                           Friendship.addressee_id == user_id)).count()
    return 0


def check_achievements(user_id: int) -> list[Achievement]:
    """Unlock every active achievement whose condition is now satisfied."""
    unlocked_ids = {ua.achievement_id for ua in UserAchievement.query.filter_by(user_id=user_id)}
    newly = []
    cache: dict[str, int] = {}
    for ach in Achievement.query.filter_by(is_active=True).all():
        if ach.id in unlocked_ids:
            continue
        if ach.condition_type not in cache:
            cache[ach.condition_type] = _metric(user_id, ach.condition_type)
        if cache[ach.condition_type] >= ach.threshold:
            db.session.add(UserAchievement(user_id=user_id, achievement_id=ach.id))
            notify(user_id, "achievement_unlocked", link="/achievements", name_ar=ach.name_ar, name_en=ach.name_en)
            newly.append(ach)
    return newly
