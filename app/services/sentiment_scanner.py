"""Market-sentiment scanner.

Fuses five per-symbol signals — momentum, news sentiment, earnings/events,
analyst targets, and insider flow — into a 0–100 composite and ranks a universe
into "top picks". Most signals are reused from `stock_analysis.get_full_analysis`
(which is Redis/DB-cached); news sentiment uses one bulk Alpaca call scored with
the existing `_score_headline` heuristic.

Because a cold scan touches yfinance/Alpaca for the whole universe, it runs as a
background job (via `app.tasks.dispatch`) and the ranked result is cached in
Redis. The API returns the cached result instantly, or `{status: "scanning"}`
while a job is in flight (the frontend polls).
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

import structlog

from app.services import stock_analysis as analysis
from app.services.broker import get_broker
from app.services.control import get_redis

logger = structlog.get_logger()

SCAN_TTL = 900          # ranked result cached 15 min
MOVERS_TTL = 300        # "today's movers" changes through the day, so cache it only 5 min
SCAN_CAP = 25           # most names scored in depth per scan (each costs several upstream calls)
LOCK_TTL = 180          # guards against duplicate concurrent scans
MAX_CONCURRENCY = 3     # gentle on yfinance/Alpaca + the bounded Redis pool

# Curated universes. No hardcoded universe existed in the codebase, so the
# scanner ships a few liquid, well-covered baskets; callers may also pass a
# custom comma-separated symbol list.
UNIVERSES: dict[str, dict[str, Any]] = {
    "megacap": {
        "label": "Megacap leaders",
        "symbols": ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA",
                    "AVGO", "JPM", "V", "UNH", "XOM", "WMT", "MA", "COST"],
    },
    "ai_semis": {
        "label": "AI & semiconductors",
        "symbols": ["NVDA", "AMD", "AVGO", "TSM", "MU", "SMCI", "ASML", "ARM",
                    "QCOM", "INTC", "MRVL", "PLTR", "SNOW", "CRM", "ORCL"],
    },
    "growth": {
        "label": "High-growth / secular",
        "symbols": ["NVDA", "TSLA", "PLTR", "SHOP", "NET", "CRWD", "DDOG", "SNOW",
                    "MELI", "ABNB", "UBER", "COIN", "RBLX", "SOFI", "DASH"],
    },
    "dividend": {
        "label": "Dividend & value blue chips",
        "symbols": ["JNJ", "PG", "KO", "PEP", "CVX", "ABBV", "MRK", "HD", "MCD",
                    "VZ", "T", "PFE", "CSCO", "IBM", "MMM"],
    },
    "financials": {
        "label": "Banks & financials",
        "symbols": ["JPM", "BAC", "WFC", "GS", "MS", "C", "SCHW", "BLK", "AXP",
                    "V", "MA", "SPGI", "CB", "PNC", "USB"],
    },
    "energy": {
        "label": "Energy",
        "symbols": ["XOM", "CVX", "COP", "SLB", "EOG", "MPC", "PSX", "VLO",
                    "OXY", "WMB", "KMI", "HAL", "DVN", "HES", "FANG"],
    },
    "healthcare": {
        "label": "Healthcare",
        "symbols": ["UNH", "JNJ", "LLY", "MRK", "ABBV", "PFE", "TMO", "ABT",
                    "DHR", "BMY", "AMGN", "CVS", "MDT", "ISRG", "GILD"],
    },
    "broad": {
        "label": "Broad market & sectors",
        "symbols": ["SPY", "QQQ", "DIA", "IWM", "XLK", "XLF", "XLE", "XLV",
                    "XLY", "XLI", "XLP", "XLU", "XLB", "XLRE", "XLC"],
    },
    # ── India (NSE) ──
    "in_nifty": {
        "market": "in",
        "label": "Nifty large-caps",
        "symbols": ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
                    "HINDUNILVR.NS", "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "LT.NS",
                    "KOTAKBANK.NS", "AXISBANK.NS", "BAJFINANCE.NS", "MARUTI.NS", "SUNPHARMA.NS"],
    },
    "in_bank": {
        "market": "in",
        "label": "India banks & financials",
        "symbols": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS",
                    "INDUSINDBK.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS", "SBILIFE.NS", "HDFCLIFE.NS"],
    },
    "in_it": {
        "market": "in",
        "label": "India IT services",
        "symbols": ["TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS", "LTIM.NS"],
    },
    "in_auto": {
        "market": "in",
        "label": "India auto",
        "symbols": ["MARUTI.NS", "TATAMOTORS.NS", "M&M.NS", "EICHERMOT.NS",
                    "HEROMOTOCO.NS", "BAJAJ-AUTO.NS"],
    },
    "in_pharma": {
        "market": "in",
        "label": "India pharma & healthcare",
        "symbols": ["SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS", "APOLLOHOSP.NS"],
    },
}
DEFAULT_UNIVERSE = "megacap"

# Weights for the composite — renormalised over whichever signals are available.
# Momentum & analyst are the most robust signals; news is a crude keyword lexicon
# so it's weighted a touch lower.
WEIGHTS = {"momentum": 0.30, "news": 0.16, "earnings": 0.16, "analyst": 0.22, "insider": 0.16}

_INSIDER_SCORE = {"net_buying": 78.0, "net_selling": 22.0, "neutral": 50.0}


def _scale(x: float | None, lo: float, hi: float) -> float | None:
    if x is None or hi == lo:
        return None
    return max(0.0, min(100.0, (x - lo) / (hi - lo) * 100.0))


def universe_symbols(key: str) -> list[str]:
    return UNIVERSES.get(key, UNIVERSES[DEFAULT_UNIVERSE])["symbols"]


# Dynamic universes are resolved when the scan runs, not hardcoded: today's movers, or the
# subsector taxonomy's sectors (`sector:<slug>`) and subsectors (`sub:<slug>`). They are far
# larger than SCAN_CAP, so `_shortlist` narrows them first with a cheap price screen.
DISCOVER_KEY = "movers"
_SLUG_OK = set("abcdefghijklmnopqrstuvwxyz0123456789-_")


def is_dynamic(key: str) -> bool:
    return key == DISCOVER_KEY or key.startswith(("sector:", "sub:"))


def _label(key: str) -> str:
    if key.startswith("custom"):
        return "Custom list"
    if key == DISCOVER_KEY:
        return "Today's movers & most active"
    if key.startswith(("sector:", "sub:")):
        return key.split(":", 1)[1].replace("-", " ").replace("_", " ").title()
    return UNIVERSES.get(key, {}).get("label", key)


def _plain_ticker(sym: str) -> bool:
    return 1 <= len(sym) <= 5 and sym.isalpha()


async def _movers_symbols() -> list[str]:
    """Today's top gainers/losers plus most-active names, minus penny stocks, warrants and units."""
    broker = get_broker()
    moved, active = await asyncio.gather(
        broker.get_movers(top=20), broker.get_most_actives(top=20), return_exceptions=True)
    if isinstance(moved, Exception) and isinstance(active, Exception):
        raise RuntimeError(f"movers feed unavailable: {moved}")
    seen: dict[str, None] = {}
    rows: list[dict[str, Any]] = []
    if not isinstance(moved, Exception):
        rows += (moved.get("gainers") or []) + (moved.get("losers") or [])
    if not isinstance(active, Exception):
        rows += active.get("most_actives") or []
    for row in rows:
        sym = str(row.get("symbol") or "").upper()
        price = row.get("price")
        if _plain_ticker(sym) and (price is None or price >= 5):
            seen[sym] = None
    return list(seen)


