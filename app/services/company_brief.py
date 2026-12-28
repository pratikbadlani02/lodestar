"""Business description for the stock card when the main profile source has none.

Yahoo (the normal source) is blocked on Render and Finnhub's profile carries no description, so:
  1. Financial Modeling Prep's profile (description, CEO, headcount, HQ, sector/industry) if a key is set;
  2. Wikipedia's article summary for the company — free, keyless, reachable from anywhere.
Wikipedia is matched by company name and then checked (it must read like a company article, and
preferably mention the ticker or an exchange) so "Block" or "Target" don't turn into the wrong page.
Results are cached for a week; nothing here raises.
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services import fmp
from app.services.control import get_redis

logger = get_logger(__name__)

TTL = 60 * 60 * 24 * 7
API = "https://en.wikipedia.org/w/api.php"
SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"

_SUFFIX = re.compile(r",?\s+(Inc\.?|Incorporated|Corporation|Corp\.?|Company|Co\.?|Ltd\.?|Limited|plc|PLC|N\.V\.|S\.A\.|SA|NV|AG|Holdings?|Group)\b.*$", re.I)
_COMPANY_WORDS = re.compile(r"\b(company|corporation|conglomerate|manufacturer|retailer|bank|holding|multinational|"
                            r"publicly traded|software|semiconductor|pharmaceutical|firm|provider|operator|producer|developer)\b", re.I)
_PRONUNCIATION = re.compile(r"\s*\((?:\s*[,;]?\s*|[^()]*[ˈˌəɪʊɛɔɑæʃʒθðŋ][^()]*)\)")


def _tidy(text: str) -> str:
    """Drop pronunciation guides and the empty brackets Wikipedia's plain text leaves behind."""
    return " ".join(_PRONUNCIATION.sub("", text or "").split())


def _clean_name(name: str) -> str:
    name = re.sub(r"\s*\(.*?\)", "", name or "")
    return _SUFFIX.sub("", name).strip(" ,.")


_EXCHANGE = re.compile(r"NASDAQ|NYSE|New York Stock Exchange|S&P 500|Nasdaq", re.I)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower().replace("&", "and"))


def _same_name(title: str, name: str) -> bool:
    """Same company name once corporate suffixes and a leading "The" are dropped, or the article title is a
    shorter form of it ("Palantir" for "Palantir Technologies", "Nvidia" for "NVIDIA"). A *longer* title
    ("Coca-Cola HBC" for "Coca-Cola") is a different company and does not count."""
    a, b = _norm(re.sub(r"^the\s+", "", _clean_name(title), flags=re.I)), _norm(re.sub(r"^the\s+", "", name, flags=re.I))
    return bool(a and b) and (a == b or b.startswith(a))


# An article about a product, person or show can mention "company"; the first sentence tells them apart.
_NOT_A_COMPANY = re.compile(r"\b(soft drink|beverage|brand of|brand|album|film|television|series|song|novel|video game|"
                            r"born|surname|disambiguation|may refer to)\b", re.I)


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=[a-z0-9\)])\.\s", text.strip(), maxsplit=1)[0][:300]


async def _search(client: httpx.AsyncClient, query: str) -> list[dict]:
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrlimit": 5, "gsrsearch": query,
        "prop": "extracts|description|info", "inprop": "url", "exintro": 1, "explaintext": 1,
        "exsentences": 4, "redirects": 1,
    }
    r = await client.get(API, params=params)
    if r.status_code == 429:                    # polite retry once; hover traffic is low and cached for a week
        await asyncio.sleep(float(r.headers.get("retry-after", 2)))
        r = await client.get(API, params=params)
    if r.status_code != 200:
        logger.warning("wikipedia_http_error", status=r.status_code, query=query)
        return []
    return sorted((r.json().get("query", {}).get("pages") or {}).values(), key=lambda p: p.get("index", 99))


async def _wikipedia(client: httpx.AsyncClient, name: str, ticker: str) -> dict[str, Any] | None:
    base = _clean_name(name)
    if not base:
        return None
    # Two tries: by company name, then by name + ticker/exchange (catches "Alphabet", "AMD", ...).
    for query in (f'"{base}" company', f"{base} {ticker} NASDAQ NYSE company"):
        best: tuple[int, dict] | None = None
        for page in await _search(client, query):
            text = f"{page.get('description') or ''} {page.get('extract') or ''}"
            title = page.get("title") or ""
            if not _COMPANY_WORDS.search(text) or _NOT_A_COMPANY.search(_first_sentence(page.get("extract") or "")):
                continue
            score = 1
            if re.search(rf"\b{re.escape(ticker)}\b", text):
                score += 3
            if _EXCHANGE.search(text):
                score += 2
            if _same_name(title, base):
                score += 3
            if _norm(title) == _norm(ticker):
                score += 3
            if best is None or score > best[0]:
                best = (score, page)
        if best and best[0] >= 4:               # require real evidence, not just "company-ish"
            page = best[1]
            return {"longBusinessSummary": _tidy(page.get("extract") or ""), "_source": "Wikipedia",
                    "_url": page.get("fullurl")}
    return None


async def get_brief(symbol: str, name: str | None) -> dict[str, Any]:
    """Profile-shaped extras ({longBusinessSummary, companyOfficers, ...}) plus ``_source``; may be empty."""
    sym = symbol.upper()
    key = f"brief:v1:{sym}"
    r = None
    try:
        r = await get_redis()
        hit = await r.get(key)
        if hit:
            return json.loads(hit)
    except Exception:  # noqa: BLE001
        r = None

    out: dict[str, Any] = {}
    prof = await fmp.company_profile(sym)
    if prof.get("longBusinessSummary"):
        out = {**prof, "_source": "Financial Modeling Prep"}
    elif name:
        try:
            async with httpx.AsyncClient(timeout=15, headers={"User-Agent": settings.sec_user_agent}) as client:
                out = await _wikipedia(client, name, sym) or {}
        except Exception as e:  # noqa: BLE001
            logger.warning("wikipedia_brief_failed", symbol=sym, error=str(e))
    if out and r is not None:
        try:
            await r.set(key, json.dumps(out), ex=TTL)
        except Exception:  # noqa: BLE001
            pass
    return out
