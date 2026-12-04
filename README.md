# ♞ CHESS ARENA — Professional Online & Offline Chess Platform

**Learn, Play, Compete & Build.** An educational full-stack project for software-engineering students
(supervisor: Eng. Hasan Hajjar). Arabic documentation: **[README_AR.md](README_AR.md)**.

**Stack:** Python 3.12 – 3.14 · Flask · Flask-SocketIO · Flask-SQLAlchemy · Flask-Login · Flask-WTF · Flask-Migrate ·
Flask-Limiter · python-chess · Minimax/Alpha-Beta · Stockfish (UCI) · Jinja2 · HTML5 · CSS3 · vanilla JavaScript ·
SVG · PWA · pywebview · PyInstaller · Inno Setup · Pytest · Playwright · Docker · Gunicorn · Nginx.

## Features
- **vs Computer** — 5 levels, educational Minimax α-β engine or Stockfish, hints, undo, pause & resume, post-game analysis.
- **Local** — two players on one device, optional clock, auto-flip, works offline (also as PWA offline page).
- **Online** — matchmaking with a widening rating window, private rooms (code + invite link), direct challenges,
  draw/resign/rematch, reconnection with a grace period, chat with filtering, mute and reports.
- **Authoritative server** — every online move, clock and result is decided in Python (python-chess);
  duplicate requests are rejected (`ply`), concurrent updates use optimistic locking, ratings are applied exactly once.
- **Ratings & stats** — ELO per category (bullet/blitz/rapid/classical), leaderboard, charts, achievements.
- **Users** — scrypt hashing, avatars re-encoded with Pillow, friends, blocks, reports, notifications, roles.
- **Admin** — platform stats, users, roles, bans, reports, reported chat logs, achievements, audit log.
- **UI** — 25+ pages, 4 themes, 2 original SVG piece sets, dark/light, Arabic (default, RTL) & English, drag & drop,
  touch, keyboard navigation, reduced motion, CSP without inline scripts.
- **Platforms** — Web, Windows desktop (Flask on 127.0.0.1 inside a pywebview window), installable PWA.
- **API** — REST `/api/v1` (OpenAPI at `/api-docs`) + documented Socket.IO events.

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # set SECRET_KEY
python scripts/fetch_vendor.py                         # Socket.IO browser client (online play)
python run.py                                          # http://127.0.0.1:5000
python -m pytest -v && node tests/js/chess-core.test.js
```
Windows users: `setup.bat` → `run.bat` / `run_desktop.bat` / `build_exe.bat`.

## Project layout
```
app/            Flask application (factory, models, routes, api, services, repositories, sockets,
                security, utils, chess_engine, templates, static, translations)
desktop/        pywebview launcher, PyInstaller spec, Inno Setup script, icon
deployment/     Nginx, systemd, Gunicorn, backups
docs/           Guides (Arabic), diagrams, database dictionary, API, test report
migrations/     Flask-Migrate environment
scripts/        assets generator, vendor fetcher, OpenAPI builder, checks
tests/          Pytest suites, JS perft tests, Playwright UI test
```

## Production
See [docs/DEPLOYMENT_GUIDE_AR.md](docs/DEPLOYMENT_GUIDE_AR.md): Ubuntu + PostgreSQL + Gunicorn (`-w 1 --threads 100`)
+ Nginx WebSocket proxy + Let's Encrypt, or `docker compose up -d --build`. Scaling out requires Redis
(`SOCKETIO_MESSAGE_QUEUE`) and sticky sessions. Online play between different places requires a deployed server.

## Honesty notes
The build environment had no internet access, so the Flask-extension/python-chess test suites were written but not
executed there — see [docs/TEST_REPORT.md](docs/TEST_REPORT.md). CI (`.github/workflows/ci.yml`) runs everything.
No EXE was built in that environment; `build-windows.yml` builds it on GitHub.

## License
GPL-3.0-or-later (python-chess and Stockfish are GPLv3). See `LICENSE` and `THIRD_PARTY_LICENSES.md`.
