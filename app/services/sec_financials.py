"""Company financials (income statement, balance sheet, cash flow) for the stock card.

Primary source is SEC EDGAR's free XBRL "company facts" API: it needs no key and, unlike Yahoo,
is reachable from Render. It covers US-listed companies that file 10-K/10-Q (USD, us-gaap tags).
Foreign filers (20-F, IFRS) and anything EDGAR doesn't have fall back to Yahoo's statements, which
work locally but are blocked on Render — so those just come back empty there.

EDGAR reports *cumulative* flow figures (3, 6, 9, 12 months from fiscal-year start), so quarterly
numbers are derived by differencing, and Q4 = full year − nine months. The result is a compact
dict (newest period first) cached for 24h; the 4 MB facts file is never kept.
"""
from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.control import get_redis

logger = get_logger(__name__)

TTL = 60 * 60 * 24 * 3          # filings change quarterly; 3 days keeps EDGAR traffic low
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
_CIKS: dict[str, str] | None = None
_sem = asyncio.Semaphore(2)          # EDGAR asks for <10 requests/second; stay far below

# Several XBRL tags can carry the same idea; the one with the most recent data wins.
FLOW_TAGS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenuesNetOfInterestExpense"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
           "DepreciationAmortizationAndAccretionNet", "DepreciationAmortizationAndOther",
           "DepreciationAndAmortizationExcludingAmortizationOfDebtIssuanceCosts"],
    "op_cf": ["NetCashProvidedByUsedInOperatingActivities",
              "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
}
EPS_TAGS = ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic"]
INSTANT_TAGS = {
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "debt": ["LongTermDebt", "LongTermDebtNoncurrent", "DebtLongtermAndShorttermCombinedAmount"],
}
FIELDS = ["revenue", "gross_profit", "operating_income", "net_income", "eps", "ebitda", "op_cf", "capex", "fcf",
          "assets", "liabilities", "equity", "cash", "debt"]


def _cik(symbol: str) -> str | None:
    global _CIKS
    if _CIKS is None:
        path = Path(__file__).resolve().parent.parent / "data" / "sec_ciks.json"
        try:
            _CIKS = json.loads(path.read_text())
        except Exception as e:  # noqa: BLE001
            logger.warning("sec_cik_map_unavailable", error=str(e))
            _CIKS = {}
    return _CIKS.get(symbol.upper().replace(".", "-"))


def _d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def _pick(gaap: dict, tags: list[str], unit: str = "USD") -> list[dict]:
    """Facts of the best tag: newest data first, then the tag order above."""
    best, best_end = [], ""
    for tag in tags:
        facts = (gaap.get(tag) or {}).get("units", {}).get(unit)
        if not facts:
            continue
        end = max(f["end"] for f in facts)
        if end > best_end:
            best, best_end = facts, end
    return best


def _dedupe(facts: list[dict]) -> dict[tuple[str | None, str], dict]:
    """One fact per (start, end): the most recently filed (restatements win)."""
    out: dict[tuple[str | None, str], dict] = {}
    for f in facts:
        k = (f.get("start"), f["end"])
        if k not in out or f.get("filed", "") > out[k].get("filed", ""):
            out[k] = f
    return out


def _flows(facts: list[dict]) -> tuple[dict[str, float], dict[str, float]]:
    """({quarter end: value}, {fiscal year end: value}) from cumulative EDGAR facts."""
    by = _dedupe(facts)
    annual: dict[str, float] = {}
    quarters: dict[str, float] = {}
    cumulative: dict[str, dict[int, tuple[str, float]]] = {}      # fiscal start -> months -> (end, value)
    for (start, end), f in by.items():
        if not start:
            continue
        days = (_d(end) - _d(start)).days
        months = round(days / 30.4)
        if 350 <= days <= 380:
            annual[end] = f["val"]
        if months in (3, 6, 9, 12):
            cumulative.setdefault(start, {})[months] = (end, f["val"])
        if 80 <= days <= 100:                                       # a stand-alone quarter, preferred
            quarters[end] = f["val"]
    for cum in cumulative.values():
        for m in (3, 6, 9, 12):
            if m in cum and (m == 3 or (m - 3) in cum):
                end, val = cum[m]
                if end not in quarters:
                    quarters[end] = val - (cum[m - 3][1] if m > 3 else 0)
    return quarters, annual


