# Lodestar

Lodestar is a personal investment research lab. Follow companies in a watchlist,
compare them with industry peers, and test an investment idea against historical
prices. Compare returns, trading costs and drawdowns before deciding whether an
idea is worth practicing with paper money.

Research and simulation are the focus. Paper trading is the default. Live trading
is a separate capability that requires explicit configuration and confirmation.

## ⚠️ Important Disclaimers

**Read this before doing anything.**

- This platform trades **real money** if you enable live mode. You can lose all of it.
- The bundled strategies (SMA crossover, RSI mean reversion, dip buy, and others)
  are **classical, documented strategies**. They are NOT guaranteed to make money. Most
  systematic strategies underperform buy-and-hold over long periods.
- **Always backtest before enabling any strategy for live trading.**
- Start in paper mode. Run for weeks. Only consider live with capital you can afford to
  lose entirely.
- This is educational software provided without warranty. You are responsible for any
  trading losses.

## Architecture

A single service runs everything:

- **FastAPI** (uvicorn) — REST API + WebSocket, serves the built React dashboard as
  static files.
- **React SPA** — dashboard (built to `frontend/dist`, served by FastAPI in production).
- **APScheduler** — periodic jobs (strategy execution, position monitoring, order sync,
  account snapshots, market-data refresh, daily P&L, price alerts) run **in-process**,
  inside the FastAPI event loop. No separate worker process.
- **PostgreSQL** — all persistence (strategies, orders, positions, backtests, audit log).
- **Redis** — kill-switch / control state and WebSocket pub/sub.
- **Alpaca** — brokerage (paper or live) and market data.

On-demand long-running work (backtests, optimizer runs) is dispatched as asyncio
background tasks; CPU-heavy compute is pushed to a thread pool.

## Quick Start (local)

