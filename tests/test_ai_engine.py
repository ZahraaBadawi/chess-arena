"""Educational AI engine (Minimax + Alpha-Beta) and evaluation function."""
import time

import pytest

from tests.conftest import HAS_CHESS

pytestmark = pytest.mark.skipif(not HAS_CHESS, reason="python-chess is not installed")

if HAS_CHESS:
    import chess

    from app.chess_engine.evaluation import MATE_SCORE, evaluate, explain
    from app.chess_engine.minimax_engine import MinimaxEngine
    from app.chess_engine.stockfish_engine import StockfishEngine


def test_start_position_is_balanced():
    assert abs(evaluate(chess.Board())) < 50


def test_evaluation_is_symmetric():
    board = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    assert evaluate(board) == -evaluate(board.mirror())


def test_material_advantage_detected():
    assert evaluate(chess.Board("4k3/8/8/8/8/8/8/3QK3 w - - 0 1")) > 700


def test_explain_has_all_components():
    parts = explain(chess.Board())
    for key in ("material", "piece_square", "mobility", "king_safety", "pawn_structure", "total"):
        assert key in parts


def test_finds_mate_in_one_for_white():
    board = chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")  # Ra8#
    result = MinimaxEngine(max_depth=2, time_limit=3).search(board)
    assert result.move.uci() == "a1a8"
    assert result.score >= MATE_SCORE - 10


def test_finds_mate_in_one_for_black():
    board = chess.Board("r5k1/8/8/8/8/8/5PPP/6K1 b - - 0 1")  # Ra1#
    assert MinimaxEngine(max_depth=2, time_limit=3).search(board).move.uci() == "a8a1"


def test_captures_hanging_queen():
    board = chess.Board("4k3/8/8/3q4/8/8/3R4/4K3 w - - 0 1")
    assert MinimaxEngine(max_depth=2, time_limit=3).search(board).move.uci() == "d2d5"


def test_respects_time_limit_and_returns_legal_move():
    board = chess.Board("r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 8")
    start = time.monotonic()
    result = MinimaxEngine(max_depth=8, time_limit=0.6).search(board)
    assert time.monotonic() - start < 2.0
    assert result.move in board.legal_moves


def test_does_not_mutate_the_callers_board():
    board = chess.Board()
    fen = board.fen()
    MinimaxEngine(max_depth=2, time_limit=1).search(board)
    assert board.fen() == fen


def test_no_legal_moves_returns_none():
    board = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert MinimaxEngine(max_depth=2).search(board).move is None


@pytest.mark.parametrize("level", ["beginner", "easy", "intermediate", "advanced", "expert"])
def test_every_level_plays_a_legal_move(level):
    board = chess.Board()
    engine = MinimaxEngine.for_level(level, max_seconds=0.5)
    assert engine.search(board).move in board.legal_moves


def test_alpha_beta_prunes_compared_to_no_ordering():
    """Alpha-beta with move ordering must visit fewer nodes than plain minimax order on the same depth."""
    board = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3")
    ordered = MinimaxEngine(max_depth=3, time_limit=30)
    ordered.search(board)

    class NoOrdering(MinimaxEngine):
        @staticmethod
        def order_moves(board, moves):
            return list(moves)

    plain = NoOrdering(max_depth=3, time_limit=30)
    plain.search(board)
    assert ordered.nodes < plain.nodes


def test_stockfish_wrapper_handles_missing_engine():
    engine = StockfishEngine(path="/definitely/not/here/stockfish")
    # When no binary exists anywhere, the app must stay usable (falls back to minimax).
    if engine.path is None:
        assert engine.is_available() is False
