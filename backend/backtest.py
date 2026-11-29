"""Backtester: compare the model's weekly lineup picks to the retroactive optimal.

For each past week W (1..current_week-1):
  1. Compute each roster player's actual fantasy score in week W via scoring.py.
  2. Optimal  : run optimize() with actual scores as projected_points (retrospective best).
  3. App pick : run project_roster(roster, season, W) → optimize() → score with actuals.
  4. Efficiency = app_pts / optimal_pts × 100.

No lookahead bias: project_roster() only uses stats from weeks < W.

CLI:
    cd backend && python -m backtest 2026 8
"""
from __future__ import annotations

import polars as pl

from scoring import score, load_league
from data.nflverse import (
    player_stats,
    schedules,
    team_def_stats,
    to_scoring_stats,
)
from projections import project_roster
from optimizer import optimize


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _actual_score(
    player: dict,
    week: int,
    stats_df: pl.DataFrame,
    def_stats_df: pl.DataFrame,
    league: dict,
) -> float:
    """Return the actual fantasy points scored by this player in the given week."""
    pos = player.get("position", "").upper()
    if pos == "DEF":
        team = player.get("team", "")
        rows = def_stats_df.filter(
            (pl.col("team") == team)
            & (pl.col("week") == week)
            & (pl.col("season_type") == "REG")
        ).to_dicts()
        if not rows:
            return 0.0
        return round(score(to_scoring_stats(rows[0], "DEF"), "DEF", league), 2)
    else:
        pid = player.get("player_id", "")
        rows = stats_df.filter(
            (pl.col("player_id") == pid)
            & (pl.col("week") == week)
            & (pl.col("season_type") == "REG")
        ).to_dicts()
        if not rows:
            return 0.0
        return round(score(to_scoring_stats(rows[0], pos), pos, league), 2)


def _opponents_for_week(
    roster: list[dict], week: int, sched_df: pl.DataFrame
) -> dict[str, str]:
    """Return {team_abbr: opponent_abbr} for every roster team in the given week."""
    teams = {p.get("team", "") for p in roster if p.get("team")}
    result: dict[str, str] = {}
    for team in teams:
        rows = sched_df.filter(
            (pl.col("week") == week)
            & (pl.col("game_type") == "REG")
            & (
                (pl.col("home_team") == team)
                | (pl.col("away_team") == team)
            )
        ).to_dicts()
        if rows:
            r = rows[0]
            result[team] = r["away_team"] if r["home_team"] == team else r["home_team"]
    return result


def _starters_table(
    result: dict, actual: dict[str, float]
) -> list[dict]:
    out = []
    for slot, players in result["starters"].items():
        for p in players:
            out.append({
                "slot":        slot,
                "player_name": p["player_name"],
                "position":    p.get("position", ""),
                "projected":   round(p.get("projected_points") or 0.0, 2),
                "actual":      round(actual.get(p["player_id"], 0.0), 2),
            })
    return out


# ---------------------------------------------------------------------------
# Per-week computation
# ---------------------------------------------------------------------------

