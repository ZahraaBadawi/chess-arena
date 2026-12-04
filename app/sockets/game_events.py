"""
In-game events.

client → server : reconnect_game (alias join_game), make_move, offer_draw, accept_draw, decline_draw,
                  claim_draw, resign, request_rematch, sync_clock
server → client : game_started, game_state, move_accepted, invalid_move, board_updated, clock_updated,
                  draw_offered, draw_declined, rematch_offered, rematch_started, game_over,
                  opponent_disconnected, opponent_reconnected
"""
from __future__ import annotations

from flask import request
from flask_login import current_user
from flask_socketio import emit
from flask_socketio import join_room as sio_join

from app.chess_engine.move_validator import InvalidMoveError
from app.extensions import socketio
from app.models import Game
from app.services import game_service
from app.services.game_service import GameError
from app.sockets import game_room, user_room
from app.sockets.utils import authenticated, emit_error
from app.utils.i18n import translate


def notify_match(game: Game) -> None:
    """Tell both players a game was created (matchmaking, room or challenge)."""
    payload = {"game_id": game.public_id, "url": f"/play/online/game/{game.public_id}",
               "time_control": game.time_control, "rated": game.rated,
               "white": game.white.username, "black": game.black.username}
    for uid in (game.white_id, game.black_id):
        socketio.emit("match_found", payload, to=user_room(uid))
        socketio.emit("game_started", payload, to=user_room(uid))


def broadcast_state(game: Game) -> None:
    state = game_service.game_state(game)
    state.pop("your_color", None)
    socketio.emit("board_updated", state, to=game_room(game.public_id))
    socketio.emit("clock_updated", state["clocks"], to=game_room(game.public_id))


def broadcast_game_over(game: Game, outcome: dict, rating: dict | None) -> None:
    broadcast_state(game)
    socketio.emit("game_over", {"game_id": game.public_id, "result": outcome["result"],
                                "termination": outcome["termination"],
                                "termination_text": translate("term_" + outcome["termination"]),
                                "rating": rating}, to=game_room(game.public_id))


def _game_id(data: dict) -> str:
    return str(data.get("game_id", ""))[:32]


def _handle(fn, data, success_event: str | None = None):
    try:
        res = fn(_game_id(data), current_user.id)
    except GameError as exc:
        emit_error(exc.code)
        return None
    game = res["game"]
    if res.get("outcome"):
        broadcast_game_over(game, res["outcome"], res.get("rating"))
    else:
        broadcast_state(game)
        if success_event:
            emit(success_event, {"by": game.color_of(current_user.id)}, to=game_room(game.public_id))
    return res


@socketio.on("reconnect_game")
@socketio.on("join_game")
@authenticated
def on_join_game(data):
    """Join (or re-join after a disconnect) the socket room of a game and receive its full state."""
    try:
        game = game_service.get_game(_game_id(data))
    except GameError as exc:
        return emit_error(exc.code)
    if not game.is_player(current_user.id):
        return emit_error("not_a_player")
    sio_join(game_room(game.public_id))
    state = game_service.game_state(game, current_user.id)
    state["chat"] = game_service.chat_history(game)
    emit("game_state", state, to=request.sid)
    emit("opponent_reconnected", {"color": game.color_of(current_user.id)}, to=game_room(game.public_id),
         include_self=False)
    if game.status == "active":
        res = game_service.check_timeout(game.public_id)
        if res:
            broadcast_game_over(res["game"], res["outcome"], res["rating"])
    return None


@socketio.on("make_move")
@authenticated
def on_make_move(data):
    try:
        res = game_service.make_move(_game_id(data), current_user.id, str(data.get("uci", "")), data.get("ply"))
    except InvalidMoveError as exc:
        return emit("invalid_move", {"code": exc.code, "message": translate(exc.code), "uci": data.get("uci")},
                    to=request.sid)
    except GameError as exc:
        return emit("invalid_move", {"code": exc.code, "message": translate(exc.code), "uci": data.get("uci")},
                    to=request.sid)
    game = res["game"]
    if res["move"]:
        emit("move_accepted", res["move"], to=request.sid)
    if res["outcome"]:
        broadcast_game_over(game, res["outcome"], res["rating"])
    else:
        broadcast_state(game)
    return None


@socketio.on("sync_clock")
@authenticated
def on_sync_clock(data):
    try:
        game = game_service.get_game(_game_id(data))
    except GameError as exc:
        return emit_error(exc.code)
    if not game.is_player(current_user.id):
        return emit_error("not_a_player")
    if game.status == "active":
        res = game_service.check_timeout(game.public_id)
        if res:
            return broadcast_game_over(res["game"], res["outcome"], res["rating"])
    emit("clock_updated", game_service.clocks(game), to=request.sid)
    return None


@socketio.on("resign")
@authenticated
def on_resign(data):
    _handle(game_service.resign, data)


@socketio.on("offer_draw")
@authenticated
def on_offer_draw(data):
    _handle(game_service.offer_draw, data, "draw_offered")


@socketio.on("accept_draw")
@authenticated
def on_accept_draw(data):
    _handle(game_service.accept_draw, data)


@socketio.on("decline_draw")
@authenticated
def on_decline_draw(data):
    _handle(game_service.decline_draw, data, "draw_declined")


@socketio.on("claim_draw")
@authenticated
def on_claim_draw(data):
    _handle(game_service.claim_draw, data)


@socketio.on("request_rematch")
@authenticated
def on_request_rematch(data):
    try:
        res = game_service.request_rematch(_game_id(data), current_user.id)
    except GameError as exc:
        return emit_error(exc.code)
    game, new_game = res["game"], res["new_game"]
    if new_game is None:
        emit("rematch_offered", {"by": game.color_of(current_user.id)}, to=game_room(game.public_id))
        return None
    payload = {"game_id": new_game.public_id, "url": f"/play/online/game/{new_game.public_id}"}
    socketio.emit("rematch_started", payload, to=game_room(game.public_id))
    notify_match(new_game)
    return None
