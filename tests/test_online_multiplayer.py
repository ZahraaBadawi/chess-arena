"""
Integration tests: two independent players connect with their own sessions & Socket.IO clients,
join one game, exchange moves and must always see the same board.
"""
from datetime import timedelta

import pytest

from tests.conftest import events, requires_stack

pytestmark = requires_stack


def _start_room_game(p):
    p["s1"].emit("create_room", {"time_control": "5+0", "rated": True, "color": "white"})
    code = events(p["s1"], "room_created")[0]["code"]
    p["s2"].emit("join_room", {"code": code})
    found1 = events(p["s1"], "match_found")
    found2 = events(p["s2"], "match_found")
    assert found1 and found2 and found1[0]["game_id"] == found2[0]["game_id"]
    gid = found1[0]["game_id"]
    for s in (p["s1"], p["s2"]):
        s.emit("join_game", {"game_id": gid})
    s1_state = events(p["s1"], "game_state")[0]
    s2_state = events(p["s2"], "game_state")[0]
    assert s1_state["your_color"] == "white" and s2_state["your_color"] == "black"
    return gid


def _move(sock, gid, uci, ply):
    sock.emit("make_move", {"game_id": gid, "uci": uci, "ply": ply})


def test_private_room_and_synchronised_moves(two_players):
    p = two_players
    gid = _start_room_game(p)
    moves = ["e2e4", "e7e5", "g1f3", "b8c6"]
    for ply, uci in enumerate(moves):
        _move(p["s1"] if ply % 2 == 0 else p["s2"], gid, uci, ply)
    b1 = events(p["s1"], "board_updated")[-1]
    b2 = events(p["s2"], "board_updated")[-1]
    assert b1["fen"] == b2["fen"]
    assert [m["uci"] for m in b1["moves"]] == moves
    assert b1["ply"] == 4


def test_cannot_move_for_opponent_or_out_of_turn(two_players):
    p = two_players
    gid = _start_room_game(p)
    _move(p["s2"], gid, "e7e5", 0)  # black tries to move first
    assert events(p["s2"], "invalid_move")[0]["code"] == "not_your_turn"
    _move(p["s1"], gid, "e7e5", 0)  # white tries to move a black piece
    assert events(p["s1"], "invalid_move")[0]["code"] == "not_your_piece"


def test_duplicate_move_is_rejected(two_players):
    p = two_players
    gid = _start_room_game(p)
    _move(p["s1"], gid, "e2e4", 0)
    _move(p["s1"], gid, "e2e4", 0)  # same request replayed
    codes = [e["code"] for e in events(p["s1"], "invalid_move")]
    assert codes and codes[0] in ("stale_move", "not_your_turn")


def test_outsider_cannot_join_or_move(app, two_players, make_user):
    from app.extensions import socketio
    p = two_players
    gid = _start_room_game(p)
    c3, _ = make_user("mallory")
    s3 = socketio.test_client(app, flask_test_client=c3)
    s3.emit("join_game", {"game_id": gid})
    assert events(s3, "error_message")[0]["code"] == "not_a_player"
    _move(s3, gid, "e2e4", 0)
    assert events(s3, "invalid_move")[0]["code"] == "not_a_player"
    assert c3.get(f"/play/online/game/{gid}").status_code == 403


def test_anonymous_socket_is_refused(app):
    from app.extensions import socketio
    s = socketio.test_client(app)
    assert not s.is_connected()


