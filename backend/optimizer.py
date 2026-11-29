"""Lineup optimizer for the Euless Dragons league.

Given a roster of players with projected_points, picks the highest-scoring
legal lineup for the slots defined in league.json:
    QB×1  RB×2  WR×2  TE×1  K×1  DEF×1  D×1

No FLEX slot → the problem decomposes by position; greedy selection is optimal.
(A FLEX slot would require ILP via PuLP — easy to add later.)

CLI usage (from backend/):
    python -m optimizer data/sample_roster.json
    python -m optimizer path/to/roster.json --json   # machine-readable output
"""
from __future__ import annotations

import json
from pathlib import Path

LEAGUE_PATH = Path(__file__).parent / "league.json"


# ---------------------------------------------------------------------------
# Eligibility helpers
# ---------------------------------------------------------------------------

def _d_eligible(player: dict, d_positions: set[str]) -> bool:
    return bool(set(player.get("eligible_positions", [])) & d_positions)


# ---------------------------------------------------------------------------
# Core optimizer
# ---------------------------------------------------------------------------

def optimize(roster: list[dict], league: dict | None = None) -> dict:
    """Pick the optimal legal lineup.

    Args:
        roster: List of player dicts (see sources/base.py for schema).
        league: Parsed league.json; loaded from disk if None.

    Returns:
        {
          "starters":        {"QB": [...], "RB": [...], ...},
          "bench":           [...],
          "total_projected": float,
          "close_calls":     [{"slot", "starter", "next_best", "margin"}, ...],
          "warnings":        [str],
        }

    close_calls are sorted ascending by margin (tightest first).
    """
    if league is None:
        with open(LEAGUE_PATH) as f:
            league = json.load(f)

    slots: dict[str, int] = league["roster"]["starters"]
    bench_size: int = league["roster"]["bench"]
    d_positions: set[str] = set(league["roster"]["d_eligible_positions"])

    # Players we won't start: OUT / IR / DOUBTFUL
    dont_start = {"out", "ir", "doubtful"}
    available = [p for p in roster if p.get("status", "active").lower() not in dont_start]
    unavailable = [p for p in roster if p.get("status", "active").lower() in dont_start]

    used_ids: set[str] = set()
    starters: dict[str, list[dict]] = {slot: [] for slot in slots}
    close_calls: list[dict] = []
    warnings: list[str] = []

    def _candidates(eligible_fn) -> list[dict]:
        return sorted(
            [p for p in available if p["player_id"] not in used_ids and eligible_fn(p)],
            key=lambda p: p.get("projected_points") or 0.0,
            reverse=True,
        )

    def assign(slot: str, count: int, eligible_fn) -> None:
        pool = _candidates(eligible_fn)
        for i in range(count):
            if i >= len(pool):
                break  # not enough eligible players
            starter = pool[i]
            starters[slot].append(starter)
            used_ids.add(starter["player_id"])
            # Close-call: compare this starter to the first player who didn't make it
            first_out_idx = count  # index of first non-starter in pool
            if first_out_idx < len(pool):
                next_best = pool[first_out_idx]
                margin = round(
                    (starter.get("projected_points") or 0.0)
                    - (next_best.get("projected_points") or 0.0),
                    2,
                )
                label = slot if count == 1 else f"{slot}{i + 1}"
                close_calls.append({
                    "slot":      label,
                    "starter":   starter,
                    "next_best": next_best,
                    "margin":    margin,
                })

    # Fill each slot
    for slot, count in slots.items():
        if slot == "D":
            assign(slot, count, lambda p: _d_eligible(p, d_positions))
        elif slot == "DEF":
            assign(slot, count, lambda p: "DEF" in p.get("eligible_positions", []))
        else:
            s = slot  # capture loop variable
            assign(slot, count, lambda p, s=s: s in p.get("eligible_positions", []))

    # Bench: best remaining available players up to bench_size
    remaining = [p for p in available if p["player_id"] not in used_ids]
    bench = sorted(remaining, key=lambda p: p.get("projected_points") or 0.0, reverse=True)
    bench = bench[:bench_size]

    # Warnings — questionable starters
    for slot, players in starters.items():
        for p in players:
            if p.get("status", "active").lower() == "questionable":
                warnings.append(
                    f"{p['player_name']} ({slot}) is QUESTIONABLE — monitor game-time status"
                )

    # Warnings — players excluded from consideration
    for p in unavailable:
        warnings.append(
            f"{p['player_name']} is {p.get('status', '').upper()} — excluded from lineup"
        )

    total = sum(
        (p.get("projected_points") or 0.0)
        for players in starters.values()
        for p in players
    )

    return {
        "starters":        starters,
        "bench":           bench,
        "total_projected": round(total, 2),
        "close_calls":     sorted(close_calls, key=lambda c: c["margin"]),
        "warnings":        warnings,
    }


