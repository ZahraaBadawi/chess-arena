"""Signed-in user area: dashboard, profile, friends, history, analysis, leaderboard, stats, achievements."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Achievement, Game, Notification, User, UserAchievement
from app.models.rating import CATEGORIES
from app.repositories import GameRepository, UserRepository
from app.routes.forms import ProfileForm
from app.services import rating_service, social_service, user_service
from app.services.user_service import AccountError
from app.utils.i18n import translate

dashboard_bp = Blueprint("dashboard", __name__)


def _page() -> int:
    try:
        return max(1, int(request.args.get("page", 1)))
    except ValueError:
        return 1


@dashboard_bp.route("/dashboard")
@login_required
def index():
    from app.services.game_service import active_games_for
    return render_template("dashboard/index.html", stats=user_service.user_stats(current_user),
                           recent=user_service.recent_games(current_user.id, 8),
                           active=active_games_for(current_user.id),
                           friends=social_service.friends_of(current_user.id)[:8])


@dashboard_bp.route("/profile/<username>")
def profile(username):
    user = UserRepository.by_username(username)
    if user is None or (user.is_banned and not (current_user.is_authenticated and current_user.is_moderator)):
        abort(404)
    relation = None
    if current_user.is_authenticated and current_user.id != user.id:
        friends = {u.id for u in social_service.friends_of(current_user.id)}
        relation = "friend" if user.id in friends else ("blocked" if social_service.is_blocked(current_user.id, user.id) else None)
    achievements = UserAchievement.query.filter_by(user_id=user.id).all()
    return render_template("dashboard/profile.html", user=user, stats=user_service.user_stats(user),
                           recent=user_service.recent_games(user.id, 10), relation=relation,
                           achievements=achievements)


@dashboard_bp.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    form = ProfileForm(obj=current_user.profile)
    if form.validate_on_submit():
        try:
            user_service.update_profile(current_user, form.display_name.data, form.bio.data, form.country.data)
            if form.avatar.data and getattr(form.avatar.data, "filename", ""):
                user_service.save_avatar(current_user, form.avatar.data)
        except AccountError as exc:
            flash(translate(exc.code), "error")
        else:
            flash(translate("profile_saved"), "success")
            return redirect(url_for("dashboard.profile", username=current_user.username))
    return render_template("dashboard/edit_profile.html", form=form)


@dashboard_bp.route("/friends")
@login_required
def friends():
    return render_template("dashboard/friends.html", friends=social_service.friends_of(current_user.id),
                           pending=social_service.pending_requests(current_user.id),
                           sent=social_service.sent_requests(current_user.id),
                           blocked=social_service.blocked_list(current_user.id))


@dashboard_bp.route("/history")
@login_required
def history():
    mode = request.args.get("mode")
    pagination = GameRepository.history(current_user.id, _page(), 20, mode)
    return render_template("dashboard/history.html", pagination=pagination, mode=mode)


@dashboard_bp.route("/games/<public_id>")
def game_detail(public_id):
    game = GameRepository.by_public_id(public_id)
    if game is None:
        abort(404)
    # Online games are public once finished; private (computer/local) games only for their owner/staff.
    owner = current_user.is_authenticated and (game.is_player(current_user.id) or current_user.is_moderator)
    if game.mode != "online" and not owner:
        abort(403)
    if game.status == "active" and not owner:
        abort(403)
    return render_template("dashboard/game_detail.html", game=game)


@dashboard_bp.route("/analysis")
@dashboard_bp.route("/analysis/<public_id>")
def analysis(public_id=None):
    game = None
    if public_id:
        game = GameRepository.by_public_id(public_id)
        if game is None:
            abort(404)
        owner = current_user.is_authenticated and (game.is_player(current_user.id) or current_user.is_moderator)
        if game.status == "active" or (game.mode != "online" and not owner):
            abort(403)  # never analyse a game that is still being played
    return render_template("dashboard/analysis.html", game=game)


@dashboard_bp.route("/leaderboard")
def leaderboard():
    category = request.args.get("category", "blitz")
    if category not in CATEGORIES:
        category = "blitz"
    return render_template("dashboard/leaderboard.html", category=category, categories=CATEGORIES,
                           pagination=rating_service.leaderboard(category, _page(), 25))


@dashboard_bp.route("/stats")
@login_required
def stats():
    return render_template("dashboard/stats.html", stats=user_service.user_stats(current_user))


@dashboard_bp.route("/achievements")
@login_required
def achievements():
    unlocked = {ua.achievement_id: ua for ua in UserAchievement.query.filter_by(user_id=current_user.id)}
    return render_template("dashboard/achievements.html",
                           achievements=Achievement.query.filter_by(is_active=True).all(), unlocked=unlocked)


@dashboard_bp.route("/notifications")
@login_required
def notifications():
    items = (Notification.query.filter_by(user_id=current_user.id)
             .order_by(Notification.created_at.desc()).limit(100).all())
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return render_template("dashboard/notifications.html", items=items)


@dashboard_bp.app_template_filter("notification_text")
def notification_text(note):
    from app.utils.i18n import get_locale
    data = dict(note.data)
    lang = get_locale()
    if "name_ar" in data:
        data["name"] = data["name_ar"] if lang == "ar" else data.get("name_en")
    return translate("notif_" + note.kind, **data)


@dashboard_bp.app_template_filter("result_for")
def result_for(game: Game, user_id):
    if game.result == "1/2-1/2":
        return "draw"
    if game.result == "*":
        return "none"
    winner = game.winner_id()
    if game.mode == "local":
        return "white" if game.result == "1-0" else "black"
    return "win" if winner == user_id else "loss"


@dashboard_bp.app_template_global("user_by_id")
def user_by_id(uid):
    return db.session.get(User, uid) if uid else None