def test_resign_updates_rating_exactly_once(app, two_players):
    p = two_players
    gid = _start_room_game(p)
    _move(p["s1"], gid, "e2e4", 0)
    _move(p["s2"], gid, "e7e5", 1)
    p["s2"].emit("resign", {"game_id": gid})
    p["s2"].emit("resign", {"game_id": gid})  # duplicate request
    over = events(p["s1"], "game_over")
    assert len(over) == 1 and over[0]["result"] == "1-0" and over[0]["termination"] == "resignation"
    from app.models import Game, PlayerRating, RatingHistory
    game = Game.query.filter_by(public_id=gid).first()
    assert game.rating_applied and game.white_rating_change > 0 > game.black_rating_change
    assert RatingHistory.query.filter_by(game_id=game.id).count() == 2
    blitz = PlayerRating.query.filter_by(user_id=p["u1"]["id"], category="blitz").first()
    assert blitz.games == 1 and blitz.wins == 1
    # finishing again does nothing
    from app.services import game_service
    from app.chess_engine.game_rules import GameOutcome
    assert game_service.finish_game(game, GameOutcome("0-1", "resignation")) is None
    assert RatingHistory.query.filter_by(game_id=game.id).count() == 2


def test_draw_offer_accept(two_players):
    p = two_players
    gid = _start_room_game(p)
    _move(p["s1"], gid, "e2e4", 0)
    _move(p["s2"], gid, "e7e5", 1)
    p["s1"].emit("offer_draw", {"game_id": gid})
    assert events(p["s2"], "draw_offered")
    p["s2"].emit("accept_draw", {"game_id": gid})
    over = events(p["s1"], "game_over")
    assert over and over[0]["result"] == "1/2-1/2" and over[0]["termination"] == "agreement"


def test_reconnect_restores_state(app, two_players):
    from app.extensions import socketio
    p = two_players
    gid = _start_room_game(p)
    _move(p["s1"], gid, "d2d4", 0)
    p["s2"].disconnect()
    s2b = socketio.test_client(app, flask_test_client=p["c2"])
    s2b.emit("reconnect_game", {"game_id": gid})
    state = events(s2b, "game_state")[0]
    assert state["ply"] == 1 and state["moves"][0]["uci"] == "d2d4" and state["your_color"] == "black"
    s2b.disconnect()


def test_timeout_is_decided_by_server(app, two_players):
    from app.extensions import db
    from app.models import Game
    from app.services import game_service
    p = two_players
    gid = _start_room_game(p)
    for ply, uci in enumerate(["e2e4", "e7e5"]):
        _move(p["s1"] if ply % 2 == 0 else p["s2"], gid, uci, ply)
    game = Game.query.filter_by(public_id=gid).first()
    game.last_move_at = game.last_move_at - timedelta(minutes=10)  # white has been thinking for 10 minutes
    db.session.commit()
    res = game_service.check_timeout(gid)
    assert res["outcome"] == {"result": "0-1", "termination": "timeout"}


def test_matchmaking_pairs_two_players(two_players):
    p = two_players
    p["s1"].emit("find_match", {"time_control": "3+0", "rated": True})
    assert events(p["s1"], "matchmaking_waiting")
    p["s2"].emit("find_match", {"time_control": "3+0", "rated": True})
    f1, f2 = events(p["s1"], "match_found"), events(p["s2"], "match_found")
    assert f1 and f2 and f1[0]["game_id"] == f2[0]["game_id"]


def test_challenge_accept(two_players):
    p = two_players
    p["s1"].emit("challenge_player", {"username": "bob", "time_control": "10+0", "rated": False})
    invite = events(p["s2"], "challenge_received")[0]
    p["s2"].emit("challenge_accepted", {"invite_id": invite["invite_id"]})
    assert events(p["s1"], "match_found")


def test_chat_between_players(two_players):
    p = two_players
    gid = _start_room_game(p)
    p["s1"].emit("send_message", {"game_id": gid, "body": "good luck, idiot"})
    msg = events(p["s2"], "receive_message")[0]
    assert msg["sender"] == "alice" and "idiot" not in msg["body"]


def test_ai_disabled_during_online_game(two_players):
    p = two_players
    _start_room_game(p)
    res = p["c1"].post("/api/v1/ai/hint", json={"history": []})
    assert res.status_code == 403


@pytest.mark.parametrize("bad", [None, "x", 123])
def test_malformed_payloads_do_not_crash(two_players, bad):
    p = two_players
    p["s1"].emit("make_move", bad)
    assert p["s1"].is_connected()
