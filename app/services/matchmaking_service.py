"""
Matchmaking, private rooms and direct challenges.

Matchmaking: كل لاعب يدخل طابور الانتظار (جدول matchmaking_queue) بنفس نظام الوقت ونوع المباراة.
نبحث عن منافس تصنيفه قريب؛ ونوسّع نافذة التصنيف كلما طال الانتظار.
"""
from __future__ import annotations

import threading
from datetime import timedelta

from app.extensions import db
from app.models import Game, GameInvite, GameRoom, MatchmakingQueue, User
from app.services import game_service
from app.services.clock import InvalidTimeControl, parse_time_control, rating_category
from app.services.game_service import GameError
from app.services.notification_service import notify
from app.services.social_service import is_blocked
from app.utils.helpers import new_room_code, utcnow

_mm_lock = threading.Lock()
BASE_WINDOW = 150
WINDOW_GROWTH_PER_10S = 50
ROOM_TTL_HOURS = 6
INVITE_TTL_MINUTES = 10


def _validate_tc(time_control: str, rated: bool) -> tuple[str, bool]:
    try:
        initial, _ = parse_time_control(time_control)
    except InvalidTimeControl as exc:
        raise GameError("invalid_time_control") from exc
    return time_control, bool(rated and initial is not None)


def _window(entry: MatchmakingQueue, now) -> int:
    waited = (now - entry.joined_at).total_seconds()
    return BASE_WINDOW + int(waited // 10) * WINDOW_GROWTH_PER_10S


# ----------------------------------------------------------------------------- matchmaking
def enqueue(user: User, time_control: str, rated: bool) -> Game | None:
    time_control, rated = _validate_tc(time_control, rated)
    initial, inc = parse_time_control(time_control)
    category = rating_category(initial, inc) or "classical"
    with _mm_lock:
        if game_service.has_active_online_game(user.id):
            raise GameError("already_in_game")
        MatchmakingQueue.query.filter_by(user_id=user.id).delete()
        my_rating = user.rating_for(category)
        now = utcnow()
        candidates = (MatchmakingQueue.query.filter(MatchmakingQueue.time_control == time_control,
                                                    MatchmakingQueue.rated == rated,
                                                    MatchmakingQueue.user_id != user.id)
                      .order_by(MatchmakingQueue.joined_at).all())
        for cand in candidates:
            if abs(cand.rating - my_rating) > max(_window(cand, now), BASE_WINDOW):
                continue
            if is_blocked(user.id, cand.user_id):
                continue
            opponent_id = cand.user_id
            db.session.delete(cand)
            db.session.commit()
            return game_service.create_online_game(user.id, opponent_id, time_control, rated)
        db.session.add(MatchmakingQueue(user_id=user.id, time_control=time_control, rated=rated, rating=my_rating))
        db.session.commit()
        return None


def cancel(user_id: int) -> None:
    with _mm_lock:
        MatchmakingQueue.query.filter_by(user_id=user_id).delete()
        db.session.commit()


def pair_waiting() -> list[Game]:
    """Background pass: windows grow with waiting time, so re-check waiting players."""
    games = []
    with _mm_lock:
        now = utcnow()
        entries = MatchmakingQueue.query.order_by(MatchmakingQueue.joined_at).all()
        used: set[int] = set()
        for i, a in enumerate(entries):
            if a.id in used:
                continue
            for b in entries[i + 1:]:
                if b.id in used or a.time_control != b.time_control or a.rated != b.rated:
                    continue
                if abs(a.rating - b.rating) > min(_window(a, now), _window(b, now)):
                    continue
                if is_blocked(a.user_id, b.user_id):
                    continue
                used.update({a.id, b.id})
                ua, ub, tc, rated = a.user_id, b.user_id, a.time_control, a.rated
                db.session.delete(a)
                db.session.delete(b)
                db.session.commit()
                games.append(game_service.create_online_game(ua, ub, tc, rated))
                break
    return games


def queue_size() -> int:
    return MatchmakingQueue.query.count()


# ----------------------------------------------------------------------------- private rooms
def create_room(host: User, time_control: str, rated: bool, host_color: str) -> GameRoom:
    time_control, rated = _validate_tc(time_control, rated)
    if host_color not in ("white", "black", "random"):
        host_color = "random"
    # close the host's previous open rooms
    GameRoom.query.filter_by(host_id=host.id, status="open").update({"status": "closed"})
    code = new_room_code()
    while GameRoom.query.filter_by(code=code).first():
        code = new_room_code()
    room = GameRoom(code=code, host_id=host.id, time_control=time_control, rated=rated, host_color=host_color,
                    status="open", expires_at=utcnow() + timedelta(hours=ROOM_TTL_HOURS))
    db.session.add(room)
    db.session.commit()
    return room


def get_open_room(code: str) -> GameRoom:
    room = GameRoom.query.filter_by(code=(code or "").strip().upper()).first()
    if room is None:
        raise GameError("room_not_found")
    if room.status != "open" or (room.expires_at and room.expires_at < utcnow()):
        raise GameError("room_closed")
    return room


def join_room(guest: User, code: str) -> Game:
    with _mm_lock:
        room = get_open_room(code)
        if room.host_id == guest.id:
            raise GameError("cannot_join_own_room")
        if is_blocked(room.host_id, guest.id):
            raise GameError("user_blocked")
        if game_service.has_active_online_game(guest.id) or game_service.has_active_online_game(room.host_id):
            raise GameError("already_in_game")
        room.guest_id = guest.id
        room.status = "playing"
        db.session.commit()
        game = game_service.create_online_game(room.host_id, guest.id, room.time_control, room.rated,
                                               a_color=room.host_color, room_id=room.id)
        room.game_id = game.id
        db.session.commit()
        return game


def close_room(host_id: int, code: str) -> None:
    room = GameRoom.query.filter_by(code=code, host_id=host_id).first()
    if room and room.status == "open":
        room.status = "closed"
        db.session.commit()


# ----------------------------------------------------------------------------- direct challenges
def challenge(sender: User, username: str, time_control: str, rated: bool, color: str) -> GameInvite:
    target = User.query.filter_by(username=username).first()
    if target is None:
        raise GameError("user_not_found")
    if target.id == sender.id:
        raise GameError("cannot_challenge_self")
    if is_blocked(sender.id, target.id):
        raise GameError("user_blocked")
    time_control, rated = _validate_tc(time_control, rated)
    GameInvite.query.filter_by(from_id=sender.id, to_id=target.id, status="pending").update({"status": "cancelled"})
    invite = GameInvite(from_id=sender.id, to_id=target.id, time_control=time_control, rated=rated,
                        color=color if color in ("white", "black") else "random")
    db.session.add(invite)
    db.session.flush()
    notify(target.id, "challenge_received", link="/play/online", username=sender.username,
           time_control=time_control, invite_id=invite.id)
    db.session.commit()
    return invite


def respond_challenge(user: User, invite_id: int, accept: bool) -> tuple[GameInvite, Game | None]:
    with _mm_lock:
        invite = db.session.get(GameInvite, int(invite_id))
        if invite is None or invite.to_id != user.id or invite.status != "pending":
            raise GameError("invite_not_found")
        if (utcnow() - invite.created_at) > timedelta(minutes=INVITE_TTL_MINUTES):
            invite.status = "expired"
            db.session.commit()
            raise GameError("invite_expired")
        if not accept:
            invite.status = "declined"
            db.session.commit()
            return invite, None
        if game_service.has_active_online_game(user.id) or game_service.has_active_online_game(invite.from_id):
            raise GameError("already_in_game")
        invite.status = "accepted"
        db.session.commit()
        game = game_service.create_online_game(invite.from_id, user.id, invite.time_control, invite.rated,
                                               a_color=invite.color)
        invite.game_id = game.id
        db.session.commit()
        return invite, game