def _backtest_week(
    roster: list[dict],
    season: int,
    week: int,
    league: dict,
    stats_df: pl.DataFrame,
    def_stats_df: pl.DataFrame,
    sched_df: pl.DataFrame,
) -> dict:
    # 1. Actual scores
    actual: dict[str, float] = {
        p["player_id"]: _actual_score(p, week, stats_df, def_stats_df, league)
        for p in roster
    }

    # 2. Retroactive optimal (oracle knows actuals)
    oracle = [
        {**p, "projected_points": actual[p["player_id"]], "status": "active"}
        for p in roster
    ]
    opt_result  = optimize(oracle, league)
    optimal_pts = opt_result["total_projected"]
    optimal_ids = {
        p["player_id"]
        for ps in opt_result["starters"].values()
        for p in ps
    }

    # 3. Model pick: project with actual opponents for this week
    opps         = _opponents_for_week(roster, week, sched_df)
    roster_week  = [
        {**p, "opponent": opps.get(p.get("team", ""), p.get("opponent", ""))}
        for p in roster
    ]
    model_proj   = project_roster(roster_week, season, week)
    model_result = optimize(model_proj, league)
    model_ids    = {
        p["player_id"]
        for ps in model_result["starters"].values()
        for p in ps
    }

    # Score model starters with actuals
    model_pts  = round(sum(actual.get(pid, 0.0) for pid in model_ids), 2)
    efficiency = round(model_pts / optimal_pts * 100, 1) if optimal_pts > 0 else 0.0

    # Misses: played by optimal but benched by model
    missed_ids = optimal_ids - model_ids
    misses = [
        {
            "player_name": p["player_name"],
            "position":    p.get("position", ""),
            "actual_pts":  round(actual.get(p["player_id"], 0.0), 2),
        }
        for p in roster if p["player_id"] in missed_ids
    ]
    misses.sort(key=lambda m: -m["actual_pts"])

    return {
        "week":             week,
        "model_points":     model_pts,
        "optimal_points":   round(optimal_pts, 2),
        "efficiency":       efficiency,
        "model_starters":   _starters_table(model_result, actual),
        "optimal_starters": _starters_table(opt_result, actual),
        "misses":           misses,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_backtest(roster: list[dict], season: int, through_week: int) -> dict:
    """Run backtest for weeks 1 through (through_week - 1).

    Args:
        roster:       Current roster player list (from ManualSource).
        season:       NFL season year.
        through_week: The current week (exclusive upper bound for past weeks).

    Returns:
        {season, weeks: [...], summary: {avg_model, avg_optimal, avg_efficiency, weeks_computed}}
    """
    if through_week <= 1:
        return {
            "season": season,
            "weeks": [],
            "summary": {
                "avg_model":      0.0,
                "avg_optimal":    0.0,
                "avg_efficiency": 0.0,
                "weeks_computed": 0,
            },
        }

    league       = load_league()
    stats_df     = player_stats([season])
    def_stats_df = team_def_stats([season])
    sched_df     = schedules([season])

    weeks_data: list[dict] = []
    for w in range(1, through_week):
        week_result = _backtest_week(
            roster, season, w,
            league, stats_df, def_stats_df, sched_df,
        )
        weeks_data.append(week_result)

    n = len(weeks_data)
    avg_model    = round(sum(w["model_points"]   for w in weeks_data) / n, 2) if n else 0.0
    avg_optimal  = round(sum(w["optimal_points"] for w in weeks_data) / n, 2) if n else 0.0
    avg_eff      = round(sum(w["efficiency"]     for w in weeks_data) / n, 1) if n else 0.0

    return {
        "season": season,
        "weeks":  weeks_data,
        "summary": {
            "avg_model":      avg_model,
            "avg_optimal":    avg_optimal,
            "avg_efficiency": avg_eff,
            "weeks_computed": n,
        },
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse, json, sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parent))

    parser = argparse.ArgumentParser(description="Backtest the lineup model.")
    parser.add_argument("season", type=int)
    parser.add_argument("week",   type=int, help="Current week (exclusive upper bound)")
    parser.add_argument("--roster", default="data/sample_roster.json")
    args = parser.parse_args()

    from sources.manual import ManualSource
    source = ManualSource(args.roster)
    roster = source.get_roster()

    result = compute_backtest(roster, args.season, args.week)

    print(f"\n=== Backtest — {args.season}, weeks 1–{args.week - 1} ===\n")
    print(f"{'Wk':>3}  {'App Pick':>9}  {'Optimal':>9}  {'Eff%':>6}  Misses")
    print("─" * 58)
    for w in result["weeks"]:
        misses_str = ", ".join(
            f"{m['player_name']} ({m['actual_pts']:.1f})" for m in w["misses"][:2]
        ) or "—"
        print(
            f"{w['week']:>3}  {w['model_points']:>9.2f}  {w['optimal_points']:>9.2f}"
            f"  {w['efficiency']:>5.1f}%  {misses_str}"
        )

    s = result["summary"]
    print("─" * 58)
    print(
        f"Avg  {s['avg_model']:>9.2f}  {s['avg_optimal']:>9.2f}"
        f"  {s['avg_efficiency']:>5.1f}%  ({s['weeks_computed']} weeks)"
    )
