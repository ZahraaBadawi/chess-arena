"""
Generate the OpenAPI 3.1 specification (app/static/openapi.json) and docs/API.md
from one compact table of endpoints, so documentation and code stay in sync.

Run:  python scripts/build_openapi.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (method, path, tag, summary, auth, request-body example or None)
ENDPOINTS = [
    ("post", "/auth/register", "Auth", "Create an account (and log in)", "public",
     {"username": "zahraa", "email": "z@example.com", "password": "Passw0rd123", "language": "ar"}),
    ("post", "/auth/login", "Auth", "Log in with username or email", "public", {"login": "zahraa", "password": "Passw0rd123"}),
    ("post", "/auth/token", "Auth", "Get a Bearer token for non-browser clients", "public", {"login": "zahraa", "password": "…"}),
    ("post", "/auth/logout", "Auth", "Log out", "login", None),
    ("get", "/auth/me", "Auth", "Current user", "login", None),
    ("post", "/auth/change-password", "Auth", "Change password", "login", {"current_password": "…", "new_password": "…"}),
    ("get", "/users/online", "Users", "Players online now", "login", None),
    ("get", "/users/search", "Users", "Search players (?q=)", "login", None),
    ("get", "/users/{username}", "Users", "Public profile", "public", None),
    ("patch", "/users/me", "Users", "Update profile", "login", {"display_name": "Zahraa", "bio": "…", "country": "…"}),
    ("post", "/users/me/avatar", "Users", "Upload avatar (multipart field 'avatar')", "login", None),
    ("post", "/users/{username}/block", "Users", "Block a player", "login", None),
    ("delete", "/users/{username}/block", "Users", "Unblock a player", "login", None),
    ("post", "/users/{username}/report", "Users", "Report a player", "login", {"reason": "abuse", "details": "…", "game_id": "…"}),
    ("get", "/friends", "Friends", "My friends", "login", None),
    ("get", "/friends/requests", "Friends", "Incoming/outgoing requests", "login", None),
    ("post", "/friends/request", "Friends", "Send a friend request", "login", {"username": "bob"}),
    ("post", "/friends/{request_id}/accept", "Friends", "Accept a request", "login", None),
    ("post", "/friends/{request_id}/decline", "Friends", "Decline a request", "login", None),
    ("delete", "/friends/{username}", "Friends", "Remove a friend", "login", None),
    ("get", "/games", "Games", "My game history (paginated, ?mode=)", "login", None),
    ("get", "/games/{game_id}", "Games", "Game details with all moves", "public*", None),
    ("get", "/games/{game_id}/pgn", "Games", "Download PGN", "public*", None),
    ("get", "/games/{game_id}/state", "Games", "Live state of an online game (players only)", "login", None),
    ("post", "/games/offline", "Games", "Save a finished computer/local game (server replays every move)", "login",
     {"mode": "computer", "moves": ["e2e4", "e7e5"], "player_color": "white", "ai_level": "easy"}),
    ("post", "/chess/move", "Chess", "Validate & apply a move (python-chess)", "public", {"history": ["e2e4"], "uci": "e7e5"}),
    ("post", "/chess/legal-moves", "Chess", "Legal moves of a square", "public", {"fen": "…", "square": "g1"}),
    ("post", "/chess/import-pgn", "Chess", "Parse a PGN into positions", "public", {"pgn": "1. e4 e5 *"}),
    ("post", "/chess/status", "Chess", "Check/mate/draw status of a FEN", "public", {"fen": "…"}),
    ("get", "/ai/engines", "AI", "Available engines and levels", "public", None),
    ("post", "/ai/play", "AI", "Validate the player's move and get the AI reply", "public",
     {"history": [], "uci": "e2e4", "level": "intermediate", "engine": "minimax"}),
    ("post", "/ai/hint", "AI", "Best move suggestion (disabled during online games)", "public", {"history": ["e2e4"]}),
    ("post", "/ai/evaluate", "AI", "Evaluation breakdown (educational)", "public", {"history": []}),
    ("post", "/ai/analyse", "AI", "Full post-game analysis", "public", {"moves": ["e2e4", "e7e5"], "engine": "minimax"}),
    ("get", "/ratings/leaderboard", "Ratings", "Leaderboard (?category=blitz)", "public", None),
    ("get", "/ratings/{username}", "Ratings", "Ratings of a player", "public", None),
    ("get", "/ratings/{username}/history", "Ratings", "Rating history", "public", None),
    ("get", "/stats/me", "Stats", "My statistics", "login", None),
    ("get", "/stats/{username}", "Stats", "Statistics of a player", "public", None),
    ("get", "/settings", "Settings", "My preferences", "login", None),
    ("put", "/settings", "Settings", "Update preferences", "login", {"theme": "emerald", "language": "en"}),
    ("get", "/notifications", "Notifications", "My notifications (paginated)", "login", None),
    ("post", "/notifications/{note_id}/read", "Notifications", "Mark one as read", "login", None),
    ("post", "/notifications/read-all", "Notifications", "Mark all as read", "login", None),
]

SOCKET_EVENTS = [
    ("client → server", "find_match", "{time_control, rated}"),
    ("client → server", "cancel_matchmaking", "{}"),
    ("client → server", "create_room", "{time_control, rated, color}"),
    ("client → server", "join_room", "{code}"),
    ("client → server", "leave_room", "{code}"),
    ("client → server", "challenge_player", "{username, time_control, rated, color}"),
    ("client → server", "challenge_accepted / challenge_declined", "{invite_id}"),
    ("client → server", "reconnect_game (alias join_game)", "{game_id}"),
    ("client → server", "make_move", "{game_id, uci, ply}"),
    ("client → server", "offer_draw / accept_draw / decline_draw / claim_draw / resign / request_rematch", "{game_id}"),
    ("client → server", "sync_clock", "{game_id}"),
    ("client → server", "send_message", "{game_id, body}"),
    ("server → client", "connected", "{username, active_games}"),
    ("server → client", "player_online / player_offline", "{username}"),
    ("server → client", "matchmaking_waiting", "{time_control, queue}"),
    ("server → client", "match_found / game_started", "{game_id, url, time_control, rated, white, black}"),
    ("server → client", "room_created / room_closed", "{code, invite_path}"),
    ("server → client", "challenge_received / challenge_declined", "{invite_id, from}"),
    ("server → client", "game_state", "full state + chat (only to the requesting socket)"),
    ("server → client", "move_accepted", "{uci, san, ply, fen}"),
    ("server → client", "invalid_move", "{code, message}"),
    ("server → client", "board_updated", "full state (both players)"),
    ("server → client", "clock_updated", "{white_ms, black_ms, turn, running}"),
    ("server → client", "draw_offered / draw_declined / rematch_offered / rematch_started", "{by | url}"),
    ("server → client", "game_over", "{result, termination, rating}"),
    ("server → client", "opponent_disconnected / opponent_reconnected", "{color, grace_seconds}"),
    ("server → client", "receive_message", "{id, sender, body, created_at}"),
    ("server → client", "notification / error_message", "{kind, params} / {code, message}"),
]


def build_spec() -> dict:
    paths: dict = {}
    for method, path, tag, summary, auth, body in ENDPOINTS:
        op = {"tags": [tag], "summary": summary, "x-auth": auth,
              "responses": {"200": {"description": "Success envelope {success, data, meta?}"},
                            "4XX": {"description": "Error envelope {success:false, error:{code,message}}"}}}
        if auth == "public":
            op["security"] = []
        params = [p.strip("{}") for p in path.split("/") if p.startswith("{")]
        if params:
            op["parameters"] = [{"name": p, "in": "path", "required": True, "schema": {"type": "string"}} for p in params]
        if body is not None:
            op["requestBody"] = {"content": {"application/json": {"example": body}}}
        paths.setdefault(path, {})[method] = op
    return {
        "openapi": "3.1.0",
        "info": {"title": "Chess Arena API", "version": "1.0.0",
                 "description": "REST API v1. Real-time game events use Socket.IO (see docs/API.md)."},
        "servers": [{"url": "/api/v1"}],
        "components": {"securitySchemes": {
            "session": {"type": "apiKey", "in": "cookie", "name": "session",
                        "description": "Browser session + X-CSRFToken header for POST/PUT/PATCH/DELETE"},
            "bearer": {"type": "http", "scheme": "bearer"}}},
        "security": [{"session": []}, {"bearer": []}],
        "paths": paths,
    }


def build_markdown() -> str:
    lines = ["# Chess Arena — API v1", "",
             "Generated by `scripts/build_openapi.py` (also produces `app/static/openapi.json`, rendered at `/api-docs`).", "",
             "## Conventions", "",
             "- Base URL: `/api/v1`",
             "- Success: `{\"success\": true, \"data\": …, \"meta\": {page, per_page, total, pages}}`",
             "- Error: `{\"success\": false, \"error\": {\"code\": \"illegal_move\", \"message\": \"…\"}}` with a proper HTTP status (400, 401, 403, 404, 409, 422, 429, 503)",
             "- Auth: browser session cookie + `X-CSRFToken` header (value of `<meta name=csrf-token>`) **or** `Authorization: Bearer <token>`",
             "- Pagination: `?page=1&per_page=20` (max 50)",
             "- Rate limits: login 10/min, register 5/min, AI play 120/min, analysis 6/min …", "",
             "## REST endpoints", "", "| Method | Path | Auth | Description |", "|---|---|---|---|"]
    for method, path, _tag, summary, auth, _ in ENDPOINTS:
        lines.append(f"| {method.upper()} | `{path}` | {auth} | {summary} |")
    lines += ["", "`public*` = public for finished online games; private (computer/local) games only for their owner.", "",
              "## Socket.IO events", "", "Connection requires a logged-in session (anonymous sockets are refused).", "",
              "| Direction | Event | Payload |", "|---|---|---|"]
    for direction, name, payload in SOCKET_EVENTS:
        lines.append(f"| {direction} | `{name}` | {payload} |")
    lines += ["", "### Example: one move", "", "```text",
              "client  → make_move     {game_id: \"a1b2…\", uci: \"e2e4\", ply: 0}",
              "server  → move_accepted {uci: \"e2e4\", san: \"e4\", ply: 1}       (to the mover)",
              "server  → board_updated {fen, moves, clocks, …}                (to both players)",
              "server  → clock_updated {white_ms, black_ms, turn, running}",
              "```", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    (ROOT / "app" / "static" / "openapi.json").write_text(json.dumps(build_spec(), indent=2, ensure_ascii=False), encoding="utf-8")
    (ROOT / "docs" / "API.md").write_text(build_markdown(), encoding="utf-8")
    print("Wrote app/static/openapi.json and docs/API.md")
