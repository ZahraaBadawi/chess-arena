"""Users, profile, settings, notifications, stats, ratings, leaderboard."""
from flask import request
from flask_login import current_user

from app.api import api_bp
from app.api.helpers import api_login_required, error, json_body, ok, pagination_args, paginated
from app.extensions import db, limiter
from app.models import Notification, PlayerRating, RatingHistory
from app.models.rating import CATEGORIES
from app.repositories import UserRepository
from app.services import rating_service, user_service
from app.services.user_service import AccountError


@api_bp.get("/users/online")
@api_login_required
def users_online():
    return ok([u.to_public_dict() for u in UserRepository.online(exclude_id=current_user.id)])


@api_bp.get("/users/search")
@api_login_required
@limiter.limit("30 per minute")
def users_search():
    return ok([u.to_public_dict() for u in UserRepository.search(request.args.get("q", ""))])


@api_bp.get("/users/<username>")
def user_detail(username):
    user = UserRepository.by_username(username)
    if user is None or user.is_banned:
        return error("user_not_found", 404)
    data = user.to_public_dict()
    data["bio"] = user.profile.bio if user.profile else None
    data["country"] = user.profile.country if user.profile else None
    return ok(data)


@api_bp.patch("/users/me")
@api_login_required
def update_me():
    data = json_body()
    try:
        user_service.update_profile(current_user, data.get("display_name"), data.get("bio"), data.get("country"))
    except AccountError as exc:
        return error(exc.code, 422)
    return ok(current_user.to_public_dict())


@api_bp.post("/users/me/avatar")
@api_login_required
@limiter.limit("10 per hour")
def upload_avatar():
    file = request.files.get("avatar")
    if file is None:
        return error("missing_fields", 422, details=["avatar"])
    try:
        user_service.save_avatar(current_user, file)
    except AccountError as exc:
        return error(exc.code, 422)
    return ok({"avatar_url": current_user.avatar_url})


@api_bp.get("/settings")
@api_login_required
def get_settings():
    return ok(user_service.ensure_settings(current_user).to_dict())


@api_bp.put("/settings")
@api_login_required
def put_settings():
    return ok(user_service.update_settings(current_user, json_body()).to_dict())


@api_bp.get("/notifications")
@api_login_required
def list_notifications():
    from app.routes.dashboard import notification_text
    page, per_page = pagination_args()
    pag = (Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc())
           .paginate(page=page, per_page=per_page, error_out=False))
    return paginated(pag, [{"id": n.id, "kind": n.kind, "text": notification_text(n), "link": n.link,
                            "is_read": n.is_read, "created_at": n.created_at.isoformat()} for n in pag.items])


@api_bp.post("/notifications/<int:note_id>/read")
@api_login_required
def read_notification(note_id):
    note = db.session.get(Notification, note_id)
    if note is None or note.user_id != current_user.id:
        return error("not_found", 404)
    note.is_read = True
    db.session.commit()
    return ok({"id": note.id, "is_read": True})


@api_bp.post("/notifications/read-all")
@api_login_required
def read_all_notifications():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return ok({"done": True})


@api_bp.get("/stats/me")
@api_login_required
def my_stats():
    return ok(user_service.user_stats(current_user))


@api_bp.get("/stats/<username>")
def user_stats(username):
    user = UserRepository.by_username(username)
    if user is None or user.is_banned:
        return error("user_not_found", 404)
    stats = user_service.user_stats(user)
    return ok(stats)


@api_bp.get("/ratings/leaderboard")
def api_leaderboard():
    category = request.args.get("category", "blitz")
    if category not in CATEGORIES:
        return error("invalid_category", 422)
    page, per_page = pagination_args(25, 100)
    pag = rating_service.leaderboard(category, page, per_page)
    start = (pag.page - 1) * pag.per_page
    return paginated(pag, [{"rank": start + i + 1, "username": r.user.username, **r.to_dict()}
                           for i, r in enumerate(pag.items)])


@api_bp.get("/ratings/<username>")
def api_user_ratings(username):
    user = UserRepository.by_username(username)
    if user is None:
        return error("user_not_found", 404)
    return ok([r.to_dict() for r in PlayerRating.query.filter_by(user_id=user.id)])


@api_bp.get("/ratings/<username>/history")
def api_rating_history(username):
    user = UserRepository.by_username(username)
    if user is None:
        return error("user_not_found", 404)
    q = RatingHistory.query.filter_by(user_id=user.id)
    if request.args.get("category") in CATEGORIES:
        q = q.filter_by(category=request.args["category"])
    rows = q.order_by(RatingHistory.created_at).limit(500).all()
    return ok([{"category": r.category, "old": r.old_rating, "new": r.new_rating,
                "date": r.created_at.isoformat()} for r in rows])
