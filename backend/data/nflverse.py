"""nflverse data loader with parquet/SQLite cache.

Data is fetched via nflreadpy (returns Polars DataFrames) and cached locally:
  - Per-dataset .parquet files for fast columnar reads
  - A SQLite 'meta.db' for last-fetched timestamps

Cache TTL: 12 hours (data refreshes weekly after games).
Cache directory: backend/nflverse_cache/ (gitignored)

Public API:
  player_stats(seasons)     -> pl.DataFrame  (offense/kicker/IDP per player per week)
  team_def_stats(seasons)   -> pl.DataFrame  (team DEF per week, with points_allowed)
  teams()                   -> pl.DataFrame  (logos, colors)
  schedules(seasons)        -> pl.DataFrame  (game schedule + final scores)

  to_scoring_stats(row, position) -> dict    (nflverse row -> scoring.py keys)
  score_player_week(season, week, ...) -> dict
  score_team_def_week(season, week, team_abbr) -> dict
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl

CACHE_DIR = Path(__file__).parent.parent / "nflverse_cache"
META_DB = CACHE_DIR / "meta.db"
CACHE_TTL = timedelta(hours=12)


# ---------------------------------------------------------------------------
# Cache helpers
# ---------------------------------------------------------------------------

def _meta_conn() -> sqlite3.Connection:
    CACHE_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(META_DB)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS cache_meta "
        "(key TEXT PRIMARY KEY, fetched_at TEXT)"
    )
    conn.commit()
    return conn


def _cache_path(key: str) -> Path:
    return CACHE_DIR / f"{key}.parquet"


def _is_fresh(key: str) -> bool:
    if not _cache_path(key).exists():
        return False
    conn = _meta_conn()
    row = conn.execute(
        "SELECT fetched_at FROM cache_meta WHERE key=?", (key,)
    ).fetchone()
    conn.close()
    if row is None:
        return False
    fetched = datetime.fromisoformat(row[0]).replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - fetched < CACHE_TTL


def _save(key: str, df: pl.DataFrame) -> None:
    CACHE_DIR.mkdir(exist_ok=True)
    df.write_parquet(_cache_path(key))
    conn = _meta_conn()
    conn.execute(
        "INSERT OR REPLACE INTO cache_meta VALUES (?, ?)",
        (key, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    conn.close()


def _load(key: str) -> pl.DataFrame:
    return pl.read_parquet(_cache_path(key))


def _seasons_key(prefix: str, seasons: list[int]) -> str:
    return f"{prefix}_{'_'.join(map(str, sorted(seasons)))}"


# ---------------------------------------------------------------------------
# Data loaders
# ---------------------------------------------------------------------------

def player_stats(seasons: list[int]) -> pl.DataFrame:
    """Weekly player stats (offense, kicker, IDP) for the given seasons."""
    key = _seasons_key("player_stats", seasons)
    if not _is_fresh(key):
        print(f"[nflverse] downloading player_stats {seasons}…")
        import nflreadpy as nfl
        df = nfl.load_player_stats(seasons=seasons)
        _save(key, df)
        print("[nflverse] cached.")
    return _load(key)


def schedules(seasons: list[int]) -> pl.DataFrame:
    """Game schedule + final scores."""
    key = _seasons_key("schedules", seasons)
    if not _is_fresh(key):
        print(f"[nflverse] downloading schedules {seasons}…")
        import nflreadpy as nfl
        df = nfl.load_schedules(seasons=seasons)
        _save(key, df)
        print("[nflverse] cached.")
    return _load(key)


def teams() -> pl.DataFrame:
    """Team metadata: abbrev, name, colors, logos."""
    key = "teams"
    if not _is_fresh(key):
        print("[nflverse] downloading teams…")
        import nflreadpy as nfl
        df = nfl.load_teams()
        _save(key, df)
        print("[nflverse] cached.")
    return _load(key)


def depth_charts(seasons: list[int]) -> pl.DataFrame:
    """NFL depth charts — most recent entry per player/position slot."""
    key = _seasons_key("depth_charts", seasons)
    if not _is_fresh(key):
        print(f"[nflverse] downloading depth_charts {seasons}…")
        import nflreadpy as nfl
        df = nfl.load_depth_charts(seasons=seasons)
        # Keep only the latest snapshot per player+position slot
        latest_dt = df["dt"].max()
        df = df.filter(pl.col("dt") == latest_dt)
        _save(key, df)
        print("[nflverse] cached.")
    return _load(key)


def team_def_stats(seasons: list[int]) -> pl.DataFrame:
    """Team defensive stats per week, with points_allowed joined from schedules.

    points_allowed = opponent's final score from the schedule.
    """
    key = _seasons_key("team_def_stats", seasons)
    if not _is_fresh(key):
        print(f"[nflverse] building team_def_stats {seasons}…")
        import nflreadpy as nfl

        ts = nfl.load_team_stats(seasons=seasons)
        sched = schedules(seasons)

        # Build a (game_id, team) -> points_allowed lookup from both sides of each game
        home_pa = sched.select([
            pl.col("game_id"),
            pl.col("home_team").alias("team"),
            pl.col("away_score").cast(pl.Float64).alias("points_allowed"),
        ])
        away_pa = sched.select([
            pl.col("game_id"),
            pl.col("away_team").alias("team"),
            pl.col("home_score").cast(pl.Float64).alias("points_allowed"),
        ])
        pa = pl.concat([home_pa, away_pa])

        ts = ts.join(pa, on=["game_id", "team"], how="left")
        _save(key, ts)
        print("[nflverse] cached.")
    return _load(key)


# ---------------------------------------------------------------------------
# Column mapping: nflverse row -> scoring.py stat keys
# ---------------------------------------------------------------------------

def _get(row: dict, col: str, default: float = 0.0) -> float:
    """Safely extract a value from a row dict, treating None/NaN as default."""
    v = row.get(col)
    if v is None:
        return default
    try:
        f = float(v)
        return default if f != f else f  # NaN check
    except (TypeError, ValueError):
        return default


def to_scoring_stats(row: dict, position: str) -> dict:
    """Map a nflverse stat row (as dict) to keys expected by scoring.py.

    Args:
        row:      A dict from pl.DataFrame.row(n, named=True) or .to_dicts()[n].
        position: Player position string (QB, RB, WR, TE, K, DEF, DL, LB, DB).

    Returns:
        Dict of {stat_name: value} compatible with scoring.score().
    """
    from scoring import POSITION_GROUP

    group = POSITION_GROUP.get(position.upper(), "offense")
    g = lambda col, d=0.0: _get(row, col, d)

    if group == "offense":
        return {
            "completions":           g("completions"),
            "pass_yards":            g("passing_yards"),
            "pass_td":               g("passing_tds"),
            "interceptions":         g("passing_interceptions"),
            "rush_attempts":         g("carries"),
            "rush_yards":            g("rushing_yards"),
            "rush_td":               g("rushing_tds"),
            "receptions":            g("receptions"),
            "rec_yards":             g("receiving_yards"),
            "rec_td":                g("receiving_tds"),
            "return_yards":          g("punt_return_yards") + g("kickoff_return_yards"),
            "return_td":             g("special_teams_tds"),
            "two_point_conversions": (
                g("passing_2pt_conversions")
                + g("rushing_2pt_conversions")
                + g("receiving_2pt_conversions")
            ),
            "fumbles":      g("fumbles_total"),
            "fumbles_lost": g("fumbles_lost_total"),
        }

    if group == "kicker":
        return {
            "fg_0_19":         g("fg_made_0_19"),
            "fg_20_29":        g("fg_made_20_29"),
            "fg_30_39":        g("fg_made_30_39"),
            "fg_40_49":        g("fg_made_40_49"),
            "fg_50_plus":      g("fg_made_50_59") + g("fg_made_60_"),
            "fg_miss_0_19":    g("fg_missed_0_19"),
            "fg_miss_20_29":   g("fg_missed_20_29"),
            "fg_miss_30_39":   g("fg_missed_30_39"),
            "fg_miss_40_49":   g("fg_missed_40_49"),
            "fg_miss_50_plus": g("fg_missed_50_59") + g("fg_missed_60_"),
            "pat_made":        g("pat_made"),
            "pat_miss":        g("pat_missed"),
        }

    if group == "idp":
        return {
            "tackle_solo":    g("def_tackles_solo"),
            "tackle_assist":  g("def_tackle_assists"),
            "sack":           g("def_sacks"),
            "interception":   g("def_interceptions"),
            "forced_fumble":  g("def_fumbles_forced"),
            "fumble_recovery": g("def_fumbles"),
            "td":             g("def_tds"),
            "safety":         g("def_safeties"),
            "pass_defended":  g("def_pass_defended"),
            "block_kick":     g("def_punt_blocks") + g("def_pat_blocks") + g("def_fg_blocks"),
        }

    if group == "team_def":
        return {
            "sack":            g("def_sacks"),
            "interception":    g("def_interceptions"),
            "fumble_recovery": g("def_fumbles"),
            "td":              g("def_tds"),
            "safety":          g("def_safeties"),
            "block_kick":      g("def_punt_blocks") + g("def_pat_blocks") + g("def_fg_blocks"),
            "return_td":       g("special_teams_tds"),
            "points_allowed":  g("points_allowed"),
        }

    return {}


# ---------------------------------------------------------------------------
# Scoring API
# ---------------------------------------------------------------------------

def score_player_week(
    season: int,
    week: int,
    player_name: str | None = None,
    player_id: str | None = None,
) -> dict:
    """Return fantasy points for an individual player (offense/kicker/IDP) in one week.

    Args:
        season:      NFL season year (e.g. 2026).
        week:        Regular-season week number (1-18).
        player_name: Partial or full display name (case-insensitive substring match).
        player_id:   Exact nflverse gsis_id (preferred for disambiguation).

    Returns:
        dict with keys: player_name, position, team, season, week, stats, points.
        On no match: dict with 'error' key.
    """
    if not player_name and not player_id:
        raise ValueError("Provide player_name or player_id")

    from scoring import score as compute_score, load_league

    league = load_league()
    df = player_stats([season])
    week_df = df.filter((pl.col("season") == season) & (pl.col("week") == week))

    if player_id:
        rows = week_df.filter(pl.col("player_id") == player_id)
    else:
        rows = week_df.filter(
            pl.col("player_display_name")
            .str.to_lowercase()
            .str.contains(player_name.lower())
        )

    if len(rows) == 0:
        label = player_id or player_name
        return {"error": f"No stats found for '{label}' in {season} week {week}"}

    if len(rows) > 1:
        names = rows["player_display_name"].to_list()
        return {
            "error": f"Ambiguous name '{player_name}' matched {names}. Use player_id."
        }

    row = rows.row(0, named=True)
    position = row.get("position") or ""

    scoring_stats = to_scoring_stats(row, position)
    try:
        pts = compute_score(scoring_stats, position, league)
    except KeyError:
        pts = 0.0

    return {
        "player_name": row.get("player_display_name", player_name),
        "player_id":   row.get("player_id"),
        "position":    position,
        "team":        row.get("team", ""),
        "opponent":    row.get("opponent_team", ""),
        "season":      season,
        "week":        week,
        "stats":       scoring_stats,
        "points":      round(pts, 2),
    }


def score_team_def_week(season: int, week: int, team_abbr: str) -> dict:
    """Return fantasy points for a team defense in one week.

    Args:
        season:     NFL season year.
        week:       Regular-season week number.
        team_abbr:  Team abbreviation as used in nflverse (e.g. 'DAL', 'KC').
    """
    from scoring import score as compute_score, load_league

    league = load_league()
    df = team_def_stats([season])

    row_df = df.filter(
        (pl.col("season") == season)
        & (pl.col("week") == week)
        & (pl.col("team") == team_abbr.upper())
    )

    if len(row_df) == 0:
        return {"error": f"No DEF data for {team_abbr} in {season} week {week}"}

    row = row_df.row(0, named=True)
    scoring_stats = to_scoring_stats(row, "DEF")
    pts = compute_score(scoring_stats, "DEF", league)

    return {
        "team":           team_abbr.upper(),
        "opponent":       row.get("opponent_team", ""),
        "season":         season,
        "week":           week,
        "stats":          scoring_stats,
        "points":         round(pts, 2),
        "points_allowed": scoring_stats.get("points_allowed"),
    }


# ---------------------------------------------------------------------------
# CLI  — python -m data.nflverse  <season> <week> <name>
#        python -m data.nflverse  <season> <week> --def <team>
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse, json

    parser = argparse.ArgumentParser(
        description="Score any player or team DEF for a past week."
    )
    parser.add_argument("season", type=int, help="NFL season year, e.g. 2026")
    parser.add_argument("week", type=int, help="Week number 1-18")
    parser.add_argument("player", nargs="?", help="Player name (partial match)")
    parser.add_argument("--def", dest="team_def", metavar="TEAM",
                        help="Score a team defense by abbreviation, e.g. DAL")
    parser.add_argument("--id", dest="player_id", help="Exact nflverse player_id")

    args = parser.parse_args()

    if args.team_def:
        result = score_team_def_week(args.season, args.week, args.team_def)
    else:
        result = score_player_week(
            args.season, args.week,
            player_name=args.player,
            player_id=args.player_id,
        )

    print(json.dumps(result, indent=2))
