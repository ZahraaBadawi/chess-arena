"""
Game service — the single source of truth for online games.
==============================================================
كل ما يغيّر حالة مباراة أونلاين يمر من هنا:
  * التحقق من الهوية ودور اللاعب وقانونية الحركة (python-chess)
  * الوقت يُحسب بتوقيت الخادم (ليس المتصفح)
  * منع التكرار: يرسل العميل رقم الحركة المتوقع (ply)؛ إن لم يطابق تُرفض الحركة
  * منع السباق: قفل لكل مباراة + Optimistic Locking في قاعدة البيانات
  * إنهاء المباراة واحتساب التصنيف مرة واحدة فقط (finish_game)

The full state is stored in the database, so a server restart or a reconnect can restore it.
"""
from __future__ import annotations

import random
import threading
from collections import defaultdict

import chess
from sqlalchemy import or_
from sqlalchemy.orm.exc import StaleDataError

from app.chess_engine.board_manager import BoardManager
from app.chess_engine.game_rules import (
    ABANDONED, AGREEMENT, GameOutcome, automatic_outcome, claimable_draw, resignation_outcome, timeout_outcome,
)
from app.chess_engine.move_validator import InvalidMoveError, validate_uci
from app.extensions import db
from app.models import Game, GameMove, Message, User
from app.models.game import MODE_ONLINE, STATUS_ABORTED, STATUS_ACTIVE, STATUS_FINISHED
from app.services import achievement_service, rating_service
from app.services.clock import ChessClock, Flagged, parse_time_control
from app.utils.helpers import utcnow

_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
_locks_guard = threading.Lock()


class GameError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def game_lock(public_id: str) -> threading.Lock:
    with _locks_guard:
        return _locks[public_id]


# ----------------------------------------------------------------------------- creation
def create_online_game(player_a: int, player_b: int, time_control: str, rated: bool,
                       a_color: str = "random", room_id: int | None = None) -> Game:
    initial, inc = parse_time_control(time_control)
    if a_color not in ("white", "black"):
        a_color = random.choice(("white", "black"))
    white_id, black_id = (player_a, player_b) if a_color == "white" else (player_b, player_a)
    now = utcnow()
    game = Game(mode=MODE_ONLINE, white_id=white_id, black_id=black_id, time_control=time_control,
                initial_seconds=initial, increment_seconds=inc, rated=bool(rated and initial is not None),
                white_time_ms=initial * 1000 if initial else None, black_time_ms=initial * 1000 if initial else None,
                status=STATUS_ACTIVE, started_at=now, last_move_at=now, room_id=room_id)
    db.session.add(game)
    db.session.commit()
    return game


def get_game(public_id: str, fresh: bool = True) -> Game:
    query = Game.query.filter_by(public_id=public_id)
    if fresh:
        query = query.populate_existing()
    game = query.first()
    if game is None:
        raise GameError("game_not_found")
    return game


def board_for(game: Game) -> chess.Board:
    """Replay all moves (not just the FEN) so repetition rules have the full history."""
    board = chess.Board(game.initial_fen)
    for mv in game.moves:
        board.push(chess.Move.from_uci(mv.uci))
    return board


def _elapsed_ms(game: Game, now) -> int:
    if not game.last_move_at:
        return 0
    return max(0, int((now - game.last_move_at).total_seconds() * 1000))


def _clock(game: Game) -> ChessClock:
    return ChessClock(game.white_time_ms, game.black_time_ms, (game.increment_seconds or 0) * 1000)


def clocks(game: Game, board: chess.Board | None = None, now=None) -> dict:
    board = board or board_for(game)
    now = now or utcnow()
    running = game.status == STATUS_ACTIVE and game.white_time_ms is not None and game.move_count >= 2
    if game.status == STATUS_ACTIVE:
        w, b = _clock(game).remaining(board.turn == chess.WHITE, _elapsed_ms(game, now), game.move_count)
    else:
        w, b = game.white_time_ms, game.black_time_ms
    return {"white_ms": w, "black_ms": b, "turn": "white" if board.turn else "black", "running": running,
            "unlimited": game.white_time_ms is None, "server_time": now.isoformat() + "Z"}