# ---------------------------------------------------------------------------
# Pretty-print helper
# ---------------------------------------------------------------------------

def _fmt_player(p: dict, width: int = 24) -> str:
    name = p.get("player_name", "Unknown")[:width]
    team = p.get("team", "???")
    opp  = p.get("opponent", "???")
    proj = p.get("projected_points") or 0.0
    status = p.get("status", "active").lower()
    flag = " ⚠ QUESTIONABLE" if status == "questionable" else ""
    return f"{name:<{width}}  {team:>3} vs {opp:<4}  {proj:6.2f} pts{flag}"


def print_lineup(result: dict, season: int, week: int) -> None:
    """Print a formatted lineup to stdout."""
    divider = "─" * 62

    print(f"\n=== Euless Dragons — Week {week}, {season} ===")
    print(f"\nOPTIMAL LINEUP  (projected: {result['total_projected']:.2f} pts)")
    print(divider)

    slot_labels = {
        "QB": "QB ", "RB": "RB ", "WR": "WR ",
        "TE": "TE ", "K": "K  ", "DEF": "DEF", "D": "D  ",
    }
    for slot, players in result["starters"].items():
        label = slot_labels.get(slot, slot[:3])
        for i, p in enumerate(players):
            suffix = str(i + 1) if len(players) > 1 else " "
            pos_tag = f"{label}{suffix}"
            pos_note = f" ({p.get('position', '')})" if slot == "D" else ""
            name_field = (p.get("player_name", "?") + pos_note)[:26]
            team = p.get("team", "???")
            opp  = p.get("opponent", "???")
            proj = p.get("projected_points") or 0.0
            status = p.get("status", "active").lower()
            flag = "  ⚠ QUESTIONABLE" if status == "questionable" else ""
            print(f"{pos_tag}  {name_field:<26}  {team:>3} vs {opp:<4}  {proj:6.2f} pts{flag}")

    print(f"\nBENCH")
    print(divider)
    for p in result["bench"]:
        pos = p.get("position", "?")
        print(f"{pos:<4}  {_fmt_player(p)}")

    if result["close_calls"]:
        print(f"\nCLOSE CALLS")
        print(divider)
        for cc in result["close_calls"]:
            s  = cc["starter"]
            nb = cc["next_best"]
            print(
                f"{cc['slot']:<4}  {s['player_name']} ({s.get('projected_points', 0):.1f})"
                f"  vs  {nb['player_name']} ({nb.get('projected_points', 0):.1f})"
                f"  →  margin +{cc['margin']:.1f}"
            )

    if result["warnings"]:
        print(f"\nWARNINGS")
        print(divider)
        for w in result["warnings"]:
            print(f"⚠  {w}")

    print()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Optimize lineup from a roster JSON file.")
    parser.add_argument("roster_file", help="Path to roster JSON (e.g. data/sample_roster.json)")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    args = parser.parse_args()

    from sources.manual import ManualSource

    source = ManualSource(args.roster_file)
    season, week = source.get_season_week()
    roster = source.get_roster()
    result = optimize(roster)

    if args.json:
        # Minimal serializable version
        out = {
            "season": season,
            "week": week,
            "total_projected": result["total_projected"],
            "starters": {
                slot: [{"player_name": p["player_name"], "projected_points": p.get("projected_points")}
                       for p in players]
                for slot, players in result["starters"].items()
            },
            "bench": [{"player_name": p["player_name"], "projected_points": p.get("projected_points")}
                      for p in result["bench"]],
            "close_calls": [
                {
                    "slot": cc["slot"],
                    "starter": cc["starter"]["player_name"],
                    "next_best": cc["next_best"]["player_name"],
                    "margin": cc["margin"],
                }
                for cc in result["close_calls"]
            ],
            "warnings": result["warnings"],
        }
        print(json.dumps(out, indent=2))
    else:
        print_lineup(result, season, week)
