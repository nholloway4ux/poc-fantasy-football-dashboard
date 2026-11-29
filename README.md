# Euless Dragons — Fantasy Football Dashboard

A personal fantasy football lineup optimizer and AI assistant for the Euless Dragons, a private Yahoo Fantasy Football league (league ID 703668).

## Overview

This app pulls live roster, matchup, and waiver wire data directly from Yahoo Fantasy Sports, projects player performance using historical NFL stats, and surfaces an AI-powered assistant to help with add/drop decisions. Everything is scored against the league's exact rules — no generic PPR assumptions.

---

## Features

- **Lineup** — Optimized weekly starter recommendations with projected points, floor/ceiling ranges, and close-call alerts
- **Roster** — Full roster view with projections, injury flags, bye week indicators, and matchup grades
- **Matchup** — Side-by-side comparison of both teams' players with projected scores
- **Waivers** — Free agent add/drop recommendations ranked by projected point gain
- **AI Assistant** — Claude-powered roster analysis with add/drop recommendations, context-aware follow-up chat, and conversation history saved per week
- **Backtest** — Week-by-week comparison of model lineup picks vs. retroactive optimal to measure projection accuracy

---

## Tech Stack

### Backend

| Technology | Version | Purpose |
|---|---|---|
| **Python** | 3.13 | Runtime |
| **FastAPI** | 0.115+ | REST API framework |
| **uvicorn** | 0.32+ | ASGI server |
| **yfpy** | 17.0.0 | Yahoo Fantasy Sports API client |
| **nflreadpy** | 0.1.5 | nflverse data loader (returns Polars DataFrames) |
| **Polars** | 2.1+ | High-performance DataFrame processing |
| **Anthropic SDK** | 0.40+ | Claude AI (Haiku 4.5) for assistant and chat |
| **python-dotenv** | 1.0+ | Environment variable management |

### Frontend

| Technology | Version | Purpose |
|---|---|---|
| **React** | 18.3 | UI framework |
| **TypeScript** | 5.6 | Type safety |
| **Vite** | 5.4 | Build tool and dev server |
| **Tailwind CSS** | 3.4 | Utility-first styling |
| **React Router** | 7.x | Client-side routing |

### Data

| Source | What it provides |
|---|---|
| **nflverse** (via nflreadpy) | Weekly player stats, schedules, team metadata, depth charts, rosters — cached as Parquet files with 12h TTL |
| **Yahoo Fantasy API** | Live roster, free agents, matchup data, actual scored points |
| **league.json** | Source of truth for all scoring rules — never hardcoded |

### Infrastructure

| Service | Purpose |
|---|---|
| **Google Cloud Run** | Backend hosting (scales to zero, free tier) |
| **Google Cloud Build** | CI/CD — auto-deploys on push to `main` |
| **Vercel** | Frontend hosting with automatic deploys |
| **GitHub** | Source control (`nholloway4ux/poc-fantasy-football-dashboard`) |

---

## League Rules

- **Platform**: Yahoo Fantasy Sports (private league 703668)
- **Scoring**: PPR
- **Roster**: 12 players — 9 starters + 3 bench
- **Starting lineup**: 1 QB · 2 RB · 2 WR · 1 TE · 1 K · 1 DEF · 1 D (IDP)
- **No FLEX slot**
- **D slot**: accepts DL, LB, or DB (IDP)
- **Scoring rules**: defined in `backend/league.json` — all projections and scoring run through this file

---

## Projection Model

Each player's projected points are computed by:

1. Pulling the last 6 weeks of regular-season stats from nflverse
2. Applying exponential decay weighting (most recent game weighted highest, decay=0.85)
3. Applying a matchup factor based on how many points the opponent's defense allows to that position vs. league average (clamped to ±35%)
4. Applying injury multipliers: Active=1.0, Questionable=0.85, Doubtful=0.40, OUT/IR=0.0
5. Scoring the projected stat line through `scoring.py` using the exact league rules
6. Floor/ceiling from the 20th/80th percentile of recent actual game scores

