"""ManualSource — reads roster/matchup data from a local JSON file.

This is the primary source for Phases 1-6 (before Yahoo OAuth is approved).
Edit the JSON file to update projections, injury statuses, etc.

JSON file format:
    {
        "season":  2026,
        "week":    8,
        "roster":  [ <player dict>, ... ],        # see LeagueSource docstring
        "free_agents": [ <player dict>, ... ],    # optional
        "matchup": {
            "opponent_name":      "Team Name",
            "opponent_projected": 120.0
        }
    }

See backend/data/sample_roster.json for a complete example.
"""
from __future__ import annotations

import json
from pathlib import Path

from .base import LeagueSource


class ManualSource(LeagueSource):
    def __init__(self, path: str | Path):
        self._path = Path(path)
        self._reload()

    def _reload(self) -> None:
        """Re-read the file from disk (call if the file was edited)."""
        with open(self._path) as f:
            self._data = json.load(f)

    def get_roster(self) -> list[dict]:
        return list(self._data["roster"])

    def get_free_agents(self, position: str | None = None) -> list[dict]:
        fas = list(self._data.get("free_agents", []))
        if position:
            pos = position.upper()
            fas = [p for p in fas if pos in p.get("eligible_positions", [])]
        return fas

    def get_matchup(self) -> dict:
        return dict(self._data.get("matchup", {}))

    def get_season_week(self) -> tuple[int, int]:
        return int(self._data["season"]), int(self._data["week"])

    def get_matchup_players(self, week: int | None = None) -> dict:
        return {
            "my_players":        list(self._data.get("roster", [])),
            "opponent_players":  [],
            "opponent_name":     self._data.get("matchup", {}).get("opponent_name", "Opponent"),
        }

    def get_team_info(self) -> dict:
        t = self._data.get("team_info", {})
        return {
            "team_name":    t.get("team_name", "My Team"),
            "manager_name": t.get("manager_name", ""),
            "wins":         int(t.get("wins", 0)),
            "losses":       int(t.get("losses", 0)),
            "ties":         int(t.get("ties", 0)),
            "rank":         int(t.get("rank", 0)),
            "total_teams":  int(t.get("total_teams", 12)),
            "points_for":   float(t.get("points_for", 0.0)),
        }
