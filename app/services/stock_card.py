"""One-call company snapshot for hover cards and the stock lookup: profile, analyst view, price.

Everything here is already cached by the services it calls (24h profile, 12h analysts, 5-minute
prices), so repeated hovers are cheap. Any piece can be missing — Yahoo is blocked on Render and the
fallbacks cover only part of it — and the card just omits what it does not have.
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.core.logging import get_logger
from app.services import company_brief
from app.services import fundamentals as fund
from app.services import subsectors as svc

logger = get_logger(__name__)

_KEY_LABELS = {
    "strong_buy": "Strong buy", "buy": "Buy", "hold": "Hold",
    "underperform": "Underperform", "sell": "Sell", "strong_sell": "Strong sell",
}


def consensus(analyst: dict[str, Any]) -> dict[str, Any] | None:
    """Overall analyst call + the rating counts behind it."""
    buy, hold, sell = (analyst.get(k) or 0 for k in
                       ("number_of_buy_ratings", "number_of_hold_ratings", "number_of_sell_ratings"))
    total = buy + hold + sell
    key = analyst.get("recommendation_key")
    label = _KEY_LABELS.get(str(key).lower()) if key and key != "none" else None
    if not label and total:
        score = (buy - sell) / total
        label = ("Strong buy" if score >= 0.6 else "Buy" if score >= 0.25
                 else "Sell" if score <= -0.25 else "Hold")
    if not label and not total:
        return None
    return {
        "label": label, "mean": analyst.get("recommendation_mean"),
        "buy": buy, "hold": hold, "sell": sell,
        "analysts": analyst.get("number_of_analysts") or (total or None),
    }


def _trim(text: str | None, limit: int = 900) -> str | None:
    if not text:
        return None
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(". ", 1)[0]
    return (cut if len(cut) > limit * 0.5 else text[:limit].rsplit(" ", 1)[0]) + ("." if cut != text[:limit] else "…")


def _div_yield(profile: dict[str, Any]) -> float | None:
    v = svc._num(profile.get("dividendYield"))
    if v is None:
        return None
    return v * 100 if profile.get("data_source") == "Finnhub" else v


def _ceo(officers: Any) -> str | None:
    for o in officers or []:
        title = str(o.get("title") or "").lower()
        if "chief executive" in title or title.startswith("ceo") or " ceo" in title:
            return " ".join(str(o.get("name") or "").split()) or None
    return None


async def get_card(symbol: str) -> dict[str, Any]:
    sym = symbol.upper()
    profile, analyst, perf = await asyncio.gather(
        fund.get_profile(sym, full=True), fund.get_analyst_data(sym), svc.get_performance([sym], max_age=300),
        return_exceptions=True,
    )
    profile = dict(profile) if isinstance(profile, dict) else {}
    analyst = analyst if isinstance(analyst, dict) else {}
    p = (perf[0].get(sym) if isinstance(perf, tuple) else None) or {}

    # No description (Yahoo blocked, Finnhub has none) or no industry: borrow from FMP / Wikipedia.
    brief_src = None
    if not profile.get("longBusinessSummary") or not (profile.get("sector") or profile.get("industry")):
        extra = await company_brief.get_brief(sym, profile.get("shortName") or profile.get("longName"))
        for k in ("longBusinessSummary", "companyOfficers", "fullTimeEmployees", "city", "state", "country",
                  "website", "sector", "industry"):
            if not profile.get(k) and extra.get(k):
                profile[k] = extra[k]
                if k == "longBusinessSummary":
                    brief_src = {"source": extra.get("_source"), "url": extra.get("_url")}

    metrics = svc._reduce_profile(sym, profile)      # same currency guards as the tables
    price = p.get("price") or profile.get("regularMarketPrice")
    target = analyst.get("target_mean")
    return {
        "symbol": sym,
        "name": profile.get("shortName") or profile.get("longName"),
        "sector": profile.get("sector"),
        "industry": profile.get("industry"),
        "summary": _trim(profile.get("longBusinessSummary")),
        "website": profile.get("website"),
        "country": profile.get("country"),
        "employees": profile.get("fullTimeEmployees"),
        "brief": {
            "ceo": _ceo(profile.get("companyOfficers")),
            "headquarters": ", ".join(str(x) for x in (profile.get("city"), profile.get("state"), profile.get("country")) if x) or None,
            "exchange": profile.get("exchange"),
            "employees": profile.get("fullTimeEmployees"),
            "website": profile.get("website"),
            "source": (brief_src or {}).get("source"),
            "source_url": (brief_src or {}).get("url"),
        },
        "stats": {
            "open": svc._num(profile.get("regularMarketOpen")),
            "high": svc._num(profile.get("regularMarketDayHigh")),
            "low": svc._num(profile.get("regularMarketDayLow")),
            "prev_close": svc._num(profile.get("regularMarketPreviousClose")),
            "volume": svc._num(profile.get("regularMarketVolume")),
            "avg_volume": svc._num(profile.get("averageVolume")),
            "shares": svc._num(profile.get("sharesOutstanding")),
            "float": svc._num(profile.get("floatShares")),
            "eps": svc._num(profile.get("trailingEps")),
            "price_to_book": svc._num(profile.get("priceToBook")),
            "peg": svc._num(profile.get("pegRatio")),
            "gross_margin": metrics["gross_margin"],
            "net_margin": svc._num(profile.get("profitMargins")),
            "roe": svc._num(profile.get("returnOnEquity")),
            "debt_to_equity": svc._num(profile.get("debtToEquity")),
            "eps_growth": metrics["eps_growth"],
        },
        "price": price,
        "change_1d": p.get("change_1d"),
        "change_1m": p.get("change_1m"),
        "change_ytd": p.get("change_ytd"),
        "from_high": p.get("from_high"),
        "market_cap": metrics["market_cap"],
        "pe": metrics["pe"], "fwd_pe": metrics["fwd_pe"], "ps": metrics["ps"],
        "rev_growth": metrics["rev_growth"], "op_margin": metrics["op_margin"],
        "reporting_currency": metrics["reporting_currency"],
        "beta": svc._num(profile.get("beta")),
        "high_52w": svc._num(profile.get("fiftyTwoWeekHigh")),
        "low_52w": svc._num(profile.get("fiftyTwoWeekLow")),
        # Yahoo reports yield in percent (0.31 = 0.31%), the Finnhub fallback as a fraction; return percent.
        "dividend_yield": _div_yield(profile),
        "analyst": {
            **(consensus(analyst) or {}),
            "target_mean": target, "target_high": analyst.get("target_high"), "target_low": analyst.get("target_low"),
            "upside": (target / price - 1) * 100 if target and price else None,
            "sources": analyst.get("sources"),
        } if (consensus(analyst) or target) else None,
        "data_source": profile.get("data_source"),
        "_profile": profile,        # for classification; stripped by the API layer
    }