def _instant(facts: list[dict]) -> dict[str, float]:
    by: dict[str, dict] = {}
    for f in facts:
        if f.get("start"):
            continue
        if f["end"] not in by or f.get("filed", "") > by[f["end"]].get("filed", ""):
            by[f["end"]] = f
    return {e: f["val"] for e, f in by.items()}


def _near(series: dict[str, float], end: str, days: int = 8) -> float | None:
    if end in series:
        return series[end]
    target = _d(end)
    best = None
    for e, v in series.items():
        gap = abs((_d(e) - target).days)
        if gap <= days and (best is None or gap < best[0]):
            best = (gap, v)
    return best[1] if best else None


def _yoy(rows: list[dict], i: int, key: str) -> float | None:
    """Growth vs the same period a year earlier (quarters are ~91 days apart, so look for ~365)."""
    cur = rows[i]
    if cur.get(key) is None:
        return None
    target = _d(cur["end"]) - timedelta(days=365)
    for r in rows[i + 1:]:
        if abs((_d(r["end"]) - target).days) <= 12 and r.get(key):
            return (cur[key] / r[key] - 1) * 100 if r[key] > 0 else None
    return None


def _assemble(gaap: dict) -> dict[str, Any] | None:
    flow_q: dict[str, dict[str, float]] = {}
    flow_a: dict[str, dict[str, float]] = {}
    for name, tags in FLOW_TAGS.items():
        flow_q[name], flow_a[name] = _flows(_pick(gaap, tags))
    flow_q["eps"], flow_a["eps"] = _flows(_pick(gaap, EPS_TAGS, "USD/shares"))
    # Many filers report depreciation and intangible amortisation as separate lines instead of one
    # D&A total: when there is no up-to-date total, add the two.
    latest = max(flow_q["operating_income"], default="")
    if latest and max(flow_q["da"], default="") < latest:
        dep_q, dep_a = _flows(_pick(gaap, ["Depreciation"]))
        am_q, am_a = _flows(_pick(gaap, ["AmortizationOfIntangibleAssets"]))
        if dep_q and max(dep_q) >= latest:
            flow_q["da"] = {e: v + am_q.get(e, 0) for e, v in dep_q.items()}
            flow_a["da"] = {e: v + am_a.get(e, 0) for e, v in dep_a.items()}
    inst = {name: _instant(_pick(gaap, tags)) for name, tags in INSTANT_TAGS.items()}

    def build(ends: list[str], flows: dict[str, dict[str, float]]) -> list[dict]:
        rows = []
        for end in ends:
            r: dict[str, Any] = {"end": end}
            for k in ("revenue", "gross_profit", "operating_income", "net_income", "eps", "da", "op_cf", "capex"):
                r[k] = _near(flows[k], end, 4)
            oi, da = r["operating_income"], r.pop("da")
            r["ebitda"] = oi + da if oi is not None and da is not None else None
            r["capex"] = abs(r["capex"]) if r["capex"] is not None else None
            r["fcf"] = r["op_cf"] - r["capex"] if r["op_cf"] is not None and r["capex"] is not None else None
            for k in ("assets", "liabilities", "equity", "cash", "debt"):
                r[k] = _near(inst[k], end)
            if r["liabilities"] is None and r["assets"] is not None and r["equity"] is not None:
                r["liabilities"] = r["assets"] - r["equity"]
            rows.append(r)
        return rows

    q_ends = sorted({e for k in ("revenue", "net_income") for e in flow_q[k]}, reverse=True)[:9]
    a_ends = sorted({e for k in ("revenue", "net_income") for e in flow_a[k]}, reverse=True)[:5]
    quarterly, annual = build(q_ends, flow_q), build(a_ends, flow_a)
    if not quarterly and not annual:
        return None
    for rows in (quarterly, annual):
        for i in range(len(rows)):
            for k in ("revenue", "net_income", "eps"):
                rows[i][f"{k}_yoy"] = _yoy(rows, i, k)
    quarterly, annual = quarterly[:5], annual[:4]

    ttm = None
    if len(quarterly) >= 4:
        last4 = quarterly[:4]
        ttm = {k: (sum(r[k] for r in last4) if all(r[k] is not None for r in last4) else None)
               for k in ("revenue", "gross_profit", "operating_income", "net_income", "eps", "ebitda", "op_cf", "fcf")}
    return {"quarterly": quarterly, "annual": annual, "ttm": ttm}


