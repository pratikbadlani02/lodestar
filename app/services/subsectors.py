"""Subsector analytics: performance, valuation and growth for a basket of tickers.

Data sources (no new vendor):
  • Prices / % change — Alpaca daily bars (IEX feed), one batched call per ~100 symbols.
  • Market cap, P/E, forward P/E, P/S, EV/EBITDA, growth, margins —
    ``fundamentals.get_profile`` (Yahoo, with the Finnhub fallback on Render where
    Yahoo is blocked). Those lookups are slow and rate-limited, so they run in the
    background and are cached; callers get whatever is ready within a short
    time budget plus a ``pending`` count and are expected to ask again.

Everything here is a pure read — it never touches the broker's trading side.
"""
from __future__ import annotations

import asyncio
import json
import math
import statistics
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.core.logging import get_logger
from app.services import fundamentals as fund
from app.services import sec_financials
from app.services.broker import AlpacaError, get_broker
from app.services.control import get_redis
from app.services.subsector_taxonomy import NON_USD_REPORTERS, SYMBOL_NAMES

logger = get_logger(__name__)

# Cache model: entries are kept in Redis for up to STORE_TTL with a ``_ts`` (epoch seconds) and each
# request says how old an entry may be (``max_age``) — so the user can pick 5 minutes or 7 days
# without anything being evicted early, and an expired entry still serves as a fallback when the
# upstream feed is down.
STORE_TTL = 60 * 60 * 24 * 7
DEFAULT_MAX_AGE = 60 * 60 * 24       # default freshness the user gets: 24 hours
MIN_MAX_AGE = 0                      # 0 = force a refetch
MAX_MAX_AGE = STORE_TTL
TTL_METRICS_EMPTY = 60 * 10          # negative cache: bad ticker / provider hiccup
METRICS_BUDGET_S = 8.0                # how long a request waits for fundamentals
BARS_BATCH = 100
PERIODS = ("1d", "1w", "1m", "3m", "ytd")
_LOOKBACK = {"1w": 5, "1m": 21, "3m": 63}   # trading days

# Valuation / growth fields summarised per subsector (key, is a multiple?)
METRIC_KEYS = (
    "pe", "fwd_pe", "ps", "ev_ebitda",
    "rev_growth", "eps_growth", "gross_margin", "op_margin",
    "revenue", "net_income", "op_cf", "fcf",     # last-12-month dollars, from SEC filings (see add_financials)
)
MULTIPLES = {"pe", "fwd_pe", "ps", "ev_ebitda"}


# ── Small helpers ────────────────────────────────────────────────
def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _median(values: list[float | None]) -> float | None:
    clean = [v for v in values if v is not None]
    return statistics.median(clean) if clean else None


def _mean(values: list[float | None]) -> float | None:
    clean = [v for v in values if v is not None]
    return sum(clean) / len(clean) if clean else None


# ── Performance (price % change) ─────────────────────────────────
SPARK_DAYS = 126          # ~6 months of trading days kept per symbol for trend lines
BENCHMARK = "SPY"


def _performance_from_bars(bars: list[dict]) -> dict[str, Any]:
    """% changes, trend and breadth inputs from a list of Alpaca daily bars (ascending)."""
    closes: list[tuple[date, float]] = []
    for b in bars:
        c = _num(b.get("c"))
        if c is None or c <= 0:
            continue
        try:
            d = datetime.fromisoformat(b["t"].replace("Z", "+00:00")).date()
        except (KeyError, ValueError, AttributeError):
            continue
        closes.append((d, c))
    out: dict[str, Any] = {
        "price": None, "as_of": None, **{f"change_{p}": None for p in PERIODS},
        "from_high": None, "above_50": None, "above_200": None, "closes": [],
    }
    if not closes:
        return out
    last_d, last = closes[-1]
    out["price"], out["as_of"] = last, last_d.isoformat()
    if len(closes) >= 2:
        out["change_1d"] = (last / closes[-2][1] - 1) * 100
    for key, n in _LOOKBACK.items():
        if len(closes) > n:
            out[f"change_{key}"] = (last / closes[-1 - n][1] - 1) * 100
    # YTD: last close of the previous calendar year (None for this year's IPOs).
    prior = [c for d, c in closes if d.year < last_d.year]
    if prior:
        out["change_ytd"] = (last / prior[-1] - 1) * 100
    vals = [c for _d, c in closes]
    # % below the 52-week closing high (0 = at the high).
    out["from_high"] = (last / max(vals[-252:]) - 1) * 100
    if len(vals) >= 50:
        out["above_50"] = last > sum(vals[-50:]) / 50
    if len(vals) >= 200:
        out["above_200"] = last > sum(vals[-200:]) / 200
    out["closes"] = [[d.isoformat(), round(c, 4)] for d, c in closes[-SPARK_DAYS:]]
    return out


