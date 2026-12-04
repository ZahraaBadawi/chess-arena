"""
Presence, matchmaking, private rooms and challenges.

Events (client → server): find_match, cancel_matchmaking, create_room, join_room, leave_room,
                          challenge_player, challenge_accepted, challenge_declined
Events (server → client): player_online, player_offline, matchmaking_waiting, match_found,
                          room_created, room_closed, challenge_received, challenge_declined, error_message
"""
from __future__ import annotations

import time

from flask import current_app, request
from flask_login import current_user
from flask_socketio import emit
from flask_socketio import join_room as sio_join
from flask_socketio import leave_room as sio_leave

from app.extensions import db, socketio
from app.models import MatchmakingQueue
from app.services import game_service, matchmaking_service
from app.services.game_service import GameError
from app.sockets import add_sid, is_connected, remove_sid, start_background_tasks, user_room
from app.sockets.utils import authenticated, emit_error

_disconnected_at: dict[int, float] = {}


@socketio.on("connect")
def on_connect(auth=None):
    if not current_user.is_authenticated or current_user.is_banned:
        return False  # refuse the WebSocket connection
    first = add_sid(current_user.id, request.sid)
    _disconnected_at.pop(current_user.id, None)
    sio_join(user_room(current_user.id))
    sio_join("lobby")
    if first:
        current_user.is_online = True
        db.session.commit()
        emit("player_online", {"username": current_user.username}, to="lobby", include_self=False)
    start_background_tasks(current_app._get_current_object())
    active = [g.public_id for g in game_service.active_games_for(current_user.id)]
    emit("connected", {"username": current_user.username, "active_games": active})
    return None


@socketio.on("disconnect")
def on_disconnect(*_args):
    user_id, last = remove_sid(request.sid)
    if user_id is None or not last:
        return
    from app.extensions import db as _db
    from app.models import User
    user = _db.session.get(User, user_id)
    if user:
        user.is_online = False
    MatchmakingQueue.query.filter_by(user_id=user_id).delete()
    _db.session.commit()
    emit("player_offline", {"username": user.username if user else None}, to="lobby")
    stamp = time.monotonic()
    _disconnected_at[user_id] = stamp
    grace = current_app.config["RECONNECT_GRACE_SECONDS"]
    app = current_app._get_current_object()
    for game in game_service.active_games_for(user_id):
        color = game.color_of(user_id)
        emit("opponent_disconnected", {"color": color, "grace_seconds": grace}, to=f"game:{game.public_id}")
        socketio.start_background_task(_abandon_later, app, user_id, game.public_id, grace, stamp)


def _abandon_later(app, user_id: int, public_id: str, grace: int, stamp: float) -> None:
    socketio.sleep(grace)
    with app.app_context():
        try:
            if is_connected(user_id) or _disconnected_at.get(user_id) != stamp:
                return  # the player came back (reconnect_game) — keep playing
            res = game_service.abandon(public_id, user_id)
            if res:
                from app.sockets.game_events import broadcast_game_over
                broadcast_game_over(res["game"], res["outcome"], res["rating"])
        finally:
            db.session.remove()


# ----------------------------------------------------------------------------- matchmaking
@socketio.on("find_match")
@authenticated
def on_find_match(data):
    try:
        game = matchmaking_service.enqueue(current_user, str(data.get("time_control", "5+0")),
                                           bool(data.get("rated", True)))
    except GameError as exc:
        return emit_error(exc.code)
    if game is None:
        emit("matchmaking_waiting", {"time_control": data.get("time_control"), "queue": matchmaking_service.queue_size()})
        return None
    from app.sockets.game_events import notify_match
    notify_match(game)
    return None


@socketio.on("cancel_matchmaking")
@authenticated
def on_cancel_matchmaking(_data):
    matchmaking_service.cancel(current_user.id)
    emit("matchmaking_cancelled", {})


# ----------------------------------------------------------------------------- private rooms
@socketio.on("create_room")
@authenticated
def on_create_room(data):
    try:
        room = matchmaking_service.create_room(current_user, str(data.get("time_control", "5+0")),
                                               bool(data.get("rated", False)), str(data.get("color", "random")))
    except GameError as exc:
        return emit_error(exc.code)
    sio_join(f"room:{room.code}")
    emit("room_created", {"code": room.code, "time_control": room.time_control, "rated": room.rated,
                          "color": room.host_color, "invite_path": f"/play/online/join/{room.code}"})
    return None


@socketio.on("join_room")
@authenticated
def on_join_room(data):
    try:
        game = matchmaking_service.join_room(current_user, str(data.get("code", "")))
    except GameError as exc:
        return emit_error(exc.code)
    from app.sockets.game_events import notify_match
    notify_match(game)
    return None


@socketio.on("leave_room")
@authenticated
def on_leave_room(data):
    code = str(data.get("code", "")).upper()
    matchmaking_service.close_room(current_user.id, code)
    sio_leave(f"room:{code}")
    emit("room_closed", {"code": code})


# ----------------------------------------------------------------------------- challenges
@socketio.on("challenge_player")
@authenticated
def on_challenge(data):
    try:
        invite = matchmaking_service.challenge(current_user, str(data.get("username", "")),
                                               str(data.get("time_control", "5+0")), bool(data.get("rated", False)),
                                               str(data.get("color", "random")))
    except GameError as exc:
        return emit_error(exc.code)
    payload = {"invite_id": invite.id, "from": current_user.username, "time_control": invite.time_control,
               "rated": invite.rated, "color": invite.color}
    emit("challenge_received", payload, to=user_room(invite.to_id))
    emit("challenge_sent", {"invite_id": invite.id, "to": data.get("username")})
    return None


def _respond(data, accept: bool):
    try:
        invite, game = matchmaking_service.respond_challenge(current_user, data.get("invite_id", 0), accept)
    except (GameError, ValueError, TypeError) as exc:
        return emit_error(getattr(exc, "code", "invite_not_found"))
    if not accept:
        emit("challenge_declined", {"invite_id": invite.id, "by": current_user.username}, to=user_room(invite.from_id))
        return None
    from app.sockets.game_events import notify_match
    notify_match(game)
    return None


@socketio.on("challenge_accepted")
@authenticated
def on_challenge_accepted(data):
    return _respond(data, True)


@socketio.on("challenge_declined")
@authenticated
def on_challenge_declined(data):
    return _respond(data, False)