async def _fetch_facts(cik: str) -> dict | None:
    async with _sem:
        try:
            async with httpx.AsyncClient(timeout=40, headers={"User-Agent": settings.sec_user_agent,
                                                              "Accept-Encoding": "gzip"}) as c:
                r = await c.get(FACTS_URL.format(cik=cik))
            if r.status_code != 200:
                logger.warning("sec_facts_http_error", status=r.status_code, cik=cik)
                return None
            return r.json()
        except Exception as e:  # noqa: BLE001 — financials are best-effort
            logger.warning("sec_facts_failed", cik=cik, error=str(e))
            return None


# ── Yahoo fallback (foreign filers; blocked on Render) ───────────
_YAHOO_ROWS = {
    "revenue": ["Total Revenue", "Operating Revenue"], "gross_profit": ["Gross Profit"],
    "operating_income": ["Operating Income"], "net_income": ["Net Income", "Net Income Common Stockholders"],
    "eps": ["Diluted EPS", "Basic EPS"], "ebitda": ["EBITDA", "Normalized EBITDA"],
    "op_cf": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "capex": ["Capital Expenditure"], "fcf": ["Free Cash Flow"],
    "assets": ["Total Assets"], "liabilities": ["Total Liabilities Net Minority Interest"],
    "equity": ["Stockholders Equity", "Common Stock Equity"],
    "cash": ["Cash And Cash Equivalents"], "debt": ["Total Debt"],
}


def _from_yahoo(stmt: dict[str, Any]) -> list[dict]:
    """Yahoo statement payload (income/balance/cash lists, one record per period) -> rows."""
    periods: dict[str, dict] = {}
    for section in ("income_statement", "balance_sheet", "cash_flow"):
        for rec in stmt.get(section) or []:
            end = str(rec.get("period", ""))[:10]
            if end:
                periods.setdefault(end, {}).update(rec)
    rows = []
    for end in sorted(periods, reverse=True):
        rec = periods[end]
        row: dict[str, Any] = {"end": end}
        for k, names in _YAHOO_ROWS.items():
            row[k] = next((rec[n] for n in names if rec.get(n) is not None), None)
        if row["capex"] is not None:
            row["capex"] = abs(row["capex"])
        rows.append(row)
    for i in range(len(rows)):
        for k in ("revenue", "net_income", "eps"):
            rows[i][f"{k}_yoy"] = _yoy(rows, i, k)
    return rows


async def _yahoo(symbol: str) -> dict[str, Any] | None:
    from app.services import fundamentals as fund
    try:
        q, a = await asyncio.gather(fund.get_fundamentals(symbol, "quarterly"), fund.get_fundamentals(symbol, "annual"))
    except Exception:  # noqa: BLE001
        return None
    quarterly, annual = _from_yahoo(q)[:5], _from_yahoo(a)[:4]
    if not quarterly and not annual:
        return None
    ttm = None
    if len(quarterly) >= 4:
        last4 = quarterly[:4]
        ttm = {k: (sum(r[k] for r in last4) if all(r.get(k) is not None for r in last4) else None)
               for k in ("revenue", "gross_profit", "operating_income", "net_income", "ebitda", "op_cf", "fcf")}
    return {"quarterly": quarterly, "annual": annual, "ttm": ttm}


async def get_financials(symbol: str, allow_yahoo: bool = True) -> dict[str, Any] | None:
    """{source, currency, quarterly[], annual[], ttm} (newest first) or None if nothing is available."""
    sym = symbol.upper()
    key = f"fin:v3:{sym}"   # (a hit may be Yahoo-sourced even when the caller passed allow_yahoo=False)
    try:
        r = await get_redis()
        hit = await r.get(key)
        if hit:
            return json.loads(hit)
    except Exception:  # noqa: BLE001
        r = None

    out: dict[str, Any] | None = None
    cik = _cik(sym)
    if cik:
        facts = await _fetch_facts(cik)
        gaap = (facts or {}).get("facts", {}).get("us-gaap")
        if gaap:
            built = await asyncio.to_thread(_assemble, gaap)
            if built:
                out = {"source": "SEC EDGAR", "currency": "USD", **built}
    if out is None and allow_yahoo:
        built = await _yahoo(sym)
        if built:
            out = {"source": "Yahoo Finance", "currency": None, **built}
    if out and r is not None:
        try:
            await r.set(key, json.dumps(out, default=str), ex=TTL)
        except Exception:  # noqa: BLE001
            pass
    return out
