"""Database schema & game-service behaviour."""
import pytest

from tests.conftest import HAS_STACK, requires_stack

pytestmark = requires_stack

if HAS_STACK:
    from sqlalchemy import inspect
    from sqlalchemy.exc import IntegrityError

EXPECTED_TABLES = {
    "users", "user_profiles", "friendships", "blocked_users", "games", "game_moves", "game_rooms", "game_invites",
    "matchmaking_queue", "player_ratings", "rating_history", "messages", "notifications", "achievements",
    "user_achievements", "user_settings", "reports", "audit_logs",
}


def test_all_tables_exist(app):
    from app.extensions import db
    assert EXPECTED_TABLES <= set(inspect(db.engine).get_table_names())


def test_default_achievements_seeded(app):
    from app.models import Achievement
    assert Achievement.query.count() >= 9


def test_unique_username_constraint(app):
    from app.extensions import db
    from app.models import User
    db.session.add(User(username="dup", email="a@a.dev", password_hash="x"))
    db.session.commit()
    db.session.add(User(username="dup", email="b@b.dev", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_unique_move_per_ply(app, make_user):
    from app.extensions import db
    from app.models import GameMove
    from app.services import game_service
    _, a = make_user("p1")
    _, b = make_user("p2")
    game = game_service.create_online_game(a["id"], b["id"], "5+0", False, a_color="white")
    db.session.add_all([GameMove(game_id=game.id, ply=1, uci="e2e4", san="e4", fen_after="x"),
                        GameMove(game_id=game.id, ply=1, uci="d2d4", san="d4", fen_after="y")])
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_claim_threefold_and_rematch(app, make_user):
    from app.services import game_service
    _, a = make_user("t1")
    _, b = make_user("t2")
    game = game_service.create_online_game(a["id"], b["id"], "unlimited", True, a_color="white")
    assert game.rated is False  # unlimited games are never rated
    ply = 0
    for _ in range(2):
        for uci in ("g1f3", "g8f6", "f3g1", "f6g8"):
            mover = a["id"] if ply % 2 == 0 else b["id"]
            game_service.make_move(game.public_id, mover, uci, ply)
            ply += 1
    res = game_service.claim_draw(game.public_id, a["id"])
    assert res["outcome"] == {"result": "1/2-1/2", "termination": "threefold_repetition"}
    game_service.request_rematch(game.public_id, a["id"])
    res = game_service.request_rematch(game.public_id, b["id"])
    new = res["new_game"]
    assert new.white_id == b["id"] and new.black_id == a["id"]  # colours swapped


def test_abandon_gives_win_to_opponent(app, make_user):
    from app.services import game_service
    _, a = make_user("ab1")
    _, b = make_user("ab2")
    game = game_service.create_online_game(a["id"], b["id"], "10+0", True, a_color="white")
    game_service.make_move(game.public_id, a["id"], "e2e4", 0)
    game_service.make_move(game.public_id, b["id"], "e7e5", 1)
    res = game_service.abandon(game.public_id, b["id"])
    assert res["outcome"] == {"result": "1-0", "termination": "abandoned"}
    assert game_service.abandon(game.public_id, b["id"]) is None  # already finished


def test_abort_before_two_moves_has_no_rating(app, make_user):
    from app.services import game_service
    _, a = make_user("ea1")
    _, b = make_user("ea2")
    game = game_service.create_online_game(a["id"], b["id"], "5+0", True, a_color="white")
    res = game_service.resign(game.public_id, a["id"])
    assert res["outcome"]["termination"] == "aborted" and res["game"].white_rating_change is None


def test_pgn_is_stored_after_game(app, make_user):
    from app.services import game_service
    _, a = make_user("pg1")
    _, b = make_user("pg2")
    game = game_service.create_online_game(a["id"], b["id"], "5+0", False, a_color="white")
    for ply, (uid, uci) in enumerate([(a, "f2f3"), (b, "e7e5"), (a, "g2g4"), (b, "d8h4")]):
        res = game_service.make_move(game.public_id, uid["id"], uci, ply)
    assert res["outcome"] == {"result": "0-1", "termination": "checkmate"}
    assert "Qh4#" in res["game"].pgn and '[White "pg1"]' in res["game"].pgn
