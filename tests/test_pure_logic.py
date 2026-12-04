"""
Pure-Python logic (no Flask / python-chess needed): ELO, game clock, chat filter, rate limiter.
These tests always run.
"""
import pytest

from app.services.chat_filter import RateLimiter, clean_message
from app.services.clock import (
    ChessClock, Flagged, InvalidTimeControl, TIME_CONTROLS, parse_time_control, rating_category,
)
from app.services.elo import expected_score, k_factor, new_ratings, score_from_result


# ------------------------------------------------------------------ ELO
def test_expected_score_equal_ratings():
    assert expected_score(1500, 1500) == pytest.approx(0.5)


def test_expected_score_400_points():
    assert expected_score(1600, 1200) == pytest.approx(10 / 11, rel=1e-6)


def test_win_increases_loss_decreases():
    a, b = new_ratings(1200, 1200, 1, 40, 40)
    assert (a, b) == (1220, 1180)


def test_draw_between_equal_players_changes_nothing():
    assert new_ratings(1500, 1500, 0.5, 20, 20) == (1500, 1500)


def test_draw_against_stronger_player_gains_points():
    a, b = new_ratings(1200, 1600, 0.5, 20, 20)
    assert a > 1200 and b < 1600


def test_upset_gives_more_points():
    upset, _ = new_ratings(1200, 1800, 1, 20, 20)
    normal, _ = new_ratings(1800, 1200, 1, 20, 20)
    assert upset - 1200 > normal - 1800


def test_rating_floor():
    a, _ = new_ratings(100, 2800, 0, 40, 10)
    assert a >= 100


def test_invalid_score():
    with pytest.raises(ValueError):
        new_ratings(1200, 1200, 0.7, 20, 20)


def test_k_factor():
    assert k_factor(0, 1200) == 40
    assert k_factor(50, 1800) == 20
    assert k_factor(50, 2450) == 10


def test_score_from_result():
    assert score_from_result("1-0") == 1 and score_from_result("0-1") == 0
    assert score_from_result("1/2-1/2") == 0.5 and score_from_result("*") is None


# ------------------------------------------------------------------ time controls
def test_all_required_time_controls_exist():
    for key in ("1+0", "2+1", "3+0", "5+0", "5+3", "10+0", "15+10", "30+0", "unlimited"):
        assert key in TIME_CONTROLS


def test_parse_time_control():
    assert parse_time_control("5+3") == (300, 3)
    assert parse_time_control("unlimited") == (None, 0)
    assert parse_time_control("7+2") == (420, 2)  # custom


@pytest.mark.parametrize("bad", ["", "abc", "0+0", "999+0", "5+500", "5"])
def test_parse_time_control_rejects(bad):
    with pytest.raises(InvalidTimeControl):
        parse_time_control(bad)


def test_rating_categories():
    assert rating_category(60, 0) == "bullet"
    assert rating_category(120, 1) == "bullet"
    assert rating_category(180, 0) == "blitz"
    assert rating_category(300, 3) == "blitz"
    assert rating_category(600, 0) == "rapid"
    assert rating_category(900, 10) == "rapid"
    assert rating_category(1800, 0) == "classical"
    assert rating_category(None, 0) is None


# ------------------------------------------------------------------ chess clock
def test_clock_does_not_run_before_both_first_moves():
    c = ChessClock.new(60, 0)
    c.press(True, 50_000, 0)   # white's first move
    c.press(False, 50_000, 1)  # black's first move
    assert c.white_ms == 60_000 and c.black_ms == 60_000


def test_clock_deducts_and_adds_increment():
    c = ChessClock.new(180, 2)
    c.press(True, 4_000, 2)
    assert c.white_ms == 180_000 - 4_000 + 2_000


def test_clock_flag():
    c = ChessClock.new(60, 0)
    assert c.flagged(True, 60_000, 4)
    with pytest.raises(Flagged) as info:
        c.press(True, 61_000, 4)
    assert info.value.white is True


def test_clock_remaining_is_read_only():
    c = ChessClock.new(60, 0)
    w, b = c.remaining(False, 5_000, 3)
    assert (w, b) == (60_000, 55_000) and c.black_ms == 60_000


def test_unlimited_clock():
    c = ChessClock.new(None)
    assert c.unlimited and not c.flagged(True, 10**9, 10)
    c.press(True, 10**9, 10)
    assert c.remaining(True, 5, 10) == (None, None)


# ------------------------------------------------------------------ chat moderation
def test_chat_masks_offensive_words_in_english_and_arabic():
    text, flagged = clean_message("you are an IDIOT and غبي")
    assert flagged and "IDIOT" not in text and "غبي" not in text


def test_chat_normalizes_arabic_variants():
    _, flagged = clean_message("يا حمار")
    assert flagged


def test_chat_keeps_normal_text_and_limits_length():
    text, flagged = clean_message("good game! " * 50, max_length=40)
    assert not flagged and len(text) <= 40


def test_chat_removes_links():
    text, _ = clean_message("visit https://evil.example now")
    assert "evil" not in text and "[link]" in text


def test_rate_limiter():
    rl = RateLimiter(limit=2, window=10)
    assert rl.allow("u", now=0) and rl.allow("u", now=1)
    assert not rl.allow("u", now=2)
    assert rl.allow("u", now=11.5)
