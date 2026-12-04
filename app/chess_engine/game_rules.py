"""
Game-ending rules.

الفرق المهم بين نوعين من التعادل:
- تعادل تلقائي (تنتهي المباراة فوراً): Stalemate، نقص المواد، تكرار الوضعية 5 مرات، قاعدة 75 حركة.
- تعادل بالمطالبة (يجب أن يطلبه اللاعب): تكرار الوضعية 3 مرات، قاعدة 50 حركة.
"""
from __future__ import annotations

from dataclasses import dataclass

import chess

TERMINATION_NAMES = {
    chess.Termination.CHECKMATE: "checkmate",
    chess.Termination.STALEMATE: "stalemate",
    chess.Termination.INSUFFICIENT_MATERIAL: "insufficient_material",
    chess.Termination.SEVENTYFIVE_MOVES: "seventyfive_moves",
    chess.Termination.FIVEFOLD_REPETITION: "fivefold_repetition",
    chess.Termination.FIFTY_MOVES: "fifty_moves",
    chess.Termination.THREEFOLD_REPETITION: "threefold_repetition",
}

# Non-board terminations decided by the server
RESIGNATION = "resignation"
TIMEOUT = "timeout"
TIMEOUT_VS_INSUFFICIENT = "timeout_vs_insufficient"
AGREEMENT = "agreement"
ABANDONED = "abandoned"


@dataclass
class GameOutcome:
    result: str          # "1-0" | "0-1" | "1/2-1/2"
    termination: str     # one of the names above

    def as_dict(self) -> dict:
        return {"result": self.result, "termination": self.termination}


def automatic_outcome(board: chess.Board) -> GameOutcome | None:
    """Outcome that ends the game immediately (no claim needed)."""
    outcome = board.outcome(claim_draw=False)
    if outcome is None:
        return None
    return GameOutcome(outcome.result(), TERMINATION_NAMES.get(outcome.termination, "other"))


def claimable_draw(board: chess.Board) -> str | None:
    """Return the claimable draw reason, if the side to move may claim one."""
    if board.can_claim_threefold_repetition():
        return "threefold_repetition"
    if board.can_claim_fifty_moves():
        return "fifty_moves"
    return None


def timeout_outcome(board: chess.Board, flagged_color: bool) -> GameOutcome:
    """
    Player whose clock hit zero loses — unless the opponent cannot possibly checkmate
    (FIDE rule 6.9): then it is a draw.
    """
    opponent = not flagged_color
    if board.has_insufficient_material(opponent):
        return GameOutcome("1/2-1/2", TIMEOUT_VS_INSUFFICIENT)
    return GameOutcome("0-1" if flagged_color == chess.WHITE else "1-0", TIMEOUT)


def resignation_outcome(resigning_color: bool) -> GameOutcome:
    return GameOutcome("0-1" if resigning_color == chess.WHITE else "1-0", RESIGNATION)


def status_dict(board: chess.Board) -> dict:
    """Everything the UI needs to know about the current position."""
    outcome = automatic_outcome(board)
    king_sq = board.king(board.turn)
    return {
        "fen": board.fen(),
        "turn": "white" if board.turn == chess.WHITE else "black",
        "is_check": board.is_check(),
        "check_square": chess.square_name(king_sq) if board.is_check() and king_sq is not None else None,
        "is_game_over": outcome is not None,
        "outcome": outcome.as_dict() if outcome else None,
        "claimable_draw": claimable_draw(board),
        "fullmove": board.fullmove_number,
        "halfmove_clock": board.halfmove_clock,
    }
