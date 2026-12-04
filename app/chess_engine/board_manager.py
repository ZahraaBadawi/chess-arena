"""
BoardManager: a thin, well-documented wrapper around python-chess.
يحوّل بين الصيغ المختلفة: FEN (وضعية)، UCI (حركة آلية)، SAN (حركة مقروءة)، PGN (مباراة كاملة).
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import chess
import chess.pgn

from app.chess_engine.game_rules import status_dict
from app.chess_engine.move_validator import InvalidMoveError, parse_fen, validate_uci

PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
START_COUNTS = {chess.PAWN: 8, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 2, chess.QUEEN: 1}


@dataclass
class MoveResult:
    uci: str
    san: str
    fen: str
    captured: str | None
    is_check: bool
    status: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"uci": self.uci, "san": self.san, "fen": self.fen, "captured": self.captured,
                "is_check": self.is_check, "status": self.status}


class BoardManager:
    def __init__(self, fen: str = chess.STARTING_FEN, moves: list[str] | None = None):
        self.initial_fen = fen
        self.board = parse_fen(fen) if fen != chess.STARTING_FEN else chess.Board()
        for uci in moves or []:
            self.board.push(validate_uci(self.board, uci))

    # ---------- moves ----------
    def apply_uci(self, uci: str) -> MoveResult:
        move = validate_uci(self.board, uci)
        san = self.board.san(move)
        captured = None
        if self.board.is_capture(move):
            if self.board.is_en_passant(move):
                captured = "p"
            else:
                piece = self.board.piece_at(move.to_square)
                captured = piece.symbol() if piece else None
        self.board.push(move)
        return MoveResult(move.uci(), san, self.board.fen(), captured, self.board.is_check(), status_dict(self.board))

    def undo(self) -> str | None:
        if not self.board.move_stack:
            return None
        return self.board.pop().uci()

    def legal_moves_uci(self) -> list[str]:
        return [m.uci() for m in self.board.legal_moves]

    # ---------- information ----------
    def status(self) -> dict:
        return status_dict(self.board)

    def san_history(self) -> list[str]:
        replay = chess.Board(self.initial_fen)
        sans = []
        for mv in self.board.move_stack:
            sans.append(replay.san(mv))
            replay.push(mv)
        return sans

    def captured_pieces(self) -> dict:
        """Pieces missing from the board (approximate for promoted positions)."""
        result = {"white": [], "black": []}  # pieces captured BY that side
        for color, key in ((chess.WHITE, "black"), (chess.BLACK, "white")):
            for ptype, count in START_COUNTS.items():
                missing = count - len(self.board.pieces(ptype, color))
                symbol = chess.piece_symbol(ptype)
                result[key].extend([symbol.upper() if color == chess.WHITE else symbol] * max(0, missing))
        return result

    def material_balance(self) -> int:
        score = 0
        for ptype, val in PIECE_VALUES.items():
            score += val * (len(self.board.pieces(ptype, chess.WHITE)) - len(self.board.pieces(ptype, chess.BLACK)))
        return score

    # ---------- PGN ----------
    def to_pgn(self, headers: dict | None = None) -> str:
        game = chess.pgn.Game()
        if self.initial_fen != chess.STARTING_FEN:
            game.setup(chess.Board(self.initial_fen))
        node = game
        for mv in self.board.move_stack:
            node = node.add_variation(mv)
        for key, value in (headers or {}).items():
            game.headers[key] = str(value)
        exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
        return game.accept(exporter)


def import_pgn(text: str) -> dict:
    """
    Parse a PGN and return every position, so the front-end can replay it.
    يعيد قائمة الحركات وكل الوضعيات لكي يستطيع المستخدم استعراض المباراة خطوة بخطوة.
    """
    if not text or len(text) > 100_000:
        raise InvalidMoveError("invalid_pgn")
    game = chess.pgn.read_game(io.StringIO(text))
    if game is None or game.errors:
        raise InvalidMoveError("invalid_pgn")
    board = game.board()
    initial_fen = board.fen()
    moves = []
    for mv in game.mainline_moves():
        san = board.san(mv)
        board.push(mv)
        moves.append({"uci": mv.uci(), "san": san, "fen": board.fen()})
    return {"headers": dict(game.headers), "initial_fen": initial_fen, "moves": moves,
            "result": game.headers.get("Result", "*"), "final_status": status_dict(board)}
