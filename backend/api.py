"""FastAPI backend for the Euless Dragons lineup optimizer.

Run from backend/:
    uvicorn api:app --reload --port 8000

For phone access on local network:
    uvicorn api:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import nflreadpy as nfl
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import data.nflverse as nflverse
from backtest import compute_backtest
from optimizer import optimize
from projections import project_roster
from scoring import POSITION_GROUP
from sources.manual import ManualSource

load_dotenv()

app = FastAPI(title="Euless Dragons Lineup API", version="0.1.0")

# ---------------------------------------------------------------------------
# Simple TTL response cache — avoids re-hitting Yahoo on every page switch
# ---------------------------------------------------------------------------
_RESP_CACHE: dict[str, tuple[float, Any]] = {}

def _cached(key: str, ttl: int, fn) -> Any:
    """Return cached result if fresh, otherwise call fn(), cache, and return."""
    entry = _RESP_CACHE.get(key)
    if entry and (time.time() - entry[0]) < ttl:
        return entry[1]
    result = fn()
    _RESP_CACHE[key] = (time.time(), result)
    return result

def _bust(prefix: str) -> None:
    """Invalidate all cache entries whose key starts with prefix."""
    for k in list(_RESP_CACHE):
        if k.startswith(prefix):
            del _RESP_CACHE[k]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_PATH = Path(__file__).parent / "data" / "sample_roster.json"

_SOURCE_TYPE = os.environ.get("SOURCE", "manual").lower()
if _SOURCE_TYPE == "yahoo":
    from sources.yahoo_source import YahooSource
    _source: ManualSource | YahooSource = YahooSource()
else:
    _source = ManualSource(DATA_PATH)


# ---------------------------------------------------------------------------
# Enrichment: merge headshots + team branding from nflverse
# ---------------------------------------------------------------------------

def _week_schedule_maps(season: int, week: int) -> tuple[dict[str, str], dict[str, str]]:
    """Return (game_status_map, opponent_map) for every team in the given week.

    game_status strings:
      - Played:   "Final (W) 27-24 vs HOU"  or  "Final (L) 10-30 @ MIN"
      - Upcoming: "Sun 1:00PM vs DAL"        or  "Thu 8:20PM @ SF"
    opponent_map: {team_abbr: opponent_abbr}
    """
    import polars as pl

    _DAY = {'Sunday': 'Sun', 'Monday': 'Mon', 'Thursday': 'Thu',
            'Saturday': 'Sat', 'Friday': 'Fri', 'Tuesday': 'Tue', 'Wednesday': 'Wed'}

    sched = nflverse.schedules([season])
    rows = sched.filter(
        (pl.col("week") == week) & (pl.col("game_type") == "REG")
    ).to_dicts()

    game_status: dict[str, str] = {}
    opp_map:     dict[str, str] = {}

    for r in rows:
        h, a = r.get("home_team", ""), r.get("away_team", "")
        hs, as_ = r.get("home_score"), r.get("away_score")
        weekday  = r.get("weekday", "") or ""
        gametime = r.get("gametime", "") or ""

        if h and a:
            opp_map[h] = a
            opp_map[a] = h

        if hs is not None and as_ is not None:
            for team, opp, my_s, opp_s, is_home in [
                (h, a, hs, as_, True), (a, h, as_, hs, False)
            ]:
                wl = "W" if my_s > opp_s else ("L" if my_s < opp_s else "T")
                loc = "vs" if is_home else "@"
                game_status[team] = f"Final ({wl}) {int(my_s)}-{int(opp_s)} {loc} {opp}"
        else:
            day = _DAY.get(weekday, weekday[:3]) if weekday else ""
            time_str = ""
            if gametime:
                try:
                    h_t, m_t = map(int, gametime.split(":"))
                    suffix = "PM" if h_t >= 12 else "AM"
                    h12 = h_t % 12 or 12
                    time_str = f"{h12}:{m_t:02d}{suffix}"
                except Exception:
                    time_str = gametime
            for team, opp, is_home in [(h, a, True), (a, h, False)]:
                loc = "vs" if is_home else "@"
                game_status[team] = f"{day} {time_str} {loc} {opp}".strip()

    return game_status, opp_map


def _enrich(players: list[dict], season: int, week: int) -> list[dict]:
    """Add headshot_url, team branding, game_status, and week-correct opponent to each player."""
    stats_df = nflverse.player_stats([season])
    headshots: dict[str, str | None] = {
        row["player_id"]: row.get("headshot_url")
        for row in stats_df.unique(subset=["player_id"]).to_dicts()
    }

    teams_df = nflverse.teams()
    team_info: dict[str, dict] = {
        row["team_abbr"]: row for row in teams_df.to_dicts()
    }

    game_status, opp_map = _week_schedule_maps(season, week)

    enriched = []
    for p in players:
        team = p.get("team", "")
        t = team_info.get(team, {})
        # Override opponent from the schedule so it's always correct for the selected week.
        # Teams on bye won't appear in opp_map; keep existing value (blank) in that case.
        opponent = opp_map.get(team) or p.get("opponent", "")
        enriched.append({
            **p,
            "opponent":      opponent,
            "headshot_url":  headshots.get(p["player_id"]) or p.get("headshot_url"),
            "team_logo":     t.get("team_logo_espn"),
            "team_color":    t.get("team_color"),
            "team_color2":   t.get("team_color2"),
            "team_wordmark": t.get("team_wordmark"),
            "game_status":   game_status.get(team, ""),
        })
    return enriched


# ---------------------------------------------------------------------------
# Shared league context injected into every AI prompt
# ---------------------------------------------------------------------------
_LEAGUE_RULES = (
    "League rules (PPR scoring, 12-man roster: 9 starters + 3 bench):\n"
    "  Required starting lineup — you must always field a COMPLETE roster:\n"
    "    • 1 QB\n"
    "    • 2 RB\n"
    "    • 2 WR\n"
    "    • 1 TE\n"
    "    • 1 K  (kicker)\n"
    "    • 1 DEF (team defense/special teams)\n"
    "    • 1 D  (IDP — must be DL, LB, or DB; no FLEX slot)\n"
    "  Bench: 3 spots — used to stash handcuffs, bye-week covers, or speculative adds.\n"
    "  Critical constraint: if a player is on bye, injured (OUT/IR/Doubtful), or being dropped,\n"
    "  a viable replacement at that exact position must exist on the bench or in free agency\n"
    "  before recommending the move. Never leave a lineup slot empty.\n"
    "  When the bench is full (3 players), any add requires a drop.\n"
    "  Depth chart rule: players marked 'BACKUP #2+' are NFL backups — do NOT recommend\n"
    "  adding a backup unless their starter is confirmed OUT/IR/Doubtful. Always prefer\n"
    "  NFL starters or players without a backup flag."
)

# ---------------------------------------------------------------------------
# Context helpers for AI prompts
# ---------------------------------------------------------------------------

def _build_depth_lookup(season: int) -> dict[str, int]:
    """Return {gsis_id: depth_rank} where 1 = NFL starter, 2+ = backup.

    Uses the most recent depth chart snapshot. For players who appear in
    multiple position slots (e.g. WR who also returns kicks), we take the
    best (lowest) rank across all slots.
    """
    import polars as pl

    df = nflverse.depth_charts([season])
    if df.is_empty():
        return {}

    # Aggregate: per player, take their best (lowest) pos_rank across all slots
    best = (
        df
        .filter(pl.col("gsis_id").is_not_null() & (pl.col("gsis_id") != ""))
        .group_by("gsis_id")
        .agg(pl.col("pos_rank").min().alias("depth_rank"))
    )
    return {row["gsis_id"]: row["depth_rank"] for row in best.to_dicts()}


def _matchup_label(factor: float, pos: str) -> str:
    """Convert matchup factor to a human-readable label."""
    pct  = (factor - 1.0) * 100
    sign = "+" if pct >= 0 else ""
    if factor >= 1.20:
        return f"great matchup ({sign}{pct:.0f}% pts allowed vs {pos})"
    elif factor >= 1.10:
        return f"good matchup ({sign}{pct:.0f}% vs {pos})"
    elif factor >= 0.90:
        return f"avg matchup ({sign}{pct:.0f}% vs {pos})"
    elif factor >= 0.80:
        return f"tough matchup ({sign}{pct:.0f}% vs {pos})"
    else:
        return f"very tough matchup ({sign}{pct:.0f}% vs {pos})"


def _weather_str(team: str, week: int, sched_df) -> str:
    """Short weather / venue string for a team's game this week."""
    import polars as pl
    rows = sched_df.filter(
        (pl.col("week") == week) &
        ((pl.col("home_team") == team) | (pl.col("away_team") == team))
    ).to_dicts()
    if not rows:
        return ""
    r    = rows[0]
    roof = (r.get("roof") or "").lower()
    if roof in ("dome", "closed", "retractable"):
        return "dome (weather N/A)"
    parts: list[str] = []
    try:
        temp = r.get("temp")
        if temp is not None:
            parts.append(f"{int(float(temp))}°F")
    except (TypeError, ValueError):
        pass
    try:
        wind = r.get("wind")
        if wind is not None:
            w = int(float(wind))
            if w >= 10:
                parts.append(f"{w}mph wind")
    except (TypeError, ValueError):
        pass
    desc = (r.get("weather") or "").strip()
    if desc and not parts:
        parts.append(desc[:40])
    return ", ".join(parts) if parts else "outdoor"


