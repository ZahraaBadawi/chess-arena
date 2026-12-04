"""
Server-side move validation.
التحقق من الحركات في الخادم: لا نثق أبداً بما يرسله المتصفح.
كل حركة تصل بصيغة UCI (مثل e2e4 أو e7e8q) ويتم فحصها بمكتبة python-chess.
"""
from __future__ import annotations

import re

import chess

UCI_PATTERN = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")


class InvalidMoveError(ValueError):
    """Raised when a move is malformed or illegal. `code` is a translation key."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def parse_fen(fen: str) -> chess.Board:
    """Build a board from FEN, rejecting invalid positions."""
    if not isinstance(fen, str) or len(fen) > 100:
        raise InvalidMoveError("invalid_fen")
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise InvalidMoveError("invalid_fen", str(exc)) from exc
    if not board.is_valid():
        raise InvalidMoveError("invalid_fen", "position is not valid")
    return board


def validate_uci(board: chess.Board, uci: str) -> chess.Move:
    """
    Return the legal chess.Move for `uci` on `board` or raise InvalidMoveError.
    1) الصيغة صحيحة؟  2) هل يوجد قطعة للاعب صاحب الدور؟  3) هل الترقية مطلوبة؟  4) هل الحركة قانونية؟
    """
    if not isinstance(uci, str):
        raise InvalidMoveError("invalid_format")
    uci = uci.strip().lower()
    if not UCI_PATTERN.match(uci):
        raise InvalidMoveError("invalid_format")

    move = chess.Move.from_uci(uci)
    piece = board.piece_at(move.from_square)
    if piece is None:
        raise InvalidMoveError("no_piece")
    if piece.color != board.turn:
        raise InvalidMoveError("not_your_piece")

    # A pawn reaching the last rank must specify the promotion piece.
    if piece.piece_type == chess.PAWN and chess.square_rank(move.to_square) in (0, 7) and move.promotion is None:
        if chess.Move(move.from_square, move.to_square, promotion=chess.QUEEN) in board.legal_moves:
            raise InvalidMoveError("promotion_required")
    if move.promotion is not None and piece.piece_type != chess.PAWN:
        raise InvalidMoveError("illegal_move")

    if move not in board.legal_moves:
        if board.is_check():
            raise InvalidMoveError("must_escape_check")
        raise InvalidMoveError("illegal_move")
    return move


def legal_targets(board: chess.Board, square_name: str) -> list[dict]:
    """Legal destination squares for a piece (used for highlighting)."""
    try:
        square = chess.parse_square(square_name)
    except ValueError as exc:
        raise InvalidMoveError("invalid_square") from exc
    result = []
    for mv in board.legal_moves:
        if mv.from_square == square:
            result.append({
                "to": chess.square_name(mv.to_square),
                "uci": mv.uci(),
                "capture": board.is_capture(mv),
                "promotion": chess.piece_symbol(mv.promotion) if mv.promotion else None,
            })
    return result
