"""Projection model v1 for the Euless Dragons league.

Algorithm (per player, per week):
  1. Pull last LOOKBACK regular-season games, sorted most-recent first.
  2. Exponentially-weighted average of each scoring-relevant stat column.
  3. Matchup adjustment (offense only): opponent's avg pts-allowed to that position
     vs league average → multiplicative factor, clamped to [0.70, 1.35].
  4. Score the projected stat line through scoring.py → raw projection.
  5. Injury/bye multiplier.
  6. Floor / ceiling from the 20th / 80th percentile of recent actual game scores
     (after matchup + injury scaling so the range reflects the real distribution).

Team DEF uses the same pipeline but:
  - points_allowed is replaced by the opponent's weighted-average points scored.
  - Floor/ceiling vary points_allowed by the low/high half of opponent recent scores.

FantasyPros sanity check:
  compare_to_fantasypros(projections, season, week) → list of discrepancy dicts.
  Flags players whose projected rank differs from FP's ECR by > 2 spots.
"""
from __future__ import annotations

import polars as pl
from pathlib import Path

from scoring import score, load_league, POSITION_GROUP
from data.nflverse import (
    player_stats, schedules, team_def_stats, teams as load_teams,
    to_scoring_stats, _save, _is_fresh, _load, _seasons_key,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LOOKBACK = 6        # weeks of history to use
DECAY    = 0.85     # per-week decay; most recent game gets weight 1.0 (normalised)

MATCHUP_MAX          = 1.35
MATCHUP_MIN          = 0.70
MATCHUP_MIN_SAMPLE   = 2   # minimum games before trusting a matchup factor

# Positions that get a matchup adjustment
_MATCHUP_POSITIONS = {'QB', 'RB', 'WR', 'TE'}

# Injury / availability multipliers
INJURY_FACTOR: dict[str, float] = {
    'active':       1.00,
    'questionable': 0.85,
    'doubtful':     0.40,
    'out':          0.00,
    'ir':           0.00,
}

# Sensible default projections when a player has no history (week 1 / new pickup)
_POSITION_DEFAULT: dict[str, float] = {
    'QB': 22.0, 'RB': 12.0, 'WR': 11.0, 'TE': 9.0,
    'K': 7.5, 'DEF': 9.0,
    'DL': 8.0, 'LB': 11.0, 'DB': 7.5,
}

# Nflverse columns used per scoring group (what we project via weighted average)
_OFFENSE_COLS = [
    'completions', 'passing_yards', 'passing_tds', 'passing_interceptions',
    'carries', 'rushing_yards', 'rushing_tds',
    'receptions', 'receiving_yards', 'receiving_tds',
    'fumbles_total', 'fumbles_lost_total', 'special_teams_tds',
    'punt_return_yards', 'kickoff_return_yards',
    'passing_2pt_conversions', 'rushing_2pt_conversions', 'receiving_2pt_conversions',
]
_KICKER_COLS = [
    'fg_made_0_19', 'fg_made_20_29', 'fg_made_30_39', 'fg_made_40_49',
    'fg_made_50_59', 'fg_made_60_',
    'fg_missed_0_19', 'fg_missed_20_29', 'fg_missed_30_39', 'fg_missed_40_49',
    'fg_missed_50_59', 'fg_missed_60_',
    'pat_made', 'pat_missed',
]
_IDP_COLS = [
    'def_tackles_solo', 'def_tackle_assists', 'def_sacks', 'def_interceptions',
    'def_fumbles_forced', 'def_fumbles', 'def_tds', 'def_safeties',
    'def_pass_defended', 'def_punt_blocks', 'def_pat_blocks', 'def_fg_blocks',
]
_DEF_COLS = _IDP_COLS + ['special_teams_tds']

_COLS_BY_GROUP: dict[str, list[str]] = {
    'offense':  _OFFENSE_COLS,
    'kicker':   _KICKER_COLS,
    'idp':      _IDP_COLS,
    'team_def': _DEF_COLS,
}

# FantasyPros position mapping: nflverse pos → FP pos label
_FP_POS: dict[str, str] = {
    'QB': 'QB', 'RB': 'RB', 'WR': 'WR', 'TE': 'TE',
    'K': 'K',
    'DEF': 'DST',
    'DL': 'DL', 'LB': 'LB', 'DB': 'DB',
}


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def _decay_weights(n: int) -> list[float]:
    w = [DECAY ** i for i in range(n)]
    s = sum(w)
    return [x / s for x in w]


def _fget(d: dict, k: str, default: float = 0.0) -> float:
    v = d.get(k)
    if v is None:
        return default
    try:
        f = float(v)
        return default if f != f else f  # NaN → default
    except (TypeError, ValueError):
        return default


def _wavg_stats(rows: list[dict], cols: list[str]) -> dict[str, float]:
    """Exponentially-weighted average of `cols` over `rows` (most-recent-first)."""
    rows = rows[:LOOKBACK]
    if not rows:
        return {c: 0.0 for c in cols}
    w = _decay_weights(len(rows))
    return {c: sum(_fget(r, c) * wi for r, wi in zip(rows, w)) for c in cols}


def _score_row(row: dict, position: str, league: dict) -> float:
    """Score a nflverse-format stat dict via scoring.py."""
    return score(to_scoring_stats(row, position), position, league)


# ---------------------------------------------------------------------------
# Matchup table
# ---------------------------------------------------------------------------

def _build_matchup_table(
    stats_df: pl.DataFrame, through_week: int
) -> dict[tuple[str, str], float]:
    """Build (position, defending_team) → matchup_factor.

    Uses fantasy_points_ppr as a directional proxy (good enough for v1).
    Clamped to [MATCHUP_MIN, MATCHUP_MAX].
    """
    past = stats_df.filter(
        (pl.col('week') < through_week) &
        (pl.col('season_type') == 'REG') &
        pl.col('opponent_team').is_not_null()
    )
    result: dict[tuple[str, str], float] = {}

    for pos in _MATCHUP_POSITIONS:
        pos_df = past.filter(pl.col('position') == pos)
        if len(pos_df) == 0:
            continue
        league_avg = pos_df['fantasy_points_ppr'].mean()
        if not league_avg or league_avg <= 0:
            continue

        grouped = (
            pos_df
            .group_by('opponent_team')
            .agg([
                pl.col('fantasy_points_ppr').mean().alias('avg'),
                pl.len().alias('n'),
            ])
        )
        for row in grouped.to_dicts():
            team = row.get('opponent_team')
            n    = row.get('n') or 0
            avg  = row.get('avg')
            if team is None or n < MATCHUP_MIN_SAMPLE or avg is None:
                continue
            raw = avg / league_avg
            result[(pos, team)] = max(MATCHUP_MIN, min(MATCHUP_MAX, raw))

    return result


# ---------------------------------------------------------------------------
# Schedule helpers
# ---------------------------------------------------------------------------

def _is_on_bye(team: str, week: int, sched_df: pl.DataFrame) -> bool:
    return len(
        sched_df.filter(
            (pl.col('week') == week) &
            ((pl.col('home_team') == team) | (pl.col('away_team') == team))
        )
    ) == 0


def _opp_scores(
    team: str, through_week: int, sched_df: pl.DataFrame
) -> list[float]:
    """Recent points scored by `team`, sorted most-recent-first."""
    rows = sched_df.to_dicts()
    out: list[tuple[int, float]] = []
    for r in rows:
        w = r.get('week')
        if w is None or w >= through_week:
            continue
        if r.get('home_team') == team and r.get('home_score') is not None:
            out.append((w, float(r['home_score'])))
        elif r.get('away_team') == team and r.get('away_score') is not None:
            out.append((w, float(r['away_score'])))
    out.sort(key=lambda x: -x[0])
    return [s for _, s in out[:LOOKBACK]]


def _weighted_pts(scores: list[float]) -> float:
    if not scores:
        return 21.5  # league-average default
    w = _decay_weights(len(scores))
    return sum(s * wi for s, wi in zip(scores, w))


# ---------------------------------------------------------------------------
# Floor / ceiling
# ---------------------------------------------------------------------------

def _floor_ceiling(pts: list[float]) -> tuple[float, float]:
    if not pts:
        return 0.0, 0.0
    s = sorted(pts)
    n = len(s)
    if n <= 2:
        return s[0], s[-1]
    return s[max(0, int(n * 0.20))], s[min(n - 1, int(n * 0.80))]


# ---------------------------------------------------------------------------
# Individual player projection
# ---------------------------------------------------------------------------

def _project_player(
    player_id: str,
    position: str,
    team: str,
    opponent: str,
    week: int,
    status: str,
    league: dict,
    stats_df: pl.DataFrame,
    sched_df: pl.DataFrame,
    matchup_table: dict[tuple[str, str], float],
) -> dict:
    group = POSITION_GROUP.get(position.upper(), 'offense')
    cols  = _COLS_BY_GROUP.get(group, _OFFENSE_COLS)

    on_bye = _is_on_bye(team, week, sched_df)
    inj    = INJURY_FACTOR.get(status.lower(), 1.0)

    if on_bye or inj == 0.0:
        return dict(
            projection=0.0, floor=0.0, ceiling=0.0,
            games_used=0, matchup_factor=1.0,
            injury_factor=inj, on_bye=on_bye, confidence='low',
        )

    # History: most recent regular-season games before this week.
    # Deduplicate by week (nflverse can produce duplicate rows for mid-season
    # transactions); keep the first row per week after sorting descending so
    # we always use the most recent entry for a given week.
    hist = (
        stats_df
        .filter(
            (pl.col('player_id') == player_id) &
            (pl.col('week') < week) &
            (pl.col('season_type') == 'REG')
        )
        .sort('week', descending=True)
        .unique(subset=['week'], keep='first')
        .sort('week', descending=True)
        .to_dicts()
    )
    n_games = min(len(hist), LOOKBACK)

    if n_games == 0:
        default = _POSITION_DEFAULT.get(position.upper(), 10.0) * inj
        return dict(
            projection=round(default, 2),
            floor=round(default * 0.5, 2),
            ceiling=round(default * 1.8, 2),
            games_used=0, matchup_factor=1.0,
            injury_factor=inj, on_bye=False, confidence='low',
        )

    # Matchup factor (offense only)
    mf = 1.0
    if position.upper() in _MATCHUP_POSITIONS:
        mf = matchup_table.get((position.upper(), opponent), 1.0)

    # Weighted average stats, scaled by matchup
    avg = _wavg_stats(hist, cols)
    adj = {k: v * mf for k, v in avg.items()}

    raw_proj = _score_row(adj, position, league)

    # Floor/ceiling from actual past game scores (also scaled by matchup factor)
    recent_pts = [_score_row(r, position, league) * mf for r in hist[:LOOKBACK]]
    floor_pt, ceil_pt = _floor_ceiling(recent_pts)

    confidence = 'high' if n_games >= 5 else 'medium' if n_games >= 3 else 'low'

    return dict(
        projection=    round(raw_proj * inj, 2),
        floor=         round(floor_pt * inj, 2),
        ceiling=       round(ceil_pt  * inj, 2),
        games_used=    n_games,
        matchup_factor=round(mf, 3),
        injury_factor= inj,
        on_bye=        False,
        confidence=    confidence,
    )


# ---------------------------------------------------------------------------
# Team DEF projection
# ---------------------------------------------------------------------------

def _project_team_def(
    team: str,
    opponent: str,
    week: int,
    league: dict,
    def_stats_df: pl.DataFrame,
    sched_df: pl.DataFrame,
) -> dict:
    on_bye = _is_on_bye(team, week, sched_df)

    hist = (
        def_stats_df
        .filter(
            (pl.col('team') == team) &
            (pl.col('week') < week) &
            (pl.col('season_type') == 'REG')
        )
        .sort('week', descending=True)
        .unique(subset=['week'], keep='first')
        .sort('week', descending=True)
        .to_dicts()
    )
    n_games = min(len(hist), LOOKBACK)

    if on_bye:
        return dict(
            projection=0.0, floor=0.0, ceiling=0.0,
            games_used=n_games, matchup_factor=1.0,
            injury_factor=1.0, on_bye=True, confidence='low',
        )

    # Opponent's projected points scored = our expected points_allowed
    opp_recent = _opp_scores(opponent, week, sched_df)
    proj_pa    = _weighted_pts(opp_recent)

    if n_games == 0:
        default = _POSITION_DEFAULT.get('DEF', 9.0)
        return dict(
            projection=round(default, 2),
            floor=round(default * 0.4, 2),
            ceiling=round(default * 1.8, 2),
            games_used=0, matchup_factor=1.0,
            injury_factor=1.0, on_bye=False, confidence='low',
        )

    avg = _wavg_stats(hist, _DEF_COLS)

    # Central projection
    avg_with_pa = {**avg, 'points_allowed': proj_pa}
    raw_proj    = _score_row(avg_with_pa, 'DEF', league)

    # Floor: opponent scores their recent high → more points allowed → worse score
    # Ceiling: opponent scores their recent low → fewer points allowed → better score
    if opp_recent:
        half = max(1, len(opp_recent) // 2)
        pa_high = sum(sorted(opp_recent)[-half:]) / half   # opponent high games
        pa_low  = sum(sorted(opp_recent)[:half])  / half   # opponent low games
    else:
        pa_high = proj_pa + 10
        pa_low  = max(0.0, proj_pa - 10)

    floor_pt = _score_row({**avg, 'points_allowed': pa_high}, 'DEF', league)
    ceil_pt  = _score_row({**avg, 'points_allowed': pa_low},  'DEF', league)

    confidence = 'high' if n_games >= 5 else 'medium' if n_games >= 3 else 'low'

    return dict(
        projection=     round(raw_proj,  2),
        floor=          round(floor_pt,  2),
        ceiling=        round(ceil_pt,   2),
        games_used=     n_games,
        matchup_factor= round(proj_pa,   1),  # repurpose field: shows projected PA
        injury_factor=  1.0,
        on_bye=         False,
        confidence=     confidence,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def project_roster(roster: list[dict], season: int, week: int) -> list[dict]:
    """Add projection, floor, ceiling, confidence to every player in roster.

    Overwrites 'projected_points' with model estimate.
    Adds: floor, ceiling, games_used, matchup_factor, confidence, on_bye.

    Args:
        roster:  List of player dicts (see sources/base.py schema).
        season:  NFL season year.
        week:    The week being projected (upcoming).
    """
    league = load_league()

    stats_df     = player_stats([season])
    sched_df     = schedules([season])
    def_stats_df = team_def_stats([season])

    matchup_table = _build_matchup_table(stats_df, week)

    results: list[dict] = []
    for p in roster:
        pos    = p.get('position', '')
        team   = p.get('team', '')
        opp    = p.get('opponent', '')
        status = p.get('status', 'active')

        if pos.upper() == 'DEF':
            proj = _project_team_def(
                team=team, opponent=opp, week=week,
                league=league, def_stats_df=def_stats_df, sched_df=sched_df,
            )
        else:
            proj = _project_player(
                player_id=p.get('player_id', ''),
                position=pos, team=team, opponent=opp,
                week=week, status=status, league=league,
                stats_df=stats_df, sched_df=sched_df,
                matchup_table=matchup_table,
            )

        # If Yahoo supplied its own projection, use that as the displayed value
        # (it reflects their injury/news-aware forecast). Still apply our
        # injury/bye multiplier so OUT/IR players correctly show 0.
        # Fall back to our model when Yahoo's value is 0 (new player, FA, ManualSource).
        yahoo_proj = float(p.get('yahoo_projected') or 0.0)
        inj_mult   = proj['injury_factor']
        on_bye_flag = proj['on_bye']

        if yahoo_proj > 0 and not on_bye_flag:
            display_proj = round(yahoo_proj * inj_mult, 2)
        else:
            display_proj = proj['projection']

        results.append({
            **p,
            'projected_points': display_proj,
            'floor':            proj['floor'],
            'ceiling':          proj['ceiling'],
            'games_used':       proj['games_used'],
            'matchup_factor':   proj['matchup_factor'],
            'confidence':       proj['confidence'],
            'on_bye':           on_bye_flag,
        })

    return results


# ---------------------------------------------------------------------------
# FantasyPros sanity check
# ---------------------------------------------------------------------------

def _fp_rankings(season: int) -> pl.DataFrame:
    """Load + cache weekly FantasyPros ECR rankings."""
    key = f'fp_rankings_{season}'
    if not _is_fresh(key):
        import nflreadpy as nfl
        df = nfl.load_ff_rankings()
        _save(key, df)
    return _load(key)


def compare_to_fantasypros(
    projections: list[dict],
    season: int,
    threshold: int = 3,
) -> list[dict]:
    """Compare projected rank order to FantasyPros ECR for each position.

    Returns a list of discrepancy dicts where |my_rank - ecr_rank| > threshold.
    Useful for spotting outliers in the projection model.

    Args:
        projections: Output of project_roster().
        season:      Season year (for caching the right rankings file).
        threshold:   Rank-order difference that counts as a discrepancy.
    """
    try:
        fp = _fp_rankings(season)
        weekly = fp.filter(pl.col('page_type').str.starts_with('weekly'))
    except Exception:
        return []

    discrepancies: list[dict] = []

    # Group by position
    by_pos: dict[str, list[dict]] = {}
    for p in projections:
        pos = p.get('position', '').upper()
        by_pos.setdefault(pos, []).append(p)

    for pos, players in by_pos.items():
        fp_pos = _FP_POS.get(pos)
        if fp_pos is None:
            continue

        fp_pos_df = weekly.filter(pl.col('pos') == fp_pos).sort('ecr')
        fp_names  = [r['player'] for r in fp_pos_df.to_dicts()]

        # My rank = sort by projected_points descending
        my_sorted = sorted(players, key=lambda p: p.get('projected_points', 0), reverse=True)

        for my_rank, player in enumerate(my_sorted, start=1):
            name = player.get('player_name', '')
            # Find in FP list (partial name match)
            fp_rank = None
            for i, fp_name in enumerate(fp_names, start=1):
                last = name.split()[-1] if name else ''
                if last and last.lower() in fp_name.lower():
                    fp_rank = i
                    break

            if fp_rank is None:
                continue

            diff = abs(my_rank - fp_rank)
            if diff > threshold:
                discrepancies.append({
                    'player_name':   name,
                    'position':      pos,
                    'my_rank':       my_rank,
                    'fp_rank':       fp_rank,
                    'rank_diff':     diff,
                    'my_projection': player.get('projected_points'),
                })

    return sorted(discrepancies, key=lambda d: -d['rank_diff'])


# ---------------------------------------------------------------------------
# CLI  — python -m projections  <season> <week>  [--compare]
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    import argparse, json, sys

    sys.path.insert(0, str(Path(__file__).parent))

    parser = argparse.ArgumentParser(description='Project a roster for a given week.')
    parser.add_argument('season', type=int)
    parser.add_argument('week',   type=int)
    parser.add_argument('--roster', default='data/sample_roster.json',
                        help='Path to roster JSON')
    parser.add_argument('--compare', action='store_true',
                        help='Show FantasyPros comparison')
    args = parser.parse_args()

    from sources.manual import ManualSource
    source  = ManualSource(args.roster)
    roster  = source.get_roster()
    results = project_roster(roster, args.season, args.week)

    print(f'\n=== Projections — Week {args.week}, {args.season} ===\n')
    print(f'{"Player":<26} {"Pos":<5} {"Proj":>6} {"Floor":>6} {"Ceiling":>7} '
          f'{"Conf":<7} {"Gms":>4} {"MF":>5}')
    print('─' * 72)
    for p in sorted(results, key=lambda x: x.get('projected_points', 0), reverse=True):
        mf = p.get('matchup_factor', 1.0)
        mf_str = f'{mf:.2f}' if p.get('position') != 'DEF' else f'PA≈{mf:.0f}'
        bye_flag = ' BYE' if p.get('on_bye') else ''
        print(
            f"{p['player_name']:<26} {p.get('position',''):<5} "
            f"{p.get('projected_points', 0):>6.1f} "
            f"{p.get('floor', 0):>6.1f} "
            f"{p.get('ceiling', 0):>7.1f} "
            f"{p.get('confidence','?'):<7} "
            f"{p.get('games_used', 0):>4} "
            f"{mf_str:>7}"
            f"{bye_flag}"
        )

    if args.compare:
        disc = compare_to_fantasypros(results, args.season)
        if disc:
            print('\n=== FantasyPros Discrepancies (rank diff > 3) ===\n')
            for d in disc:
                print(
                    f"  {d['player_name']:<25} {d['position']:<5} "
                    f"my #{d['my_rank']} vs FP #{d['fp_rank']} "
                    f"(diff {d['rank_diff']:+d})  proj={d['my_projection']:.1f}"
                )
        else:
            print('\n✓ No major rank discrepancies vs FantasyPros.')