async def get_performance(
    symbols: list[str], max_age: int = DEFAULT_MAX_AGE,
) -> tuple[dict[str, dict], str | None]:
    """{symbol: performance dict}, plus an error string if the price feed failed.

    A cached entry is used while it is younger than ``max_age`` seconds; only the rest hit
    Alpaca. If Alpaca fails, expired entries are served instead of nothing.
    """
    now = time.time()
    syms = sorted({s.upper() for s in symbols})
    result: dict[str, dict] = {}
    stale: dict[str, dict] = {}
    missing: list[str] = []
    r = None
    try:
        r = await get_redis()
        cached = await r.mget([f"sub:perf:v3:{s}" for s in syms]) if syms else []
        for s, raw in zip(syms, cached):
            entry = json.loads(raw) if raw else None
            if entry and now - entry.get("_ts", 0) <= max_age:
                result[s] = entry
            else:
                missing.append(s)
                if entry:
                    stale[s] = entry
    except Exception as e:  # noqa: BLE001 — cache is optional
        logger.warning("subsector_perf_cache_read_failed", error=str(e))
        missing = [s for s in syms if s not in result]

    error: str | None = None
    if missing:
        start = datetime.now(timezone.utc) - timedelta(days=400)
        broker = get_broker()
        for i in range(0, len(missing), BARS_BATCH):
            chunk = missing[i:i + BARS_BATCH]
            try:
                bars = await broker.get_multi_bars(chunk, "1Day", start=start)
            except AlpacaError as e:
                error = f"price feed error: {e}"[:300]
                logger.warning("subsector_perf_failed", error=str(e))
                for s in chunk:                      # serve expired data rather than blanks
                    if s in stale:
                        result[s] = stale[s]
                continue
            ts = time.time()
            for s in chunk:
                result[s] = {**_performance_from_bars(bars.get(s) or []), "_ts": ts}
            if r is not None:
                try:
                    pipe = r.pipeline()
                    for s in chunk:
                        pipe.set(f"sub:perf:v3:{s}", json.dumps(result[s]), ex=STORE_TTL)
                    await pipe.execute()
                except Exception as e:  # noqa: BLE001
                    logger.warning("subsector_perf_cache_write_failed", error=str(e))
    return result, error


def oldest_ts(*dicts: dict[str, dict]) -> float | None:
    """Age of the stalest cached figure behind a response (epoch seconds), for the UI."""
    stamps = [v["_ts"] for d in dicts for v in d.values() if isinstance(v, dict) and v.get("_ts")]
    return min(stamps) if stamps else None


# ── Fundamentals (market cap, valuation, growth) ─────────────────
def _reduce_profile(sym: str, p: dict[str, Any]) -> dict[str, Any]:
    """Pick the comparison fields out of a Yahoo/Finnhub-shaped profile.

    Companies that report in a non-USD currency (TSMC in TWD, ASML in EUR, ...) get
    their currency-dependent figures dropped: P/S and EV/EBITDA mix a USD price with
    local-currency financials, and the Finnhub fallback can return the market cap
    itself in the filing currency (TSM showed ~55T, i.e. TWD). Yahoo's market cap is
    in USD, so it is kept. Unitless ratios (P/E, growth, margins) are unaffected.
    """
    source = p.get("data_source")
    fin_ccy = p.get("financialCurrency")
    reporting_ccy = fin_ccy if fin_ccy and fin_ccy != "USD" else NON_USD_REPORTERS.get(sym)
    non_usd = reporting_ccy is not None
    ev, ebitda = _num(p.get("enterpriseValue")), _num(p.get("ebitda"))
    pe, fwd_pe, ps = _num(p.get("trailingPE")), _num(p.get("forwardPE")), _num(p.get("priceToSalesTrailing12Months"))
    cap = _num(p.get("marketCap"))
    if non_usd:
        ps = None
        ev = None
        if source != "Yahoo Finance":
            cap = None
    return {
        "name": p.get("shortName") or p.get("longName"),
        "market_cap": cap,
        # Negative / zero multiples are meaningless for a median (loss-making firms).
        "pe": pe if pe and pe > 0 else None,
        "fwd_pe": fwd_pe if fwd_pe and fwd_pe > 0 else None,
        "ps": ps if ps and ps > 0 else None,
        "ev_ebitda": ev / ebitda if ev and ebitda and ev > 0 and ebitda > 0 else None,
        "rev_growth": _num(p.get("revenueGrowth")),
        "eps_growth": _num(p.get("earningsGrowth")),
        "gross_margin": _num(p.get("grossMargins")),
        "op_margin": _num(p.get("operatingMargins")),
        "source": source,
        "reporting_currency": reporting_ccy,   # None = reports in USD
    }


