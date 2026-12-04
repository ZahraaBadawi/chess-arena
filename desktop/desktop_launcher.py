"""
Chess Arena — Desktop launcher (pywebview).
============================================================
How it works (كيف يعمل تطبيق الديسكتوب):
1. Picks a per-user data folder (Windows: %APPDATA%\\ChessArena) for the SQLite DB, logs, settings.
2. Finds a FREE port on 127.0.0.1 (never exposed to the network) → handles port conflicts.
3. Starts the SAME Flask + Socket.IO application in a background thread (Offline Mode).
4. Opens a native window (no browser bar) showing a splash screen until the server answers /health.
5. Menu → "Online Mode" opens the central server (HTTPS) after checking connectivity.
6. Saves window size/position; stops the local server when the window closes.

Security: no `js_api` is exposed, so neither local nor remote pages can call Python functions.
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

APP_NAME = "ChessArena"
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(ROOT))

SPLASH_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;background:radial-gradient(circle at 50% 30%,#163a2d,#0b0c0f 70%);color:#f3efe6;
font-family:'Segoe UI',Tahoma,sans-serif;display:grid;place-items:center}
.box{text-align:center}.logo{font-size:84px;color:#d4b26a;filter:drop-shadow(0 0 18px rgba(212,178,106,.45))}
h1{letter-spacing:.2em;font-weight:800;margin:.2em 0}.b{color:#d4b26a}
.bar{width:220px;height:4px;background:#222;border-radius:2px;overflow:hidden;margin:18px auto}
.bar i{display:block;height:100%;width:40%;background:#d4b26a;animation:m 1.1s infinite ease-in-out}
@keyframes m{0%{transform:translateX(-100%)}100%{transform:translateX(250%)}}p{color:#a7a39a}</style></head>
<body><div class="box"><div class="logo">&#9822;</div><h1>CHESS <span class="b">ARENA</span></h1>
<div class="bar"><i></i></div><p>Starting local server… / جارٍ تشغيل الخادم المحلي…</p></div></body></html>"""


# ----------------------------------------------------------------------------- paths & settings
def user_data_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


DATA_DIR = user_data_dir()
SETTINGS_FILE = DATA_DIR / "desktop_settings.json"
DEFAULTS = {"width": 1280, "height": 840, "x": None, "y": None, "maximized": False,
            "server_url": os.environ.get("CHESS_ARENA_SERVER_URL", "https://chess.example.com")}


def load_settings() -> dict:
    try:
        return {**DEFAULTS, **json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save_settings(data: dict) -> None:
    current = load_settings()  # keep keys written by the settings page (server_url)
    current.update({k: v for k, v in data.items() if k in DEFAULTS})
    try:
        SETTINGS_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")
    except OSError:
        pass


def free_port(preferred: int = 5765) -> int:
    """Try the preferred port, otherwise let the OS choose a free one (port-conflict handling)."""
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free local port")


def configure_environment() -> None:
    os.environ["CHESS_ARENA_DATA_DIR"] = str(DATA_DIR)
    os.environ["DESKTOP_MODE"] = "1"
    os.environ.setdefault("APP_ENV", "development")
    os.environ.setdefault("AUTO_CREATE_DB", "1")
    key_file = DATA_DIR / ".secret_key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32), encoding="utf-8")
    os.environ["SECRET_KEY"] = key_file.read_text(encoding="utf-8").strip()
    engines = ROOT / "engines"
    exe = engines / ("stockfish.exe" if sys.platform.startswith("win") else "stockfish")
    if exe.exists():
        os.environ.setdefault("STOCKFISH_PATH", str(exe))


# ----------------------------------------------------------------------------- local server
class LocalServer:
    def __init__(self, port: int):
        self.port = port
        self.url = f"http://127.0.0.1:{port}"
        self.thread: threading.Thread | None = None
        self.error: Exception | None = None

    def start(self) -> None:
        def run():
            try:
                from app import create_app
                from app.extensions import socketio
                app = create_app("development")
                app.config["DEBUG"] = False
                # Bound to 127.0.0.1 only: the server is not reachable from the network.
                socketio.run(app, host="127.0.0.1", port=self.port, debug=False, use_reloader=False,
                             allow_unsafe_werkzeug=True, log_output=False)
            except Exception as exc:  # noqa: BLE001
                self.error = exc
        self.thread = threading.Thread(target=run, name="chess-arena-server", daemon=True)
        self.thread.start()

    def wait_ready(self, timeout: float = 40.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.error:
                return False
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=1) as r:  # noqa: S310 (localhost)
                    if r.status == 200:
                        return True
            except OSError:
                time.sleep(0.25)
        return False


def server_reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=4) as r:  # noqa: S310
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


# ----------------------------------------------------------------------------- window
def main() -> None:
    configure_environment()
    import webview
    from webview.menu import Menu, MenuAction, MenuSeparator

    settings = load_settings()
    server = LocalServer(free_port())
    server.start()

    window = webview.create_window(
        "Chess Arena", html=SPLASH_HTML, width=settings["width"], height=settings["height"],
        x=settings["x"], y=settings["y"], min_size=(900, 640), resizable=True, background_color="#0b0c0f",
        text_select=False,
    )

    def go_offline():
        window.load_url(server.url + "/")

    def go_online():
        url = load_settings()["server_url"]
        if server_reachable(url):
            window.load_url(url)
        else:
            window.load_url(server.url + "/desktop/go-online")  # explains the problem and offers offline play

    def open_settings():
        window.load_url(server.url + "/desktop/settings")

    menu = [
        Menu("Chess Arena", [
            MenuAction("Offline mode / الوضع المحلي", go_offline),
            MenuAction("Online mode / الوضع الأونلاين", go_online),
            MenuSeparator(),
            MenuAction("Server settings / إعدادات الخادم", open_settings),
            MenuSeparator(),
            MenuAction("Exit / خروج", window.destroy),
        ]),
    ]

    def on_closing():
        try:
            save_settings({"width": window.width, "height": window.height, "x": window.x, "y": window.y})
        except Exception:  # noqa: BLE001
            pass

    def boot():
        if server.wait_ready():
            go_offline()
        else:
            message = str(server.error or "timeout")
            window.load_html(f"<body style='background:#111;color:#eee;font-family:sans-serif;padding:2rem'>"
                             f"<h2>Chess Arena could not start the local server</h2><pre>{message}</pre>"
                             f"<p>Log folder: {DATA_DIR / 'logs'}</p></body>")

    window.events.closing += on_closing
    webview.start(boot, menu=menu, private_mode=False, storage_path=str(DATA_DIR / "webview"),
                  icon=str(ROOT / "desktop" / "assets" / "app_icon.ico"))
    # The window is closed: the daemon server thread stops together with the process.
    os._exit(0)


if __name__ == "__main__":
    main()
