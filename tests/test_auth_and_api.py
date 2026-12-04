"""Accounts, permissions and REST API (requires the Flask stack)."""
import pytest

from tests.conftest import register, requires_stack

pytestmark = requires_stack


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200 and res.get_json()["database"] is True


def test_register_login_logout_flow(client):
    data = register(client, "zahraa")
    assert data["username"] == "zahraa" and data["ratings"]["blitz"] == 1200
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    res = client.post("/api/v1/auth/login", json={"login": "zahraa", "password": "Passw0rd123"})
    assert res.status_code == 200


def test_password_is_hashed(app, client):
    from app.models import User
    register(client, "hashme")
    user = User.query.filter_by(username="hashme").first()
    assert user.password_hash != "Passw0rd123" and user.password_hash.startswith(("scrypt", "pbkdf2"))


@pytest.mark.parametrize("payload,code", [
    ({"username": "ab", "email": "a@b.co", "password": "Passw0rd123"}, "username_invalid"),
    ({"username": "valid_name", "email": "bad", "password": "Passw0rd123"}, "email_invalid"),
    ({"username": "valid_name", "email": "a@b.co", "password": "short1"}, "password_length"),
    ({"username": "valid_name", "email": "a@b.co", "password": "onlyletters"}, "password_weak"),
    ({"username": "admin", "email": "a@b.co", "password": "Passw0rd123"}, "username_taken"),
])
def test_register_validation(client, payload, code):
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code in (409, 422) and res.get_json()["error"]["code"] == code


def test_unique_username_case_insensitive(client, app):
    register(client, "Unique")
    res = app.test_client().post("/api/v1/auth/register", json={"username": "unique", "email": "x@y.dev", "password": "Passw0rd123"})
    assert res.get_json()["error"]["code"] == "username_taken"


def test_wrong_password(client):
    register(client, "carol")
    client.post("/api/v1/auth/logout")
    res = client.post("/api/v1/auth/login", json={"login": "carol", "password": "nope12345"})
    assert res.status_code == 401


def test_bearer_token(client, app):
    register(client, "tokenuser")
    token = client.post("/api/v1/auth/token", json={"login": "tokenuser", "password": "Passw0rd123"}).get_json()["data"]["token"]
    anon = app.test_client()
    assert anon.get("/api/v1/auth/me").status_code == 401
    assert anon.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_settings_roundtrip(client):
    register(client, "settings_user")
    res = client.put("/api/v1/settings", json={"theme": "neon", "piece_set": "modern", "language": "en", "theme_x": 1})
    data = res.get_json()["data"]
    assert data["theme"] == "neon" and data["piece_set"] == "modern" and data["language"] == "en"
    assert client.put("/api/v1/settings", json={"theme": "hacker"}).get_json()["data"]["theme"] == "neon"


def test_friends_flow(make_user):
    c1, _ = make_user("f_one")
    c2, _ = make_user("f_two")
    assert c1.post("/api/v1/friends/request", json={"username": "f_two"}).status_code == 201
    req_id = c2.get("/api/v1/friends/requests").get_json()["data"]["incoming"][0]["id"]
    assert c2.post(f"/api/v1/friends/{req_id}/accept").status_code == 200
    assert [f["username"] for f in c1.get("/api/v1/friends").get_json()["data"]] == ["f_two"]
    assert c2.get("/api/v1/notifications").get_json()["meta"]["total"] >= 1
    assert c1.delete("/api/v1/friends/f_two").status_code == 200
    assert c1.get("/api/v1/friends").get_json()["data"] == []


def test_block_prevents_friend_request(make_user):
    c1, _ = make_user("blocker")
    c2, _ = make_user("blocked")
    c1.post("/api/v1/users/blocked/block")
    res = c2.post("/api/v1/friends/request", json={"username": "blocker"})
    assert res.get_json()["error"]["code"] == "user_blocked"