async def _taxonomy_symbols(key: str) -> tuple[str, list[str]]:
    """(label, symbols) for `sector:<slug>` / `sub:<slug>` from the subsector tables."""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.core.db import AsyncSessionLocal
    from app.core.models import Sector, Subsector

    kind, _, slug = key.partition(":")
    if not slug or set(slug) - _SLUG_OK:
        raise ValueError(f"unknown universe: {key}")
    async with AsyncSessionLocal() as db:
        if kind == "sector":
            sec = (await db.execute(
                select(Sector).where(Sector.slug == slug)
                .options(selectinload(Sector.subsectors).selectinload(Subsector.members))
            )).scalars().first()
            if not sec:
                raise ValueError(f"unknown sector: {slug}")
            syms = [m.symbol for sub in sec.subsectors for m in sub.members]
            return sec.name, list(dict.fromkeys(syms))
        sub = (await db.execute(
            select(Subsector).where(Subsector.slug == slug).options(selectinload(Subsector.members))
        )).scalars().first()
        if not sub:
            raise ValueError(f"unknown subsector: {slug}")
        return sub.name, [m.symbol for m in sub.members]


async def resolve_universe(key: str) -> tuple[str, list[str]]:
    if key == DISCOVER_KEY:
        return _label(key), await _movers_symbols()
    return await _taxonomy_symbols(key)


