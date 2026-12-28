"""
Financial Modeling Prep fallback for analyst price targets
(https://financialmodelingprep.com, free tier: 250 calls/day).

Yahoo (yfinance) is the primary source for price targets but blocks Render's
egress IP, and Finnhub's price-target endpoint is premium-only. When
``FMP_API_KEY`` is set, ``fundamentals.get_analyst_data`` fills the target
fields from here whenever Yahoo returned none.

Results are cached 12h (and only when non-empty) so a handful of tracked
symbols stays far inside the daily quota. Nothing here raises: on any failure
the caller just gets an empty dict.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from app.core.config import settings
from app.core.markets import Market, detect_market
from app.core.logging import get_logger
from app.services.control import get_redis

logger = get_logger(__name__)

BASE_URL = "https://financialmodelingprep.com/stable"
TTL_TARGETS = 60 * 60 * 12

_sem = asyncio.Semaphore(3)


def enabled() -> bool:
    return bool(settings.fmp_api_key)


async def price_targets(symbol: str) -> dict[str, Any]:
    """Analyst price-target range in the same keys get_analyst_data uses."""
    sym = symbol.upper()
    if not enabled() or detect_market(sym) != Market.US:   # free plan: US only
        return {}
    key = f"fmp:targets:{sym}"

    r = None
    try:
        r = await get_redis()
        hit = await r.get(key)
        if hit:
            return json.loads(hit)
    except Exception:  # noqa: BLE001 — cache is optional
        r = None

    try:
        async with _sem:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{BASE_URL}/price-target-consensus",
                    params={"symbol": sym, "apikey": settings.fmp_api_key},
                )
        if resp.status_code != 200:
            logger.warning("fmp_http_error", status=resp.status_code, symbol=sym)
            return {}
        rows = resp.json()
    except Exception as e:  # noqa: BLE001 — best-effort fallback
        logger.warning("fmp_request_failed", symbol=sym, error=str(e))
        return {}

    # FMP signals errors/limits with a dict body (e.g. {"Error Message": ...}).
    if not isinstance(rows, list) or not rows:
        return {}
    row = rows[0]
    out = {
        "target_high": row.get("targetHigh"),
        "target_low": row.get("targetLow"),
        "target_mean": row.get("targetConsensus"),
        "target_median": row.get("targetMedian"),
    }
    if not any(out.values()):
        return {}
    if r is not None:
        try:
            await r.set(key, json.dumps(out), ex=TTL_TARGETS)
        except Exception:  # noqa: BLE001
            pass
    return out


TTL_FLOAT = 60 * 60 * 24


async def shares_float(symbol: str) -> dict[str, Any]:
    """Free-float and outstanding share counts (for short % of float)."""
    sym = symbol.upper()
    if not enabled() or detect_market(sym) != Market.US:   # free plan: US only
        return {}
    key = f"fmp:float:{sym}"

    r = None
    try:
        r = await get_redis()
        hit = await r.get(key)
        if hit:
            return json.loads(hit)
    except Exception:  # noqa: BLE001
        r = None

    try:
        async with _sem:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{BASE_URL}/shares-float",
                    params={"symbol": sym, "apikey": settings.fmp_api_key},
                )
        if resp.status_code != 200:
            logger.warning("fmp_http_error", status=resp.status_code, symbol=sym)
            return {}
        rows = resp.json()
    except Exception as e:  # noqa: BLE001
        logger.warning("fmp_request_failed", symbol=sym, error=str(e))
        return {}
    if not isinstance(rows, list) or not rows:
        return {}
    out = {
        "floatShares": rows[0].get("floatShares"),
        "sharesOutstanding": rows[0].get("outstandingShares"),
    }
    if not any(out.values()):
        return {}
    if r is not None:
        try:
            await r.set(key, json.dumps(out), ex=TTL_FLOAT)
        except Exception:  # noqa: BLE001
            pass
    return out


TTL_PROFILE = 60 * 60 * 24 * 7


async def company_profile(symbol: str) -> dict[str, Any]:
    """Business description, CEO, headcount, HQ and sector/industry (Yahoo-shaped keys).

    Used for the stock card's Brief when Yahoo is blocked. Empty dict if unavailable (no key, plan
    limit, unknown symbol) — callers just fall through to the next source."""
    sym = symbol.upper()
    if not enabled() or detect_market(sym) != Market.US:
        return {}
    key = f"fmp:profile:{sym}"

    r = None
    try:
        r = await get_redis()
        hit = await r.get(key)
        if hit:
            return json.loads(hit)
    except Exception:  # noqa: BLE001
        r = None

    try:
        async with _sem:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(f"{BASE_URL}/profile", params={"symbol": sym, "apikey": settings.fmp_api_key})
        if resp.status_code != 200:
            logger.warning("fmp_http_error", status=resp.status_code, symbol=sym)
            return {}
        rows = resp.json()
    except Exception as e:  # noqa: BLE001
        logger.warning("fmp_request_failed", symbol=sym, error=str(e))
        return {}
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return {}
    p = rows[0]
    out = {
        "longBusinessSummary": p.get("description"),
        "companyOfficers": [{"name": p.get("ceo"), "title": "Chief Executive Officer"}] if p.get("ceo") else None,
        "fullTimeEmployees": int(p["fullTimeEmployees"]) if str(p.get("fullTimeEmployees") or "").isdigit() else None,
        "city": p.get("city"), "state": p.get("state"), "country": p.get("country"),
        "website": p.get("website"), "sector": p.get("sector"), "industry": p.get("industry"),
    }
    out = {k: v for k, v in out.items() if v}
    if not out.get("longBusinessSummary"):
        return {}
    if r is not None:
        try:
            await r.set(key, json.dumps(out), ex=TTL_PROFILE)
        except Exception:  # noqa: BLE001
            pass
    return out