def _build_recent_scores(stats_df, week: int, league: dict, n: int = 4) -> dict:
    """Pre-compute last n game fantasy scores for every player keyed by player_id."""
    import polars as pl
    from scoring import score as _score
    from data.nflverse import to_scoring_stats

    recent = (
        stats_df
        .filter(
            (pl.col("week") >= max(1, week - n - 1)) &
            (pl.col("week") < week) &
            (pl.col("season_type") == "REG")
        )
        .sort("week", descending=True)
        .to_dicts()
    )
    out: dict[str, list[float]] = {}
    for row in recent:
        pid = row.get("player_id") or ""
        if not pid or len(out.get(pid, [])) >= n:
            continue
        pos = row.get("position") or ""
        try:
            pts = _score(to_scoring_stats(row, pos), pos, league)
            out.setdefault(pid, []).append(round(pts, 1))
        except Exception:
            pass
    return out


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

# Cache TTLs (seconds). Past weeks are immutable so they get a long TTL.
_TTL_CURRENT = 180   # 3 min  — live/current week data
_TTL_PAST    = 3600  # 1 hr   — past weeks never change
_TTL_WAIVERS = 300   # 5 min  — waiver wire

def _ttl_for_week(week: int, current_week: int) -> int:
    return _TTL_PAST if week < current_week else _TTL_CURRENT


