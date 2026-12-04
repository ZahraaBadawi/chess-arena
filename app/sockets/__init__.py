"""
Real-time layer (Flask-SocketIO).

Rooms used:
  user:<id>        → every socket of one user (notifications, match_found, challenges)
  game:<public_id> → both players of one game
  lobby            → everyone online (presence events)

الحالة المهمة (المباريات، الوقت، العروض) محفوظة في قاعدة البيانات؛
هنا في الذاكرة فقط: أي socket يخص أي مستخدم (يُعاد بناؤه تلقائياً عند إعادة الاتصال).
"""
from __future__ import annotations

import threading
from collections import defaultdict

from app.extensions import socketio

_sids_by_user: dict[int, set[str]] = defaultdict(set)
_user_by_sid: dict[str, int] = {}
_presence_lock = threading.Lock()
_background_started = False
_background_lock = threading.Lock()


def add_sid(user_id: int, sid: str) -> bool:
    """Returns True if this is the user's first connection."""
    with _presence_lock:
        first = not _sids_by_user[user_id]
        _sids_by_user[user_id].add(sid)
        _user_by_sid[sid] = user_id
        return first


def remove_sid(sid: str) -> tuple[int | None, bool]:
    """Returns (user_id, was_last_connection)."""
    with _presence_lock:
        user_id = _user_by_sid.pop(sid, None)
        if user_id is None:
            return None, False
        _sids_by_user[user_id].discard(sid)
        last = not _sids_by_user[user_id]
        if last:
            _sids_by_user.pop(user_id, None)
        return user_id, last


def is_connected(user_id: int) -> bool:
    with _presence_lock:
        return bool(_sids_by_user.get(user_id))


def game_room(public_id: str) -> str:
    return f"game:{public_id}"


def user_room(user_id: int) -> str:
    return f"user:{user_id}"


def start_background_tasks(app) -> None:
    """Clock sweeper + matchmaking re-pairing. Started once, on the first connection."""
    global _background_started
    with _background_lock:
        if _background_started or app.testing:
            return
        _background_started = True
    socketio.start_background_task(_sweeper, app)


def _sweeper(app) -> None:
    from app.models import Game
    from app.services import game_service, matchmaking_service
    from app.sockets.game_events import broadcast_game_over, notify_match
    tick = 0
    while True:
        socketio.sleep(1)
        tick += 1
        with app.app_context():
            try:
                ids = [g.public_id for g in Game.query.filter(Game.status == "active", Game.mode == "online",
                                                              Game.white_time_ms.isnot(None),
                                                              Game.move_count >= 2).all()]
                for pid in ids:
                    res = game_service.check_timeout(pid)
                    if res:
                        broadcast_game_over(res["game"], res["outcome"], res["rating"])
                if tick % 3 == 0:
                    for game in matchmaking_service.pair_waiting():
                        notify_match(game)
            except Exception:  # noqa: BLE001 — never let the background loop die
                app.logger.exception("background sweeper error")
                from app.extensions import db
                db.session.rollback()
            finally:
                from app.extensions import db
                db.session.remove()


from app.sockets import chat, game_events, lobby  # noqa: E402,F401