def _player_info(user: User | None, category_rating: int | None) -> dict | None:
    if user is None:
        return None
    return {"id": user.id, "username": user.username, "display_name": user.display_name,
            "avatar_url": user.avatar_url, "rating": category_rating, "online": user.is_online}


def game_state(game: Game, viewer_id: int | None = None) -> dict:
    from app.services.clock import rating_category
    board = board_for(game)
    category = rating_category(game.initial_seconds, game.increment_seconds) or "classical"
    last = game.moves[-1] if game.moves else None
    status_outcome = None
    if game.status in (STATUS_FINISHED, STATUS_ABORTED):
        status_outcome = {"result": game.result, "termination": game.termination,
                          "white_change": game.white_rating_change, "black_change": game.black_rating_change}
    king = board.king(board.turn)
    return {
        "id": game.public_id,
        "status": game.status,
        "rated": game.rated,
        "time_control": game.time_control,
        "initial_fen": game.initial_fen,
        "fen": board.fen(),
        "ply": game.move_count,
        "moves": [{"uci": m.uci, "san": m.san} for m in game.moves],
        "last_move": last.uci if last else None,
        "check_square": chess.square_name(king) if board.is_check() and king is not None else None,
        "white": _player_info(game.white, game.white.rating_for(category) if game.white else None),
        "black": _player_info(game.black, game.black.rating_for(category) if game.black else None),
        "your_color": game.color_of(viewer_id),
        "clocks": clocks(game, board),
        "draw_offer_by": game.color_of(game.draw_offer_by_id),
        "rematch_offer_by": game.color_of(game.rematch_offer_by_id),
        "rematch_game_id": _public_id(game.rematch_game_id),
        "claimable_draw": claimable_draw(board) if game.status == STATUS_ACTIVE else None,
        "outcome": status_outcome,
    }


def _public_id(game_db_id: int | None) -> str | None:
    if not game_db_id:
        return None
    g = db.session.get(Game, game_db_id)
    return g.public_id if g else None


# ----------------------------------------------------------------------------- finishing
def finish_game(game: Game, outcome: GameOutcome, board: chess.Board | None = None,
                status: str = STATUS_FINISHED) -> dict | None:
    """
    End the game exactly once. Returns rating changes (or None).
    إذا كانت المباراة منتهية مسبقاً لا نفعل شيئاً → لا احتساب مزدوج للنتيجة.
    """
    if game.status in (STATUS_FINISHED, STATUS_ABORTED):
        return None
    board = board or board_for(game)
    now = utcnow()
    if game.status == STATUS_ACTIVE and game.white_time_ms is not None and outcome.termination != "timeout":
        w, b = _clock(game).remaining(board.turn == chess.WHITE, _elapsed_ms(game, now), game.move_count)
        game.white_time_ms, game.black_time_ms = w, b
    game.status = status
    game.result = outcome.result if status == STATUS_FINISHED else "*"
    game.termination = outcome.termination
    game.ended_at = now
    game.draw_offer_by_id = None
    game.fen = board.fen()
    game.pgn = pgn_for(game, board)
    changes = None
    if status == STATUS_FINISHED:
        changes = rating_service.apply_game_result(game)
        for uid in (game.white_id, game.black_id):
            if uid:
                achievement_service.check_achievements(uid)
    return changes


def pgn_for(game: Game, board: chess.Board | None = None) -> str:
    manager = BoardManager(game.initial_fen)
    manager.board = board.copy() if board is not None else board_for(game)
    headers = {
        "Event": "Chess Arena " + ("Rated" if game.rated else "Casual") + " game",
        "Site": "Chess Arena",
        "Date": (game.started_at or game.created_at or utcnow()).strftime("%Y.%m.%d"),
        "White": game.white.username if game.white else ("Computer" if game.mode == "computer" else "White"),
        "Black": game.black.username if game.black else ("Computer" if game.mode == "computer" else "Black"),
        "Result": game.result,
        "TimeControl": "-" if game.initial_seconds is None else f"{game.initial_seconds}+{game.increment_seconds}",
        "Termination": game.termination or "unterminated",
    }
    return manager.to_pgn(headers)