async def ev_ebitda_from_sec(sym: str, profile: dict[str, Any]) -> float | None:
    """EV/EBITDA when the quote source has no EBITDA (Finnhub on Render).

    EBITDA = trailing-twelve-month operating income + depreciation & amortisation from SEC filings;
    EV = the provider's own enterprise value. Without a provider EV the multiple stays blank — an EV
    rebuilt from the tagged long-term debt alone ignores leases and short-term debt and was off by
    2x for some leveraged companies. Banks and firms whose filings don't tag operating income or D&A
    in a standard way come back None as well.
    """
    ev = _num(profile.get("enterpriseValue"))
    if not ev or ev <= 0:
        return None
    fin = await sec_financials.get_financials(sym, allow_yahoo=False)
    if not fin or fin.get("source") != "SEC EDGAR":
        return None
    ebitda = _num((fin.get("ttm") or {}).get("ebitda"))
    return ev / ebitda if ebitda and ebitda > 0 else None


FIN_KEYS = ("revenue", "net_income", "op_cf", "fcf")


async def add_financials(sym: str, metrics: dict[str, Any]) -> dict[str, Any]:
    """Fill revenue, net income, operating cash flow and free cash flow (US dollars) from SEC filings.

    Uses the trailing twelve months, or the last fiscal year when fewer than four quarters are tagged
    (``fin_basis`` says which). Companies that report in another currency stay blank, like P/S. Sets
    ``fin_ts`` either way so a name with no filings is not retried on every request.
    """
    out = {**metrics, "fin_ts": time.time(), "fin_basis": None, **{k: None for k in FIN_KEYS}}
    if metrics.get("reporting_currency") is not None:
        return out
    try:
        fin = await sec_financials.get_financials(sym, allow_yahoo=False)
    except Exception as e:  # noqa: BLE001 — financials are a bonus; never lose the row
        logger.warning("subsector_financials_failed", symbol=sym, error=str(e))
        return {**metrics, **{k: metrics.get(k) for k in FIN_KEYS}}        # transient: leave unset, retry later
    if not fin or fin.get("source") != "SEC EDGAR":
        return out
    ttm, annual = fin.get("ttm") or {}, (fin.get("annual") or [{}])[0]
    for basis, src in (("ttm", ttm), ("fy", annual)):
        vals = {k: _num(src.get(k)) for k in FIN_KEYS}
        if vals["revenue"] is not None or vals["net_income"] is not None:
            out.update(vals)
            out["fin_basis"] = basis
            break
    return out


async def _enrich(sym: str, metrics: dict[str, Any]) -> dict[str, Any]:
    """Backfill the financial fields onto a metrics entry cached before they existed (keeps its ``_ts``)."""
    async with _fetch_sem:
        enriched = await add_financials(sym, metrics)
    if "fin_ts" in enriched:
        try:
            r = await get_redis()
            await r.set(f"sub:metrics:v4:{sym}", json.dumps(enriched), ex=STORE_TTL)
        except Exception as e:  # noqa: BLE001
            logger.warning("subsector_metrics_cache_write_failed", error=str(e))
    return enriched


_inflight: dict[str, asyncio.Task] = {}
_fetch_sem = asyncio.Semaphore(6)