async def _shortlist(symbols: list[str], cap: int = SCAN_CAP, min_price: float = 0.0) -> list[str]:
    """Narrow a big universe to ``cap`` names worth a full scan.

    One batched daily-bars call ranks every name by a blend of 1-week / 1-month / 3-month change,
    so a 150-name sector costs about as much as a 15-name list. Names without price history are
    dropped (the full scan couldn't score them either).
    """
    if len(symbols) <= cap and not min_price:
        return symbols
    from app.services import subsectors as sub_svc
    perf, _err = await sub_svc.get_performance(symbols, max_age=3600)

    def score(sym: str) -> float | None:
        p = perf.get(sym.upper()) or {}
        if min_price and (p.get("price") or 0) < min_price:
            return None
        parts = [(p.get("change_1w"), 0.3), (p.get("change_1m"), 0.4), (p.get("change_3m"), 0.3)]
        got = [(v, w) for v, w in parts if v is not None]
        return sum(v * w for v, w in got) / sum(w for _v, w in got) if got else None

    scored = [(score(s), s) for s in symbols]
    ranked = sorted((x for x in scored if x[0] is not None), reverse=True)
    if not ranked:                       # price feed down: fall back to the head of the list
        return symbols[:cap]
    return [s for _sc, s in ranked[:cap]]


