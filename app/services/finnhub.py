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
from app.core.logging import get_logger
from app.services.control import get_redis

logger = get_logger(__name__)

BASE_URL = "https://finnhub.io/api/v1"
TTL_RECS = 60 * 60 * 12
TTL_INSIDER = 60 * 60 * 12
TTL_SURPRISE = 60 * 60 * 6
TTL_CALENDAR = 60 * 60 * 2

# Free tier is 60 req/min: cap concurrency and retry politely on 429.
_sem = asyncio.Semaphore(3)

# Open-market insider trades only: P = purchase, S = sale. Awards (A), option
# exercises (M), tax withholding (F), gifts (G) etc. say little about conviction.
_INSIDER_CODES = {"P": "Purchase", "S": "Sale"}


def enabled() -> bool:
    return bool(settings.finnhub_api_key)


async def _get_json(path: str, params: dict[str, Any]) -> Any:
    """GET a Finnhub endpoint; returns parsed JSON or None on any failure."""
    if not enabled():
        return None
    headers = {"X-Finnhub-Token": settings.finnhub_api_key}
    async with _sem:
        for attempt in range(3):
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
        return {
            "recommendations": trend,
            "number_of_buy_ratings": cur["strongBuy"] + cur["buy"],
            "number_of_hold_ratings": cur["hold"],
            "number_of_sell_ratings": cur["sell"] + cur["strongSell"],
        }

    return await _cached(f"fh:recs:{sym}", TTL_RECS, loader)


# ── Insider transactions ──────────────────────────────────────────
async def insider_transactions(symbol: str) -> list[dict[str, Any]]:
    """Open-market insider buys/sells, shaped like yfinance's insider_transactions."""
    sym = symbol.upper()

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
