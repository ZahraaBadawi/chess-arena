"""Friends, blocking, reporting, challenges and rooms (REST side)."""
from flask_login import current_user

from app.api import api_bp
from app.api.helpers import api_login_required, error, json_body, ok
from app.extensions import limiter
from app.services import social_service
from app.services.social_service import SocialError


def _friend_dict(u):
    return {"username": u.username, "display_name": u.display_name, "avatar_url": u.avatar_url,
            "is_online": u.is_online}


@api_bp.get("/friends")
@api_login_required
def list_friends():
    return ok([_friend_dict(u) for u in social_service.friends_of(current_user.id)])


@api_bp.get("/friends/requests")
@api_login_required
def friend_requests():
    return ok({
        "incoming": [{"id": r.id, "from": r.requester.username, "created_at": r.created_at.isoformat()}
                     for r in social_service.pending_requests(current_user.id)],
        "outgoing": [{"id": r.id, "to": r.addressee.username} for r in social_service.sent_requests(current_user.id)],
    })


@api_bp.post("/friends/request")
@api_login_required
@limiter.limit("20 per hour")
def send_friend_request():
    try:
        fr = social_service.send_request(current_user, json_body().get("username", ""))
    except SocialError as exc:
        return error(exc.code, 404 if exc.code == "user_not_found" else 409)
    return ok({"id": fr.id, "status": fr.status}, 201)


@api_bp.post("/friends/<int:request_id>/accept")
@api_login_required
def accept_friend(request_id):
    try:
        fr = social_service.respond(current_user, request_id, True)
    except SocialError as exc:
        return error(exc.code, 404)
    return ok({"id": fr.id, "status": "accepted"})


@api_bp.post("/friends/<int:request_id>/decline")
@api_login_required
def decline_friend(request_id):
    try:
        social_service.respond(current_user, request_id, False)
    except SocialError as exc:
        return error(exc.code, 404)
    return ok({"id": request_id, "status": "declined"})


@api_bp.delete("/friends/<username>")
@api_login_required
def remove_friend(username):
    try:
        social_service.remove_friend(current_user, username)
    except SocialError as exc:
        return error(exc.code, 404)
    return ok({"removed": username})


@api_bp.post("/users/<username>/block")
@api_login_required
def block_user(username):
    try:
        social_service.block(current_user, username)
    except SocialError as exc:
        return error(exc.code, 404 if exc.code == "user_not_found" else 422)
    return ok({"blocked": username})


@api_bp.delete("/users/<username>/block")
@api_login_required
def unblock_user(username):
    try:
        social_service.unblock(current_user, username)
    except SocialError as exc:
        return error(exc.code, 404)
    return ok({"unblocked": username})


@api_bp.post("/users/<username>/report")
@api_login_required
@limiter.limit("10 per hour")
def report_user(username):
    data = json_body()
    game_db_id = message_id = None
    if data.get("game_id"):
        from app.repositories import GameRepository
        game = GameRepository.by_public_id(str(data["game_id"]))
        if game and game.is_player(current_user.id):
            game_db_id = game.id
            if data.get("message_id"):
                from app.extensions import db
                from app.models import Message
                msg = db.session.get(Message, int(data["message_id"]))
                if msg and msg.game_id == game.id:
                    message_id = msg.id
    try:
        rep = social_service.report_user(current_user, username, data.get("reason", ""), data.get("details", ""),
                                         game_id=game_db_id, message_id=message_id)
    except SocialError as exc:
        return error(exc.code, 404 if exc.code == "user_not_found" else 422)
    return ok({"id": rep.id, "status": rep.status}, 201)
