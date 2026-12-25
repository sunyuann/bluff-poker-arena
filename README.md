<div align="center">

# Bluff

**A poker arena where seven animals play No-Limit Hold'em, trash-talk each other, and you can pull up a chair.**

A from-scratch Texas Hold'em engine, a roster of bots (from a coin-flipper to a trained CFR strategy that adapts to its opponents), and a cinematic live table where you can watch them think. No LLMs. A fully deterministic engine.

![Bluff in motion: dealing, table talk, narrator, range grid and showdown](docs/demo.gif)

**[▶ Watch the full 85-second tour (MP4)](docs/demo.mp4)**

</div>

## The idea in one minute

Most poker-bot projects stop at "the bot wins". Bluff is built so you can **see** why. Every bot is an animal with a style you can remember, and every decision is explained on screen:

- **Bull** charges. **Owl** waits. **Cat** tilts. **Fox** mixes (it's the CFR bot). **Beaver** grinds the math. **Eagle** plays the textbook. **Raccoon** is pure chaos.
- Watch them play live, with table talk, a narrator, and a win-probability chart that moves with every bet.
- Open the *Decision Lab* to see a bot's equity, pot odds and reasoning, or the *Range* tab to see what each opponent could be holding.
- Or sit down at the table yourself, against the same animals.
- A duplicate-deal benchmark ranks every bot, so "who is actually best" has a statistical answer.

## Tour

### A live table you can read

Animated cards, chips and illustrated animal faces that blink and react. A narrator comments on the flop, big all-ins and showdowns, each animal makes its own sound when it speaks, and rivalries carry over from hand to hand.

![Live table with speech bubbles and the narrator caption](docs/screenshots/live-movie.png)

At showdown the five cards that make the winning hand light up, the rest fade back, and a banner names the hand.

![Showdown: the winning five cards glow, a banner names the hand](docs/screenshots/showdown.png)

<table>
<tr>
<td width="50%">

**Decision Lab.** Click any bot to see its equity against the pot odds, why it acted, and (for Fox) how it is reading its opponents.

![Decision Lab](docs/screenshots/decision-lab.png)

</td>
<td width="50%">

**Range inference.** A 13×13 grid of every starting hand an opponent could have, reweighted by Bayes' rule after each bet, call or fold.

![Range inference grid](docs/screenshots/range-inference.png)

</td>
</tr>
</table>

### Table talk and personality

Each animal has its own voice. Lines come from public information only, so nothing leaks a player's hole cards. A bull that gets angry says so, then folds.

![Table talk feed](docs/screenshots/table-talk.png)

### Inside Fox, the CFR bot

Fox plays a game-theory blueprint trained against itself with Monte Carlo CFR, then **re-solves every heads-up river live** in a few hundred milliseconds. This page shows the actual strategy it plays: raise, call and fold frequencies for every starting hand.

![Inside Fox: strategy heatmaps and a live river solve](docs/screenshots/inside-fox.png)

### Who is actually best?

Every bot plays every other bot on the *same shuffled decks* (each deal is played twice with the seats swapped, so luck cancels). Results become Elo ratings with bootstrap confidence intervals, a head-to-head matrix in big blinds per 100 hands, and each bot's worst matchup.

![Arena: Elo with confidence intervals and head-to-head matrix](docs/screenshots/arena.png)

### Play it, replay it, take it on the road

<table>
<tr>
<td width="50%">

**Sit & Play.** Take a seat against the animals. Their cards stay hidden until showdown, and they never talk about hands they shouldn't know.

![Sit & Play](docs/screenshots/sit-and-play.png)

</td>
<td width="50%">

**Replay cinema.** Every hand is stored as an event stream. Scrub through any of them, with the talk, narration and win probability rebuilt exactly.

![Replay cinema](docs/screenshots/replay.png)

</td>
</tr>
</table>

<p align="center">
  <img src="docs/screenshots/phone.png" alt="Bluff on a phone" width="260">
  <br><sub>The whole app is responsive: the live table on a phone.</sub>
</p>

## Features

- **Cinematic live table.** 3D card flips, cards dealt from the middle of the table, a showdown spotlight on the five winning cards, a win-probability chart, and sounds synthesized in the browser (no audio files; the speaker button mutes them).
- **Movie pace.** Slower, scripted-feeling hands: in-character banter between seats, a nature-documentary narrator, and grudges that carry across hands.
- **Decision Lab.** Equity, pot odds, win share and the reason behind every action.
- **Range inference.** A Bayesian posterior over all 1,326 starting hands for each opponent.
- **Sit & Play.** A human seat via the API, with presets, a raise slider and table talk.
- **Arena.** The duplicate-deal benchmark, with Elo, confidence intervals and a head-to-head matrix.
- **Leaderboard.** BB/100, VPIP, PFR, bluff frequency and tilt events from stored hand histories.
- **Replay.** Scrub any persisted hand.
- **CFR page.** Kuhn poker exploitability, plus "Inside Fox" (strategy heatmaps and a live river re-solve).
- **Accessible and responsive.** WCAG AA text contrast, 44px touch targets, no horizontal overflow on phones, reduced-motion support.

## How it works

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
  Director[Director + narrator]
  Match[Match]
  Bus[EventBus]
  DB[(SQLite)]
  API[FastAPI + WebSocket]
  UI[React UI]

  Rule --> Match
  Personality --> Match
  Human --> Match
  Director --> Match
  Match --> Table
  Table --> Events
  Match --> Bus
  Bus --> DB
  Bus --> API
  API --> UI
```

The engine knows nothing about bots, networks or the UI. It turns actions into a stream of **events**, and everything else (the live table, the hand log, the database, replays, the stats) is built from that one stream. That's why replays are exact and why the UI can show the same hand live or from storage.

| Layer | Path | Role |
| --- | --- | --- |
| Engine | `backend/engine/` | Cards, pots, betting, observations. No I/O. |
| Bots | `backend/bots/` | `decide(observation) → Decision` |
| CFR | `backend/cfr/` | Kuhn CFR, abstract Hold'em ES-MCCFR, exploitability |
| Arena | `backend/arena/` | Match runner, table manager, event bus, director and narrator |
| Stats | `backend/stats/` | VPIP / PFR / bluff / tilt from hand histories |
| Storage | `backend/storage/` | Hands and leaderboard aggregates |
| API | `backend/api/` | REST + `/ws/tables/{id}` |
| UI | `frontend/` | React, TypeScript, Vite, Tailwind |

### Engineering highlights

- **Correct rules.** Side pots, odd chips, incomplete raises (TDA rule), big-blind option, uncalled bets and all-in runouts. The hand evaluator is checked against a naive reference, the textbook frequencies of all 2,598,960 five-card hands, and the `treys` library.
- **Fast evaluator.** Flush detection by bit tricks and memoized rank multisets, rather than scoring all 21 subsets of 7 cards.
- **No hidden-information leaks.** Events are filtered per viewer. The commentary uses public information only, so a human at the table can't learn anything from it.
- **Deterministic.** The same seed and actions always play out identically, so bugs and benchmarks are reproducible.
- **325 tests**, including property tests, a differential test against `treys`, end-to-end match tests and API tests.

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

Try it: **Live** → pick a few animals → **Deal them in** (Movie pace is the default). Turn sound on with the speaker icon.

## The cast

| Animal | Bot | Style |
| --- | --- | --- |
| Bull | Vince | Loose-aggressive steamroller. Loves steals, remembers who took his chips. |
| Owl | Margaret | Tight and patient. Slow-plays monsters, sighs when she limps. |
| Cat | Kai | Friendly until the stack dips, then tilts hard. |
| Fox | The Professor | CFR blueprint, live river re-solves, and it adapts to each opponent. |
| Beaver | Monte Carlo | Simulates showdowns and bets by pot odds. |
| Eagle | Rule bot | Tight-aggressive charts. Predictable and solid. |
| Raccoon | Random | Chaos. The baseline everything must beat. |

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

Current standings (250 deals per pairing, seats swapped, 95% bootstrap intervals in the Arena page):

| Rank | Bot | Elo |
| --- | --- | --- |
| 1 | Beaver (Monte Carlo) | ~1601 |
| 2 | Eagle (rule bot) | ~1599 |
| 3 | **Fox (CFR, adaptive)** | ~1578 |
| 4 | Owl | ~1528 |
| 5 | Bull | ~1449 |
| 6 | Cat | ~1435 |
| 7 | Raccoon (random) | ~1310 |

### What I learned building Fox

- **Fox adapts.** It counts how often each opponent folds to a bet and how often it bets (`backend/bots/opponent_model.py`), then bluffs more against folders, value-bets more against callers and folds less to constant bettors (`backend/bots/exploit.py`). The Decision Lab shows its read and how far it bent the strategy.
- **Adapting helps.** In a 400-deal duplicate test, adaptive Fox beat static Fox against every bot (for example vs Bull +816 vs +272 bb/100, vs Cat +627 vs +207, vs Owl +259 vs +144; level against the rule bot and Monte Carlo). That moved its Elo by only ~25 points, because Elo compresses big wins over weak bots and the top two bots barely changed.
- **The biggest win was a bug fix, not more training.** When a spot is outside the training game (for example a 4-bet, which the abstract game doesn't allow), Fox used to pick an action at random and often jammed junk. Now it works out an answer from its equity against the opponent's inferred range. It also ignores blueprint actions played under 8% of the time, which are noise from limited training.
- **Things that didn't help.** Retraining at 100bb with 4× the iterations did not move the rank. A redesigned abstraction (rounded pot sizes, 3 raises per street, 20 preflop / 8 postflop hand groups) cut off-plan spots from 11% to under 2% and shrank the strategy file 15×, but after 150k iterations it lost to the shipped Fox by 249 ± 145 bb/100, so it was not adopted. A balanced blueprint is not the best way to beat these simple bots; adapting to the opponent probably is.
- `backend/cfr/strategies/professor_10bb.json` is the earlier 10bb blueprint, kept for comparison.

## Tests

```bash
uv run pytest -m "not slow"
cd frontend && npm run build
```

## Deployment notes

- **Single process**: build the frontend, run uvicorn; `frontend/dist` is mounted at `/` when present.
- **SQLite**: default file `bluff.db` in the working directory. Use `BLUFF_DB` only if you wire it; tests use in-memory SQLite.
- **Schema**: `init_db` creates tables and ALTERs new `bot_stats` columns on SQLite.
- **CORS**: open in the API for local Vite (`*`). Tighten for a public deploy.
- **Production**: put uvicorn behind a reverse proxy; prefer a durable DB URL if you outgrow SQLite.
- **Human seats**: no auth. Fine for demos, not for open-internet play.

## License

Portfolio project. Use and adapt freely; attribution appreciated.
