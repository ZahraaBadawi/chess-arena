"""
AI service: chooses an engine, enforces time/concurrency limits, and never blocks the UI.

- المتصفح يرسل طلب fetch غير متزامن، لذلك لا تتجمد الواجهة أثناء تفكير المحرك.
- في الخادم: Semaphore يحدد عدد عمليات البحث المتزامنة (حماية الموارد).
- إذا لم يتوفر Stockfish نستخدم المحرك التعليمي تلقائياً.
"""
from __future__ import annotations

import threading

import chess
from flask import current_app

from app.chess_engine.evaluation import explain
from app.chess_engine.minimax_engine import LEVELS as MINIMAX_LEVELS
from app.chess_engine.minimax_engine import MinimaxEngine
from app.chess_engine.stockfish_engine import StockfishEngine

LEVEL_NAMES = list(MINIMAX_LEVELS.keys())  # beginner, easy, intermediate, advanced, expert

_stockfish: StockfishEngine | None = None
_stockfish_lock = threading.Lock()
_semaphore: threading.BoundedSemaphore | None = None


class EngineBusy(RuntimeError):
    pass


def _get_semaphore() -> threading.BoundedSemaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = threading.BoundedSemaphore(current_app.config.get("AI_MAX_CONCURRENT", 2))
    return _semaphore


def stockfish() -> StockfishEngine:
    global _stockfish
    with _stockfish_lock:
        if _stockfish is None:
            _stockfish = StockfishEngine(current_app.config.get("STOCKFISH_PATH") or None)
        return _stockfish


def engines_info() -> dict:
    return {"minimax": True, "stockfish": stockfish().is_available(), "levels": LEVEL_NAMES}


def _resolve_engine(name: str) -> str:
    if name == "stockfish" and stockfish().is_available():
        return "stockfish"
    return "minimax"


def best_move(board: chess.Board, level: str = "intermediate", engine: str = "minimax") -> dict:
    if level not in LEVEL_NAMES:
        level = "intermediate"
    max_seconds = current_app.config.get("AI_MAX_THINK_SECONDS", 5.0)
    sem = _get_semaphore()
    if not sem.acquire(timeout=max_seconds):
        raise EngineBusy()
    try:
        used = _resolve_engine(engine)
        if used == "stockfish":
            try:
                result = stockfish().best_move(board, level, max_seconds)
                result["requested"] = engine
                return result
            except Exception:  # noqa: BLE001 — engine crashed: fall back gracefully
                current_app.logger.exception("Stockfish failed, falling back to minimax")
        result = MinimaxEngine.for_level(level, max_seconds).search(board).as_dict()
        result["requested"] = engine
        return result
    finally:
        sem.release()


def evaluate_position(board: chess.Board, engine: str = "minimax", seconds: float = 0.2) -> dict:
    """Evaluation for hints/analysis (always strong, independent of difficulty)."""
    used = _resolve_engine(engine)
    if used == "stockfish":
        try:
            return stockfish().analyse(board, seconds=seconds)
        except Exception:  # noqa: BLE001
            current_app.logger.exception("Stockfish analyse failed")
    eng = MinimaxEngine(max_depth=3, time_limit=max(seconds, 0.1), node_limit=60_000)
    res = eng.search(board)
    return {"score": res.score, "best": res.move.uci() if res.move else None, "pv": res.pv,
            "depth": res.depth, "engine": "minimax"}


def analyse_game(initial_fen: str, moves: list[str], engine: str = "minimax", max_plies: int = 160) -> dict:
    """
    Post-game analysis: evaluates every position and classifies each move by how much
    evaluation it lost (من منظور اللاعب الذي حرّك):
      ≥ 300 cp → blunder (خطأ فادح) | ≥ 120 → mistake (خطأ) | ≥ 50 → inaccuracy (عدم دقة)
    """
    board = chess.Board(initial_fen)
    seconds = 0.08 if _resolve_engine(engine) == "stockfish" else 0.12
    sem = _get_semaphore()
    if not sem.acquire(timeout=5):
        raise EngineBusy()
    try:
        before = evaluate_position(board, engine, seconds)
        results = []
        summary = {"white": {"inaccuracy": 0, "mistake": 0, "blunder": 0, "loss": 0},
                   "black": {"inaccuracy": 0, "mistake": 0, "blunder": 0, "loss": 0}}
        for ply, uci in enumerate(moves[:max_plies], start=1):
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves:
                break
            mover_white = board.turn == chess.WHITE
            san = board.san(move)
            best = before.get("best")
            board.push(move)
            if board.is_game_over():
                outcome = board.outcome()
                score_after = 0 if outcome.winner is None else (100_000 if outcome.winner else -100_000)
                after = {"score": score_after, "best": None}
            else:
                after = evaluate_position(board, engine, seconds)
            sign = 1 if mover_white else -1
            loss = max(0, sign * (before["score"] - after["score"]))
            loss = min(loss, 1500)
            label = "best" if uci == best else ("blunder" if loss >= 300 else "mistake" if loss >= 120
                                               else "inaccuracy" if loss >= 50 else "good")
            side = "white" if mover_white else "black"
            if label in ("inaccuracy", "mistake", "blunder"):
                summary[side][label] += 1
            summary[side]["loss"] += loss
            results.append({"ply": ply, "uci": uci, "san": san, "eval": max(-2000, min(2000, after["score"])),
                            "best": best, "loss": loss, "label": label})
            before = after
        for side in ("white", "black"):
            count = max(1, sum(1 for r in results if (r["ply"] % 2 == 1) == (side == "white")))
            avg = summary[side]["loss"] / count
            summary[side]["avg_loss"] = round(avg, 1)
            summary[side]["accuracy"] = round(max(0.0, min(100.0, 103 - 0.6 * avg)), 1)
        return {"moves": results, "summary": summary, "engine": _resolve_engine(engine)}
    finally:
        sem.release()


def explain_position(board: chess.Board) -> dict:
    return explain(board)
