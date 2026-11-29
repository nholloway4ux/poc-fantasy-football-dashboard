"""LeagueSource interface.

All data sources (ManualSource, YahooSource) implement this ABC so the rest of
the app is source-agnostic. ManualSource is always available; YahooSource
requires OAuth approval (Phase 7).

Player dict schema (all sources must return this shape):
    {
        "player_id":          str,   # unique ID (nflverse gsis_id or synthetic)
        "player_name":        str,
        "position":           str,   # QB / RB / WR / TE / K / DEF / DL / LB / DB
        "eligible_positions": list[str],
        "team":               str,   # NFL team abbreviation, e.g. "DAL"
        "opponent":           str,   # opponent this week
        "projected_points":   float,
        "status":             str,   # active | questionable | doubtful | out | ir
        "headshot_url":       str | None,
    }
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class LeagueSource(ABC):
    @abstractmethod
    def get_roster(self) -> list[dict]:
        """Return all players currently on my roster."""

    @abstractmethod
    def get_free_agents(self, position: str | None = None) -> list[dict]:
        """Return available free agents, optionally filtered by position."""

    @abstractmethod
    def get_matchup(self) -> dict:
        """Return current-week matchup info.

        Expected keys: opponent_name, opponent_projected (float).
        """

    @abstractmethod
    def get_season_week(self) -> tuple[int, int]:
        """Return (season_year, week_number) for the current scoring period."""

    @abstractmethod
    def get_matchup_players(self, week: int | None = None) -> dict:
        """Return both teams' rosters for the given matchup week (default: current).

        Expected keys:
            my_players        list[dict]  — my roster (player dicts)
            opponent_players  list[dict]  — opponent roster
            opponent_name     str
        """

    @abstractmethod
    def get_team_info(self) -> dict:
        """Return my fantasy team metadata.

        Expected keys:
            team_name     str   — e.g. "Snake Eyes"
            manager_name  str   — e.g. "Nicholas"
            wins          int
            losses        int
            ties          int
            rank          int   — current standings rank
            total_teams   int   — total teams in the league
            points_for    float — total points scored this season
        """
