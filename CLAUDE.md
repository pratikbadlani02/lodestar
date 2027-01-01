# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Lodestar is a personal investment research lab. Keep it in simulation or paper mode. A FastAPI backend executes
trading strategies against the Alpaca brokerage (paper by default, live behind a
two-flag gate), persists everything to PostgreSQL, and serves a React SPA dashboard.
Periodic work (strategy ticks, position monitoring, order sync) runs on an in-process
APScheduler inside the FastAPI event loop — there is no separate worker process.

## Commands

Backend (Python 3.12, FastAPI):
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload          # API + scheduler on :8000, hot reload
alembic upgrade head                   # apply DB migrations (needs DATABASE_URL reachable)
alembic revision -m "description"      # create a new migration
python scripts/seed_strategies.py      # seed the 3 default strategies (PAUSED); works from the repo root
```

Frontend (React + Vite, in `frontend/`):
```bash
cd frontend
npm install
npm run dev        # dev server on :3000, proxies /api → :8000
npm run build      # outputs frontend/dist (served by FastAPI in prod)
```
`app/main.py` mounts `frontend/dist` as static files with an SPA fallback. If `dist`
doesn't exist (dev/CI), the root path returns a JSON identity response instead.

Run `python -m unittest tests.test_order_safety` in an isolated paper environment and
`python -I scripts/check_order_persistence.py` with local PostgreSQL utilities on PATH.
The latter creates and stops its own socket-only database. See `docs/webull-architecture.md`
for isolation commands, recovery semantics and remaining release gates. Do not start the
scheduler against a configured account for an offline test.

## Core trading flow

Strategies never touch the broker. The path is strictly:

```
Strategy.generate_signal()  →  execute_order()  →  risk_manager.check_order()  →  AlpacaBroker
   (app/strategies/*)         (services/execution)    (services/risk)            (services/broker)
```

- **`app/strategies/`** — each strategy subclasses `BaseStrategy` (`base.py`), declares
  `name`, `required_bars`, `default_params`, and implements `generate_signal(symbol, df)`
  returning a `Signal` (BUY/SELL/HOLD/CLOSE) or `None`. Strategies are pure functions of
  an OHLCV DataFrame — no I/O. Register new ones in `app/strategies/registry.py`
  (`STRATEGY_REGISTRY`, keyed by `cls.name`); that's all the API and scheduler need to
  pick them up.
- **`services/execution.py`** — `execute_order()` needs a dedicated session. It commits intent
  before broker dispatch; the caller commits the result. Use `execute_automated_order()` for
  scheduler jobs so unrelated changes stay in their own transaction. Never repeat an unknown
  submission. Use `sync_order_status()` for read-only broker lookup.
- **`services/risk.py`** — `RiskManager.check_order()` enforces the kill switch, same-side
  order overlap guard, rate limit, broker availability, buy clock, daily loss limit, available
  long shares, strategy ownership, position count, aggregate size and buying power. Outstanding buys reserve
  remaining notional and new slots per market/mode. `services/strategy_positions.py` links priced, fully filled
  strategy entries to local positions. Manual fills invalidate the link. Limits come from
  `app/core/config.py` and apply to **both paper and live**.
- **`services/broker.py`** — `AlpacaBroker`, a thin async `httpx` wrapper over Alpaca's
  REST API (raw HTTP, not `alpaca-py`, to avoid sync/async mismatch). Singleton via
  `get_broker()`. Only the execution/risk layers call it.

## Scheduler & background work (`app/scheduler.py`, `app/tasks.py`)

The project once used Celery (beat + worker); it now uses an in-process APScheduler that
runs inside the FastAPI event loop (`lifespan` in `app/main.py`), sharing the DB pool,
broker HTTP client, and Redis connection with the request path. Some code comments still
reference the old Celery setup for context — they are historical, not current behavior.

Periodic jobs registered in `scheduler.py` (`coalesce=True`, `max_instances=1`):
`run_active_strategies` (60s), `monitor_open_positions` (30s, stop-loss/take-profit),
`sync_open_orders` (30s), `snapshot_account` (5min), `check_price_alerts` (60s),
`fetch_market_data` (hourly), `compute_strategy_pnl` (daily 21:30 UTC).

On-demand long tasks (backtests, optimizer) are fired via `tasks.dispatch(coro)` —
`asyncio.create_task` with a strong-ref set so the GC can't cancel them. CPU-heavy
numpy/pandas simulation is pushed to a thread with `asyncio.to_thread` so it doesn't
block the loop.

**Scheduler is single-instance only.** Horizontal scaling would require a Redis leader
lock. On Render's free tier the web service sleeps when idle and the scheduler stops with
it (see `DEPLOY.md` for the keep-alive pinger).

## Backtesting (`run_backtest` in `app/tasks.py`)

`run_backtest` is a dispatcher that routes a backtest to one of several engines based on
`strategy_type`, checked in this order:
1. **Cross-sectional / portfolio** (`strategies/cross_sectional.py`,
   `CROSS_SECTIONAL_REGISTRY` — `xs_momentum`, `xs_multifactor`, `risk_parity`, …) → `PortfolioBacktestEngine`, ranks a basket and rotates capital.
   `xs_trend_momentum` is the competition-study strategy: put SPY in the symbol list (read for its risk-off
   switch, never held) and run with `rebalance_days` 5; see `research/competition/README.md`.
2. **Options / volatility** (`services/options_backtester.py`, `OPTIONS_REGISTRY`) →
   `OptionsBacktestEngine` (Black-Scholes priced).
3. **Event-driven / PEAD** (`services/event_backtester.py`, `EVENT_REGISTRY`) →
   `EventBacktestEngine` (uses earnings surprises from `services/fundamentals.py`).
4. **Multi-symbol regular strategies** → `SignalPortfolioEngine` (one shared cash pool; same exit rules,
   warm-up and costs as the single-symbol engine, via the shared `ExitRules`; sizes each position at
   `position_size_pct` of equity if that param is set, else equity ÷ `max_positions`).
5. **Single-symbol regular strategies** → per-symbol `create_engine`
   (`services/backtester.py`).

When adding a new strategy family, add its registry membership and the matching branch here.

**Exit rules & warm-up (single- and multi-symbol engines; warm-up also for the cross-sectional engine).** A strategy's params may carry
`stop_loss_pct`, `take_profit_pct`, `trailing_stop_pct` and `max_hold_days` (calendar days) —
the same names as the `Strategy` columns that `services/position_monitor.py` enforces live,
so backtest and live behave alike. `POST /api/strategies` copies a strategy's own defaults
into those columns. Rules are off unless set. `run_backtest` also loads indicator warm-up
bars before `start_date` and passes `eval_start`, so trading (and metrics) start on
`start_date`.

`python scripts/check_engine_parity.py` (no DB needed) verifies a one-symbol run is identical through both
engines; run it after changing either one. `python scripts/check_xs_trend_momentum.py` checks the trend-momentum strategy.

**Trading costs.** Every engine except options charges slippage and commission per fill via
`services/costs.py` (`CostModel`). Set `slippage_bps`, `commission_per_trade` ($ per fill) and
`commission_pct` (% of the fill's notional) in the backtest's `params`; unset values fall back to
`BACKTEST_SLIPPAGE_BPS` (2), `BACKTEST_COMMISSION_PER_TRADE` (0) and `BACKTEST_COMMISSION_PCT` (0).
`POST /api/backtests` rejects bad values with a 400 (options backtests reject cost settings, since they
don't model them). Results carry `total_costs` (slippage + commission, stored in `backtests.total_costs`).
Open positions are liquidated at the end of a run *with* costs. Costs matter: `dip_buy` is about
+20% a year at 2 bps and negative by 50 bps (`research/README.md`).

**Live execution is long-only, one position per symbol**: `run_active_strategies` skips a BUY
when the symbol is already held and a SELL/CLOSE when it is not (never opens a short).

**Strategy evidence.** `research/README.md` documents how `dip_buy` was found and
validated, the honest size of its edge, and why a dozen older strategies were retired.
`research/competition/README.md` does it for a US momentum strategy and lists the traps (universe
hindsight inflated results ~25 pts/yr; start-date luck; survivorship). It also records a human-style
swing-trading idea (leader pullbacks, ATR stops, 2R partials) that was built as a simulator and **rejected**
(no edge over random entries, below SPY in both eras) — so it is not in the app. Review any new strategy the same way (many windows/stocks, a final exam on untouched
data) before trusting a backtest — in-sample optimisation on one stock is mostly noise.

## Data & persistence

- **ORM models**: `app/core/models.py` (all tables in one file). Enum columns use
  `values_callable=lambda x: [e.value for e in x]` so asyncpg sends enum **values**
  (`"pending"`) not names (`"PENDING"`) — keep this on any new `Enum` column or inserts
  break. Enums also use `create_type=False` (migrations own the PG type).
- **Migrations**: `alembic/versions/` (`0001` … `0014`). Schema changes go through
  Alembic, never `create_all`. `alembic/env.py` reads `DATABASE_URL` from env.
- **DB access**: async SQLAlchemy 2.0. Use `AsyncSessionLocal()` from `app/core/db.py`.
  Two URLs in config: `database_url` (asyncpg, app) and `database_url_sync` (psycopg2,
  Alembic); validators coerce Render/Heroku `postgres://` URLs to the right dialect.
- **Market data**: OHLCV bars are cached in the `ohlcv` table; `services/market_data.py`
  fetches/stores from Alpaca (`fetch_and_store_bars`) and returns DataFrames
  (`get_bars_df`).

## Safety model

- **Paper vs live** — live requires the exact Alpaca live origin AND `ALPACA_LIVE_CONFIRMED=true`.
  Reject other origins and unconfirmed live configurations. Default is paper; never weaken this.
- **Kill switch** — Redis-backed (survives restarts), checked first in the risk gate.
  Toggle via the `/api/control` endpoints. `emergency_liquidate_all` (execution.py)
  cancels all orders and closes all positions.
- **Strategies are created PAUSED**. Activation is a separate status-only update with `paper_reviewed: true`.
  The signal job skips live configurations, disabled strategies and ineligible input bars. These guards
  do not replace the global trading kill switch or the separate position monitor.
- **Roles** — `admin` can do everything; `viewer` is read-only. Every state-changing trading
  route (orders, strategies, backtests, optimizer, `/api/control/*`) uses `require_admin`;
  watchlists and price alerts stay open to any logged-in user. `POST /api/market/fetch/*`
  requires login. Unknown `/api/*` paths return a JSON 404 (they never fall through to the SPA).
- **Webhook receiver** — `POST /api/webhooks/alpaca` is disabled unless `WEBHOOK_SECRET` is set;
  callers must then send it as the `X-Webhook-Secret` header.
- **Audit log** — every sensitive action (order submit/reject, kill switch, liquidate,
  login) is written to `audit_log` via `services/audit.py`.

## Subsector watchlists (`app/api/subsectors.py`, `app/services/subsectors.py`)

A shared (not per-user) sector → subsector taxonomy with a default watchlist per subsector, shown on
the `/subsectors` page. Tables `sectors` / `subsectors` / `subsector_symbols` (migration `0007`, seeded
from `app/services/subsector_taxonomy.py` — pure data: edit it to change the defaults; technology is the
GICS breakdown plus three flagged "tech-adjacent" subsectors). Reads: any logged-in user. Edits
(add/remove symbol, restore defaults): `require_admin`, audited. Endpoints under `/api/subsectors`:
`taxonomy`, `summary?sector=|subsectors=` (equal-weight avg % change 1D/1W/1M/3M/YTD, names, total/median
market cap, median P/E, fwd P/E, P/S, EV/EBITDA, growth, margins) and `{slug}?sort=&order=` (constituents).
Prices come from Alpaca batched daily bars (`AlpacaBroker.get_multi_bars`); market cap and valuation come
from `fundamentals.get_profile` (Yahoo, Finnhub fallback), cached in Redis and loaded in the background —
responses carry `fundamentals_pending` and the page polls until it reaches 0. Finnhub's fallback has no
EBITDA, so when Yahoo is unreachable EV/EBITDA is built from SEC filings (`subsectors.ev_ebitda_from_sec`:
provider EV ÷ TTM operating income + D&A; ~73% of names, median ~7% off Yahoo's figure, blank for banks and
filers with non-standard tags). Other Yahoo-only fields stay blank on Render. The stock card's description
falls back to FMP's profile (if `FMP_API_KEY`) then Wikipedia (`services/company_brief.py`, shown with its
source) when Yahoo gives none.

Caching: Redis entries (`sub:perf:v3:*`, `sub:metrics:v4:*`) hold a `_ts` and live 7 days; each request passes
`max_age` (default 24h, 60s–7d) saying how old they may be, and `refresh=true` refetches prices. Expired entries
still serve if the price feed is down. The page keeps the same window client-side (`lib/subsectorCache.js`,
localStorage, user-selectable 5 min–7 days, default 24h), sorts client-side, and prefetches a sector's other
subsectors so switching is instant. Watchlist overview uses 5-minute prices.

Stock placement and lookup: `services/classify.py` maps a profile's industry (Yahoo or Finnhub wording) to a
subsector — high confidence on an industry match, "low" when only the sector is known, "none" when there is no
data (it never guesses). `POST /api/subsectors/stocks` (admin) adds stocks and, with `auto`, puts each in its
correct subsector even if the user was viewing another; unplaceable ones come back in `needs_choice`.
`GET /api/subsectors/stock/{symbol}` returns the company card (profile, analyst consensus/targets, stats, current
subsectors, suggestion) that powers the hover card (`components/StockCard.jsx`, also on Watchlists) and the
"Search a stock" panel. The card has Brief / Financials / Analysts tabs. Financials
(`GET /api/subsectors/stock/{symbol}/financials`, `services/sec_financials.py`) come from SEC EDGAR's free XBRL
company-facts API — no key, works on Render — with Yahoo statements as the fallback for foreign filers (blank on
Render). EDGAR reports cumulative figures, so quarters are derived by differencing (Q4 = year − 9 months); the
ticker→CIK map is the bundled `app/data/sec_ciks.json` (refresh it from sec.gov/files/company_tickers.json).
Set `SEC_USER_AGENT` ("AppName you@example.com") if EDGAR ever returns 403. Offline checks:
`python scripts/check_classify.py`, `python scripts/check_sec_financials.py`.

Taxonomy changes: `subsector_taxonomy.py` is versioned (`VERSIONS` = migration numbers): each subsector has
`since` (the version that created it) and `adds[version]` (names added later), and `seed_symbols(sub, upto)`
returns the list as of a version. Migration `0007` seeded the original, `0008` the emerging-tech themes plus
more names, `0010` more names and new subsectors in every sector, `0011` the same again for the non-tech sectors; each inserts only what is missing for its own
version and never touches admin edits (a name an admin removed stays removed). To extend again: add a new
version string, new `adds`/subsectors tagged with it, and a new migration copying `0011`'s pattern — never edit
what an old version seeds. Per-subsector payloads also carry an
equal-weight index sparkline, vs-SPY excess return, breadth (% up / above 50d and 200d / near 52w high) and
best/worst name; `/api/subsectors/{slug}/earnings` is separate because it is slow. Companies that report in a
non-USD currency (`NON_USD_REPORTERS`, or Yahoo `financialCurrency`) get a currency tag and lose market cap
(when not from Yahoo), P/S and EV/EBITDA, since providers mix currencies.

Beginner explanations: `app/services/subsector_blurbs.py` holds a plain-English `about` per sector and per subsector
(style tag growth/cyclical/defensive/income/speculative/mixed, what it is, what moves it, how to read its numbers).
`/subsectors/taxonomy` returns them (`about`, `info`); `scripts/check_blurbs.py` fails if a subsector has none, so a new
subsector (new taxonomy version) needs a blurb. The UI shows them in hover cards (`components/SubsectorInfo.jsx` on tiles,
comparison rows, sector tabs; generic `components/HoverCard.jsx`, also used for sidebar item descriptions via `desc` in
`Layout.jsx`'s `NAV_GROUPS`) and an "About" strip above the table. Metric definitions reuse the Field Guide glossary
(`lib/learnGlossary.js`): give a `DataTable` column, `Stat` or `SectionHeader` a `term="<glossary id>"` to get the dotted
hover definition (`components/Term.jsx`).

AI company snapshot (`services/ai_summary.py`, `components/SubsectorAiSummary.jsx`, migration `0012`, table `subsector_summaries`):
a panel on each subsector page, written by Gemini with Google Search grounding from our own table of figures (market cap, valuation,
growth, margins, momentum, revenue, profit, cash flow) for **every** name, written in batches of 12 per call (the first call also writes
the overview/tips/themes; each batch sees the whole group for `vs_peers`). `POST /api/subsectors/{slug}/ai-summary` (any logged-in user, 10/day for
non-admins) starts a background job and `GET` returns `{status: none|generating|ready|error, summary}`; the result is stored, shown
with its Google searches and web sources, and flagged stale after a year. Snapshots are **sticky**: a plain POST on a subsector that has
one just returns it; only an admin can replace it (`?force=true`, the "Rewrite" button). Needs `GEMINI_API_KEY`. Models: `GEMINI_MODEL`
(default `gemini-3.5-flash-lite`) first, then `GEMINI_FALLBACK_MODEL` (default `gemma-4-31b-it`, then `gemma-4-26b-a4b-it`) when the first is
rate-limited (429), overloaded (5xx) or unknown (404); a 400 is retried without Google Search (the page then says it ran on the
model's own knowledge; `grounded: false`; also on a 429 that names a search/grounding quota). A short 429/503 (Google's "retry in Ns" up
to 20s, or 4s for 503) is retried once. `GEMINI_API_BASE` overrides the endpoint. The AI Studio API is tried first and also accepts the
`AQ.` keys; the Vertex API (needs its API enabled on the key's Cloud project) is only the fallback, and is skipped once Studio has
accepted the key. Failures show Google's reason and the quota that was hit (e.g. a free-tier per-day limit) on the page. The prompt is
educational only (no buy/sell calls); the parser drops companies the model invents.
Test offline with a fake server and `GEMINI_API_BASE`; the key is only ever sent in the `x-goog-api-key` header.

Background fill (`ai_summary.prewarm_next`, scheduler job `ai_summary_prewarm`): every `AI_SUMMARY_PREWARM_MINUTES` (15) it writes up one
subsector — those with no snapshot first (biggest first), then snapshots missing names (a top-up that only adds the missing companies and
keeps the existing text). At most `AI_SUMMARY_PREWARM_DAILY` (60) a day; a Google rate/daily limit pauses it 1–6 h (Redis `aisum:prewarm:pause`);
any other failure skips that subsector for 6 h. A later batch that fails keeps what was written; a name the model never returns is retried
once, then recorded in the payload's `gave_up`. `AI_SUMMARY_PREWARM=false` turns it off. Admin `GET /api/subsectors/ai-summary-progress`
reports complete/partial/missing. It only runs while the (free-tier) service is awake.

Revenue, net income, operating cash flow and free cash flow (last 12 months, US dollars) are columns on the subsector table:
`subsectors.add_financials` reads them from SEC EDGAR (`sec_financials.get_financials`, `ttm`, else the last fiscal year; `fin_basis`
says which) when a symbol's metrics load, and `get_metrics` backfills them onto older cached entries (marker `fin_ts`). Foreign
filers that report in another currency stay blank, like P/S. The constituents table has a column selector (Valuation & growth /
Revenue, profit & cash flow / All columns, kept in `quant_sub_cols`) because all of them together are wider than the card. The page's own cache key is versioned (`lodestar_sub_cache_v2`):
bump it whenever the payload gains fields, or users see the old shape until their cache expires.

Personal watchlists (`app/api/watchlists.py`) also gained per-symbol `items` (note, target price, tag;
migration `0009`), `GET /watchlists/{id|all}/overview` (daily-bar performance, market cap, valuation,
sparkline, subsector links) and `GET /watchlists/all/quotes` for the combined "All lists" view.

The side-panel / ticker list ("Default") is stored in the browser (`quant_railwatch_v1`, `lib/marketDefaults.js`), not the
database, so it works signed-out. `lib/api.js` adds it as a virtual list (`id: 'default'`) to `listWatchlists` for signed-in
users and routes its quotes/overview through `POST /watchlists/adhoc/{quotes,overview}`, its edits to localStorage, and
"All lists" merges it in — so every list picker shows it. The Watchlists page has a "Save a copy to my account" button.

## State backup & rebuild (`app/services/backup.py`, `app/api/backup.py`, `scripts/restore_state.py`, `REBUILD.md`)

Check Render's actual Postgres expiry date. In addition to optional encrypted SQL dumps, the app keeps a selective copy: users, strategies, watchlists (+ items),
price alerts, the subsector taxonomy with admin edits, AI snapshots and the newest 50 backtests (no trades). It is gzip-compressed and
encrypted (Fernet, scrypt key from `BACKUP_PASSPHRASE`; the passphrase is optional but the repo is public, so set it) and written as one file
(`BACKUP_PATH`, `lodestar-state.enc`) on the `BACKUP_BRANCH` (`state-backup`) of `BACKUP_GITHUB_REPO` through the GitHub contents API with
`BACKUP_GITHUB_TOKEN` (fine-grained, Contents read/write). The branch is created from the default branch on first upload and `main` is never
written. **Never stored: password hashes, API keys, tokens.** Restored users get a random unusable password; an admin sets real ones with
`PATCH /api/users/{id}/password`.

- Scheduler job `state_backup` ticks hourly and acts only when `BACKUP_INTERVAL_HOURS` (24) passed since the last check (the free tier
  sleeps, so one long timer would keep resetting). It skips when the data hash is unchanged, refuses an empty database, and refuses a copy
  under 50% of the previous row count (`force` overrides both).
- `boot_restore()` runs before the scheduler only on configured, empty databases without user or trading records. It must halt both controls before download. Selective restores insert active strategies as paused, skip existing rows and replace the taxonomy. Full SQL backups are separate; see `REBUILD.md`.
- Admin API: `GET /api/admin/backup/status`, `POST /api/admin/backup/run?force=`, `GET /api/admin/backup/download` (plain JSON).
  Status lives in Redis (`backup:status`) and warns when the copy is unencrypted in a public repo.
- Unconfigured (no repo/token) it is a no-op. Not yet exercised against real GitHub (tested with a fake server). Runbook: `REBUILD.md`.

## Sentiment scanner (`app/services/sentiment_scanner.py`, `/api/market/sentiment-scan*`)

Ranks a universe by five fused signals (momentum, news, earnings track, analyst, insider) in a background job, cached in
Redis (15 min; 5 min for movers). Besides the curated 15-name baskets (`UNIVERSES`) it has *dynamic* universes resolved at scan
time: `movers` (Alpaca top gainers/losers + most-active, plain tickers, price >= $5 — changes daily) and `sector:<slug>` /
`sub:<slug>` from the subsector taxonomy. A dynamic universe is far bigger than a scan can afford, so `_shortlist` ranks it with one
batched daily-bars call (`subsectors.get_performance`, blend of 1w/1m/3m change) and scores only the top `SCAN_CAP` (25) in
depth; the result carries `universe_size` and the page says so. `/sentiment-scan/universes` returns `universes` plus the
taxonomy's `sectors` (each with `subsectors`). Unknown universe keys are a 400.

## API & frontend layout

- **API routers** live in `app/api/` and are all mounted under `/api` in `app/main.py`
  (auth, strategies, orders, account, backtests, control, market, analytics, alerts,
  optimizer, export, realtime/WebSocket, watchlists, subsectors, price_alerts, users, health, audit).
  Swagger at `/api/docs`. The SPA static mount is added LAST so it can't shadow `/api/*`.
- **Auth** — JWT bearer (`app/core/security.py`). Login (`api/auth.py`) checks the DB
  `users` table first, then falls back to the config-based admin
  (`ADMIN_USERNAME`/`ADMIN_PASSWORD`); the config admin is always role `admin`.
- **Frontend** — React + Vite + Tailwind + Zustand. Pages in `frontend/src/pages/`,
  shared API client in `frontend/src/lib/api.js`.
- **Quote polling** — never use a bare `setInterval` for `/market/snapshots` (or other live quotes): use `startPolling(fn, ms, {el, immediate})`
  from `frontend/src/lib/polling.js`. It pauses while the tab is hidden (and, with `el`, while that element is off screen or collapsed) and
  refreshes at once on return. The watchlist rail, ticker strip and top-bar quote also exist only on market/trading routes
  (`isMarketView`, the allow-list in the same file; add a new market page's first path segment there).

## Configuration

All settings are in `app/core/config.py` (pydantic-settings, loaded from `.env`; copy
`.env.example`). Risk limits, Alpaca keys, DB/Redis URLs, and the live-trading flags all
live there. `secret_key` only warns (doesn't fail) if left at the default — generate one
with `openssl rand -hex 32`.

## Deployment

Single Docker container (`Dockerfile`): stage 1 builds the frontend, stage 2 is the
Python runtime whose entrypoint runs `alembic upgrade head && uvicorn app.main:app`.
Render blueprint in `render.yaml` (web service + managed Postgres, `autoDeploy` from
`main`); full walkthrough in `DEPLOY.md`. Redis is external (e.g. Upstash) for control
state + WebSocket pub/sub.
