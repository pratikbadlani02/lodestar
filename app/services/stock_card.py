"""One-call company snapshot for hover cards and the stock lookup: profile, analyst view, price.

Everything here is already cached by the services it calls (24h profile, 12h analysts, 5-minute
prices), so repeated hovers are cheap. Any piece can be missing — Yahoo is blocked on Render and the
fallbacks cover only part of it — and the card just omits what it does not have.
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.core.logging import get_logger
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


def _trim(text: str | None, limit: int = 420) -> str | None:
    if not text:
        return None
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(". ", 1)[0]
    return (cut if len(cut) > limit * 0.5 else text[:limit].rsplit(" ", 1)[0]) + ("." if cut != text[:limit] else "…")


async def get_card(symbol: str) -> dict[str, Any]:
    sym = symbol.upper()
    profile, analyst, perf = await asyncio.gather(
        fund.get_profile(sym, full=True), fund.get_analyst_data(sym), svc.get_performance([sym], max_age=300),
        return_exceptions=True,
    )
    profile = profile if isinstance(profile, dict) else {}
    analyst = analyst if isinstance(analyst, dict) else {}
    p = (perf[0].get(sym) if isinstance(perf, tuple) else None) or {}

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
        "dividend_yield": svc._num(profile.get("dividendYield")),
        "analyst": {
            **(consensus(analyst) or {}),
            "target_mean": target, "target_high": analyst.get("target_high"), "target_low": analyst.get("target_low"),
            "upside": (target / price - 1) * 100 if target and price else None,
            "sources": analyst.get("sources"),
        } if (consensus(analyst) or target) else None,
        "data_source": profile.get("data_source"),
        "_profile": profile,        # for classification; stripped by the API layer
    }