If Yahoo provides its own projected points for a player (via the Fantasy API), those are used as the display value with the injury multiplier applied on top.

---

## AI Assistant

Powered by **Claude Haiku 4.5**. Each analysis call provides Claude with:

- Full roster with projected points, injury status, bye week flags
- Up to 60 available free agents
- **Matchup quality** — opponent's points-allowed rank vs. that position
- **Recent form** — last 4 game scores per player
- **Weather** — dome vs. outdoor, temperature, wind
- **NFL depth chart rank** — flags backup players so Claude won't recommend non-starters
- Exact league rules (lineup slots, bench size, scoring)

Conversation history is saved to `localStorage` per week so analysis persists across page navigations.

---

## Project Structure

```
├── backend/
│   ├── api.py              # FastAPI routes
│   ├── scoring.py          # Scoring engine (reads league.json)
│   ├── projections.py      # Projection model
│   ├── optimizer.py        # Greedy lineup optimizer
│   ├── backtest.py         # Week-by-week model accuracy check
│   ├── league.json         # League scoring rules (source of truth)
│   ├── data/
│   │   ├── nflverse.py     # nflreadpy loader + Parquet/SQLite cache
│   │   └── sample_roster.json
│   ├── sources/
│   │   ├── base.py         # LeagueSource interface
│   │   ├── manual.py       # ManualSource (JSON file, no Yahoo needed)
│   │   └── yahoo_source.py # YahooSource (live data via yfpy)
│   ├── Dockerfile
│   └── pyproject.toml
│
└── frontend/
    ├── src/
    │   ├── api.ts           # API client (proxies locally, Cloud Run in prod)
    │   ├── App.tsx          # Root layout and routes
    │   ├── WeekContext.tsx  # Global week state
    │   ├── components/
    │   │   ├── TopNav.tsx   # Navigation + week picker
    │   │   └── PlayerCard.tsx
    │   └── pages/
    │       ├── Lineup.tsx
    │       ├── Roster.tsx
    │       ├── Matchup.tsx
    │       ├── Waivers.tsx
    │       ├── Assistant.tsx
    │       └── Backtest.tsx
    ├── package.json         # Version source of truth (semver)
    └── vite.config.ts
```

---

## Running Locally

### Prerequisites

- Python 3.12+
- Node.js 18+
- A Yahoo Fantasy app with OAuth credentials (see `.env.example`)
- An Anthropic API key

### Backend

```bash
cd backend
cp ../.env.example .env   # fill in credentials
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

The backend starts at `http://localhost:8000`. On first run it downloads and caches nflverse data (~30s).

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend starts at `http://localhost:5173` and proxies `/api` to `localhost:8000`.

### Yahoo OAuth (one-time setup)

```bash
cd backend
python3 -m sources.yahoo_auth
```

Follow the prompts, paste the redirect URL, and the token is saved to `backend/private/oauth2.json`. Then set `SOURCE=yahoo` in `.env`.

### Running Tests

```bash
cd backend
pytest
```

33 scoring tests must pass. Never modify scoring rules without keeping these tests green.

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `SOURCE` | Yes | `yahoo` or `manual` |
| `YAHOO_CLIENT_ID` | If SOURCE=yahoo | Yahoo app client ID |
| `YAHOO_CLIENT_SECRET` | If SOURCE=yahoo | Yahoo app client secret |
| `YAHOO_LEAGUE_ID` | No | Defaults to `703668` |
| `YAHOO_TEAM_ID` | No | Fallback if auto-detection fails |
| `YAHOO_OAUTH_TOKEN` | Cloud Run only | Compact JSON of oauth2.json contents |
| `ANTHROPIC_API_KEY` | Yes | For the AI assistant |

---

## Version

`v0.9.0` — displayed in the app footer, sourced from `frontend/package.json`.
