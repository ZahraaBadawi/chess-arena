"""Small shared helpers (time, ids, safe redirects)."""
from __future__ import annotations

import secrets
import string
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

from flask import request


def utcnow() -> datetime:
    """UTC time without tzinfo (SQLite stores naive datetimes)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_public_id() -> str:
    return secrets.token_hex(8)


ROOM_ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "O0I1")


def new_room_code(length: int = 6) -> str:
    return "".join(secrets.choice(ROOM_ALPHABET) for _ in range(length))


def is_safe_redirect(target: str | None) -> bool:
    """Prevent open-redirects after login: only same-host URLs are allowed."""
    if not target:
        return False
    host_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and host_url.netloc == test_url.netloc


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))
