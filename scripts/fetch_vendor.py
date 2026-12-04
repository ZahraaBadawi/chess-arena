"""
Download the Socket.IO browser client into app/static/vendor so the app never depends on a CDN at runtime.
(Online play needs it; offline modes do not.)

Run:  python scripts/fetch_vendor.py
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

VERSION = "4.8.1"  # compatible with python-socketio 5.x (Socket.IO protocol v5)
SOURCES = [
    f"https://cdn.socket.io/{VERSION}/socket.io.min.js",
    f"https://cdn.jsdelivr.net/npm/socket.io-client@{VERSION}/dist/socket.io.min.js",
]
TARGET = Path(__file__).resolve().parent.parent / "app" / "static" / "vendor" / "socket.io.min.js"
GPL_URL = "https://www.gnu.org/licenses/gpl-3.0.txt"
GPL_TARGET = Path(__file__).resolve().parent.parent / "LICENSE-GPL-3.0.txt"


def fetch_gpl_text() -> None:
    """The full GNU GPL v3 text (required when distributing builds that include python-chess / Stockfish)."""
    if GPL_TARGET.exists():
        return
    try:
        with urllib.request.urlopen(GPL_URL, timeout=30) as response:  # noqa: S310
            GPL_TARGET.write_bytes(response.read())
        print(f"Saved {GPL_TARGET.name}")
    except Exception as exc:  # noqa: BLE001
        print(f"Could not download the GPL text: {exc}")


def main() -> int:
    fetch_gpl_text()
    if TARGET.exists() and TARGET.stat().st_size > 10_000:
        print(f"Already present: {TARGET}")
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    for url in SOURCES:
        try:
            print(f"Downloading {url} …")
            with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310 (fixed https URLs)
                data = response.read()
            if b"io" not in data[:5000] or len(data) < 10_000:
                raise ValueError("unexpected content")
            TARGET.write_bytes(data)
            print(f"Saved {len(data):,} bytes → {TARGET}")
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"  failed: {exc}")
    print("Could not download the Socket.IO client. Online play will be unavailable until the file exists.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
