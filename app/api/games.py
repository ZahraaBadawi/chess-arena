"""Games: history, details, PGN export, saving offline games, online state."""
from flask import Response, request
from flask_login import current_user

from app.api import api_bp
from app.api.helpers import api_login_required, error, json_body, ok, pagination_args, paginated
from app.chess_engine.move_validator import InvalidMoveError
from app.extensions import limiter
from app.repositories import GameRepository
from app.services import game_service
from app.services.game_service import GameError


def _can_view(game) -> bool:
    owner = current_user.is_authenticated and (game.is_player(current_user.id) or current_user.is_moderator)
    if game.mode != "online":
        return owner
    if game.status == "active":
        return owner
    return True


@api_bp.get("/games")
@api_login_required
def my_games():
    page, per_page = pagination_args()
    pag = GameRepository.history(current_user.id, page, per_page, request.args.get("mode"))
    return paginated(pag, [g.summary() for g in pag.items])


@api_bp.get("/games/<public_id>")
def game_detail(public_id):
    game = GameRepository.by_public_id(public_id)
    if game is None:
        return error("game_not_found", 404)
    if not _can_view(game):
        return error("forbidden", 403)
    data = game.summary()
    data.update({"initial_fen": game.initial_fen, "fen": game.fen,
                 "moves": [{"ply": m.ply, "uci": m.uci, "san": m.san, "fen": m.fen_after,
                            "white_ms": m.white_time_ms, "black_ms": m.black_time_ms} for m in game.moves]})
    return ok(data)


@api_bp.get("/games/<public_id>/pgn")
def game_pgn(public_id):
    game = GameRepository.by_public_id(public_id)
    if game is None:
        return error("game_not_found", 404)
    if not _can_view(game):
        return error("forbidden", 403)
    pgn = game.pgn or game_service.pgn_for(game)
    return Response(pgn, mimetype="application/x-chess-pgn",
                    headers={"Content-Disposition": f'attachment; filename="chess-arena-{game.public_id}.pgn"'})


@api_bp.get("/games/<public_id>/state")
@api_login_required
def online_state(public_id):
    game = GameRepository.by_public_id(public_id)
    if game is None or game.mode != "online":
        return error("game_not_found", 404)
    if not game.is_player(current_user.id) and not current_user.is_moderator:
        return error("forbidden", 403)
    return ok(game_service.game_state(game, current_user.id))


@api_bp.post("/games/offline")
@api_login_required
@limiter.limit("30 per hour")
def save_offline():
    """Save a computer/local game to the history. Never affects ratings."""
    data = json_body()
    try:
        game = game_service.save_offline_game(
            current_user.id, data.get("mode", ""), data.get("moves") or [], data.get("initial_fen") or "",
            data.get("player_color", "white"), data.get("claimed"), data.get("ai_level"), data.get("ai_engine"))
    except (GameError, InvalidMoveError) as exc:
        return error(exc.code, 422)
    return ok(game.summary(), 201)
