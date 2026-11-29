"""Tests for scoring.py — hand-calculated against league.json rules."""
import pytest
from scoring import score, load_league, score_offense, score_kicker, score_team_def, score_idp

LEAGUE = load_league()


# ---------------------------------------------------------------------------
# Offense — passing
# ---------------------------------------------------------------------------

def test_offense_passing_basic():
    # completions: 20*0.5=10, pass_yards: 280/35=8.0, pass_td: 1*6=6, INT: 1*-3=-3
    stats = {"completions": 20, "pass_yards": 280, "pass_td": 1, "interceptions": 1}
    assert score_offense(stats, LEAGUE) == pytest.approx(21.0)


def test_offense_passing_yardage_bonus():
    # completions: 30*0.5=15, pass_yards: 350/35+5=15, pass_td: 3*6=18
    stats = {"completions": 30, "pass_yards": 350, "pass_td": 3}
    assert score_offense(stats, LEAGUE) == pytest.approx(48.0)


def test_offense_passing_just_under_bonus():
    # 349 yards does NOT trigger the 350 bonus
    # completions: 25*0.5=12.5, pass_yards: 349/35=9.971..., pass_td: 2*6=12
    stats = {"completions": 25, "pass_yards": 349, "pass_td": 2}
    expected = 12.5 + 349 / 35 + 12.0
    assert score_offense(stats, LEAGUE) == pytest.approx(expected)


# ---------------------------------------------------------------------------
# Offense — rushing
# ---------------------------------------------------------------------------

def test_offense_rushing_with_bonus():
    # rush_attempts: 20*0.5=10, rush_yards: 150/15+5=15, rush_td: 1*6=6
    stats = {"rush_attempts": 20, "rush_yards": 150, "rush_td": 1}
    assert score_offense(stats, LEAGUE) == pytest.approx(31.0)


def test_offense_rushing_no_bonus():
    # rush_attempts: 10*0.5=5, rush_yards: 80/15=5.333...
    stats = {"rush_attempts": 10, "rush_yards": 80}
    assert score_offense(stats, LEAGUE) == pytest.approx(5.0 + 80 / 15)


# ---------------------------------------------------------------------------
# Offense — receiving
# ---------------------------------------------------------------------------

def test_offense_receiving_with_bonus():
    # receptions: 10*1=10, rec_yards: 150/15+5=15, rec_td: 1*6=6
    stats = {"receptions": 10, "rec_yards": 150, "rec_td": 1}
    assert score_offense(stats, LEAGUE) == pytest.approx(31.0)


def test_offense_receiving_no_bonus():
    # receptions: 6*1=6, rec_yards: 80/15=5.333...
    stats = {"receptions": 6, "rec_yards": 80}
    assert score_offense(stats, LEAGUE) == pytest.approx(6.0 + 80 / 15)


# ---------------------------------------------------------------------------
# Offense — misc
# ---------------------------------------------------------------------------

def test_offense_fumbles():
    # fumbles: 2*-0.5=-1, fumbles_lost: 1*-2=-2
    stats = {"fumbles": 2, "fumbles_lost": 1}
    assert score_offense(stats, LEAGUE) == pytest.approx(-3.0)


def test_offense_return_yards_and_td():
    # return_yards: 75/25=3.0, return_td: 1*7=7
    stats = {"return_yards": 75, "return_td": 1}
    assert score_offense(stats, LEAGUE) == pytest.approx(10.0)


def test_offense_two_point_and_fumble_return_td():
    # two_point_conversions: 1*2=2, off_fumble_return_td: 1*7=7
    stats = {"two_point_conversions": 1, "off_fumble_return_td": 1}
    assert score_offense(stats, LEAGUE) == pytest.approx(9.0)


def test_offense_full_qb_game():
    # 26 comp, 312 pass yds, 2 TD, 1 INT, 4 carries, 28 rush yds
    stats = {
        "completions": 26, "pass_yards": 312, "pass_td": 2, "interceptions": 1,
        "rush_attempts": 4, "rush_yards": 28,
    }
    expected = 26 * 0.5 + 312 / 35 + 2 * 6 + 1 * -3 + 4 * 0.5 + 28 / 15
    assert score_offense(stats, LEAGUE) == pytest.approx(expected)


def test_offense_zero_stats():
    assert score_offense({}, LEAGUE) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Kicker
# ---------------------------------------------------------------------------

def test_kicker_fg_50_plus_and_pat():
    # fg_50_plus: 1*6=6, pat_made: 2*1=2
    stats = {"fg_50_plus": 1, "pat_made": 2}
    assert score_kicker(stats, LEAGUE) == pytest.approx(8.0)


def test_kicker_multiple_distances():
    # fg_20_29: 3, fg_30_39: 3.5, fg_40_49: 5, pat_made: 3*1=3
    stats = {"fg_20_29": 1, "fg_30_39": 1, "fg_40_49": 1, "pat_made": 3}
    assert score_kicker(stats, LEAGUE) == pytest.approx(14.5)


