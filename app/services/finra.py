"""
FINRA bi-monthly short interest (public file, no API key).

Yahoo's short-interest fields come from ``Ticker.info``, which Yahoo blocks on
Render. FINRA publishes the same underlying data twice a month as a pipe-
delimited file at ``cdn.finra.org/equity/otcmarket/biweekly/shrtYYYYMMDD.csv``
(one row per symbol: current + previous short position, average daily volume,
days to cover). Files appear ~a week after each settlement date, so the newest
one is found by probing weekdays backwards from today.

The parsed table (~22k symbols) is kept in process memory and refreshed every
``_TTL`` seconds. Nothing here raises: failures yield an empty dict.
"""
from __future__ import annotations

import asyncio
import csv
import io
import time
from datetime import date, timedelta
from typing import Any

import httpx

from app.core.logging import get_logger
from app.core.markets import Market, detect_market

logger = get_logger(__name__)

URL = "https://cdn.finra.org/equity/otcmarket/biweekly/shrt{ymd}.csv"
_TTL = 12 * 60 * 60          # re-resolve the newest file twice a day
_RETRY_AFTER_FAIL = 15 * 60  # don't hammer FINRA if a refresh failed
_MAX_LOOKBACK_DAYS = 75

_table: dict[str, dict[str, Any]] = {}
_settlement: str | None = None
_loaded_at = 0.0
_failed_at = 0.0
_lock = asyncio.Lock()


def _num(v: str | None) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def _parse(text: str) -> dict[str, dict[str, Any]]:
    table: dict[str, dict[str, Any]] = {}
    for row in csv.DictReader(io.StringIO(text), delimiter="|", quotechar='"'):
        sym = (row.get("symbolCode") or "").strip().upper()
        cur = _num(row.get("currentShortPositionQuantity"))
        if not sym or cur is None:
            continue
        table[sym] = {
            "current": cur,
            "previous": _num(row.get("previousShortPositionQuantity")),
            "avg_volume": _num(row.get("averageDailyVolumeQuantity")),
            "days_to_cover": _num(row.get("daysToCoverQuantity")),
            "change_pct": _num(row.get("changePercent")),
            "settlement": row.get("settlementDate"),
        }
    return table


async def _fetch_latest() -> tuple[str, dict[str, dict[str, Any]]] | None:
    today = date.today()
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        for back in range(_MAX_LOOKBACK_DAYS):
            d = today - timedelta(days=back)
            if d.weekday() >= 5:      # settlement dates are business days
                continue
            try:
                resp = await client.get(URL.format(ymd=d.strftime("%Y%m%d")))
            except Exception as e:  # noqa: BLE001
                logger.warning("finra_request_failed", error=str(e))
                return None
            if resp.status_code == 200 and resp.text.lstrip().startswith('"accountingYearMonthNumber"'):
                table = _parse(resp.text)
                if table:
                    return d.isoformat(), table
            # A missing file answers 403/404 — keep walking back.
    return None


async def _ensure_table() -> None:
    global _table, _settlement, _loaded_at, _failed_at
    now = time.monotonic()
    if _table and now - _loaded_at < _TTL:
        return
    if not _table and _failed_at and now - _failed_at < _RETRY_AFTER_FAIL:
        return
    async with _lock:
        now = time.monotonic()
        if _table and now - _loaded_at < _TTL:
            return
        res = await _fetch_latest()
        if res:
            _settlement, _table = res
            _loaded_at = time.monotonic()
            logger.info("finra_short_interest_loaded", settlement=_settlement, symbols=len(_table))
        else:
            _failed_at = time.monotonic()
            if _table:               # keep serving the stale table
                _loaded_at = _failed_at - _TTL + _RETRY_AFTER_FAIL
            logger.warning("finra_short_interest_unavailable")


async def short_interest(symbol: str) -> dict[str, Any]:
    """Latest FINRA short-interest row for a US symbol, or {} when unknown."""
    sym = symbol.upper()
    if sym.startswith("^") or detect_market(sym) != Market.US:   # US-listed tickers only
        return {}
    await _ensure_table()
    row = _table.get(sym)
    if not row:
        return {}
    return {**row, "file_settlement": _settlement}
