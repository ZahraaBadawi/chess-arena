"""
AI endpoints (play vs computer, hints, evaluation, post-game analysis).

Fair-play rule: while the signed-in user has an ACTIVE online game, hints/analysis/engine
moves are refused inside the app. (This cannot stop every external form of cheating.)
"""
import chess
from flask_login import current_user

from app.api import api_bp
from app.api.helpers import error, json_body, ok
from app.chess_engine.board_manager import BoardManager
from app.chess_engine.game_rules import status_dict
from app.chess_engine.move_validator import InvalidMoveError
from app.extensions import limiter
from app.services import ai_service
from app.services.ai_service import EngineBusy
from app.services.game_service import has_active_online_game

START = chess.STARTING_FEN


def _fair_play_block():
    if current_user.is_authenticated and has_active_online_game(current_user.id):
        return error("ai_disabled_during_online", 403)
    return None


def _manager(data: dict) -> BoardManager:
    history = data.get("history") or []
    if not isinstance(history, list) or len(history) > 1000:
        raise InvalidMoveError("invalid_moves")
    return BoardManager(data.get("initial_fen") or START, history)


@api_bp.get("/ai/engines")
def ai_engines():
    return ok(ai_service.engines_info())


@api_bp.post("/ai/play")
@limiter.limit("120 per minute")
def ai_play():
    """
    Body: {initial_fen?, history: [uci...], uci?: player's move, level, engine}
    The server validates the player's move, then lets the AI answer — all in Python.
    """
    blocked = _fair_play_block()
    if blocked:
        return blocked
    data = json_body()
    try:
        manager = _manager(data)
        player = manager.apply_uci(data["uci"]).as_dict() if data.get("uci") else None
    except InvalidMoveError as exc:
        return error(exc.code, 422)
    response = {"player_move": player, "ai_move": None, "status": manager.status()}
    if manager.board.is_game_over():
        return ok(response)
    try:
        ai = ai_service.best_move(manager.board, data.get("level", "intermediate"), data.get("engine", "minimax"))
    except EngineBusy:
        return error("engine_busy", 503)
    if ai.get("move"):
        result = manager.apply_uci(ai["move"]).as_dict()
        result.update({"engine": ai.get("engine"), "score": ai.get("score"), "depth": ai.get("depth"),
                       "nodes": ai.get("nodes")})
        response["ai_move"] = result
    response["status"] = manager.status()
    return ok(response)


@api_bp.post("/ai/hint")
@limiter.limit("30 per minute")
def ai_hint():
    blocked = _fair_play_block()
    if blocked:
        return blocked
    data = json_body()
    try:
        manager = _manager(data)
    except InvalidMoveError as exc:
        return error(exc.code, 422)
    if manager.board.is_game_over():
        return error("game_over", 422)
    try:
        ev = ai_service.evaluate_position(manager.board, data.get("engine", "minimax"), 0.4)
    except EngineBusy:
        return error("engine_busy", 503)
    best = ev.get("best")
    san = manager.board.san(chess.Move.from_uci(best)) if best else None
    return ok({"uci": best, "san": san, "score": ev.get("score"), "engine": ev.get("engine")})


@api_bp.post("/ai/evaluate")
@limiter.limit("30 per minute")
def ai_evaluate():
    blocked = _fair_play_block()
    if blocked:
        return blocked
    try:
        manager = _manager(json_body())
    except InvalidMoveError as exc:
        return error(exc.code, 422)
    return ok({"explain": ai_service.explain_position(manager.board), "status": status_dict(manager.board)})


@api_bp.post("/ai/analyse")
@limiter.limit("6 per minute")
def ai_analyse():
    """Post-game analysis. Body: {initial_fen?, moves: [uci...], engine?} or {game_id}."""
    blocked = _fair_play_block()
    if blocked:
        return blocked
    data = json_body()
    initial = data.get("initial_fen") or START
    moves = data.get("moves") or []
    if data.get("game_id"):
        from app.repositories import GameRepository
        game = GameRepository.by_public_id(str(data["game_id"]))
        if game is None:
            return error("game_not_found", 404)
        if game.status == "active":
            return error("game_still_active", 403)
        owner = current_user.is_authenticated and (game.is_player(current_user.id) or current_user.is_moderator)
        if game.mode != "online" and not owner:
            return error("forbidden", 403)
        initial, moves = game.initial_fen, [m.uci for m in game.moves]
    if not isinstance(moves, list) or len(moves) > 600:
        return error("invalid_moves", 422)
    try:
        BoardManager(initial, moves)  # validate the whole game first
        return ok(ai_service.analyse_game(initial, moves, data.get("engine", "minimax")))
    except InvalidMoveError as exc:
        return error(exc.code, 422)
    except EngineBusy:
        return error("engine_busy", 503)
