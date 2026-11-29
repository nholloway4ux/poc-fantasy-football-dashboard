"""Scoring engine for the Euless Dragons Yahoo league.

Converts a stat line (dict of stat name -> number) into fantasy points using
the rules in league.json. Four scoring groups:

  offense  - QB / RB / WR / TE
  kicker   - K
  team_def - DEF (team defense / special teams)
  idp      - D (individual defensive player: DL, LB, DB)
"""
import json
from pathlib import Path

LEAGUE_PATH = Path(__file__).parent / "league.json"

POSITION_GROUP = {
    "QB": "offense", "RB": "offense", "WR": "offense", "TE": "offense",
    "K": "kicker",
    "DEF": "team_def",
    "DL": "idp", "LB": "idp", "DB": "idp", "D": "idp",
}


def load_league(path=LEAGUE_PATH):
    with open(path) as f:
        return json.load(f)


def _yards(stat_value, rule):
    """Per-yard points (prorated) plus the flat bonus at the threshold."""
    pts = stat_value / rule["yards_per_point"]
    bonus_at = rule.get("bonus_at")
    if bonus_at is not None and stat_value >= bonus_at:
        pts += rule["bonus_points"]
    return pts


def _flat(stats, rules, skip=()):
    """Sum stat * value for every flat (number) rule present in stats."""
    total = 0.0
    for key, value in rules.items():
        if key in skip or not isinstance(value, (int, float)):
            continue
        total += stats.get(key, 0) * value
    return total


def score_offense(stats, league):
    rules = league["scoring"]["offense"]
    total = _flat(stats, rules)
    for key in ("pass_yards", "rush_yards", "rec_yards", "return_yards"):
        total += _yards(stats.get(key, 0), rules[key])
    return total


def score_kicker(stats, league):
    return _flat(stats, league["scoring"]["kicker"])


def score_team_def(stats, league):
    rules = league["scoring"]["team_defense"]
    total = _flat(stats, rules)
    if stats.get("points_allowed") is not None:
        pa = stats["points_allowed"]
        for bracket in rules["points_allowed"]:
            if pa <= bracket["max"]:
                total += bracket["points"]
                break
    return total


def score_idp(stats, league):
    return _flat(stats, league["scoring"]["idp"])


def score(stats, position, league=None):
    """Fantasy points for one stat line at the given position (QB, RB, K, DEF, LB, ...)."""
    league = league or load_league()
    group = POSITION_GROUP[position.upper()]
    fn = {
        "offense": score_offense,
        "kicker": score_kicker,
        "team_def": score_team_def,
        "idp": score_idp,
    }[group]
    return fn(stats, league)