def test_kicker_all_fg_distance_buckets():
    # 3 + 3 + 3.5 + 5 + 6 = 20.5
    stats = {"fg_0_19": 1, "fg_20_29": 1, "fg_30_39": 1, "fg_40_49": 1, "fg_50_plus": 1}
    assert score_kicker(stats, LEAGUE) == pytest.approx(20.5)


def test_kicker_missed_fg_penalties():
    # fg_miss_20_29: -3, fg_miss_40_49: -1, pat_miss: -5
    stats = {"fg_miss_20_29": 1, "fg_miss_40_49": 1, "pat_miss": 1}
    assert score_kicker(stats, LEAGUE) == pytest.approx(-9.0)


def test_kicker_pat_miss_penalty():
    stats = {"pat_miss": 1}
    assert score_kicker(stats, LEAGUE) == pytest.approx(-5.0)


# ---------------------------------------------------------------------------
# Team Defense
# ---------------------------------------------------------------------------

def test_team_def_shutout():
    # points_allowed=0 → 20pts, sack: 2*3=6, interception: 1*3=3
    stats = {"points_allowed": 0, "sack": 2, "interception": 1}
    assert score_team_def(stats, LEAGUE) == pytest.approx(29.0)


def test_team_def_6_points_allowed():
    # pa=6 → 15, sack: 3*3=9, td: 1*7=7, safety: 1*3=3
    stats = {"points_allowed": 6, "sack": 3, "td": 1, "safety": 1}
    assert score_team_def(stats, LEAGUE) == pytest.approx(34.0)


def test_team_def_13_points_allowed():
    # pa=10 → 10, fumble_recovery: 2*2=4, block_kick: 1*3=3
    stats = {"points_allowed": 10, "fumble_recovery": 2, "block_kick": 1}
    assert score_team_def(stats, LEAGUE) == pytest.approx(17.0)


def test_team_def_20_points_allowed():
    # pa=20 → 7, sack: 4*3=12
    stats = {"points_allowed": 20, "sack": 4}
    assert score_team_def(stats, LEAGUE) == pytest.approx(19.0)


def test_team_def_34_points_allowed():
    # pa=34 → -1, sack: 2*3=6
    stats = {"points_allowed": 34, "sack": 2}
    assert score_team_def(stats, LEAGUE) == pytest.approx(5.0)


def test_team_def_over_34_points_allowed():
    # pa=42 → -5, sack: 1*3=3
    stats = {"points_allowed": 42, "sack": 1}
    assert score_team_def(stats, LEAGUE) == pytest.approx(-2.0)


def test_team_def_no_points_allowed_key():
    # No points_allowed in stats → no bracket applied
    stats = {"sack": 3, "interception": 2}
    assert score_team_def(stats, LEAGUE) == pytest.approx(15.0)


# ---------------------------------------------------------------------------
# IDP
# ---------------------------------------------------------------------------

def test_idp_lb_tackle_volume():
    # tackle_solo: 8*1.5=12, tackle_assist: 4*1=4, sack: 1*4=4, pass_defended: 2*1=2
    stats = {"tackle_solo": 8, "tackle_assist": 4, "sack": 1, "pass_defended": 2}
    assert score_idp(stats, LEAGUE) == pytest.approx(22.0)


def test_idp_db_interception():
    # tackle_solo: 5*1.5=7.5, interception: 1*3=3, pass_defended: 3*1=3
    stats = {"tackle_solo": 5, "interception": 1, "pass_defended": 3}
    assert score_idp(stats, LEAGUE) == pytest.approx(13.5)


def test_idp_dl_sack_specialist():
    # tackle_solo: 3*1.5=4.5, sack: 2*4=8, forced_fumble: 1*3=3, fumble_recovery: 1*3=3
    stats = {"tackle_solo": 3, "sack": 2, "forced_fumble": 1, "fumble_recovery": 1}
    assert score_idp(stats, LEAGUE) == pytest.approx(18.5)


def test_idp_td_and_safety():
    # tackle_solo: 2*1.5=3, td: 1*7=7, safety: 1*3=3
    stats = {"tackle_solo": 2, "td": 1, "safety": 1}
    assert score_idp(stats, LEAGUE) == pytest.approx(13.0)


# ---------------------------------------------------------------------------
# score() dispatcher
# ---------------------------------------------------------------------------

def test_score_dispatcher_qb():
    stats = {"completions": 20, "pass_yards": 280, "pass_td": 1, "interceptions": 1}
    assert score(stats, "QB") == pytest.approx(21.0)


def test_score_dispatcher_k():
    stats = {"fg_50_plus": 1, "pat_made": 2}
    assert score(stats, "K") == pytest.approx(8.0)


def test_score_dispatcher_def():
    stats = {"points_allowed": 0, "sack": 2, "interception": 1}
    assert score(stats, "DEF") == pytest.approx(29.0)


def test_score_dispatcher_lb():
    stats = {"tackle_solo": 8, "tackle_assist": 4, "sack": 1, "pass_defended": 2}
    assert score(stats, "LB") == pytest.approx(22.0)


def test_score_dispatcher_case_insensitive():
    stats = {"completions": 20, "pass_yards": 280, "pass_td": 1, "interceptions": 1}
    assert score(stats, "qb") == pytest.approx(21.0)