@app.get("/api/lineup")
def get_lineup(week: int | None = None):
    """Optimized starting lineup for the current week."""
    _source._reload()
    season, current_week = _source.get_season_week()
    week = week or current_week

    def _build():
        roster    = _source.get_roster()
        enriched  = _enrich(roster, season, week)
        projected = project_roster(enriched, season, week)
        result    = optimize(projected)
        return {
            "season":          season,
            "week":            week,
            "total_projected": result["total_projected"],
            "starters":        result["starters"],
            "bench":           result["bench"],
            "close_calls": [
                {"slot": cc["slot"], "starter": cc["starter"],
                 "next_best": cc["next_best"], "margin": cc["margin"]}
                for cc in result["close_calls"]
            ],
            "warnings": result["warnings"],
            "matchup":  _source.get_matchup(),
        }

    return _cached(f"lineup_{season}_{week}", _ttl_for_week(week, current_week), _build)


@app.get("/api/roster")
def get_roster(week: int | None = None):
    """All roster players with projections + which ones are starting."""
    _source._reload()
    season, current_week = _source.get_season_week()
    week = week or current_week

    def _build():
        roster    = _source.get_roster()
        enriched  = _enrich(roster, season, week)
        projected = project_roster(enriched, season, week)
        opt       = optimize(projected)
        starter_ids = {
            p["player_id"]
            for players in opt["starters"].values()
            for p in players
        }
        return {
            "season":      season,
            "week":        week,
            "players":     projected,
            "starter_ids": list(starter_ids),
            "matchup":     _source.get_matchup(),
        }

    return _cached(f"roster_{season}_{week}", _ttl_for_week(week, current_week), _build)