def _build_pick(symbol: str, a: dict[str, Any], news_net: int | None) -> dict[str, Any] | None:
    """Turn a full-analysis payload + news net-score into a ranked pick."""
    if not a or a.get("error"):
        return None
    rets = a.get("returns") or {}
    tech = a.get("technicals") or {}
    score = a.get("score") or {}
    at = a.get("analyst_targets") or {}
    drift = a.get("post_earnings_drift") or {}
    insider = a.get("insider_flow") or {}

    sub: dict[str, float | None] = {}
    tags: list[tuple[str, str]] = []

    # ── Momentum ──
    # Momentum: blend the composite-score momentum with raw 3-month return so
    # strong movers separate from the pack instead of all pinning near the top.
    mom = score.get("momentum")
    r3 = rets.get("3m")
    r3_score = _scale(r3, -25, 45) if r3 is not None else None
    if mom is not None and r3_score is not None:
        mom = mom * 0.6 + r3_score * 0.4
    elif mom is None:
        mom = r3_score
    sub["momentum"] = mom
    if tech.get("trend") == "bullish":
        tags.append(("Uptrend", "up"))
    elif tech.get("trend") == "bearish":
        tags.append(("Downtrend", "down"))
    if r3 is not None and r3 >= 12:
        tags.append((f"+{r3:.0f}% in 3 months", "up"))
    elif r3 is not None and r3 <= -10:
        tags.append((f"{r3:.0f}% in 3 months", "down"))

    # ── News sentiment ──
    if news_net is not None:
        sub["news"] = _scale(news_net, -8, 8)
        if news_net >= 2:
            tags.append(("Positive news flow", "up"))
        elif news_net <= -2:
            tags.append(("Negative headlines", "down"))
    else:
        sub["news"] = None

    # ── Earnings / events (beat track record) ──
    beat = (drift.get("beat") or {}).get("samples") or 0
    miss = (drift.get("miss") or {}).get("samples") or 0
    if beat + miss > 0:
        beat_rate = beat / (beat + miss)
        sub["earnings"] = beat_rate * 100
        if beat_rate >= 0.6 and (beat + miss) >= 3:
            tags.append(("Strong earnings track record", "up"))
    else:
        sub["earnings"] = None

    # ── Analyst (mean upside blended with buy ratio) ──
    up = at.get("target_mean_upside_pct")
    analyst_score = _scale(up, -25, 50) if up is not None else None
    nb = at.get("number_of_buy_ratings")
    nh = at.get("number_of_hold_ratings")
    ns = at.get("number_of_sell_ratings")
    if nb is not None:
        total = (nb or 0) + (nh or 0) + (ns or 0)
        if total > 0:
            br = (nb / total) * 100
            analyst_score = br if analyst_score is None else analyst_score * 0.6 + br * 0.4
    sub["analyst"] = analyst_score
    if up is not None and up >= 10:
        tags.append((f"Analysts see +{up:.0f}%", "up"))

    # ── Insider flow ──
    verdict = insider.get("verdict")
    sub["insider"] = _INSIDER_SCORE.get(verdict)
    if verdict == "net_buying":
        tags.append(("Insider buying", "up"))
    elif verdict == "net_selling":
        tags.append(("Insider selling", "down"))

    # ── Composite (renormalised over available signals) ──
    num = den = 0.0
    for k, w in WEIGHTS.items():
        s = sub.get(k)
        if s is not None:
            num += s * w
            den += w
    if den == 0:
        return None
    overall = round(num / den, 1)

    return {
        "symbol": symbol,
        "last_price": a.get("last_price"),
        "change_1d": rets.get("1d"),
        "overall": overall,
        "signals": {k: (round(v) if v is not None else None) for k, v in sub.items()},
        "tags": [{"label": l, "tone": t} for l, t in tags[:4]],
        "news_net": news_net,
        "upside_pct": up,
        "trend": tech.get("trend"),
        "verdict": score.get("verdict"),
        "rationale": _rationale(sub, tags, overall),
    }


def _rationale(sub: dict[str, float | None], tags: list[tuple[str, str]], overall: float) -> str:
    ups = [l for l, t in tags if t == "up"]
    downs = [l for l, t in tags if t == "down"]
    if overall >= 66 and ups:
        return "Bullish setup — " + ", ".join(ups[:3]).lower() + "."
    if overall <= 40 and downs:
        return "Caution — " + ", ".join(downs[:3]).lower() + "."
    if ups and downs:
        return f"Mixed — {ups[0].lower()} but {downs[0].lower()}."
    if ups:
        return "Leaning positive — " + ", ".join(ups[:2]).lower() + "."
    if downs:
        return "Leaning weak — " + ", ".join(downs[:2]).lower() + "."
    return "Balanced signals, no strong tilt either way."


async def _news_net_by_symbol(symbols: list[str]) -> dict[str, int]:
    """News net-sentiment per symbol (Alpaca for US, yfinance for India)."""
    from app.api.market import _score_headline  # lazy: avoid circular import
    from app.core.markets import Market, detect_market
    out: dict[str, int] = {}
    try:
        if symbols and detect_market(symbols[0]) == Market.IN:
            from app.services import india_market as india
            articles = await india.get_news(symbols, limit=50)
        else:
            broker = get_broker()
            articles = await broker.get_news(symbols=symbols, limit=50)
    except Exception as e:  # noqa: BLE001 — news is best-effort
        logger.warning("scan_news_failed", error=str(e))
        return out
    wanted = {s.upper() for s in symbols}
    for art in articles:
        s = _score_headline(f"{art.get('headline', '')} {art.get('summary', '')}")
        bump = 1 if s > 0 else -1 if s < 0 else 0
        for sym in (art.get("symbols") or []):
            su = str(sym).upper()
            if su in wanted:
                out[su] = out.get(su, 0) + bump
    return out