async def _load_metrics(sym: str) -> dict[str, Any] | None:
    """Fetch + cache one symbol's metrics; None if the provider returned nothing."""
    async with _fetch_sem:
        try:
            profile = await fund.get_profile(sym, full=False)
        except Exception as e:  # noqa: BLE001 — never let one symbol sink the batch
            logger.warning("subsector_metrics_failed", symbol=sym, error=str(e))
            return None
    metrics = {**_reduce_profile(sym, profile), "_ts": time.time()}
    if metrics["ev_ebitda"] is None and metrics["reporting_currency"] is None and metrics["market_cap"]:
        try:
            metrics["ev_ebitda"] = await ev_ebitda_from_sec(sym, profile)
        except Exception as e:  # noqa: BLE001 — a missing multiple must never lose the rest of the row
            logger.warning("subsector_ev_ebitda_failed", symbol=sym, error=str(e))
    has_data = metrics["market_cap"] is not None or metrics["pe"] is not None
    if has_data:
        metrics = await add_financials(sym, metrics)
    try:
        r = await get_redis()
        await r.set(f"sub:metrics:v4:{sym}", json.dumps(metrics),
                    ex=STORE_TTL if has_data else TTL_METRICS_EMPTY)
    except Exception as e:  # noqa: BLE001
        logger.warning("subsector_metrics_cache_write_failed", error=str(e))
    return metrics


def _start(sym: str) -> asyncio.Task:
    """One shared background task per symbol, whoever asked first."""
    task = _inflight.get(sym)
    if task is None or task.done():
        task = asyncio.create_task(_load_metrics(sym))
        _inflight[sym] = task
        task.add_done_callback(lambda t, s=sym: _inflight.pop(s, None) if _inflight.get(s) is t else None)
    return task


def _start_enrich(sym: str, metrics: dict[str, Any]) -> asyncio.Task:
    key = f"enrich:{sym}"
    task = _inflight.get(key)
    if task is None or task.done():
        task = asyncio.create_task(_enrich(sym, metrics))
        _inflight[key] = task
        task.add_done_callback(lambda t, k=key: _inflight.pop(k, None) if _inflight.get(k) is t else None)
    return task


async def get_metrics(
    symbols: list[str], budget_s: float = METRICS_BUDGET_S, max_age: int = DEFAULT_MAX_AGE,
) -> tuple[dict[str, dict], int]:
    """{symbol: metrics} for what is cached (younger than ``max_age``) or arrives within
    ``budget_s``, and how many symbols are still loading in the background.

    An expired entry is returned meanwhile as a placeholder, so a refresh never blanks the page."""
    now = time.time()
    syms = sorted({s.upper() for s in symbols})
    result: dict[str, dict] = {}
    todo: list[str] = []
    try:
        r = await get_redis()
        cached = await r.mget([f"sub:metrics:v4:{s}" for s in syms]) if syms else []
        for s, raw in zip(syms, cached):
            entry = json.loads(raw) if raw else None
            if entry:
                result[s] = entry                       # fresh, or a placeholder if expired
            if not entry or now - entry.get("_ts", 0) > max_age:
                todo.append(s)
    except Exception as e:  # noqa: BLE001
        logger.warning("subsector_metrics_cache_read_failed", error=str(e))
        todo = syms

    # Entries cached before the financial fields existed: backfill them (SEC only, no provider refetch).
    backfill = [s for s in syms if s not in todo and (result.get(s) or {}).get("market_cap") is not None
                and "fin_ts" not in result[s]]
    pending = 0
    tasks: dict[str, asyncio.Task] = {s: _start(s) for s in todo}
    tasks.update({s: _start_enrich(s, result[s]) for s in backfill})
    if tasks:
        done, not_done = await asyncio.wait(tasks.values(), timeout=budget_s)
        pending = len(not_done)
        for s, t in tasks.items():
            if t in done and not t.cancelled() and t.exception() is None and t.result():
                result[s] = t.result()
    return result, pending


# ── Summaries ────────────────────────────────────────────────────
def company_name(symbol: str, metrics: dict | None) -> str | None:
    return SYMBOL_NAMES.get(symbol) or ((metrics or {}).get("name"))