@app.get("/api/waivers")
def get_waivers():
    """Free-agent add/drop recommendations ranked by projected gain."""
    # Check cache before touching Yahoo at all
    # Use a fixed key — waivers is always current week
    cache_key = "waivers_current"
    entry = _RESP_CACHE.get(cache_key)
    if entry and (time.time() - entry[0]) < _TTL_WAIVERS:
        return entry[1]

    _source._reload()
    season, week = _source.get_season_week()

    # Enrich + project the current roster; run optimizer to find bench
    roster    = _source.get_roster()
    ros_proj  = project_roster(_enrich(roster, season, week), season, week)
    opt       = optimize(ros_proj)
    bench     = opt["bench"]

    # Enrich + project free agents
    fas     = _source.get_free_agents()
    if not fas:
        return {"season": season, "week": week, "recommendations": []}
    fa_proj = project_roster(_enrich(fas, season, week), season, week)

    def _drop_candidate(fa: dict) -> dict | None:
        fa_pos   = fa.get("position", "").upper()
        fa_group = POSITION_GROUP.get(fa_pos, "offense")
        same_pos = [p for p in bench if p.get("position", "").upper() == fa_pos]
        if same_pos:
            return min(same_pos, key=lambda p: p.get("projected_points", 0))
        same_grp = [
            p for p in bench
            if POSITION_GROUP.get(p.get("position", "").upper(), "offense") == fa_group
        ]
        if same_grp:
            return min(same_grp, key=lambda p: p.get("projected_points", 0))
        return min(bench, key=lambda p: p.get("projected_points", 0)) if bench else None

    recs = []
    for fa in fa_proj:
        drop = _drop_candidate(fa)
        gain = round(
            (fa.get("projected_points") or 0) - (drop.get("projected_points") or 0 if drop else 0),
            2,
        )
        recs.append({"add": fa, "drop": drop, "gain": gain})

    recs.sort(key=lambda r: -r["gain"])
    result = {"season": season, "week": week, "recommendations": recs}
    _RESP_CACHE[cache_key] = (time.time(), result)
    return result