def _commit() -> None:
    try:
        db.session.commit()
    except StaleDataError as exc:  # another request changed the game at the same time
        db.session.rollback()
        raise GameError("conflict") from exc


# ----------------------------------------------------------------------------- actions
def make_move(public_id: str, user_id: int, uci: str, expected_ply: int | None) -> dict:
    """
    Returns {"game": Game, "move": {...} | None, "outcome": {...} | None, "rating": {...} | None}.
    Raises GameError / InvalidMoveError.
    """
    with game_lock(public_id):
        game = get_game(public_id)
        if game.status != STATUS_ACTIVE:
            raise GameError("game_not_active")
        color = game.color_of(user_id)
        if color is None:
            raise GameError("not_a_player")
        board = board_for(game)
        if (board.turn == chess.WHITE) != (color == "white"):
            raise GameError("not_your_turn")
        try:
            ply_ok = expected_ply is not None and int(expected_ply) == game.move_count
        except (TypeError, ValueError):
            ply_ok = False
        if not ply_ok:
            raise GameError("stale_move")  # duplicate or out-of-date request

        now = utcnow()
        elapsed = _elapsed_ms(game, now)
        clock = _clock(game)
        try:
            clock.press(board.turn == chess.WHITE, elapsed, game.move_count)
        except Flagged as flag:
            outcome = timeout_outcome(board, chess.WHITE if flag.white else chess.BLACK)
            if flag.white:
                game.white_time_ms = 0
            else:
                game.black_time_ms = 0
            rating = finish_game(game, outcome, board)
            _commit()
            return {"game": game, "move": None, "outcome": outcome.as_dict(), "rating": rating}

        move = validate_uci(board, uci)  # raises InvalidMoveError
        san = board.san(move)
        captured = board.is_capture(move)
        board.push(move)
        game.white_time_ms, game.black_time_ms = clock.white_ms, clock.black_ms
        game.move_count += 1
        game.moves.append(GameMove(ply=game.move_count, uci=move.uci(), san=san, fen_after=board.fen(),
                                   white_time_ms=clock.white_ms, black_time_ms=clock.black_ms))
        game.fen = board.fen()
        game.last_move_at = now
        if game.draw_offer_by_id and game.draw_offer_by_id != user_id:
            game.draw_offer_by_id = None  # moving implicitly declines the opponent's draw offer

        outcome = automatic_outcome(board)
        rating = finish_game(game, outcome, board) if outcome else None
        _commit()
        return {"game": game,
                "move": {"uci": move.uci(), "san": san, "ply": game.move_count, "captured": captured,
                         "check": board.is_check(), "fen": board.fen()},
                "outcome": outcome.as_dict() if outcome else None, "rating": rating}


def check_timeout(public_id: str) -> dict | None:
    """Called periodically and on demand: ends the game if the side to move has flagged."""
    with game_lock(public_id):
        game = get_game(public_id)
        if game.status != STATUS_ACTIVE or game.white_time_ms is None:
            return None
        board = board_for(game)
        white_to_move = board.turn == chess.WHITE
        if not _clock(game).flagged(white_to_move, _elapsed_ms(game, utcnow()), game.move_count):
            return None
        if white_to_move:
            game.white_time_ms = 0
        else:
            game.black_time_ms = 0
        outcome = timeout_outcome(board, chess.WHITE if white_to_move else chess.BLACK)
        rating = finish_game(game, outcome, board)
        _commit()
        return {"game": game, "outcome": outcome.as_dict(), "rating": rating}


def _require_player(game: Game, user_id: int) -> str:
    color = game.color_of(user_id)
    if color is None:
        raise GameError("not_a_player")
    return color