def test_report_user(make_user):
    c1, _ = make_user("rep_a")
    make_user("rep_b")
    res = c1.post("/api/v1/users/rep_b/report", json={"reason": "abuse", "details": "rude"})
    assert res.status_code == 201


def test_chess_move_endpoint_validates_on_server(client):
    ok = client.post("/api/v1/chess/move", json={"history": ["e2e4"], "uci": "e7e5"}).get_json()
    assert ok["success"] and ok["data"]["san"] == "e5"
    bad = client.post("/api/v1/chess/move", json={"history": ["e2e4"], "uci": "e2e4"})
    assert bad.status_code == 422


def test_ai_play_returns_validated_moves(client):
    res = client.post("/api/v1/ai/play", json={"history": [], "uci": "e2e4", "level": "beginner", "engine": "minimax"})
    data = res.get_json()["data"]
    assert data["player_move"]["san"] == "e4" and data["ai_move"]["uci"]


def test_ai_works_without_stockfish(client):
    res = client.post("/api/v1/ai/play", json={"history": [], "uci": "d2d4", "level": "easy", "engine": "stockfish"})
    assert res.status_code == 200 and res.get_json()["data"]["ai_move"]


def test_ai_rejects_illegal_player_move(client):
    res = client.post("/api/v1/ai/play", json={"history": [], "uci": "e2e5", "level": "easy"})
    assert res.status_code == 422


def test_save_offline_game_cannot_fake_a_win(client):
    register(client, "faker")
    # A short game that is NOT over: the server must not record a win for the player.
    res = client.post("/api/v1/games/offline", json={"mode": "computer", "moves": ["e2e4", "e7e5"], "player_color": "white",
                                                     "claimed": "win", "ai_level": "expert"})
    assert res.status_code == 201 and res.get_json()["data"]["result"] == "*"
    mate = ["f2f3", "e7e5", "g2g4", "d8h4"]
    res = client.post("/api/v1/games/offline", json={"mode": "computer", "moves": mate, "player_color": "black", "ai_level": "expert"})
    assert res.get_json()["data"]["result"] == "0-1"
    stats = client.get("/api/v1/stats/me").get_json()["data"]
    assert stats["ratings"]["blitz"]["rating"] == 1200  # offline games never change ratings


def test_pgn_import(client):
    res = client.post("/api/v1/chess/import-pgn", json={"pgn": "1. e4 e5 2. Nf3 Nc6 *"})
    assert len(res.get_json()["data"]["moves"]) == 4


def test_pages_render(client):
    for url in ("/", "/rules", "/settings", "/download", "/offline", "/play/", "/play/computer", "/play/local",
                "/leaderboard", "/analysis", "/auth/login", "/auth/register", "/api-docs", "/manifest.webmanifest",
                "/service-worker.js"):
        assert client.get(url).status_code == 200, url
    assert client.get("/no-such-page").status_code == 404


def test_signed_in_pages_render(client):
    register(client, "pages_user")
    for url in ("/dashboard", "/profile/pages_user", "/profile/edit", "/friends", "/history", "/stats",
                "/achievements", "/notifications", "/play/online", "/play/online/find", "/play/online/create",
                "/play/online/join", "/play/online/join/ABCDEF", "/play/online/players", "/auth/change-password"):
        assert client.get(url).status_code == 200, url


def test_online_pages_require_login(client):
    res = client.get("/play/online")
    assert res.status_code == 302 and "/auth/login" in res.headers["Location"]


def test_language_switch_and_rtl(client):
    assert 'dir="rtl"' in client.get("/").get_data(as_text=True)  # Arabic is the default
    client.get("/lang/en")
    assert 'dir="ltr"' in client.get("/").get_data(as_text=True)


def test_security_headers(client):
    res = client.get("/")
    assert "default-src 'self'" in res.headers["Content-Security-Policy"]
    assert res.headers["X-Frame-Options"] == "DENY"
