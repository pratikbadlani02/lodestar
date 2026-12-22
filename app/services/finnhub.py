"""
Finnhub fallback data source (https://finnhub.io, free tier: 60 calls/min).

Yahoo Finance (yfinance) blocks most datacenter egress IPs — including Render's —
with "Invalid Crumb" / "unable to access this feature", which leaves analyst,
insider and earnings data blank in production. When ``FINNHUB_API_KEY`` is set,
``app/services/fundamentals.py`` falls back to these endpoints whenever the
Yahoo payload comes back empty.

Every function returns data already reshaped to match the Yahoo-derived payloads
the rest of the app consumes, or an empty value on any failure (the caller
treats "empty" as "no data" — nothing here raises).

Price targets (``/stock/price-target``) are premium-only on Finnhub, so analyst
upside is unavailable from this source; the buy/hold/sell ratio is provided.
"""
from __future__ import annotations

import asyncio
import json
from datetime import date, timedelta
from typing import Any

import httpx

from app.core.config import settings
from app.core.markets import Market, detect_market
from app.core.logging import get_logger
from app.services.control import get_redis

logger = get_logger(__name__)

BASE_URL = "https://finnhub.io/api/v1"
TTL_RECS = 60 * 60 * 12
TTL_INSIDER = 60 * 60 * 12
TTL_SURPRISE = 60 * 60 * 6
TTL_CALENDAR = 60 * 60 * 2

# Free tier is 60 req/min: cap concurrency, space calls ~1s apart, and retry
# politely on 429.
_sem = asyncio.Semaphore(3)
_MIN_INTERVAL = 1.0
_slot_lock = asyncio.Lock()
_next_slot = 0.0


async def _pace() -> None:
    """Reserve the next request slot so bursts never exceed ~60 calls/min."""
    global _next_slot
    loop = asyncio.get_running_loop()
    async with _slot_lock:
        now = loop.time()
        wait = max(0.0, _next_slot - now)
        _next_slot = max(now, _next_slot) + _MIN_INTERVAL
    if wait:
        await asyncio.sleep(wait)

# Open-market insider trades only: P = purchase, S = sale. Awards (A), option
# exercises (M), tax withholding (F), gifts (G) etc. say little about conviction.
_INSIDER_CODES = {"P": "Purchase", "S": "Sale"}


def enabled() -> bool:
    return bool(settings.finnhub_api_key)


def _us_only(symbol: str) -> bool:
    """Finnhub's free plan covers US listings only — NSE/BSE symbols get a 403
    every time, burning the 60 calls/min budget US symbols need."""
    return detect_market(symbol) == Market.US


async def _get_json(path: str, params: dict[str, Any]) -> Any:
    """GET a Finnhub endpoint; returns parsed JSON or None on any failure."""
    if not enabled():
        return None
    headers = {"X-Finnhub-Token": settings.finnhub_api_key}
    async with _sem:
        for attempt in range(3):
            await _pace()
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.get(f"{BASE_URL}/{path}", params=params, headers=headers)
                if resp.status_code == 429:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                if resp.status_code != 200:
                    logger.warning("finnhub_http_error", path=path, status=resp.status_code)
                    return None
                return resp.json()
            except Exception as e:  # noqa: BLE001 — best-effort fallback
                logger.warning("finnhub_request_failed", path=path, error=str(e))
                return None
    logger.warning("finnhub_rate_limited", path=path)
    return None


async def _cached(key: str, ttl: int, loader) -> Any:
    """Redis cache; only non-empty results are stored."""
    try:
        r = await get_redis()
        hit = await r.get(key)
        if hit:
            return json.loads(hit)
    except Exception:  # noqa: BLE001 — cache is optional
        r = None
    data = await loader()
    if data and r is not None:
        try:
            await r.set(key, json.dumps(data, default=str), ex=ttl)
        except Exception:  # noqa: BLE001
            pass
    return data


