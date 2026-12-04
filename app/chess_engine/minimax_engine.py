"""
Educational chess engine: Minimax + Alpha-Beta Pruning.
================================================================
الفكرة (تشبيه من الحياة): تخيّل أنك تلعب وتفكّر "إذا حرّكت هذه القطعة، سيرد خصمي بأفضل رد له،
ثم أرد أنا بأفضل رد لي..." — هذا هو Minimax:
  * الأبيض (Max) يختار الحركة التي تعطي أكبر تقييم.
  * الأسود (Min) يختار الحركة التي تعطي أصغر تقييم.

Alpha-Beta: إذا اكتشفنا أن فرعاً ما أسوأ بالتأكيد من خيار وجدناه سابقاً، نتوقف عن فحصه (Pruning).
  alpha = أفضل نتيجة مضمونة للأبيض حتى الآن
  beta  = أفضل نتيجة مضمونة للأسود حتى الآن
  إذا أصبح alpha >= beta → لا داعي لإكمال هذا الفرع.

تحسينات إضافية:
  * Move Ordering   : نفحص الأسر والترقيات والكش أولاً → تقليم أكثر.
  * Quiescence      : في نهاية العمق نكمل فحص الأسر فقط لتجنّب "تأثير الأفق".
  * Iterative Deep. : نبحث بعمق 1 ثم 2 ثم 3... ونتوقف عند انتهاء الوقت.
  * Node / Time limit: حدود موارد تمنع المحرك من استهلاك الخادم.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

import chess

from app.chess_engine.evaluation import MATE_SCORE, PIECE_VALUE, evaluate

LEVELS = {
    # level: (max depth, seconds, randomness in centipawns)
    "beginner": (1, 0.3, 300),
    "easy": (2, 0.6, 120),
    "intermediate": (3, 1.5, 30),
    "advanced": (4, 3.0, 0),
    "expert": (5, 4.5, 0),
}


class SearchTimeout(Exception):
    pass


@dataclass
class SearchResult:
    move: chess.Move | None
    score: int                 # centipawns, White's perspective
    depth: int
    nodes: int
    elapsed: float
    pv: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"move": self.move.uci() if self.move else None, "score": self.score, "depth": self.depth,
                "nodes": self.nodes, "elapsed": round(self.elapsed, 3), "pv": self.pv, "engine": "minimax"}


class MinimaxEngine:
    def __init__(self, max_depth: int = 3, time_limit: float = 2.0, randomness: int = 0,
                 node_limit: int = 400_000, quiescence_depth: int = 4, rng: random.Random | None = None):
        self.max_depth = max_depth
        self.time_limit = time_limit
        self.randomness = randomness
        self.node_limit = node_limit
        self.quiescence_depth = quiescence_depth
        self.rng = rng or random.Random()
        self.nodes = 0
        self._deadline = 0.0

    @classmethod
    def for_level(cls, level: str, max_seconds: float | None = None) -> "MinimaxEngine":
        depth, seconds, randomness = LEVELS.get(level, LEVELS["intermediate"])
        if max_seconds is not None:
            seconds = min(seconds, max_seconds)
        return cls(max_depth=depth, time_limit=seconds, randomness=randomness)

    # ------------------------------------------------------------------ public API
    def search(self, board: chess.Board) -> SearchResult:
        """Iterative deepening search. Always returns a legal move if one exists."""
        start = time.monotonic()
        self._deadline = start + self.time_limit
        self.nodes = 0
        board = board.copy()  # never mutate the caller's board

        legal = list(board.legal_moves)
        if not legal:
            return SearchResult(None, evaluate(board), 0, 0, 0.0)

        best = SearchResult(legal[0], 0, 0, 0, 0.0, [legal[0].uci()])
        for depth in range(1, self.max_depth + 1):
            try:
                scored = self._root(board, depth)
            except SearchTimeout:
                break  # keep the result of the last completed depth
            move, score = self._choose(scored, board.turn)
            best = SearchResult(move, score, depth, self.nodes, time.monotonic() - start, [move.uci()])
            if abs(score) >= MATE_SCORE - 100:
                break  # found a forced mate — no need to search deeper
        best.nodes = self.nodes
        best.elapsed = time.monotonic() - start
        return best

    # ------------------------------------------------------------------ internals
    def _root(self, board: chess.Board, depth: int) -> list[tuple[chess.Move, int]]:
        maximizing = board.turn == chess.WHITE
        alpha, beta = -MATE_SCORE * 2, MATE_SCORE * 2
        scored = []
        for move in self.order_moves(board, board.legal_moves):
            board.push(move)
            score = self.minimax(board, depth - 1, alpha, beta, not maximizing, ply=1)
            board.pop()
            scored.append((move, score))
            # With randomness we need exact scores for every move, so only prune when deterministic.
            if self.randomness == 0:
                if maximizing:
                    alpha = max(alpha, score)
                else:
                    beta = min(beta, score)
        return scored

    def _choose(self, scored: list[tuple[chess.Move, int]], turn: bool) -> tuple[chess.Move, int]:
        """Pick the best move; weaker levels pick randomly among 'good enough' moves."""
        sign = 1 if turn == chess.WHITE else -1
        scored.sort(key=lambda ms: sign * ms[1], reverse=True)
        best_move, best_score = scored[0]
        if self.randomness <= 0:
            return best_move, best_score
        candidates = [ms for ms in scored if sign * (best_score - ms[1]) <= self.randomness]
        return self.rng.choice(candidates)

    def _check_limits(self) -> None:
        self.nodes += 1
        if self.nodes % 512 == 0 and (time.monotonic() > self._deadline or self.nodes > self.node_limit):
            raise SearchTimeout()

    def minimax(self, board: chess.Board, depth: int, alpha: int, beta: int, maximizing: bool, ply: int) -> int:
        """Classic minimax with alpha-beta pruning. Scores are always from White's view."""
        self._check_limits()

        if board.is_checkmate():
            # Prefer faster mates: subtract the distance (ply) from the mate score.
            return -(MATE_SCORE - ply) if board.turn == chess.WHITE else (MATE_SCORE - ply)
        if board.is_stalemate() or board.is_insufficient_material() or board.can_claim_fifty_moves() \
                or board.is_repetition(2):
            return 0
        if depth <= 0:
            return self.quiescence(board, alpha, beta, maximizing, self.quiescence_depth)

        if maximizing:
            value = -MATE_SCORE * 2
            for move in self.order_moves(board, board.legal_moves):
                board.push(move)
                value = max(value, self.minimax(board, depth - 1, alpha, beta, False, ply + 1))
                board.pop()
                alpha = max(alpha, value)
                if alpha >= beta:
                    break  # ✂ beta cut-off: Black will never allow this line
            return value

        value = MATE_SCORE * 2
        for move in self.order_moves(board, board.legal_moves):
            board.push(move)
            value = min(value, self.minimax(board, depth - 1, alpha, beta, True, ply + 1))
            board.pop()
            beta = min(beta, value)
            if alpha >= beta:
                break  # ✂ alpha cut-off: White will never allow this line
        return value

    def quiescence(self, board: chess.Board, alpha: int, beta: int, maximizing: bool, depth: int) -> int:
        """Search captures only, so we never stop evaluating in the middle of an exchange."""
        self._check_limits()
        stand_pat = evaluate(board)
        if depth == 0:
            return stand_pat
        if maximizing:
            if stand_pat >= beta:
                return stand_pat
            alpha = max(alpha, stand_pat)
            for move in self.order_moves(board, (m for m in board.legal_moves if board.is_capture(m))):
                board.push(move)
                score = self.quiescence(board, alpha, beta, False, depth - 1)
                board.pop()
                if score >= beta:
                    return score
                alpha = max(alpha, score)
            return alpha
        if stand_pat <= alpha:
            return stand_pat
        beta = min(beta, stand_pat)
        for move in self.order_moves(board, (m for m in board.legal_moves if board.is_capture(m))):
            board.push(move)
            score = self.quiescence(board, alpha, beta, True, depth - 1)
            board.pop()
            if score <= alpha:
                return score
            beta = min(beta, score)
        return beta

    @staticmethod
    def order_moves(board: chess.Board, moves) -> list[chess.Move]:
        """
        Move ordering: good moves first → more alpha-beta cut-offs.
        MVV-LVA: أسر أثمن قطعة بأرخص قطعة أولاً (Most Valuable Victim - Least Valuable Attacker).
        """
        def score(move: chess.Move) -> int:
            s = 0
            if board.is_capture(move):
                victim = board.piece_at(move.to_square)
                attacker = board.piece_at(move.from_square)
                victim_val = PIECE_VALUE[victim.piece_type] if victim else PIECE_VALUE[chess.PAWN]
                attacker_val = PIECE_VALUE[attacker.piece_type] if attacker else 0
                s += 10 * victim_val - attacker_val + 10_000
            if move.promotion:
                s += PIECE_VALUE.get(move.promotion, 0) + 9_000
            if board.gives_check(move):
                s += 500
            return s

        return sorted(moves, key=score, reverse=True)
