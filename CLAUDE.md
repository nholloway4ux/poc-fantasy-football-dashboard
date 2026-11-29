# Claude Code Rules — Euless Dragons Lineup App

- Read `PROJECT_PLAN.md` and `league.json` before making changes.
- Never rewrite scoring rules from memory. They come from `league.json`; tests in `backend/test_scoring.py` must always pass.
- Never commit secrets (`.env`, Yahoo tokens). Secrets go in `.env` (gitignored). Ask before touching any credential file.
- Build behind the `LeagueSource` interface. `ManualSource` must always work without Yahoo.
- Verify external API details (nflverse column names, yfpy methods) against current docs before relying on them.
- Work one phase at a time (see `PROJECT_PLAN.md` section 9), run tests after each change, keep changes small.
- The league is Yahoo private league ID 703668 (Euless Dragons). No FLEX slot. D slot accepts DL/LB/DB.
- Run tests from `backend/`: `cd backend && pytest`