# ── Analyst recommendation trend ──────────────────────────────────
async def recommendations(symbol: str) -> dict[str, Any]:
    """Latest buy/hold/sell counts + trend rows (Yahoo-shaped, newest first)."""
    sym = symbol.upper()
    if not _us_only(sym):
        return {}

    async def loader() -> dict[str, Any]:
        rows = await _get_json("stock/recommendation", {"symbol": sym})
        if not rows or not isinstance(rows, list):
            return {}
        rows = sorted(rows, key=lambda r: r.get("period") or "", reverse=True)[:12]
        trend = [
            {
                "period": f"-{i}m" if i else "0m",
                "strongBuy": r.get("strongBuy") or 0,
                "buy": r.get("buy") or 0,
                "hold": r.get("hold") or 0,
                "sell": r.get("sell") or 0,
                "strongSell": r.get("strongSell") or 0,
            }
            for i, r in enumerate(rows)
        ]
        cur = trend[0]
        n = sum(cur[k] for k in ("strongBuy", "buy", "hold", "sell", "strongSell"))
        # Same 1 (strong buy) .. 5 (strong sell) scale Yahoo's recommendationMean uses.
        mean = (
            (cur["strongBuy"] * 1 + cur["buy"] * 2 + cur["hold"] * 3 + cur["sell"] * 4 + cur["strongSell"] * 5) / n
            if n else None
        )
        key = (
            None if mean is None else
            "strong_buy" if mean <= 1.5 else "buy" if mean <= 2.5 else
            "hold" if mean <= 3.5 else "sell" if mean <= 4.5 else "strong_sell"
        )
        return {
            "recommendation_mean": round(mean, 2) if mean is not None else None,
            "recommendation_key": key,
            "number_of_analysts": n or None,
            "recommendations": trend,
            "number_of_buy_ratings": cur["strongBuy"] + cur["buy"],
            "number_of_hold_ratings": cur["hold"],
            "number_of_sell_ratings": cur["sell"] + cur["strongSell"],
        }

    return await _cached(f"fh:recs:v2:{sym}", TTL_RECS, loader)


# ── Insider transactions ──────────────────────────────────────────
async def insider_transactions(symbol: str) -> list[dict[str, Any]]:
    """Open-market insider buys/sells, shaped like yfinance's insider_transactions."""
    sym = symbol.upper()
    if not _us_only(sym):
        return []

    async def loader() -> list[dict[str, Any]]:
        start = (date.today() - timedelta(days=400)).isoformat()
        payload = await _get_json("stock/insider-transactions", {"symbol": sym, "from": start})
        rows = (payload or {}).get("data") if isinstance(payload, dict) else None
        out: list[dict[str, Any]] = []
        for t in rows or []:
            code = t.get("transactionCode")
            if code not in _INSIDER_CODES or t.get("isDerivative"):
                continue
            change = t.get("change")
            when = t.get("transactionDate") or t.get("filingDate")
            if change is None or not when:
                continue
            price = t.get("transactionPrice") or 0
            shares = abs(float(change))
            out.append({
                "Start Date": when,
                "Insider": t.get("name"),
                "Transaction": _INSIDER_CODES[code],
                "Text": f"{_INSIDER_CODES[code]} at price {price} per share." if price else _INSIDER_CODES[code],
                "Shares": shares,
                "Value": round(shares * float(price), 2) if price else None,
            })
        out.sort(key=lambda r: r["Start Date"], reverse=True)
        return out[:60]

    return await _cached(f"fh:insider:{sym}", TTL_INSIDER, loader) or []


# ── Earnings surprise history ─────────────────────────────────────
async def earnings_surprise(symbol: str) -> list[dict[str, Any]]:
    """Last reported quarters, oldest→newest, shaped like get_earnings_surprise."""
    sym = symbol.upper()
    if not _us_only(sym):
        return []

    async def loader() -> list[dict[str, Any]]:
        rows = await _get_json("stock/earnings", {"symbol": sym, "limit": 12})
        if not rows or not isinstance(rows, list):
            return []
        recs = []
        for r in sorted(rows, key=lambda x: x.get("period") or ""):
            pct = r.get("surprisePercent")
            recs.append({
                "quarter": r.get("period"),
                "actual": r.get("actual"),
                "estimate": r.get("estimate"),
                "surprise": r.get("surprise"),
                # Yahoo reports a fraction (0.063); Finnhub a percentage (6.3).
                "surprise_pct": (pct / 100.0) if isinstance(pct, (int, float)) else None,
            })
        return recs

    return await _cached(f"fh:surprise:{sym}", TTL_SURPRISE, loader) or []


