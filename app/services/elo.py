"""
ELO rating math (pure functions).

النتيجة المتوقعة للاعب A أمام B:
    E_A = 1 / (1 + 10^((R_B - R_A) / 400))
التصنيف الجديد:
    R'_A = R_A + K × (S_A - E_A)
حيث S_A = 1 للفوز، 0.5 للتعادل، 0 للخسارة.
K كبير للاعب الجديد (يتحرك تصنيفه بسرعة) وصغير للاعب المحترف.
"""
from __future__ import annotations

MIN_RATING = 100


def expected_score(rating_a: float, rating_b: float) -> float:
    return 1.0 / (1.0 + 10 ** ((rating_b - rating_a) / 400.0))


def k_factor(games_played: int, rating: int) -> int:
    if games_played < 30:
        return 40
    if rating >= 2400:
        return 10
    return 20


def new_ratings(rating_a: int, rating_b: int, score_a: float, k_a: int, k_b: int) -> tuple[int, int]:
    """Return the new (A, B) ratings. score_a ∈ {1, 0.5, 0}."""
    if score_a not in (0, 0.5, 1):
        raise ValueError("score must be 0, 0.5 or 1")
    exp_a = expected_score(rating_a, rating_b)
    exp_b = 1 - exp_a
    a = round(rating_a + k_a * (score_a - exp_a))
    b = round(rating_b + k_b * ((1 - score_a) - exp_b))
    return max(MIN_RATING, a), max(MIN_RATING, b)


def score_from_result(result: str) -> float | None:
    """White's score from a PGN result string."""
    return {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(result)
