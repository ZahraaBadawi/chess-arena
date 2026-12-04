"""
Chess clock logic (pure Python — no Flask, no database → easy to unit-test).

الخادم هو المرجع النهائي للوقت: المتصفح يعرض العدّاد فقط،
أما حساب الوقت المستهلك فيتم هنا اعتماداً على وقت الخادم.

Policy: the clock starts running only after each side has made its first move
(ply >= 2) — the same convention used by most online platforms.
"""
from __future__ import annotations

from dataclasses import dataclass

TIME_CONTROLS = {
    # key: (label, initial seconds, increment seconds)
    "1+0": ("Bullet", 60, 0),
    "2+1": ("Bullet", 120, 1),
    "3+0": ("Blitz", 180, 0),
    "5+0": ("Blitz", 300, 0),
    "5+3": ("Blitz", 300, 3),
    "10+0": ("Rapid", 600, 0),
    "15+10": ("Rapid", 900, 10),
    "30+0": ("Classical", 1800, 0),
    "unlimited": ("Unlimited", None, 0),
}

MAX_CUSTOM_MINUTES = 180
MAX_CUSTOM_INCREMENT = 60


class InvalidTimeControl(ValueError):
    pass


def parse_time_control(value: str) -> tuple[int | None, int]:
    """'5+3' → (300, 3). 'unlimited' → (None, 0). Custom 'M+I' is accepted within limits."""
    value = (value or "").strip().lower()
    if value in TIME_CONTROLS:
        _, initial, inc = TIME_CONTROLS[value]
        return initial, inc
    try:
        minutes_s, inc_s = value.split("+")
        minutes, inc = float(minutes_s), int(inc_s)
    except (ValueError, AttributeError) as exc:
        raise InvalidTimeControl(value) from exc
    if not (0 < minutes <= MAX_CUSTOM_MINUTES) or not (0 <= inc <= MAX_CUSTOM_INCREMENT):
        raise InvalidTimeControl(value)
    return int(minutes * 60), inc


def rating_category(initial_seconds: int | None, increment: int) -> str | None:
    """Estimated game duration = initial + 40 × increment (Lichess-style buckets)."""
    if initial_seconds is None:
        return None  # unlimited games are never rated
    estimate = initial_seconds + 40 * increment
    if estimate < 180:
        return "bullet"
    if estimate < 480:
        return "blitz"
    if estimate < 1500:
        return "rapid"
    return "classical"


class Flagged(Exception):
    """The side to move ran out of time."""

    def __init__(self, white: bool):
        super().__init__("white flagged" if white else "black flagged")
        self.white = white


@dataclass
class ChessClock:
    white_ms: int | None
    black_ms: int | None
    increment_ms: int = 0

    @classmethod
    def new(cls, initial_seconds: int | None, increment_seconds: int = 0) -> "ChessClock":
        if initial_seconds is None:
            return cls(None, None, 0)
        ms = initial_seconds * 1000
        return cls(ms, ms, increment_seconds * 1000)

    @property
    def unlimited(self) -> bool:
        return self.white_ms is None

    def remaining(self, white_to_move: bool, elapsed_ms: int, plies_played: int) -> tuple[int | None, int | None]:
        """Clock values right now (without changing state)."""
        if self.unlimited:
            return None, None
        running = plies_played >= 2
        w, b = self.white_ms, self.black_ms
        if running:
            if white_to_move:
                w = max(0, w - elapsed_ms)
            else:
                b = max(0, b - elapsed_ms)
        return w, b

    def flagged(self, white_to_move: bool, elapsed_ms: int, plies_played: int) -> bool:
        if self.unlimited or plies_played < 2:
            return False
        left = self.white_ms if white_to_move else self.black_ms
        return elapsed_ms >= left

    def press(self, white_to_move: bool, elapsed_ms: int, plies_played: int) -> None:
        """
        The side to move has just moved after `elapsed_ms`.
        يخصم الوقت المستهلك ثم يضيف الزيادة Increment. يرفع Flagged إذا انتهى الوقت قبل الحركة.
        """
        if self.unlimited:
            return
        if plies_played < 2:
            return  # clocks not running yet
        if self.flagged(white_to_move, elapsed_ms, plies_played):
            raise Flagged(white_to_move)
        if white_to_move:
            self.white_ms = self.white_ms - elapsed_ms + self.increment_ms
        else:
            self.black_ms = self.black_ms - elapsed_ms + self.increment_ms
