"""
Stockfish integration through the UCI protocol.
================================================
UCI (Universal Chess Interface) بروتوكول نصي: نرسل للمحرك أوامر مثل
    position fen <FEN>
    go movetime 500
فيرد:  bestmove e2e4
مكتبة python-chess تدير هذا الحوار عبر chess.engine.SimpleEngine.

إذا لم يكن Stockfish مثبتاً، تعيد is_available() القيمة False ويستخدم التطبيق المحرك التعليمي.
"""
from __future__ import annotations

import os
import shutil
import sys
import threading
from pathlib import Path

import chess
import chess.engine

from app.chess_engine.evaluation import MATE_SCORE

LEVELS = {
    # level: (Skill Level 0-20, think seconds, depth limit)
    "beginner": (0, 0.05, 3),
    "easy": (4, 0.1, 6),
    "intermediate": (9, 0.3, 10),
    "advanced": (15, 0.7, 16),
    "expert": (20, 1.5, None),
}

_ROOT = Path(__file__).resolve().parents[2]


def find_stockfish(configured: str | None = None) -> str | None:
    """Search: configured path → STOCKFISH_PATH env → ./engines folder → system PATH."""
    candidates = [configured, os.environ.get("STOCKFISH_PATH")]
    exe = "stockfish.exe" if sys.platform.startswith("win") else "stockfish"
    bundle_root = Path(getattr(sys, "_MEIPASS", _ROOT))  # PyInstaller support
    for base in (bundle_root / "engines", _ROOT / "engines"):
        if base.is_dir():
            candidates.append(str(base / exe))
            candidates.extend(str(p) for p in sorted(base.glob("stockfish*")) if p.is_file())
    candidates.append(shutil.which("stockfish"))
    for path in candidates:
        if path and Path(path).is_file() and os.access(path, os.X_OK):
            return path
    return None


class StockfishEngine:
    """One engine process shared by the app, protected by a lock (UCI engines are single-threaded I/O)."""

    def __init__(self, path: str | None = None, threads: int = 1, hash_mb: int = 32):
        self.path = find_stockfish(path)
        self.threads = threads
        self.hash_mb = hash_mb
        self._engine: chess.engine.SimpleEngine | None = None
        self._lock = threading.Lock()

    def is_available(self) -> bool:
        return self.path is not None

    def _ensure(self) -> chess.engine.SimpleEngine:
        if self._engine is None:
            if not self.path:
                raise RuntimeError("Stockfish is not installed")
            self._engine = chess.engine.SimpleEngine.popen_uci(self.path)
            self._engine.configure({"Threads": self.threads, "Hash": self.hash_mb})
        return self._engine

    def close(self) -> None:
        with self._lock:
            if self._engine is not None:
                try:
                    self._engine.quit()
                except chess.engine.EngineError:
                    pass
                self._engine = None

    def _restart_on_failure(self) -> None:
        try:
            if self._engine:
                self._engine.close()
        except Exception:  # noqa: BLE001 - engine already dead
            pass
        self._engine = None

    def best_move(self, board: chess.Board, level: str = "intermediate", max_seconds: float = 2.0) -> dict:
        skill, seconds, depth = LEVELS.get(level, LEVELS["intermediate"])
        limit = chess.engine.Limit(time=min(seconds, max_seconds), depth=depth)
        with self._lock:
            try:
                engine = self._ensure()
                engine.configure({"Skill Level": skill})
                result = engine.play(board, limit, info=chess.engine.INFO_SCORE)
            except (chess.engine.EngineError, chess.engine.EngineTerminatedError, OSError):
                self._restart_on_failure()
                raise
        score = result.info.get("score")
        return {"move": result.move.uci() if result.move else None,
                "score": score_to_cp(score) if score else None, "engine": "stockfish"}

    def analyse(self, board: chess.Board, seconds: float = 0.2, depth: int | None = None) -> dict:
        """Evaluation of a position (White's perspective) + best line."""
        with self._lock:
            try:
                engine = self._ensure()
                engine.configure({"Skill Level": 20})
                info = engine.analyse(board, chess.engine.Limit(time=seconds, depth=depth))
            except (chess.engine.EngineError, chess.engine.EngineTerminatedError, OSError):
                self._restart_on_failure()
                raise
        pv = [m.uci() for m in info.get("pv", [])][:8]
        return {"score": score_to_cp(info["score"]), "best": pv[0] if pv else None, "pv": pv,
                "depth": info.get("depth"), "engine": "stockfish"}


def score_to_cp(score: chess.engine.PovScore) -> int:
    return score.white().score(mate_score=MATE_SCORE)