def resign(public_id: str, user_id: int) -> dict:
    with game_lock(public_id):
        game = get_game(public_id)
        color = _require_player(game, user_id)
        if game.status != STATUS_ACTIVE:
            raise GameError("game_not_active")
        board = board_for(game)
        if game.move_count < 2:
            outcome = GameOutcome("*", "aborted")
            finish_game(game, outcome, board, status=STATUS_ABORTED)
            _commit()
            return {"game": game, "outcome": outcome.as_dict(), "rating": None}
        outcome = resignation_outcome(chess.WHITE if color == "white" else chess.BLACK)
        rating = finish_game(game, outcome, board)
        _commit()
        return {"game": game, "outcome": outcome.as_dict(), "rating": rating}


def offer_draw(public_id: str, user_id: int) -> dict:
    """Offer a draw. If the opponent already offered one, this accepts it."""
    with game_lock(public_id):
        game = get_game(public_id)
        _require_player(game, user_id)
        if game.status != STATUS_ACTIVE:
            raise GameError("game_not_active")
        opponent = game.opponent_id(user_id)
        if game.draw_offer_by_id == opponent:
            return _agree_draw(game)
        if game.draw_offer_by_id == user_id:
            raise GameError("draw_already_offered")
        game.draw_offer_by_id = user_id
        _commit()
        return {"game": game, "outcome": None, "rating": None}


def _agree_draw(game: Game) -> dict:
    outcome = GameOutcome("1/2-1/2", AGREEMENT)
    rating = finish_game(game, outcome)
    _commit()
    return {"game": game, "outcome": outcome.as_dict(), "rating": rating}


def accept_draw(public_id: str, user_id: int) -> dict:
    with game_lock(public_id):
        game = get_game(public_id)
        _require_player(game, user_id)
        if game.status != STATUS_ACTIVE:
            raise GameError("game_not_active")
        if game.draw_offer_by_id != game.opponent_id(user_id):
            raise GameError("no_draw_offer")
        return _agree_draw(game)


def decline_draw(public_id: str, user_id: int) -> dict:
    with game_lock(public_id):
        game = get_game(public_id)
        _require_player(game, user_id)
        if game.draw_offer_by_id != game.opponent_id(user_id):
            raise GameError("no_draw_offer")
        game.draw_offer_by_id = None
        _commit()
        return {"game": game, "outcome": None, "rating": None}


def claim_draw(public_id: str, user_id: int) -> dict:
    """Threefold repetition / fifty-move rule are claimed by the player to move."""
    with game_lock(public_id):
        game = get_game(public_id)
        color = _require_player(game, user_id)
        if game.status != STATUS_ACTIVE:
            raise GameError("game_not_active")
        board = board_for(game)
        if (board.turn == chess.WHITE) != (color == "white"):
            raise GameError("not_your_turn")
        reason = claimable_draw(board)
        if reason is None:
            raise GameError("no_claimable_draw")
        outcome = GameOutcome("1/2-1/2", reason)
        rating = finish_game(game, outcome, board)
        _commit()
        return {"game": game, "outcome": outcome.as_dict(), "rating": rating}


def abandon(public_id: str, leaver_id: int) -> dict | None:
    """Player did not reconnect within the grace period."""
    with game_lock(public_id):
        game = get_game(public_id)
        if game.status != STATUS_ACTIVE or not game.is_player(leaver_id):
            return None
        board = board_for(game)
        if game.move_count < 2:
            outcome = GameOutcome("*", "aborted")
            finish_game(game, outcome, board, status=STATUS_ABORTED)
            _commit()
            return {"game": game, "outcome": outcome.as_dict(), "rating": None}
        result = "0-1" if game.white_id == leaver_id else "1-0"
        outcome = GameOutcome(result, ABANDONED)
        rating = finish_game(game, outcome, board)
        _commit()
        return {"game": game, "outcome": outcome.as_dict(), "rating": rating}


