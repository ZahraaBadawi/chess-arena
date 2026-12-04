"""
Position evaluation for the educational engine.
دالة التقييم: تعطي رقماً (بوحدة السنتي-بيدق centipawn) يعبّر عن أفضلية الأبيض.
  موجب  => الأبيض أفضل      سالب => الأسود أفضل

المكوّنات (كل واحدة منفصلة ليسهل على الطالب دراستها وتعديلها):
1. Material        : مجموع قيم القطع.
2. Piece-Square    : جداول تعطي مكافأة لكل قطعة حسب مربعها (الحصان في المركز أفضل من الطرف).
3. Mobility        : عدد الحركات المتاحة (المرونة).
4. King Safety     : درع البيادق أمام الملك في وسط اللعبة.
5. Pawn Structure  : عقوبة البيادق المضاعفة والمعزولة.
"""
from __future__ import annotations

import chess

MATE_SCORE = 100_000

PIECE_VALUE = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

# Piece-square tables from White's point of view, rank 8 first (index 0 = a8).
# الجداول مكتوبة كما تُرى الرقعة من جهة الأبيض: السطر الأول هو الصف الثامن.
PST = {
    chess.PAWN: [
        0, 0, 0, 0, 0, 0, 0, 0,
        50, 50, 50, 50, 50, 50, 50, 50,
        10, 10, 20, 30, 30, 20, 10, 10,
        5, 5, 10, 25, 25, 10, 5, 5,
        0, 0, 0, 20, 20, 0, 0, 0,
        5, -5, -10, 0, 0, -10, -5, 5,
        5, 10, 10, -20, -20, 10, 10, 5,
        0, 0, 0, 0, 0, 0, 0, 0,
    ],
    chess.KNIGHT: [
        -50, -40, -30, -30, -30, -30, -40, -50,
        -40, -20, 0, 0, 0, 0, -20, -40,
        -30, 0, 10, 15, 15, 10, 0, -30,
        -30, 5, 15, 20, 20, 15, 5, -30,
        -30, 0, 15, 20, 20, 15, 0, -30,
        -30, 5, 10, 15, 15, 10, 5, -30,
        -40, -20, 0, 5, 5, 0, -20, -40,
        -50, -40, -30, -30, -30, -30, -40, -50,
    ],
    chess.BISHOP: [
        -20, -10, -10, -10, -10, -10, -10, -20,
        -10, 0, 0, 0, 0, 0, 0, -10,
        -10, 0, 5, 10, 10, 5, 0, -10,
        -10, 5, 5, 10, 10, 5, 5, -10,
        -10, 0, 10, 10, 10, 10, 0, -10,
        -10, 10, 10, 10, 10, 10, 10, -10,
        -10, 5, 0, 0, 0, 0, 5, -10,
        -20, -10, -10, -10, -10, -10, -10, -20,
    ],
    chess.ROOK: [
        0, 0, 0, 0, 0, 0, 0, 0,
        5, 10, 10, 10, 10, 10, 10, 5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        0, 0, 0, 5, 5, 0, 0, 0,
    ],
    chess.QUEEN: [
        -20, -10, -10, -5, -5, -10, -10, -20,
        -10, 0, 0, 0, 0, 0, 0, -10,
        -10, 0, 5, 5, 5, 5, 0, -10,
        -5, 0, 5, 5, 5, 5, 0, -5,
        0, 0, 5, 5, 5, 5, 0, -5,
        -10, 5, 5, 5, 5, 5, 0, -10,
        -10, 0, 5, 0, 0, 0, 0, -10,
        -20, -10, -10, -5, -5, -10, -10, -20,
    ],
    chess.KING: [  # middlegame: stay castled
        -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -20, -30, -30, -40, -40, -30, -30, -20,
        -10, -20, -20, -20, -20, -20, -20, -10,
        20, 20, 0, 0, 0, 0, 20, 20,
        20, 30, 10, 0, 0, 10, 30, 20,
    ],
}