Prerequisites: Python 3.12, Node 20, a reachable PostgreSQL and Redis, and an Alpaca
account ([paper trading is free](https://app.alpaca.markets)).

```bash
cp .env.example .env          # then edit: SECRET_KEY, ADMIN_PASSWORD, ALPACA_* keys, DATABASE_URL, REDIS_URL
pip install -r requirements.txt
alembic upgrade head          # create all tables
python scripts/seed_strategies.py   # optional: seed 3 default strategies (PAUSED)

# build the dashboard (or run the Vite dev server separately, see below)
cd frontend && npm install && npm run build && cd ..

uvicorn app.main:app --reload # API + scheduler on http://localhost:8000
```

Open `http://localhost:8000` and log in with the credentials from your `.env`.
Interactive API docs: `http://localhost:8000/api/docs`.

### Frontend dev server

```bash
cd frontend
npm run dev        # http://localhost:3000, proxies /api → :8000
```

### Docker

```bash
docker build -t lodestar .
docker run -p 8000:8000 --env-file .env lodestar
```
The container entrypoint runs `alembic upgrade head` then starts uvicorn.

## Cloud Deployment

A Render blueprint is included (`render.yaml`): a Docker web service plus a managed
Postgres, with `autoDeploy` from `main`. Redis is external (e.g. Upstash). See
[`DEPLOY.md`](./DEPLOY.md) for the full walkthrough, including the free-tier sleep caveat
and keep-alive pinger.

## Safety Model

### Paper vs Live

Live trading requires BOTH:
1. `ALPACA_BASE_URL=https://api.alpaca.markets` (not the paper URL)
2. `ALPACA_LIVE_CONFIRMED=true`

The default is `https://paper-api.alpaca.markets`. A live origin without confirmation,
or a different trading origin, fails startup. Indian instruments remain simulated.
Manual orders default to `expected_mode=paper`; a mismatch is HTTP 409, not a reroute.

### Risk gate (every order)

Manual and strategy orders share the kill switch, overlap check, rate limit, broker availability,
buy-session clock, daily loss limit, long-share availability, open-position limit, resulting
symbol exposure and buying power checks. A US buy without a limit needs a recent ask.
Working and uncertain buys reserve buying power and new position slots across symbols.
This can conservatively count funds the broker has already held. See [reservation rules](docs/webull-architecture.md#reservations-and-ownership).
Risk rejections are recorded with an audit entry. A timeout is not a rejection: check the
client reference in Orders and at the broker. Never submit a replacement on the strength of a timeout.

### Strategy safeguards

- All strategies are **created paused**. Only one single-market signal strategy can be activated at a time.
  Activation requires an admin's paper review. The signal job skips live configurations. This does not
  disable other execution routes: keep paper mode configured and controls halted for research.
- Apply migrations through `0014` before starting the updated API. Only priced, fully filled strategy entries can establish new managed holdings.
  Manual fills invalidate ownership. Legacy and partially filled entries require manual review.
- US exits are polled, not broker-held. Check the actual coverage count on Strategies.
  A healthy job can check zero positions. Unlinked holdings have no automated exit protection.
- `strategies_enabled` pauses strategy signals; use the trading kill switch to block monitor orders as well.
- Each strategy has its own `position_size_pct` cap.
- Strategies never call the broker directly — they emit signals that flow through
  execution → risk → broker.

### Kill switch & liquidate

- **Kill switch** (`/api/control` endpoints): Redis-backed, survives restarts, blocks all
  order submission. Does NOT close positions.
- **Liquidate**: submit the reviewed `expected_mode` and reason. Check [per-market verification](docs/webull-architecture.md#emergency-action-contract)
  for residual orders or positions. An HTTP 200 alone does not confirm that the accounts are flat.

### Audit log

Every sensitive action (strategy change, order submit/reject, kill switch, liquidate,
login) is recorded immutably in the `audit_log` table.

## Strategies

Strategies live in `app/strategies/` and are registered in
`app/strategies/registry.py`. Each subclasses `BaseStrategy`, declares its `name`,
`required_bars`, and `default_params`, and implements `generate_signal(symbol, df)` over
an OHLCV DataFrame. Backtests additionally support cross-sectional/portfolio, options,
and event-driven engines (see `CLAUDE.md` for the routing). Except for options, backtests charge slippage
(default 2 bps) and optional commission on every fill; override per backtest with `slippage_bps`,
`commission_per_trade`, `commission_pct` in its params, or globally via `BACKTEST_*` env vars.

**Compare Backtests** plots percentage returns from each run's starting capital against actual dates.
The table shows costs already included in the result, both in the instrument's currency and as a share of
starting capital. Do not subtract them again. Differences in dates, symbols or cost assumptions are flagged.
The chart aligns exchange-local dates and shows the overlap of saved observations, which can be
less than the requested window. Cross-currency returns exclude exchange-rate changes.
**Rerun older simulations before comparing them.** New results carry simulation version 2. Earlier
results are unchanged and may omit partial sales, exclude commissions from trade percentages,
or overstate option returns. Each partial exit now counts separately. Equity trade returns divide
net P/L by entry notional. Trade CSV exports preserve zero P/L and leave unknown values blank.

Use separate simulations for US and Indian symbols. Each run has one cash balance, with no USD/INR
conversion. Starting capital must be positive with at most two decimal places. Blank fee fields use
server defaults; enter zero for an explicit zero charge. Options simulations exclude these fees.
Multi-symbol studies require at least 50 shared evaluation sessions across all requested names.
Invalid daily prices, inconsistent ranges or calculation failures stop the study.

**Options** use one underlying and Black-Scholes model prices, not historical quotes. Each cycle
needs enough current cash to buy 100 shares per covered call or cover 100 times the put strike.
The first 60 sessions of history are loaded before the requested window. Tenor is in calendar days;
the opening cadence is in trading sessions. Unexpired obligations close at model value. Trade return
uses equity at the start of the cycle. No early exercise, dividends or execution costs are modeled.

**Earnings drift** uses one symbol and estimates announcement dates from quarter-end plus a lag.
The estimate can precede publication. Check the reported quarter count: provider history can be
partial. No usable reports means insufficient data, not a zero return.

**Profitable runs** is the share of completed runs with a recorded return above zero, among recent
runs with recorded returns. It is not the win rate of individual trades. A run with no trades has no
trade win rate. History averages are per run, not portfolio returns or annualized performance.

**Compare with market** on a completed backtest compares US simulations with SPY (an S&P 500 ETF)
and Indian simulations with the Nifty 50 index. It requests Yahoo Finance daily closing prices on
demand, without a brokerage account. The chart starts both series at zero on the first shared
exchange date and ends on the last shared date. The difference is strategy return minus benchmark
return in percentage points. Check the matched session count: this window may omit early or late
results, including the change from initial capital to the first close. Benchmark returns exclude
reinvested dividends and trading costs. They are not total returns or risk-adjusted alpha.

**Strategy Lab → Optimizer** reserves the first 80% of common daily sessions for warm-up and training.
All candidates exclude the same warm-up based on the longest lookback in the grid. At least 20
scored sessions must remain. Check the reported scoring dates and sample size before comparing trials.
Only the winning parameters are tested on the last 20%, starting in cash with prior bars available
for indicators. Training and holdout returns cover different durations. Repeating the search after
seeing the holdout can overfit it. Older runs have no recorded holdout. This is a single split, not
rolling walk-forward validation or a check for survivorship bias.

**Strategy Lab → Portfolio Simulator** tests one to ten US or Indian holdings in one currency.
Weights below 100% leave cash. The simulation buys fractional shares at the first common close and
sells at the last, with a cost in basis points on each side. It shows net contributions, drawdown
and a price benchmark. No interest, dividends, taxes or rebalancing are modeled. Changing the draft
clears the result. Both tools use Yahoo Finance historical prices on request and submit no orders.

**Reading the results.** New simulations record the peak and trough of the worst drawdown before
chart sampling. Missing prices and unreconciled strategy profits are unknown, not zero. US account
risk uses current weights and needs 29 shared daily returns. It is not an account performance report.
Alert checks run only while the service is awake. Last evaluated is the last successful comparison,
not the price timestamp. Percentage thresholds measure change from the daily open, including declines.
See the [recommendation register](docs/webull-architecture.md#recommendation-status) for evidence and limits.

## Going Live (read carefully)

**Keep this revision in paper evaluation.** Resolve the [release blockers](docs/webull-architecture.md#delivery-checkpoint)
before considering the following operational checklist. Historical results are not a release gate by themselves.

1. Run in paper mode for at least 2 weeks and confirm strategies behave as expected.
2. Backtest each strategy on 2+ years of data (rough minimums: Sharpe > 0.5, max DD < 20%).
3. Review every risk limit in `.env` for your own risk tolerance.
4. Set `MAX_POSITION_SIZE_PCT` small (e.g. 2%) for your first live run.
5. Fund the Alpaca live account with ONLY money you can lose 100% of.
6. Set `ALPACA_BASE_URL=https://api.alpaca.markets` and `ALPACA_LIVE_CONFIRMED=true`.
7. Redeploy / restart and watch the logs closely for the first week.

## Documentation

- [Finance comparison](docs/webull-finance.md) and [architecture decisions](docs/webull-architecture.md).
- [Verification and unresolved order runbook](docs/webull-architecture.md#delivery-checkpoint).
- [`CLAUDE.md`](./CLAUDE.md) — codebase architecture and conventions.
- [`DEPLOY.md`](./DEPLOY.md) — cloud deployment walkthrough.
- `docs/` — supplementary notes.

## License

Educational software. Use at your own risk. No warranty.
