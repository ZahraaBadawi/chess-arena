"""
Chess rules endpoints (stateless): the browser asks the Python back-end to validate moves
in Local mode, list legal moves, and import PGN.
"""
from app.api import api_bp
from app.api.helpers import error, json_body, ok
from app.chess_engine.board_manager import BoardManager, import_pgn
from app.chess_engine.game_rules import status_dict
from app.chess_engine.move_validator import InvalidMoveError, legal_targets, parse_fen
from app.extensions import limiter


@api_bp.post("/chess/move")
@limiter.limit("240 per minute")
def chess_move():
    """Validate & apply one move on a position. Body: {fen, uci, history?: [uci...] (for repetition)}."""
    data = json_body()
    try:
        history = data.get("history") or []
        if not isinstance(history, list) or len(history) > 1000:
            return error("invalid_moves", 422)
        initial = data.get("initial_fen") or "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        if history:
            manager = BoardManager(initial, history)
            if data.get("fen") and manager.board.fen() != data["fen"]:
                return error("position_mismatch", 409)
        else:
            manager = BoardManager(data.get("fen") or initial)
        result = manager.apply_uci(data.get("uci", ""))
    except InvalidMoveError as exc:
        return error(exc.code, 422)
    return ok(result.as_dict())


@api_bp.post("/chess/legal-moves")
@limiter.limit("240 per minute")
def chess_legal_moves():
    data = json_body()
    try:
        board = parse_fen(data.get("fen", ""))
        return ok({"moves": legal_targets(board, data.get("square", "")), "status": status_dict(board)})
    except InvalidMoveError as exc:
        return error(exc.code, 422)


@api_bp.post("/chess/import-pgn")
@limiter.limit("30 per minute")
def chess_import_pgn():
    try:
        return ok(import_pgn(json_body().get("pgn", "")))
    except InvalidMoveError as exc:
        return error(exc.code, 422)


@api_bp.post("/chess/status")
def chess_status():
    try:
        return ok(status_dict(parse_fen(json_body().get("fen", ""))))
    except InvalidMoveError as exc:
        return error(exc.code, 422)
