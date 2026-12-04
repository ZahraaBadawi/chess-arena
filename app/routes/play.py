"""Game pages: mode selection, computer, local, online lobby, matchmaking, rooms, live game."""
from flask import Blueprint, abort, render_template
from flask_login import current_user, login_required

from app.repositories import GameRepository, UserRepository
from app.services.ai_service import LEVEL_NAMES, engines_info
from app.services.clock import TIME_CONTROLS

play_bp = Blueprint("play", __name__)


@play_bp.route("/")
def modes():
    return render_template("games/modes.html")


@play_bp.route("/computer")
def computer():
    return render_template("games/computer.html", levels=LEVEL_NAMES, engines=engines_info(),
                           time_controls=TIME_CONTROLS)


@play_bp.route("/local")
def local():
    return render_template("games/local.html", time_controls=TIME_CONTROLS)


@play_bp.route("/online")
@login_required
def online():
    from app.services import social_service
    from app.models import GameInvite
    invites = GameInvite.query.filter_by(to_id=current_user.id, status="pending").order_by(GameInvite.id.desc()).all()
    return render_template("games/online.html", time_controls=TIME_CONTROLS,
                           friends=social_service.friends_of(current_user.id), invites=invites)


@play_bp.route("/online/find")
@login_required
def find_match():
    return render_template("games/find_match.html", time_controls=TIME_CONTROLS)


@play_bp.route("/online/create")
@login_required
def create_room():
    return render_template("games/create_room.html", time_controls=TIME_CONTROLS)


@play_bp.route("/online/join")
@play_bp.route("/online/join/<code>")
@login_required
def join_room(code=None):
    return render_template("games/join_room.html", code=(code or "").upper()[:8])


@play_bp.route("/online/players")
@login_required
def online_players():
    return render_template("games/players.html", players=UserRepository.online(exclude_id=current_user.id),
                           time_controls=TIME_CONTROLS)


@play_bp.route("/online/game/<public_id>")
@login_required
def online_game(public_id):
    game = GameRepository.by_public_id(public_id)
    if game is None or game.mode != "online":
        abort(404)
    if not game.is_player(current_user.id) and not current_user.is_moderator:
        abort(403)  # spectating is not part of V1: only players (and staff) may open a game
    return render_template("games/online_game.html", game=game)