async def run_scan(universe_key: str, symbols: list[str] | None) -> None:
    """Background job: compute + rank picks, cache the result in Redis.

    ``symbols`` is None for a dynamic universe (movers / sector / subsector), which is resolved
    here and shortlisted to SCAN_CAP names.
    """
    r = await get_redis()
    key = f"sentiment:scan:{universe_key}"
    try:
        label = _label(universe_key)
        universe_size = len(symbols) if symbols else 0
        if symbols is None:
            label, symbols = await resolve_universe(universe_key)
            universe_size = len(symbols)
            if not symbols:
                raise ValueError("no symbols found for this universe")
            symbols = await _shortlist(symbols, min_price=5.0 if universe_key == DISCOVER_KEY else 0.0)
        news_net = await _news_net_by_symbol(symbols)
        sem = asyncio.Semaphore(MAX_CONCURRENCY)

        async def one(sym: str) -> dict[str, Any] | None:
            async with sem:
                try:
                    a = await analysis.get_full_analysis(sym, light=True)
                except Exception as e:  # noqa: BLE001 — one bad symbol shouldn't sink the scan
                    logger.warning("scan_symbol_failed", symbol=sym, error=str(e))
                    return None
            return _build_pick(sym, a, news_net.get(sym.upper()))

        results = await asyncio.gather(*[one(s) for s in symbols])
        picks = [p for p in results if p and p.get("overall") is not None]
        picks.sort(key=lambda p: p["overall"], reverse=True)
        for i, p in enumerate(picks):
            p["rank"] = i + 1

        payload = {
            "status": "ready",
            "universe": universe_key,
            "label": label,
            "universe_size": universe_size,
            "shortlisted": len(symbols),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "count": len(picks),
            "picks": picks,
        }
        # If none of the Yahoo-backed signals (earnings / analyst / insider)
        # came back for ANY pick, upstream was almost certainly blocked — cache
        # briefly so the next visit retries instead of showing blanks for 15 min.
        yahoo_ok = any(
            (p["signals"].get(k) is not None) for p in picks for k in ("earnings", "analyst", "insider")
        )
        if picks and not yahoo_ok:
            logger.warning("sentiment_scan_no_yahoo_signals", universe=universe_key, count=len(picks))
        await r.set(key, json.dumps(payload, default=str), ex=(MOVERS_TTL if universe_key == DISCOVER_KEY else SCAN_TTL) if (yahoo_ok or not picks) else 120)
        logger.info("sentiment_scan_done", universe=universe_key, count=len(picks))
    except Exception as e:  # noqa: BLE001
        logger.error("sentiment_scan_failed", universe=universe_key, error=str(e))
        await r.set(key, json.dumps({"status": "error", "universe": universe_key, "error": str(e)}), ex=60)
    finally:
        try:
            await r.delete(f"{key}:lock")
        except Exception:  # noqa: BLE001
            pass


async def get_or_trigger(universe_key: str, symbols: list[str] | None = None, refresh: bool = False) -> dict[str, Any]:
    """Return the cached ranked scan, or kick off a background scan and report progress."""
    dynamic = symbols is None and is_dynamic(universe_key)
    syms = None if dynamic else (symbols or universe_symbols(universe_key))
    r = await get_redis()
    key = f"sentiment:scan:{universe_key}"

    if not refresh:
        cached = await r.get(key)
        if cached:
            try:
                return json.loads(cached)
            except json.JSONDecodeError:
                pass

    # Acquire a short-lived lock so we don't fan out duplicate scans.
    locked = await r.set(f"{key}:lock", "1", ex=LOCK_TTL, nx=True)
    if locked:
        from app.tasks import dispatch  # lazy import
        dispatch(run_scan(universe_key, syms))

    return {
        "status": "scanning",
        "universe": universe_key,
        "label": _label(universe_key),
        "count": len(syms) if syms else None,
    }