def build_rows(symbols: list[str], perf: dict[str, dict], metrics: dict[str, dict]) -> list[dict]:
    rows = []
    for s in symbols:
        p, m = perf.get(s) or {}, metrics.get(s) or {}
        rows.append({
            "symbol": s,
            "name": company_name(s, m),
            "price": p.get("price"),
            **{f"change_{k}": p.get(f"change_{k}") for k in PERIODS},
            "from_high": p.get("from_high"),
            "above_50": p.get("above_50"),
            "above_200": p.get("above_200"),
            "spark": [c for _d, c in (p.get("closes") or [])[-60:]],
            "market_cap": m.get("market_cap"),
            "reporting_currency": m.get("reporting_currency"),
            **{k: m.get(k) for k in METRIC_KEYS},
            "fin_basis": m.get("fin_basis"),
        })
    return rows


SORT_FIELDS = {
    "symbol", "price", "market_cap", "from_high", *(f"change_{k}" for k in PERIODS), *METRIC_KEYS,
}


def sort_rows(rows: list[dict], sort: str, descending: bool) -> list[dict]:
    """Sort by a field; rows without a value always go last."""
    have = [r for r in rows if r.get(sort) is not None]
    lack = [r for r in rows if r.get(sort) is None]
    have.sort(key=lambda r: r[sort], reverse=descending)
    return have + lack


def _share(rows: list[dict], pred, field: str) -> float | None:
    """% of the rows that have ``field`` and satisfy ``pred`` (None when no row has it)."""
    have = [r for r in rows if r.get(field) is not None]
    return 100 * sum(1 for r in have if pred(r[field])) / len(have) if have else None


def summarize(rows: list[dict]) -> dict[str, Any]:
    """Aggregate a subsector's constituent rows."""
    caps = [r["market_cap"] for r in rows if r.get("market_cap")]
    moved = [r for r in rows if r.get("change_1d") is not None]
    best = max(moved, key=lambda r: r["change_1d"], default=None)
    worst = min(moved, key=lambda r: r["change_1d"], default=None)
    return {
        "names": len(rows),
        "priced": sum(1 for r in rows if r.get("price") is not None),
        # Equal-weight average % change over each window (names without data skipped).
        "performance": {k: _mean([r.get(f"change_{k}") for r in rows]) for k in PERIODS},
        "market_cap": {
            "total": sum(caps) if caps else None,
            "median": statistics.median(caps) if caps else None,
            "covered": len(caps),
        },
        "median": {k: _median([r.get(k) for r in rows]) for k in METRIC_KEYS},
        # How many names actually contributed to each median.
        "coverage": {k: sum(1 for r in rows if r.get(k) is not None) for k in METRIC_KEYS},
        # Share of names that are up / above their moving averages / near the 52-week high.
        "breadth": {
            "up_1d": _share(rows, lambda v: v > 0, "change_1d"),
            "up_1m": _share(rows, lambda v: v > 0, "change_1m"),
            "above_50": _share(rows, bool, "above_50"),
            "above_200": _share(rows, bool, "above_200"),
            "near_high": _share(rows, lambda v: v >= -5, "from_high"),
        },
        "best": {"symbol": best["symbol"], "change": best["change_1d"]} if best else None,
        "worst": {"symbol": worst["symbol"], "change": worst["change_1d"]} if worst else None,
    }


def relative_to(performance: dict[str, float | None], bench: dict[str, float | None]) -> dict[str, float | None]:
    """Excess return over the benchmark, in percentage points, per window."""
    return {
        k: (performance[k] - bench[k]) if performance.get(k) is not None and bench.get(k) is not None else None
        for k in PERIODS
    }


def index_series(symbols: list[str], perf: dict[str, dict]) -> list[float]:
    """Equal-weight index (base 100) of the symbols over the cached window.

    Daily-rebalanced: each day's move is the average move of the names that traded on
    both that day and the previous one, so names listed mid-window don't cause jumps.
    """
    by_symbol = {s: dict(perf[s]["closes"]) for s in symbols if perf.get(s, {}).get("closes")}
    dates = sorted({d for series in by_symbol.values() for d in series})
    level, out, prev = 100.0, [], None
    for d in dates:
        if prev is not None:
            moves = [series[d] / series[prev] - 1 for series in by_symbol.values() if d in series and prev in series]
            if moves:
                level *= 1 + sum(moves) / len(moves)
        out.append(round(level, 3))
        prev = d
    return out
