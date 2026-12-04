"""Server-side chess rules (python-chess layer)."""
import pytest

from tests.conftest import HAS_CHESS

pytestmark = pytest.mark.skipif(not HAS_CHESS, reason="python-chess is not installed")

if HAS_CHESS:
    import chess

    from app.chess_engine.board_manager import BoardManager, import_pgn
    from app.chess_engine.game_rules import automatic_outcome, claimable_draw, timeout_outcome
    from app.chess_engine.move_validator import InvalidMoveError, legal_targets, parse_fen, validate_uci


def test_all_twenty_opening_moves_are_legal():
    board = chess.Board()
    moves = [m.uci() for m in board.legal_moves]
    assert len(moves) == 20
    for uci in moves:
        validate_uci(chess.Board(), uci)


@pytest.mark.parametrize("uci,code", [
    ("e2e5", "illegal_move"), ("e7e5", "not_your_piece"), ("e3e4", "no_piece"),
    ("zz99", "invalid_format"), ("e2e4q", "illegal_move"), ("", "invalid_format"),
])
def test_illegal_moves_rejected(uci, code):
    with pytest.raises(InvalidMoveError) as info:
        validate_uci(chess.Board(), uci)
    assert info.value.code == code


def test_must_escape_check():
    board = chess.Board("k3r3/8/8/8/8/8/P7/4K3 w - - 0 1")  # white king on e1 is in check from the rook on e8
    with pytest.raises(InvalidMoveError) as info:
        validate_uci(board, "a2a3")
    assert info.value.code == "must_escape_check"
    assert validate_uci(board, "e1d1")  # stepping out of the file is legal


def test_castling_kingside_and_queenside():
    m = BoardManager("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    assert m.apply_uci("e1g1").san == "O-O"
    assert m.apply_uci("e8c8").san == "O-O-O"
    assert m.board.piece_at(chess.F1).piece_type == chess.ROOK


def test_cannot_castle_through_check():
    with pytest.raises(InvalidMoveError):
        validate_uci(chess.Board("4k3/8/8/8/8/8/5r2/4K2R w K - 0 1"), "e1g1")


def test_en_passant():
    m = BoardManager("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    result = m.apply_uci("e5d6")
    assert result.san == "exd6" and result.captured == "p"
    assert m.board.piece_at(chess.D5) is None


def test_promotion_required_and_underpromotion():
    board = chess.Board("8/4P3/8/8/8/8/8/k6K w - - 0 1")
    with pytest.raises(InvalidMoveError) as info:
        validate_uci(board, "e7e8")
    assert info.value.code == "promotion_required"
    m = BoardManager("8/4P3/8/8/8/8/8/k6K w - - 0 1")
    assert m.apply_uci("e7e8n").san == "e8=N"


def test_checkmate():
    m = BoardManager()
    for uci in ("f2f3", "e7e5", "g2g4"):
        m.apply_uci(uci)
    res = m.apply_uci("d8h4")
    assert res.san == "Qh4#"
    out = automatic_outcome(m.board)
    assert out.result == "0-1" and out.termination == "checkmate"


def test_stalemate():
    out = automatic_outcome(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"))
    assert out.result == "1/2-1/2" and out.termination == "stalemate"


def test_insufficient_material():
    out = automatic_outcome(chess.Board("8/8/8/8/8/8/5B2/k6K w - - 0 1"))
    assert out.termination == "insufficient_material"


def test_threefold_is_claimable_not_automatic():
    m = BoardManager()
    for _ in range(2):
        for uci in ("g1f3", "g8f6", "f3g1", "f6g8"):
            m.apply_uci(uci)
    assert claimable_draw(m.board) == "threefold_repetition"
    assert automatic_outcome(m.board) is None


def test_fivefold_is_automatic():
    m = BoardManager()
    for _ in range(4):
        for uci in ("g1f3", "g8f6", "f3g1", "f6g8"):
            m.apply_uci(uci)
    assert automatic_outcome(m.board).termination == "fivefold_repetition"


def test_fifty_and_seventyfive_move_rules():
    assert claimable_draw(chess.Board("8/8/8/8/8/8/5R2/k6K w - - 100 80")) == "fifty_moves"
    assert automatic_outcome(chess.Board("8/8/8/8/8/8/5R2/k6K w - - 150 100")).termination == "seventyfive_moves"


def test_timeout_vs_insufficient_material_is_draw():
    board = chess.Board("8/8/8/8/8/8/5N2/k6K w - - 0 1")  # black (bare king) flags; white has only a knight
    assert timeout_outcome(board, chess.BLACK).result == "1/2-1/2"
    assert timeout_outcome(chess.Board(), chess.WHITE).result == "0-1"


def test_legal_targets():
    targets = {t["to"] for t in legal_targets(chess.Board(), "g1")}
    assert targets == {"f3", "h3"}


def test_parse_fen_rejects_invalid():
    with pytest.raises(InvalidMoveError):
        parse_fen("not a fen")


def test_pgn_export_and_import_roundtrip():
    m = BoardManager()
    for uci in ("e2e4", "e7e5", "g1f3", "b8c6", "f1b5"):
        m.apply_uci(uci)
    pgn = m.to_pgn({"White": "A", "Black": "B", "Result": "*"})
    assert "1. e4 e5 2. Nf3 Nc6 3. Bb5" in pgn
    data = import_pgn(pgn)
    assert [x["uci"] for x in data["moves"]] == ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5"]
    assert data["headers"]["White"] == "A"


def test_import_invalid_pgn():
    with pytest.raises(InvalidMoveError):
        import_pgn("1. e4 e5 2. Ke3 Qxz9")


def test_san_history_and_captures():
    m = BoardManager()
    for uci in ("e2e4", "d7d5", "e4d5"):
        m.apply_uci(uci)
    assert m.san_history() == ["e4", "d5", "exd5"]
    assert m.captured_pieces()["white"] == ["p"]
    assert m.material_balance() == 1