KING_ENDGAME = [  # endgame: the king becomes active and goes to the centre
    -50, -40, -30, -20, -20, -30, -40, -50,
    -30, -20, -10, 0, 0, -10, -20, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -30, 0, 0, 0, 0, -30, -30,
    -50, -30, -30, -30, -30, -30, -30, -50,
]

MOBILITY_WEIGHT = 4
SHIELD_BONUS = 12
DOUBLED_PENALTY = 15
ISOLATED_PENALTY = 12


def pst_index(square: int, color: bool) -> int:
    """Convert a python-chess square (a1=0) into the table index (a8=0) for `color`."""
    if color == chess.WHITE:
        return chess.square_mirror(square)
    return square


def is_endgame(board: chess.Board) -> bool:
    queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + len(board.pieces(chess.QUEEN, chess.BLACK))
    minors = sum(len(board.pieces(p, c)) for p in (chess.KNIGHT, chess.BISHOP, chess.ROOK) for c in chess.COLORS)
    return queens == 0 or (queens <= 2 and minors <= 2)


def material(board: chess.Board) -> int:
    score = 0
    for ptype, value in PIECE_VALUE.items():
        score += value * (len(board.pieces(ptype, chess.WHITE)) - len(board.pieces(ptype, chess.BLACK)))
    return score


def piece_square(board: chess.Board, endgame: bool) -> int:
    score = 0
    for square, piece in board.piece_map().items():
        table = KING_ENDGAME if (piece.piece_type == chess.KING and endgame) else PST[piece.piece_type]
        value = table[pst_index(square, piece.color)]
        score += value if piece.color == chess.WHITE else -value
    return score


def mobility(board: chess.Board) -> int:
    """Difference in pseudo-legal move counts (cheap approximation of activity)."""
    original = board.turn
    board.turn = chess.WHITE
    white_moves = board.pseudo_legal_moves.count()
    board.turn = chess.BLACK
    black_moves = board.pseudo_legal_moves.count()
    board.turn = original
    return MOBILITY_WEIGHT * (white_moves - black_moves)


def king_safety(board: chess.Board, endgame: bool) -> int:
    if endgame:
        return 0
    score = 0
    for color in chess.COLORS:
        king = board.king(color)
        if king is None:
            continue
        direction = 1 if color == chess.WHITE else -1
        file_ = chess.square_file(king)
        rank = chess.square_rank(king)
        shield = 0
        for df in (-1, 0, 1):
            f, r = file_ + df, rank + direction
            if 0 <= f <= 7 and 0 <= r <= 7:
                piece = board.piece_at(chess.square(f, r))
                if piece and piece.piece_type == chess.PAWN and piece.color == color:
                    shield += 1
        bonus = shield * SHIELD_BONUS
        score += bonus if color == chess.WHITE else -bonus
    return score


def pawn_structure(board: chess.Board) -> int:
    score = 0
    for color in chess.COLORS:
        pawns = board.pieces(chess.PAWN, color)
        files = [chess.square_file(sq) for sq in pawns]
        penalty = 0
        for f in set(files):
            count = files.count(f)
            if count > 1:
                penalty += DOUBLED_PENALTY * (count - 1)
            if (f - 1) not in files and (f + 1) not in files:
                penalty += ISOLATED_PENALTY * count
        score += -penalty if color == chess.WHITE else penalty
    return score


def evaluate(board: chess.Board) -> int:
    """Static evaluation from White's perspective, in centipawns."""
    if board.is_checkmate():
        return -MATE_SCORE if board.turn == chess.WHITE else MATE_SCORE
    if board.is_stalemate() or board.is_insufficient_material():
        return 0
    endgame = is_endgame(board)
    return (material(board) + piece_square(board, endgame) + mobility(board)
            + king_safety(board, endgame) + pawn_structure(board))


def explain(board: chess.Board) -> dict:
    """Breakdown of each component — useful for students on the analysis page."""
    endgame = is_endgame(board)
    parts = {
        "material": material(board),
        "piece_square": piece_square(board, endgame),
        "mobility": mobility(board),
        "king_safety": king_safety(board, endgame),
        "pawn_structure": pawn_structure(board),
    }
    parts["total"] = evaluate(board)
    parts["endgame"] = endgame
    return parts
