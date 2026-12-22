# Bluff

A No-Limit Texas Hold'em **poker bot arena**. Rule bots, Monte Carlo equity grinders, personality bots (tilt, grudges, table talk), and a CFR “Professor” collide on a live felt — or you can sit down and play.

No LLMs. Deterministic engine. Portfolio-quality tests.

## Architecture

```mermaid
flowchart LR
  subgraph engine [Pure engine]
    Table[Table / GameState]
    Events[Events]
  end
  subgraph brains [Bots]
    Rule[Rule / MC / CFR]
    Personality[Personality + tilt]
    Human[HumanBot]
  end
  Match[Match]
  Bus[EventBus]
  DB[(SQLite)]
  API[FastAPI + WebSocket]
  UI[React UI]

  Rule --> Match
  Personality --> Match
  Human --> Match
  Match --> Table
  Table --> Events
  Match --> Bus
  Bus --> DB
  Bus --> API
  API --> UI
```

| Layer | Path | Role |
| --- | --- | --- |
| Engine | `backend/engine/` | Cards, pots, betting, observations — no I/O |
| Bots | `backend/bots/` | `decide(observation) → Decision` |
| CFR | `backend/cfr/` | Kuhn CFR, abstract Hold'em ES-MCCFR, exploitability |
| Arena | `backend/arena/` | Match runner, table manager, event bus |
| Stats | `backend/stats/` | VPIP / PFR / bluff / tilt from hand histories |
| Storage | `backend/storage/` | Hands + leaderboard aggregates |
| API | `backend/api/` | REST + `/ws/tables/{id}` |
| UI | `frontend/` | Live table, runout-equity race, cast dossiers, sit-and-play, leaderboard, CFR, replay cinema |

## Quick start

```bash
# API (also serves frontend/dist when built)
uv sync
uv run uvicorn backend.api.app:app --reload --port 8000

# UI (dev, proxies /api and /ws → :8000)
cd frontend
npm install
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173) for the Vite app, or build and use the API host alone:

```bash
cd frontend && npm run build
uv run uvicorn backend.api.app:app --port 8000
# → http://127.0.0.1:8000
```

## Features

- **Live table** — animated cards/chips, table talk, illustrated animal avatars that blink and react, and table sounds (synthesized in the browser; speaker button in the nav mutes them)
- **Decision Lab** — click any bot to see its equity vs pot odds, win share, and why it acted
- **Range inference** — a 13×13 grid of what each opponent could be holding, updated by Bayes after every action
- **Sit & play** — human seat via `POST /tables/sit` + action endpoint
- **Arena** — duplicate-deal benchmark and Elo for every bot (`backend/arena/benchmark_results.json`)
- **Leaderboard** — BB/100, VPIP, PFR, bluff frequency, tilt events
- **Hand replay** — scrub any persisted event stream
- **CFR page** — Kuhn exploitability, plus "Inside Fox": the strategy heatmap and a live river re-solve

## Training CFR

Fox (`professor`) is an external-sampling MCCFR blueprint over an abstract heads-up game. In pots with three or more players it switches to equity against each opponent's inferred range.

```bash
# Kuhn exploitability curve (feeds GET /cfr/training-metrics)
uv run python -m backend.scripts.build_training_metrics --iterations 3000

# Quick single-process run (10bb abstract stacks by default)
uv run python -m backend.scripts.train_cfr --iterations 10000

# The shipped blueprint: 100bb stacks (tables play 100bb), all cores, compressed output.
# --slim writes a small playable file to --out and a full, resumable
# professor.ckpt.json next to it (git-ignored). Resume with --resume.
uv run python -m backend.scripts.train_cfr --stack 200 --workers 11 --round-iters 500 \
  --iterations 200000 --slim --out backend/cfr/strategies/professor.json.gz
```

## Benchmark

```bash
# Every bot vs every other bot on the same shuffled decks, then Elo (feeds the Arena page)
uv run python -m backend.scripts.run_benchmark --deals 250 --workers 11
```

Status: Fox is 3rd in the Arena (Elo ~1580), ahead of Margaret, Vince and Kai, just behind the rule bot and Monte Carlo, and beats Monte Carlo head-to-head. Fox also adapts (the Decision Lab shows its read on the opponent and how far it bent the strategy): it counts how often each opponent folds to a bet and how often it bets (`backend/bots/opponent_model.py`), bluffs more against folders, value-bets more against callers, folds less to constant bettors (`backend/bots/exploit.py`), and reads their hands differently in its range model. In a 400-deal duplicate test, adaptive Fox beat static Fox against every bot (e.g. vs Vince +816 vs +272 bb/100, vs Kai +627 vs +207, vs Margaret +259 vs +144; level against the rule bot and Monte Carlo, and level head-to-head). That moved its Elo by only ~25 points because Elo compresses big wins over weak bots and the top two bots barely changed. Most of that came from one fix rather than more training: when a spot is outside the training game (for example a 4-bet, which the abstract game doesn't allow) Fox used to pick an action at random and often jammed junk. Now it works out an answer from its equity against the opponent's inferred range. It also ignores blueprint actions played under 8% of the time, which are noise from limited training. Retraining at 100bb with 4x the iterations on its own did not move the rank, and neither did a redesigned abstraction (rounded pot sizes instead of exact earlier-street histories, 3 raises per street, 20 preflop / 8 postflop hand groups; branch `experiment/coarse-abstraction`). It cut Fox's off-plan spots from 11% to under 2% and shrank the strategy file 15x, but after 150k iterations it lost to the shipped Fox by 249 ± 145 bb/100, so it was not adopted. A balanced blueprint is not the best way to beat these simple bots; adapting to the opponent probably is. `backend/cfr/strategies/professor_10bb.json` is the earlier 10bb blueprint, kept for comparison.

## Tests

```bash
uv run pytest -m "not slow"
cd frontend && npm run build
```

## Demo GIF

Record a short loop for portfolio use:

1. Lobby → **Meet the cast** → **Watch a live table** → deal **Bull / Owl / Cat / Fox**
2. Toggle **Bot reasoning**, watch table talk — catch a **BLUFF** callout; Fox shows mix confidence
3. **Sit & play** for one hand, then **Replay cinema**
4. Open **Leaderboard** and **CFR** chart

Save as `docs/demo.gif` (create the folder when you record). Tools: [ScreenToGif](https://www.screentogif.com/) on Windows, or `ffmpeg` from a screen capture.

## Deployment notes

- **Single process**: build the frontend, run uvicorn; `frontend/dist` is mounted at `/` when present.
- **SQLite**: default file `bluff.db` in the working directory. Use `BLUFF_DB` only if you wire it; tests use in-memory SQLite.
- **Schema**: `init_db` creates tables and ALTERs new `bot_stats` columns on SQLite.
- **CORS**: open in API for local Vite (`*`). Tighten for a public deploy.
- **Production**: put uvicorn behind a reverse proxy; prefer a durable DB URL if you outgrow SQLite.
- **Human seats**: no auth — fine for demos, not for open internet play money.

## License

Portfolio project — use and adapt freely with attribution appreciated.
