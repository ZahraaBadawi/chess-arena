"""
Admin dashboard. Every route checks permissions on the BACK-END:
  * Moderator: reports, bans, reported chats, games list
  * Administrator: everything + roles + achievements + audit log
"""
from datetime import timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from app.extensions import db
from app.models import Achievement, AuditLog, Game, Message, Report, User
from app.models.user import ROLES
from app.repositories import UserRepository
from app.security import role_required
from app.services.notification_service import audit
from app.utils.helpers import utcnow
from app.utils.i18n import translate

admin_bp = Blueprint("admin", __name__)


def _page() -> int:
    try:
        return max(1, int(request.args.get("page", 1)))
    except ValueError:
        return 1


def _audit(action, target_type=None, target_id=None, details=None):
    audit(current_user.id, action, target_type, target_id, details, request.remote_addr)


@admin_bp.route("/")
@role_required("moderator")
def index():
    now = utcnow()
    days = [(now - timedelta(days=i)).date() for i in range(13, -1, -1)]
    since = now - timedelta(days=14)
    games_per_day = dict(db.session.query(func.date(Game.created_at), func.count(Game.id))
                         .filter(Game.created_at >= since).group_by(func.date(Game.created_at)).all())
    users_per_day = dict(db.session.query(func.date(User.created_at), func.count(User.id))
                         .filter(User.created_at >= since).group_by(func.date(User.created_at)).all())
    chart = [{"day": d.isoformat(), "games": games_per_day.get(d.isoformat(), games_per_day.get(d, 0)),
              "users": users_per_day.get(d.isoformat(), users_per_day.get(d, 0))} for d in days]
    stats = {
        "users": User.query.count(),
        "online": User.query.filter_by(is_online=True).count(),
        "active_games": Game.query.filter_by(status="active", mode="online").count(),
        "finished_games": Game.query.filter_by(status="finished").count(),
        "open_reports": Report.query.filter_by(status="open").count(),
        "banned": User.query.filter_by(is_banned=True).count(),
        "by_mode": dict(db.session.query(Game.mode, func.count(Game.id)).group_by(Game.mode).all()),
    }
    return render_template("admin/index.html", stats=stats, chart=chart)


@admin_bp.route("/users")
@role_required("moderator")
def users():
    term = request.args.get("q", "").strip()[:50]
    return render_template("admin/users.html", pagination=UserRepository.paginate(_page(), 25, term), q=term, roles=ROLES)


@admin_bp.route("/users/<int:user_id>/ban", methods=["POST"])
@role_required("moderator")
def ban(user_id):
    user = db.session.get(User, user_id) or abort(404)
    if user.id == current_user.id or user.has_role(current_user.role) and not current_user.is_admin:
        abort(403)  # moderators cannot ban other staff
    if user.is_admin:
        abort(403)
    user.is_banned = not user.is_banned
    user.ban_reason = (request.form.get("reason") or "")[:255] if user.is_banned else None
    user.token_version += 1
    if user.is_banned:
        user.is_online = False
    _audit("ban" if user.is_banned else "unban", "user", user.id, user.ban_reason)
    db.session.commit()
    flash(translate("saved"), "success")
    return redirect(request.referrer or url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/role", methods=["POST"])
@role_required("admin")
def change_role(user_id):
    user = db.session.get(User, user_id) or abort(404)
    role = request.form.get("role")
    if role not in ROLES or user.id == current_user.id:
        abort(400)
    old = user.role
    user.role = role
    _audit("change_role", "user", user.id, f"{old} -> {role}")
    db.session.commit()
    flash(translate("saved"), "success")
    return redirect(request.referrer or url_for("admin.users"))


@admin_bp.route("/reports")
@role_required("moderator")
def reports():
    status = request.args.get("status", "open")
    q = Report.query
    if status in ("open", "resolved", "dismissed"):
        q = q.filter_by(status=status)
    pagination = q.order_by(Report.created_at.desc()).paginate(page=_page(), per_page=25, error_out=False)
    return render_template("admin/reports.html", pagination=pagination, status=status)


@admin_bp.route("/reports/<int:report_id>", methods=["POST"])
@role_required("moderator")
def handle_report(report_id):
    rep = db.session.get(Report, report_id) or abort(404)
    action = request.form.get("action")
    if action not in ("resolved", "dismissed"):
        abort(400)
    rep.status = action
    rep.handled_by_id = current_user.id
    rep.resolution_note = (request.form.get("note") or "")[:300]
    rep.resolved_at = utcnow()
    _audit("report_" + action, "report", rep.id, rep.resolution_note)
    db.session.commit()
    flash(translate("saved"), "success")
    return redirect(url_for("admin.reports"))


@admin_bp.route("/chats/<int:game_id>")
@role_required("moderator")
def chat_log(game_id):
    """Chat logs are visible to staff only when the game is linked to a report (privacy)."""
    game = db.session.get(Game, game_id) or abort(404)
    if not Report.query.filter_by(game_id=game.id).first() and not current_user.is_admin:
        abort(403)
    _audit("view_chat", "game", game.id)
    db.session.commit()
    messages = Message.query.filter_by(game_id=game.id).order_by(Message.id).all()
    return render_template("admin/chat.html", game=game, messages=messages)


@admin_bp.route("/games")
@role_required("moderator")
def games():
    status = request.args.get("status", "")
    q = Game.query
    if status in ("active", "finished", "aborted"):
        q = q.filter_by(status=status)
    pagination = q.order_by(Game.created_at.desc()).paginate(page=_page(), per_page=25, error_out=False)
    return render_template("admin/games.html", pagination=pagination, status=status)


@admin_bp.route("/achievements", methods=["GET", "POST"])
@role_required("admin")
def achievements():
    if request.method == "POST":
        f = request.form
        try:
            threshold = max(1, int(f.get("threshold", 1)))
        except ValueError:
            abort(400)
        if f.get("condition_type") not in ("games_played", "wins", "rating", "ai_win", "friends"):
            abort(400)
        code = (f.get("code") or "").strip().lower()[:40]
        if not code or Achievement.query.filter_by(code=code).first():
            flash(translate("code_taken"), "error")
        else:
            db.session.add(Achievement(code=code, name_ar=f.get("name_ar", "")[:80] or code,
                                       name_en=f.get("name_en", "")[:80] or code,
                                       description_ar=f.get("description_ar", "")[:200],
                                       description_en=f.get("description_en", "")[:200],
                                       icon=f.get("icon", "trophy")[:16], condition_type=f["condition_type"],
                                       threshold=threshold))
            _audit("create_achievement", "achievement", None, code)
            db.session.commit()
            flash(translate("saved"), "success")
        return redirect(url_for("admin.achievements"))
    return render_template("admin/achievements.html", achievements=Achievement.query.order_by(Achievement.id).all())


@admin_bp.route("/achievements/<int:ach_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_achievement(ach_id):
    ach = db.session.get(Achievement, ach_id) or abort(404)
    ach.is_active = not ach.is_active
    _audit("toggle_achievement", "achievement", ach.id, str(ach.is_active))
    db.session.commit()
    return redirect(url_for("admin.achievements"))


@admin_bp.route("/audit")
@role_required("admin")
def audit_log():
    pagination = AuditLog.query.order_by(AuditLog.created_at.desc()).paginate(page=_page(), per_page=50, error_out=False)
    return render_template("admin/audit.html", pagination=pagination)