# ── Upcoming earnings date ────────────────────────────────────────
async def next_earnings(symbol: str) -> dict[str, Any] | None:
    sym = symbol.upper()
    if not _us_only(sym):
        return None

    async def loader() -> dict[str, Any]:
        today = date.today()
        payload = await _get_json("calendar/earnings", {
            "symbol": sym, "from": today.isoformat(), "to": (today + timedelta(days=120)).isoformat(),
        })
        events = (payload or {}).get("earningsCalendar") if isinstance(payload, dict) else None
        if not events:
            return {}
        ev = sorted(events, key=lambda e: e.get("date") or "9999")[0]
        return {
            "symbol": sym,
            "earnings_date": ev.get("date"),
            "eps_estimate": ev.get("epsEstimate"),
            "revenue_estimate": ev.get("revenueEstimate"),
        }

    return await _cached(f"fh:nextearn:{sym}", TTL_CALENDAR, loader) or None


# ── Company profile / key stats ───────────────────────────────────
TTL_PROFILE = 60 * 60 * 24


def _mul(v: Any, k: float) -> float | None:
    return float(v) * k if isinstance(v, (int, float)) else None


def _pct(v: Any) -> float | None:
    """Finnhub reports ratios as percentages (27.6); Yahoo as fractions (0.276)."""
    return float(v) / 100.0 if isinstance(v, (int, float)) else None


async def profile(symbol: str, full: bool = True) -> dict[str, Any]:
    """Yahoo-shaped company profile built from /stock/metric (+ /stock/profile2).

    ``full=False`` skips /stock/profile2 (name, industry, ...) and only pulls the
    ratios — enough for peer-percentile maths at half the API cost.
    """
    sym = symbol.upper()
    if not _us_only(sym):
        return {}

    async def loader() -> dict[str, Any]:
        m_payload = await _get_json("stock/metric", {"symbol": sym, "metric": "all"})
        m = (m_payload or {}).get("metric") if isinstance(m_payload, dict) else None
        if not m:
            return {}
        p = (await _get_json("stock/profile2", {"symbol": sym}) or {}) if full else {}
        d2e = m.get("totalDebt/totalEquityQuarterly")
        return {
            "symbol": sym,
            "shortName": p.get("name"),
            "longName": p.get("name"),
            "exchange": p.get("exchange"),
            "industry": p.get("finnhubIndustry"),
            "country": p.get("country"),
            "website": p.get("weburl"),
            "ipoExpectedDate": p.get("ipo"),
            "currency": p.get("currency"),
            # Finnhub reports market cap / shares / volume in millions.
            "marketCap": _mul(m.get("marketCapitalization"), 1e6),
            "enterpriseValue": _mul(m.get("enterpriseValue"), 1e6),
            "sharesOutstanding": _mul(p.get("shareOutstanding"), 1e6),
            "averageVolume": _mul(m.get("3MonthAverageTradingVolume"), 1e6),
            "averageVolume10days": _mul(m.get("10DayAverageTradingVolume"), 1e6),
            "trailingPE": m.get("peTTM"),
            "forwardPE": m.get("forwardPE"),
            "priceToBook": m.get("pbAnnual"),
            "priceToSalesTrailing12Months": m.get("psTTM"),
            "trailingEps": m.get("epsTTM"),
            "beta": m.get("beta"),
            "fiftyTwoWeekHigh": m.get("52WeekHigh"),
            "fiftyTwoWeekLow": m.get("52WeekLow"),
            "dividendYield": _pct(m.get("dividendYieldIndicatedAnnual")),
            "payoutRatio": _pct(m.get("payoutRatioTTM")),
            "profitMargins": _pct(m.get("netProfitMarginTTM")),
            "grossMargins": _pct(m.get("grossMarginTTM")),
            "operatingMargins": _pct(m.get("operatingMarginTTM")),
            "returnOnEquity": _pct(m.get("roeTTM")),
            "returnOnAssets": _pct(m.get("roaTTM")),
            "revenueGrowth": _pct(m.get("revenueGrowthTTMYoy")),
            "earningsGrowth": _pct(m.get("epsGrowthTTMYoy")),
            "currentRatio": m.get("currentRatioQuarterly"),
            "quickRatio": m.get("quickRatioQuarterly"),
            # Yahoo expresses debt/equity as a percentage-style number (84.3, not 0.84).
            "debtToEquity": d2e * 100 if isinstance(d2e, (int, float)) else None,
        }

    return await _cached(f"fh:profile:{sym}:{int(full)}", TTL_PROFILE, loader) or {}
