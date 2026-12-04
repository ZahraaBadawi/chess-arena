# Changelog

## [1.0.2] — 2026-12-04
### Fixed
- Windows: JavaScript/SVG files could be served with a wrong MIME type from the registry, so the browser blocked them
  (empty board). Correct MIME types are now registered at start-up.

## [1.0.1] — 2026-12-03
### Changed
- Python 3.14 support: dependencies use minimum versions (Pillow>=11.3, PyInstaller>=6.16, psycopg2-binary>=2.9.11…)
  so pip installs releases with ready-made wheels; CI tests 3.12/3.13/3.14; Docker image on python:3.14-slim.
- `run.py` explains how to fix missing packages instead of crashing; python-dotenv is optional.
- VS Code settings: `.venv` interpreter by default + launch configurations.

## [1.0.0] — 2026-12-03
### Added
- Flask application factory with blueprints, service layer, repositories and 18-table SQLAlchemy schema.
- Server-side chess rules (python-chess): legality, check/mate, stalemate, castling, en passant, promotion,
  3/5-fold repetition, 50/75-move rules, insufficient material, timeout-vs-insufficient, FEN/PGN/SAN/UCI.
- Educational Minimax + Alpha-Beta engine (quiescence, MVV-LVA ordering, iterative deepening, limits) and Stockfish UCI wrapper.
- Online play with Flask-SocketIO: matchmaking, private rooms, challenges, draw/resign/rematch, reconnection, chat.
- Authoritative server clock with increments; ELO per category applied exactly once; achievements.
- REST API v1 with OpenAPI spec; bearer tokens for non-browser clients.
- 25+ pages, 4 themes, 2 original SVG piece sets, Arabic (default) & English, RTL/LTR, PWA, offline local board.
- Desktop app (pywebview), PyInstaller spec, Inno Setup installer, GitHub Actions (CI + Windows build).
- Docker Compose, Nginx (WebSocket), systemd, Gunicorn and backup scripts.
- Arabic educational documentation, diagrams, data dictionary, student guide, test report.
