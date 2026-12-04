"""
Chat moderation helpers (pure Python).
- clean_message: trims, limits length, masks offensive words (Arabic + English list, extendable).
- RateLimiter : simple sliding-window limiter per user (in memory, per process).
"""
from __future__ import annotations

import re
import threading
import time
from collections import defaultdict, deque

# A short starter list. Teachers/admins can extend it. نقطة بداية قابلة للتوسيع.
BLOCKED_WORDS = {
    "idiot", "stupid", "loser", "noob", "trash", "moron", "dumb",
    "غبي", "حمار", "تافه", "حقير", "كلب", "حيوان",
}
_word_re = re.compile(r"[\w؀-ۿ]+", re.UNICODE)
_url_re = re.compile(r"(https?://|www\.)\S+", re.IGNORECASE)


def normalize_arabic(word: str) -> str:
    word = re.sub("[إأآا]", "ا", word)
    word = word.replace("ة", "ه").replace("ى", "ي")
    return re.sub("[ً-ْـ]", "", word)  # remove harakat and tatweel


_NORMALIZED = {normalize_arabic(w.lower()) for w in BLOCKED_WORDS}


def clean_message(text: str, max_length: int = 200) -> tuple[str, bool]:
    """Return (clean_text, was_flagged)."""
    text = (text or "").replace("\r", " ").replace("\n", " ").strip()[:max_length]
    flagged = False

    def mask(match: re.Match) -> str:
        nonlocal flagged
        word = match.group(0)
        if normalize_arabic(word.lower()) in _NORMALIZED:
            flagged = True
            return "*" * len(word)
        return word

    text = _word_re.sub(mask, text)
    text = _url_re.sub("[link]", text)
    return text, flagged


class RateLimiter:
    """Allow at most `limit` events per `window` seconds per key."""

    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self._events: dict[object, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: object, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            q = self._events[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True
