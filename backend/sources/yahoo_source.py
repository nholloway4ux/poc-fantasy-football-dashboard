"""YahooSource — fetches live roster, matchup, and free-agent data from Yahoo Fantasy Sports.

Implements the LeagueSource interface using the yfpy library (v17+).

One-time setup (must be run before starting the server):
    cd backend && python3 -m sources.yahoo_auth

This opens a browser for OAuth, saves a token to backend/private/oauth2.json, and
auto-refreshes on every subsequent call without any further user action.

To enable Yahoo mode, set SOURCE=yahoo in your .env file.

Requires in .env:
    YAHOO_CLIENT_ID=...
    YAHOO_CLIENT_SECRET=...
    YAHOO_LEAGUE_ID=703668      # optional, falls back to this default
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import polars as pl
from dotenv import load_dotenv
from yfpy import YahooFantasySportsQuery

import data.nflverse as nflverse
from .base import LeagueSource

load_dotenv()

logger = logging.getLogger(__name__)

# Default token storage (gitignored via backend/private/)
_TOKEN_FILE = Path(__file__).parent.parent / "private" / "oauth2.json"

# League ID (can be overridden via env var)
_LEAGUE_ID = os.environ.get("YAHOO_LEAGUE_ID", "703668")

# ---------------------------------------------------------------------------
# Team abbreviation normalisation: Yahoo → nflverse
# ---------------------------------------------------------------------------

# Yahoo uses different team codes in some cases. Map them to standard nflverse abbrs.
_YAHOO_TEAM_MAP: dict[str, str] = {
    "GBP": "GB",
    "KCC": "KC",
    "NOS": "NO",
    "SFO": "SF",
    "TBB": "TB",
    "NWE": "NE",
    "LVR": "LV",
    "JAX": "JAC",
    "WSH": "WAS",
    "LAR": "LA",
    "ARZ": "ARI",
    "CLV": "CLE",
    "HST": "HOU",
    "OAK": "LV",   # legacy - Raiders moved
}

# ---------------------------------------------------------------------------
# Position normalisation: Yahoo → our schema
# ---------------------------------------------------------------------------

_YAHOO_POS_MAP: dict[str, str] = {
    "D/ST": "DEF",
    "DST":  "DEF",
    "ST":   "DEF",
    "IDP_DL": "DL",
    "IDP_LB": "LB",
    "IDP_DB": "DB",
    "IDP":    "D",   # generic IDP flex
    "DEF":    "DEF", # pass-through
}

# ---------------------------------------------------------------------------
# Stats line builder
# ---------------------------------------------------------------------------

# Yahoo stat_id → human-readable label
_STAT_LABELS: dict[int, str] = {
    2:  'Comp',      4:  'Pass Yds', 5:  'Pass TD',  6:  'Int',
    8:  'Rush Att',  9:  'Rush Yds', 10: 'Rush TD',
    11: 'Rec',       12: 'Rec Yds',  13: 'Rec TD',   78: 'Tar',
    14: 'Ret Yds',   15: 'Ret TD',   17: 'Fum',
    22: 'FG',        24: 'XP',
    31: 'Pts Alwd',  32: 'Sacks',    33: 'Int',      55: 'D-TD',
    38: 'Tkl',       40: 'Sack',     41: 'PD',
}

# Preferred display order per position (most important stats first)
_STAT_ORDER: dict[str, list[int]] = {
    'QB':  [2, 4, 5, 6, 8, 9, 10],
    'RB':  [8, 9, 10, 78, 11, 12, 13],
    'WR':  [11, 12, 13, 78, 8, 9, 10],
    'TE':  [11, 12, 13, 78],
    'K':   [22, 24],
    'DEF': [31, 32, 33, 55],
    'D':   [38, 40, 41],
    'DL':  [38, 40, 41],
    'LB':  [38, 40, 41],
    'DB':  [38, 41, 40],
}

# Yahoo status abbreviation → our schema
_STATUS_MAP: dict[str, str] = {
    "Q":   "questionable",
    "D":   "doubtful",
    "O":   "out",
    "IR":  "ir",
    "PUP": "ir",
    "NA":  "ir",
    "SUSP": "out",
    "NFI": "ir",
}


# ---------------------------------------------------------------------------
# YahooSource
# ---------------------------------------------------------------------------

class YahooSource(LeagueSource):
    """Live data source backed by the Yahoo Fantasy Sports REST API.

    Args:
        token_file: Path to the OAuth2 token JSON file.
                    Created by `python3 -m sources.yahoo_auth`.
        league_id:  Yahoo league ID (default: 703668).
    """

    def __init__(
        self,
        token_file: Path = _TOKEN_FILE,
        league_id: str = _LEAGUE_ID,
    ) -> None:
        self._token_file = Path(token_file)
        self._league_id  = league_id
        # Per-request cache (cleared by _reload())
        self._cache: dict[str, Any] = {}
        # Lazy YahooFantasySportsQuery; rebuilt after each _reload()
        self._q: YahooFantasySportsQuery | None = None

    # ------------------------------------------------------------------
    # LeagueSource interface
    # ------------------------------------------------------------------

    def get_season_week(self) -> tuple[int, int]:
        if "season_week" not in self._cache:
            import nflreadpy as nfl
            game   = self._query.get_current_game_info()
            season = int(game.season or 0)
            week   = int(game.current_week or 0)
            # Yahoo sometimes returns current_week=0; fall back to nflreadpy
            if season == 0:
                season = nfl.get_current_season()
            if week == 0:
                week = nfl.get_current_week()
            self._cache["season_week"] = (season, week)
        return self._cache["season_week"]

    def get_roster(self) -> list[dict]:
        season, week = self.get_season_week()
        opp_map  = self._opponent_map(season, week)
        gsis_map = self._gsis_map(season)
        team_id  = self._my_team_id()
        players  = self._query.get_team_roster_player_info_by_week(team_id, "current")
        return [self._player_dict(p, opp_map, gsis_map) for p in players]

    # Yahoo position codes used in free-agent queries (maps our schema → Yahoo API codes)
    _INTERNAL_TO_YAHOO_POS: dict[str, list[str]] = {
        "QB":  ["QB"],
        "RB":  ["RB"],
        "WR":  ["WR"],
        "TE":  ["TE"],
        "K":   ["K"],
        "DEF": ["DEF"],
        "DL":  ["IDP_DL"],
        "LB":  ["IDP_LB"],
        "DB":  ["IDP_DB"],
        "D":   ["IDP_DL", "IDP_LB", "IDP_DB"],
    }
    # All positions queried when no filter is specified
    _ALL_FA_YAHOO_POSITIONS = ["QB", "RB", "WR", "TE", "K", "DEF", "IDP_DL", "IDP_LB", "IDP_DB"]

    def get_free_agents(self, position: str | None = None, max_per_position: int = 50) -> list[dict]:
        """Return available (not rostered) free agents, optionally filtered by position.

        Queries Yahoo by position and paginates (25 per page) up to max_per_position
        players per position. status=A = available in the league (not on any roster).
        """
        season, week = self.get_season_week()
        opp_map  = self._opponent_map(season, week)
        gsis_map = self._gsis_map(season)
        league_key = self._query.get_league_key()

        if position:
            yahoo_positions = self._INTERNAL_TO_YAHOO_POS.get(position.upper(), [position.upper()])
        else:
            yahoo_positions = self._ALL_FA_YAHOO_POSITIONS

        all_players: list[dict] = []
        seen_ids: set = set()

        for ypos in yahoo_positions:
            fetched = 0
            start   = 0
            while fetched < max_per_position:
                count = min(25, max_per_position - fetched)
                url = (
                    f"https://fantasysports.yahooapis.com/fantasy/v2/league/"
                    f"{league_key}/players;status=A;position={ypos}"
                    f";start={start};count={count}"
                )
                try:
                    raw = self._query.query(url, ["league", "players"])
                except Exception as e:
                    logger.warning("FA query failed pos=%s start=%d: %s", ypos, start, e)
                    break

                players = raw if isinstance(raw, list) else ([raw] if raw else [])
                if not players:
                    break

                for p in players:
                    pid = getattr(p, "player_id", None)
                    if pid and pid not in seen_ids:
                        seen_ids.add(pid)
                        all_players.append(self._player_dict(p, opp_map, gsis_map))

                fetched += len(players)
                if len(players) < count:
                    break  # Last page for this position
                start += count

        return all_players

    def get_matchup_players(self, week: int | None = None) -> dict:
        """Fetch both teams' rosters for the given matchup week (default: current)."""
        season, current_week = self.get_season_week()
        effective_week = week or current_week

        cache_key = f"matchup_players_{effective_week}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        opp_map  = self._opponent_map(season, effective_week)
        gsis_map = self._gsis_map(season)
        my_id    = self._my_team_id()

        sb = self._query.get_league_scoreboard_by_week(effective_week)
        opp_id   = None
        opp_name = "Opponent"
        for mu in (getattr(sb, "matchups", None) or []):
            teams = mu.teams if isinstance(mu.teams, list) else []
            my_t  = [t for t in teams if int(getattr(t, "team_id", -1)) == my_id]
            opp_t = [t for t in teams if int(getattr(t, "team_id", -1)) != my_id]
            if my_t and opp_t:
                opp_id = int(opp_t[0].team_id)
                raw_name = getattr(opp_t[0], "name", "Opponent")
                opp_name = raw_name.decode("utf-8", errors="replace") if isinstance(raw_name, bytes) else str(raw_name)
                break

        chosen = effective_week if effective_week != current_week else "current"

        my_players: list[dict] = []
        try:
            raw = self._query.get_team_roster_player_info_by_week(my_id, chosen)
            my_players = [self._player_dict(p, opp_map, gsis_map) for p in raw]
        except Exception as e:
            logger.warning(f"Could not fetch my roster for week {effective_week}: {e}")
            if not my_players:
                my_players = self.get_roster()

        opp_players: list[dict] = []
        if opp_id:
            try:
                raw = self._query.get_team_roster_player_info_by_week(opp_id, chosen)
                opp_players = [self._player_dict(p, opp_map, gsis_map) for p in raw]
            except Exception as e:
                logger.warning(f"Could not fetch opponent roster for week {effective_week}: {e}")

        result = {
            "my_players":       my_players,
            "opponent_players": opp_players,
            "opponent_name":    opp_name,
        }
        self._cache[cache_key] = result
        return result

    def get_team_info(self) -> dict:
        if "team_info" in self._cache:
            return self._cache["team_info"]

        team_id = self._my_team_id()

        # get_league_standings() returns a Standings object with a .teams list
        # that includes full record + points data
        standings_obj = self._query.get_league_standings()
        all_teams = getattr(standings_obj, "teams", []) or []
        total_teams = len(all_teams)

        my_team = next((t for t in all_teams if int(getattr(t, "team_id", -1)) == team_id), None)
        if not my_team:
            result = {
                "team_name": "My Team", "manager_name": "",
                "wins": 0, "losses": 0, "ties": 0,
                "rank": 0, "total_teams": total_teams, "points_for": 0.0,
            }
            self._cache["team_info"] = result
            return result

        name = my_team.name
        if isinstance(name, bytes):
            name = name.decode("utf-8", errors="replace")

        # Standings data lives in team_standings.outcome_totals
        ts      = getattr(my_team, "team_standings", None)
        ot      = getattr(ts, "outcome_totals", None) if ts else None
        wins    = int(getattr(ot, "wins",   0) or 0) if ot else int(getattr(my_team, "wins",   0) or 0)
        losses  = int(getattr(ot, "losses", 0) or 0) if ot else int(getattr(my_team, "losses", 0) or 0)
        ties    = int(getattr(ot, "ties",   0) or 0) if ot else int(getattr(my_team, "ties",   0) or 0)
        rank    = int(getattr(ts, "rank", 0) or 0) if ts else int(getattr(my_team, "rank", 0) or 0)
        pts_for = float(getattr(ts, "points_for", 0.0) or 0.0) if ts else float(getattr(my_team, "points_for", 0.0) or 0.0)

        # Manager name
        managers = getattr(my_team, "managers", None) or []
        if not isinstance(managers, list):
            managers = [managers]
        manager_name = ""
        for m in managers:
            if getattr(m, "is_current_login", 0):
                manager_name = str(getattr(m, "nickname", "") or getattr(m, "manager_id", "") or "")
                break
        if not manager_name and managers:
            m0 = managers[0]
            manager_name = str(getattr(m0, "nickname", "") or getattr(m0, "manager_id", "") or "")
        # Also try user_display_name on the team directly
        if not manager_name:
            manager_name = str(getattr(my_team, "user_display_name", "") or "")

        result = {
            "team_name":    str(name),
            "manager_name": manager_name,
            "wins":         wins,
            "losses":       losses,
            "ties":         ties,
            "rank":         rank,
            "total_teams":  total_teams,
            "points_for":   pts_for,
        }
        self._cache["team_info"] = result
        return result

    def get_matchup(self) -> dict:
        _, week = self.get_season_week()
        my_id   = self._my_team_id()
        sb      = self._query.get_league_scoreboard_by_week(week)
        for mu in (sb.matchups or []):
            teams = mu.teams if isinstance(mu.teams, list) else []
            my_teams  = [t for t in teams if t.team_id == my_id]
            opp_teams = [t for t in teams if t.team_id != my_id]
            if my_teams and opp_teams:
                opp = opp_teams[0]
                name = opp.name
                if isinstance(name, bytes):
                    name = name.decode("utf-8", errors="replace")
                return {
                    "opponent_name":      str(name),
                    "opponent_projected": float(opp.projected_points or 0.0),
                }
        return {"opponent_name": "Unknown", "opponent_projected": 0.0}

    # ------------------------------------------------------------------
    # Reload (called by api.py before each request)
    # ------------------------------------------------------------------

    _RELOAD_INTERVAL = 120  # seconds between full Yahoo session rebuilds

    def _reload(self) -> None:
        """Clear per-request cache and reset the yfpy query object.

        For YahooSource, rebuilding the OAuth session on every request costs
        2-4 seconds of network round-trips. We throttle to once per
        _RELOAD_INTERVAL so back-to-back page switches are fast.
        """
        import time as _time
        now = _time.time()
        last = getattr(self, "_last_reload", 0.0)
        if (now - last) < self._RELOAD_INTERVAL:
            return  # Reuse existing session and cache
        self._cache = {}
        self._q = None
        self._last_reload = now

    # ------------------------------------------------------------------
    # Internal: lazy query object
    # ------------------------------------------------------------------

    @property
    def _query(self) -> YahooFantasySportsQuery:
        if self._q is None:
            self._q = self._build_query()
        return self._q

    @_query.setter
    def _query(self, value: YahooFantasySportsQuery | None) -> None:
        self._q = value

    def _build_query(self) -> YahooFantasySportsQuery:
        """Create (or re-authenticate) the yfpy query object and save the refreshed token."""
        consumer_key    = os.environ.get("YAHOO_CLIENT_ID")
        consumer_secret = os.environ.get("YAHOO_CLIENT_SECRET")

        if not consumer_key or not consumer_secret:
            raise EnvironmentError(
                "YAHOO_CLIENT_ID and YAHOO_CLIENT_SECRET must be set in .env. "
                "See .env.example for instructions."
            )

        token = self._load_token()
        if token is None:
            raise FileNotFoundError(
                f"No Yahoo OAuth token found at {self._token_file}.\n"
                "Run the one-time auth setup:\n"
                "    cd backend && python3 -m sources.yahoo_auth\n"
                "Or set YAHOO_OAUTH_TOKEN env var with the JSON token contents."
            )

        q = YahooFantasySportsQuery(
            league_id=self._league_id,
            game_code="nfl",
            yahoo_consumer_key=consumer_key,
            yahoo_consumer_secret=consumer_secret,
            yahoo_access_token_json=token,
            env_var_fallback=False,
            browser_callback=False,   # no browser in server context
        )

        # Persist the (possibly refreshed) token
        self._save_token(q._yahoo_access_token_dict)
        return q

    # ------------------------------------------------------------------
    # Token helpers
    # ------------------------------------------------------------------

    def _load_token(self) -> dict | None:
        # 1. Try env var first (used in Cloud Run / production)
        env_token = os.environ.get("YAHOO_OAUTH_TOKEN")
        if env_token:
            try:
                return json.loads(env_token)
            except Exception as e:
                logger.warning(f"Could not parse YAHOO_OAUTH_TOKEN env var: {e}")
        # 2. Fall back to local file (used in development)
        if self._token_file.exists():
            try:
                return json.loads(self._token_file.read_text())
            except Exception as e:
                logger.warning(f"Could not load token file: {e}")
        return None

    def _save_token(self, token: dict) -> None:
        # Only write to file in development (file-based token)
        if not os.environ.get("YAHOO_OAUTH_TOKEN"):
            self._token_file.parent.mkdir(parents=True, exist_ok=True)
            self._token_file.write_text(json.dumps(token, indent=2))

    # ------------------------------------------------------------------
    # Internal: team ID detection
    # ------------------------------------------------------------------

    def _my_team_id(self) -> int:
        if "team_id" in self._cache:
            return self._cache["team_id"]

        teams = self._query.get_league_teams()
        for team in teams:
            managers = team.managers
            if not isinstance(managers, list):
                managers = [managers] if managers else []
            for m in managers:
                if getattr(m, "is_current_login", 0):
                    tid = int(team.team_id)
                    self._cache["team_id"] = tid
                    return tid

        # Fallback: env-var override
        env_team_id = os.environ.get("YAHOO_TEAM_ID")
        if env_team_id:
            tid = int(env_team_id)
            self._cache["team_id"] = tid
            return tid

        raise ValueError(
            "Could not detect my team in the league. "
            "Set YAHOO_TEAM_ID in .env as a fallback."
        )

    # ------------------------------------------------------------------
    # Internal: nflverse helpers (cached per reload)
    # ------------------------------------------------------------------

    def _opponent_map(self, season: int, week: int) -> dict[str, str]:
        """Build {team_abbr: opponent_abbr} for the current week using nflverse schedules."""
        key = "opp_map"
        if key not in self._cache:
            sched = nflverse.schedules([season])
            rows  = sched.filter(
                (pl.col("week") == week) & (pl.col("game_type") == "REG")
            ).to_dicts()
            m: dict[str, str] = {}
            for r in rows:
                h = r.get("home_team", "")
                a = r.get("away_team", "")
                if h and a:
                    m[h] = a
                    m[a] = h
            self._cache[key] = m
        return self._cache[key]

    def _gsis_map(self, season: int) -> dict[tuple[str, str], str]:
        """Build name/team → gsis_id lookup from nflverse player_stats.

        Stores two keys per player so Yahoo lookups have two chances to match:
          1. (full_display_name, team)  e.g. ("matthew stafford", "LAR")
          2. (last_name, team)          e.g. ("stafford", "LAR")  ← fallback

        Sorts descending by week before dedup so we always use the most recent team.
        """
        key = "gsis_map"
        if key not in self._cache:
            stats = nflverse.player_stats([season])
            deduped = (
                stats
                .sort("week", descending=True)
                .unique(subset=["player_id"], keep="first")
            )
            m: dict[tuple[str, str], str] = {}
            for row in deduped.to_dicts():
                pid  = row.get("player_id", "")
                name = (row.get("player_display_name", "") or row.get("player_name", "") or "").strip().lower()
                team = (row.get("recent_team", "") or row.get("team", "") or "").upper()
                if not pid or not name or not team:
                    continue
                # Primary key: full display name
                m[(name, team)] = pid
                # Fallback key: last name only (don't overwrite a full-name entry)
                last = name.split()[-1]
                if (last, team) not in m:
                    m[(last, team)] = pid
            self._cache[key] = m
        return self._cache[key]

    # ------------------------------------------------------------------
    # Internal: normalisation helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_stats_line(player, pos: str) -> str:
        """Decode Yahoo stat objects into a compact readable string, e.g. '17 Comp, 220 Pass Yds, TD, Int'."""
        stats_obj = getattr(player, 'stats', None) or []
        sv: dict[int, float] = {}
        for s in stats_obj:
            v = float(getattr(s, 'value', 0) or 0)
            if v > 0:
                sv[int(getattr(s, 'stat_id', -1))] = v

        if not sv:
            return ''

        order = _STAT_ORDER.get(pos, list(sv.keys()))
        # Include any non-zero stats not in the order list
        order = order + [k for k in sv if k not in order]

        parts: list[str] = []
        for sid in order:
            v = sv.get(sid)
            if not v:
                continue
            label = _STAT_LABELS.get(sid)
            if not label:
                continue
            # Show "TD" instead of "1 TD" for TDs/Ints
            if v == 1 and label in ('Pass TD', 'Rush TD', 'Rec TD', 'Ret TD', 'D-TD', 'Int'):
                parts.append(label)
            else:
                parts.append(f'{int(v) if v == int(v) else round(v, 1)} {label}')
            if len(parts) >= 5:
                break

        return ', '.join(parts)

    @staticmethod
    def _norm_team(yahoo_abbr: str) -> str:
        abbr = (yahoo_abbr or "").upper()
        return _YAHOO_TEAM_MAP.get(abbr, abbr)

    @staticmethod
    def _norm_pos(yahoo_pos: str) -> str:
        p = (yahoo_pos or "").upper().replace(" ", "")
        return _YAHOO_POS_MAP.get(p, p)

    @staticmethod
    def _norm_eligible(player) -> list[str]:
        raw = player.eligible_positions
        if isinstance(raw, list):
            return [YahooSource._norm_pos(str(p)) for p in raw]
        if isinstance(raw, str):
            return [YahooSource._norm_pos(raw)]
        return [YahooSource._norm_pos(player.primary_position or "")]

    @staticmethod
    def _norm_status(yahoo_status: str) -> str:
        return _STATUS_MAP.get((yahoo_status or "").upper(), "active")

    # ------------------------------------------------------------------
    # Internal: player dict builder
    # ------------------------------------------------------------------

    def _player_dict(
        self,
        player,
        opp_map: dict[str, str],
        gsis_map: dict[tuple[str, str], str],
    ) -> dict:
        team_abbr = self._norm_team(player.editorial_team_abbr or "")
        pos       = self._norm_pos(player.primary_position or player.display_position or "")

        # Team DST: synthetic player_id matching sample_roster.json convention
        if pos == "DEF":
            player_id = f"def-{team_abbr.lower()}"
        else:
            full_name = (player.full_name or "").strip()
            last_name = full_name.split()[-1] if full_name else ""
            # 1. Try exact full-name + team match
            player_id = gsis_map.get((full_name.lower(), team_abbr))
            # 2. Fall back to last-name + team (handles minor name format differences)
            if not player_id and last_name:
                player_id = gsis_map.get((last_name.lower(), team_abbr))
            # 3. Synthetic ID as last resort (model will use position defaults)
            if not player_id:
                player_id = f"yahoo-{player.player_id}"

        headshot = player.image_url or None
        if not headshot:
            hs_obj = getattr(player, "headshot", None)
            if hs_obj:
                headshot = getattr(hs_obj, "url", None)

        # selected_position: "QB"/"RB"/etc = starter slot, "BN" = bench, "IR" = injured reserve
        # yfpy may return a SelectedPosition object rather than a plain string — extract robustly
        sp_raw = getattr(player, "selected_position", None)
        sp = ""
        if sp_raw is not None:
            if isinstance(sp_raw, str):
                sp = sp_raw.upper().strip()
            else:
                # Try common sub-attributes yfpy uses on SelectedPosition objects
                for _sub in ("position", "value", "position_type", "coverage_type"):
                    _v = getattr(sp_raw, _sub, None)
                    if isinstance(_v, str) and _v:
                        sp = _v.upper().strip()
                        break
        is_starter = sp not in ("BN", "IR", "PUP", "NA") if sp else True
        logger.debug("selected_position raw=%r → sp=%r → is_starter=%s  player=%s",
                     sp_raw, sp, is_starter, player.full_name)

        # Yahoo's own projection (pre-game forecast); 0 when not yet available
        yahoo_proj = float(getattr(player, "player_projected_points_value", None) or 0.0)
        actual_pts = float(player.player_points_value or 0.0)

        return {
            "player_id":          player_id,
            "player_name":        player.full_name or "",
            "position":           pos,
            "eligible_positions": self._norm_eligible(player),
            "team":               team_abbr,
            "opponent":           opp_map.get(team_abbr, ""),
            "projected_points":   yahoo_proj,  # will be refined by project_roster
            "yahoo_projected":    yahoo_proj,  # preserved so project_roster can use it
            "actual_points":      actual_pts,
            "stats_line":         self._build_stats_line(player, pos),
            "status":             self._norm_status(player.status or ""),
            "headshot_url":       headshot or getattr(player, "headshot_url", None),
            "is_starter":         is_starter,
        }