@app.get("/api/assistant")
def get_assistant(week: int | None = None):
    """AI-powered add/drop recommendations via Claude Haiku."""
    import json
    import anthropic as _anthropic

    _source._reload()
    season, current_week = _source.get_season_week()
    week = week or current_week

    roster   = _source.get_roster()
    ros_proj = project_roster(_enrich(roster, season, week), season, week)

    fas = _source.get_free_agents()
    if not fas:
        return {"season": season, "week": week, "summary": "No free agents available.", "recommendations": []}

    fa_proj = project_roster(_enrich(fas, season, week), season, week)
    # Sort: active players first (by projected pts), then injured/bye players last
    fa_proj.sort(key=lambda p: (
        1 if (p.get("on_bye") or p.get("status", "") in ("out", "ir", "doubtful")) else 0,
        -(p.get("projected_points") or 0),
    ))

    fa_by_name     = {p["player_name"].lower(): p for p in fa_proj}
    roster_by_name = {p["player_name"].lower(): p for p in ros_proj}

    from scoring import load_league as _ll
    _league      = _ll()
    _stats_df    = nflverse.player_stats([season])
    _sched_df    = nflverse.schedules([season])
    _recent      = _build_recent_scores(_stats_df, week, _league)
    _depth       = _build_depth_lookup(season)

    def _fmt(p: dict) -> str:
        pts    = p.get("projected_points") or 0
        status = p.get("status", "")
        pos    = p.get("position", "")
        bye    = " [BYE]" if p.get("on_bye") else ""
        s_flag = f" [{status.upper()}]" if status and status not in ("active", "") else ""
        extras: list[str] = []
        # Depth chart
        depth_rank = _depth.get(p.get("player_id", ""), None)
        if depth_rank is not None and depth_rank > 1:
            extras.append(f"BACKUP #{depth_rank} on depth chart")
        # Matchup quality
        mf = p.get("matchup_factor", 1.0)
        if pos.upper() in ("QB", "RB", "WR", "TE") and abs(mf - 1.0) > 0.05:
            extras.append(_matchup_label(mf, pos))
        # Recent form
        scores = _recent.get(p.get("player_id", ""), [])
        if scores:
            extras.append(f"last {len(scores)} games: {', '.join(str(s) for s in scores)}")
        # Weather
        wx = _weather_str(p.get("team", ""), week, _sched_df)
        if wx:
            extras.append(f"wx: {wx}")
        base = f"{p['player_name']} ({pos}, {p.get('team', '?')}) {pts:.1f}pts{s_flag}{bye}"
        return base + (" — " + "; ".join(extras) if extras else "")

    roster_lines = "\n".join(f"  {_fmt(p)}" for p in ros_proj)
    # Send up to 60 FAs to Claude — covers all positions with active players first
    fa_lines     = "\n".join(f"  {_fmt(p)}" for p in fa_proj[:60])

    prompt = (
        f"You are a fantasy football analyst for the Euless Dragons, a private Yahoo league. "
        f"It is Week {week} of the {season} NFL season.\n\n"
        f"{_LEAGUE_RULES}\n\n"
        f"My current roster:\n{roster_lines}\n\n"
        f"Waiver wire / free agents available to pick up (complete list — all positions):\n{fa_lines}\n\n"
        f"Give me your top 3-5 add/drop recommendations. Prioritize moves that keep the lineup complete "
        f"(bye weeks, injuries) before pure point upgrades.\n\n"
        f"Respond ONLY with valid JSON (no markdown fences, no extra text):\n"
        f'{{\n'
        f'  "summary": "2-3 sentence overview of your waiver strategy this week",\n'
        f'  "recommendations": [\n'
        f'    {{\n'
        f'      "rank": 1,\n'
        f'      "add": "exact player name from free agents list",\n'
        f'      "drop": "exact player name from my roster",\n'
        f'      "gain": <number>,\n'
        f'      "reason": "1-2 sentence explanation"\n'
        f'    }}\n'
        f'  ]\n'
        f'}}'
    )

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not set in .env")

    client = _anthropic.Anthropic(api_key=api_key)
    msg    = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )

    text = msg.content[0].text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        end   = -1 if lines[-1].strip() == "```" else len(lines)
        text  = "\n".join(lines[1:end])

    try:
        ai = json.loads(text)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail=f"AI response parse error: {exc}\n\nRaw: {text[:300]}")

    def _find_player(name: str, lookup: dict) -> dict | None:
        key = name.lower()
        if key in lookup:
            return lookup[key]
        for k, v in lookup.items():
            if key in k or k in key:
                return v
        return None

    enriched_recs = []
    for rec in ai.get("recommendations", []):
        add_p  = _find_player(rec.get("add", ""),  fa_by_name)
        drop_p = _find_player(rec.get("drop", ""), roster_by_name)
        enriched_recs.append({
            "rank":   rec.get("rank", len(enriched_recs) + 1),
            "add":    add_p  or {"player_name": rec.get("add",  ""), "position": "", "team": ""},
            "drop":   drop_p or {"player_name": rec.get("drop", ""), "position": "", "team": ""},
            "gain":   rec.get("gain", 0),
            "reason": rec.get("reason", ""),
        })

    return {"season": season, "week": week, "summary": ai.get("summary", ""), "recommendations": enriched_recs}


# ---------------------------------------------------------------------------
# Pydantic models for chat request
# ---------------------------------------------------------------------------
from pydantic import BaseModel  # noqa: E402 — imported here to keep grouping

class _ChatMsg(BaseModel):
    role: str
    content: str

class _ChatRequest(BaseModel):
    messages: list[_ChatMsg]
    week: int | None = None


