"""Authentication pages: register, login, logout, change password."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db, limiter
from app.routes.forms import ChangePasswordForm, LoginForm, RegisterForm
from app.services.notification_service import audit
from app.services.user_service import AccountError, authenticate, change_password, register
from app.utils.helpers import is_safe_redirect
from app.utils.i18n import get_locale, translate

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = LoginForm()
    if form.validate_on_submit():
        try:
            user = authenticate(form.login.data, form.password.data)
        except AccountError as exc:
            flash(translate(exc.code), "error")
        else:
            login_user(user, remember=form.remember.data)
            audit(user.id, "login", "user", user.id, ip=request.remote_addr)
            db.session.commit()
            nxt = request.args.get("next")
            return redirect(nxt if is_safe_redirect(nxt) else url_for("dashboard.index"))
    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def register_view():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = RegisterForm()
    if form.validate_on_submit():
        try:
            user = register(form.username.data, form.email.data, form.password.data, language=get_locale())
        except AccountError as exc:
            flash(translate(exc.code), "error")
        else:
            login_user(user)
            flash(translate("welcome_new_user", username=user.username), "success")
            return redirect(url_for("dashboard.index"))
    elif request.method == "POST":
        flash(translate("form_invalid"), "error")
    return render_template("auth/register.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    current_user.is_online = False
    db.session.commit()
    logout_user()
    flash(translate("logged_out"), "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
@limiter.limit("5 per minute", methods=["POST"])
def change_password_view():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        try:
            change_password(current_user, form.current_password.data, form.new_password.data)
        except AccountError as exc:
            flash(translate(exc.code), "error")
        else:
            flash(translate("password_changed"), "success")
            return redirect(url_for("dashboard.profile", username=current_user.username))
    elif request.method == "POST":
        flash(translate("form_invalid"), "error")
    return render_template("auth/change_password.html", form=form)
