"""
In-game chat: send_message → receive_message.
- Only the two players of the game may chat.
- Max 5 messages / 10 seconds per user, max 200 characters.
- Offensive words are masked and the message is flagged (visible to moderators via reports).
- Muting is done on the client (the muted player's messages are hidden); reporting uses the REST API.
"""
from flask import current_app, request
from flask_login import current_user
from flask_socketio import emit

from app.extensions import db, socketio
from app.models import Message
from app.services import game_service
from app.services.chat_filter import RateLimiter, clean_message
from app.services.game_service import GameError
from app.services.social_service import is_blocked
from app.sockets import game_room
from app.sockets.utils import authenticated, emit_error

_chat_limiter = RateLimiter(limit=5, window=10.0)


@socketio.on("send_message")
@authenticated
def on_send_message(data):
    try:
        game = game_service.get_game(str(data.get("game_id", ""))[:32], fresh=False)
    except GameError as exc:
        return emit_error(exc.code)
    if not game.is_player(current_user.id):
        return emit_error("not_a_player")
    opponent = game.opponent_id(current_user.id)
    if opponent and is_blocked(current_user.id, opponent):
        return emit_error("user_blocked")
    if not _chat_limiter.allow(current_user.id):
        return emit_error("chat_rate_limited")
    body, flagged = clean_message(str(data.get("body", "")), current_app.config["CHAT_MAX_LENGTH"])
    if not body:
        return None
    msg = Message(game_id=game.id, sender_id=current_user.id, body=body, is_flagged=flagged)
    db.session.add(msg)
    db.session.commit()
    emit("receive_message", msg.to_dict(), to=game_room(game.public_id))
    if flagged:
        emit("message_filtered", {"id": msg.id}, to=request.sid)
    return None