@app.post("/api/assistant/chat")
def post_assistant_chat(req: _ChatRequest):
    """Continue a conversation with the AI assistant, with full roster context injected."""
    import anthropic as _anthropic

    _source._reload()
    season, current_week = _source.get_season_week()
    week = req.week or current_week

    roster   = _source.get_roster()
    ros_proj = project_roster(_enrich(roster, season, week), season, week)

    fas = _source.get_free_agents()
    fa_proj: list[dict] = []
    if fas:
        fa_proj = project_roster(_enrich(fas, season, week), season, week)
        fa_proj.sort(key=lambda p: (
            1 if (p.get("on_bye") or p.get("status", "") in ("out", "ir", "doubtful")) else 0,
            -(p.get("projected_points") or 0),
        ))

    from scoring import load_league as _ll
    _league   = _ll()
    _stats_df = nflverse.player_stats([season])
    _sched_df = nflverse.schedules([season])
    _recent   = _build_recent_scores(_stats_df, week, _league)
    _depth    = _build_depth_lookup(season)

    def _fmt(p: dict) -> str:
        pts    = p.get("projected_points") or 0
        status = p.get("status", "")
        pos    = p.get("position", "")
        bye    = " [BYE]" if p.get("on_bye") else ""
        s_flag = f" [{status.upper()}]" if status and status not in ("active", "") else ""
        extras: list[str] = []
        depth_rank = _depth.get(p.get("player_id", ""), None)
        if depth_rank is not None and depth_rank > 1:
            extras.append(f"BACKUP #{depth_rank} on depth chart")
        mf = p.get("matchup_factor", 1.0)
        if pos.upper() in ("QB", "RB", "WR", "TE") and abs(mf - 1.0) > 0.05:
            extras.append(_matchup_label(mf, pos))
        scores = _recent.get(p.get("player_id", ""), [])
        if scores:
            extras.append(f"last {len(scores)} games: {', '.join(str(s) for s in scores)}")
        wx = _weather_str(p.get("team", ""), week, _sched_df)
        if wx:
            extras.append(f"wx: {wx}")
        base = f"{p['player_name']} ({pos}, {p.get('team','?')}) {pts:.1f}pts{s_flag}{bye}"
        return base + (" — " + "; ".join(extras) if extras else "")

    roster_lines = "\n".join(f"  {_fmt(p)}" for p in ros_proj)
    fa_lines     = "\n".join(f"  {_fmt(p)}" for p in fa_proj[:60])

    system_prompt = (
        f"You are a fantasy football analyst for the Euless Dragons, a private Yahoo league. "
        f"It is Week {week} of the {season} NFL season.\n\n"
        f"{_LEAGUE_RULES}\n\n"
        f"MY CURRENT ROSTER:\n{roster_lines}\n\n"
        f"WAIVER WIRE / FREE AGENTS AVAILABLE TO PICK UP (this is the complete list — all positions):\n{fa_lines}\n\n"
        f"IMPORTANT: The waiver wire list above IS your complete source of available players. "
        f"Do not say you lack access to waiver data — the full list is provided above. "
        f"If no players of a requested position appear in the list, say that position is thin on waivers this week. "
        f"Be concise and direct. Focus on actionable advice. "
        f"When recommending drops, prioritize players on bye weeks or with IR/OUT/Doubtful status. "
        f"Always confirm that dropping a player won't leave a lineup slot empty. "
        f"Always explain your reasoning briefly."
    )

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not set in .env")

    client = _anthropic.Anthropic(api_key=api_key)
    msg = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        system=system_prompt,
        messages=[{"role": m.role, "content": m.content} for m in req.messages],
    )

    return {"reply": msg.content[0].text.strip()}


@app.get("/api/backtest")
def get_backtest():
    """Week-by-week comparison of model lineup picks vs retroactive optimal."""
    _source._reload()
    season, week = _source.get_season_week()
    roster = _source.get_roster()
    return compute_backtest(roster, season, week)


@app.get("/api/matchup-players")
def get_matchup_players(week: int | None = None):
    """Both teams' player-level data for the given matchup week."""
    _source._reload()
    season, current_week = _source.get_season_week()
    week = week or current_week

    def _build():
        data     = _source.get_matchup_players(week)
        my_proj  = project_roster(_enrich(data["my_players"],       season, week), season, week)
        opp_proj = project_roster(_enrich(data["opponent_players"], season, week), season, week)
        return {
            "season":           season,
            "week":             week,
            "my_players":       my_proj,
            "opponent_players": opp_proj,
            "opponent_name":    data["opponent_name"],
            "matchup":          _source.get_matchup(),
        }

    return _cached(f"matchup_{season}_{week}", _ttl_for_week(week, current_week), _build)


@app.get("/api/team")
def get_team():
    """My fantasy team metadata: name, record, rank, manager."""
    return _cached("team", _TTL_CURRENT, lambda: (_source._reload() or _source.get_team_info()))


@app.get("/api/teams")
def get_teams():
    """All NFL team metadata (logos, colors, abbreviations)."""
    return _cached("nfl_teams", _TTL_PAST, lambda: nflverse.teams().to_dicts())


@app.get("/api/status")
def get_status():
    """App health and current NFL week."""
    return _cached("status", 60, lambda: {
        "current_season": nfl.get_current_season(),
        "current_week":   nfl.get_current_week(),
        "source":         _SOURCE_TYPE,
        "data_file":      str(DATA_PATH) if _SOURCE_TYPE == "manual" else None,
    })