def request_rematch(public_id: str, user_id: int) -> dict:
    """First request = offer. Request from the other player = accept → new game with colours swapped."""
    with game_lock(public_id):
        game = get_game(public_id)
        _require_player(game, user_id)
        if game.status not in (STATUS_FINISHED, STATUS_ABORTED):
            raise GameError("game_not_finished")
        if game.rematch_game_id:
            return {"game": game, "new_game": db.session.get(Game, game.rematch_game_id)}
        opponent = game.opponent_id(user_id)
        if game.rematch_offer_by_id == opponent:
            new_game = create_online_game(game.black_id, game.white_id, game.time_control, game.rated,
                                          a_color="white", room_id=game.room_id)
            game.rematch_game_id = new_game.id
            game.rematch_offer_by_id = None
            _commit()
            return {"game": game, "new_game": new_game}
        game.rematch_offer_by_id = user_id
        _commit()
        return {"game": game, "new_game": None}


def active_games_for(user_id: int) -> list[Game]:
    return Game.query.filter(Game.status == STATUS_ACTIVE, Game.mode == MODE_ONLINE,
                             or_(Game.white_id == user_id, Game.black_id == user_id)).all()


def has_active_online_game(user_id: int) -> bool:
    return Game.query.filter(Game.status == STATUS_ACTIVE, Game.mode == MODE_ONLINE,
                             or_(Game.white_id == user_id, Game.black_id == user_id)).first() is not None


def chat_history(game: Game, limit: int = 50) -> list[dict]:
    msgs = Message.query.filter_by(game_id=game.id).order_by(Message.id.desc()).limit(limit).all()
    return [m.to_dict() for m in reversed(msgs)]


# ----------------------------------------------------------------------------- offline games (computer/local)
def save_offline_game(user_id: int, mode: str, moves: list[str], initial_fen: str, player_color: str,
                      claimed: str | None, ai_level: str | None = None, ai_engine: str | None = None) -> Game:
    """
    Store a finished computer/local game in the user's history. The server REPLAYS every move,
    so the stored result cannot be faked: a win is only recorded if the final position proves it.
    claimed: "resign" | "timeout" | None  (only allowed to record a LOSS for the player).
    """
    if mode not in ("computer", "local"):
        raise GameError("invalid_mode")
    if not isinstance(moves, list) or len(moves) > 1000:
        raise GameError("invalid_moves")
    manager = BoardManager(initial_fen or chess.STARTING_FEN)
    for uci in moves:
        manager.apply_uci(uci)  # raises InvalidMoveError
    board = manager.board
    outcome = automatic_outcome(board)
    if outcome is None and claimable_draw(board) and claimed == "draw":
        outcome = GameOutcome("1/2-1/2", claimable_draw(board))
    if outcome is None and claimed in ("resign", "timeout") and mode == "computer":
        player_white = player_color == "white"
        outcome = GameOutcome("0-1" if player_white else "1-0", "resignation" if claimed == "resign" else "timeout")
    if outcome is None and claimed in ("resign_white", "resign_black") and mode == "local":
        outcome = GameOutcome("0-1" if claimed == "resign_white" else "1-0", "resignation")
    if outcome is None and claimed == "draw_agreed" and mode == "local":
        outcome = GameOutcome("1/2-1/2", AGREEMENT)

    white_id = user_id if (mode == "local" or player_color == "white") else None
    black_id = user_id if (mode == "computer" and player_color == "black") else None
    now = utcnow()
    game = Game(mode=mode, white_id=white_id, black_id=black_id, rated=False, time_control="unlimited",
                initial_fen=manager.initial_fen, fen=board.fen(), move_count=len(moves),
                status=STATUS_FINISHED if outcome else STATUS_ABORTED,
                result=outcome.result if outcome else "*", termination=outcome.termination if outcome else "unfinished",
                ai_level=ai_level, ai_engine=ai_engine, started_at=now, ended_at=now, rating_applied=True)
    replay = chess.Board(manager.initial_fen)
    for ply, mv in enumerate(board.move_stack, start=1):
        san = replay.san(mv)
        replay.push(mv)
        game.moves.append(GameMove(ply=ply, uci=mv.uci(), san=san, fen_after=replay.fen()))
    db.session.add(game)
    db.session.flush()
    game.pgn = pgn_for(game, board)
    achievement_service.check_achievements(user_id)
    db.session.commit()
    return game


__all__ = ["GameError", "InvalidMoveError", "make_move", "create_online_game", "game_state"]
