"""AI company snapshot for a subsector page.

One Gemini call per subsector, grounded with Google Search (the Gemini API's built-in tool), so it sees
the companies together and can compare them. We hand it the numbers we already hold (market cap,
valuation, growth, margins, price momentum); it adds what each business does and why it is different,
using current web information, and returns JSON the page renders as cards.

Generation is a background job (like the sentiment scanner): the POST starts it, the page polls GET.
The finished snapshot is stored in `subsector_summaries` (one row per slug) so it survives restarts and
costs nothing to show again; a user presses Refresh to regenerate it.

Educational only: the prompt forbids buy/sell calls and price targets. Nothing here raises to the
caller except `Refused` (limits / not configured); upstream failures become an `error` state.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus

import httpx
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.db import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.models import Subsector, SubsectorSummary
from app.services import subsectors as svc
from app.services.control import get_redis
from app.services.subsector_blurbs import info_for

logger = get_logger(__name__)

BATCH_SIZE = 12              # companies written up per Gemini call (a big subsector takes several calls)
STATE_TTL = 300              # a "generating" marker lives this long if the job dies
ERROR_TTL = 600
STALE_AFTER_DAYS = 365      # a snapshot rarely goes out of date; it is only flagged after a year
HTTP_TIMEOUT = 150.0
STUDIO = "https://generativelanguage.googleapis.com/v1beta/models"
VERTEX = "https://aiplatform.googleapis.com/v1/publishers/google/models"


class Refused(Exception):
    """The request can't start (not configured, daily limit, bad slug). Message is user-safe."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def enabled() -> bool:
    return bool(settings.gemini_api_key)


# ── Prompt ────────────────────────────────────────────────────────
def _fmt(v: Any, suffix: str = "", digits: int = 1) -> str:
    if v is None:
        return "n/a"
    try:
        return f"{float(v):.{digits}f}{suffix}"
    except (TypeError, ValueError):
        return "n/a"


def _cap(v: Any) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "n/a"
    for div, unit in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(x) >= div:
            return f"${x / div:.1f}{unit}"
    return f"${x:,.0f}"


def _facts_line(r: dict) -> str:
    return (f"{r['symbol']} | {r.get('name') or r['symbol']} | mkt cap {_cap(r.get('market_cap'))} | "
            f"P/E {_fmt(r.get('pe'))} | fwd P/E {_fmt(r.get('fwd_pe'))} | P/S {_fmt(r.get('ps'))} | "
            f"EV/EBITDA {_fmt(r.get('ev_ebitda'))} | revenue {_cap(r.get('revenue'))} | net income {_cap(r.get('net_income'))} | "
            f"op cash flow {_cap(r.get('op_cf'))} | free cash flow {_cap(r.get('fcf'))} (last 12 months) | rev growth {_fmt(_pct(r.get('rev_growth')), '%')} | "
            f"op margin {_fmt(_pct(r.get('op_margin')), '%')} | 1M {_fmt(r.get('change_1m'), '%')} | "
            f"3M {_fmt(r.get('change_3m'), '%')} | YTD {_fmt(r.get('change_ytd'), '%')}")


def _pct(v: Any) -> float | None:
    """Growth and margin fields are fractions (0.12 = 12%); show them as percentages."""
    try:
        return None if v is None else float(v) * 100
    except (TypeError, ValueError):
        return None


def build_prompt(sub_name: str, sector_name: str, slug: str, rows: list[dict], total: int,
                 peers: list[dict] | None = None, overview: bool = True) -> str:
    """``rows`` are the companies to write up in this call; ``peers`` (all names in the subsector) give the
    comparison context when the subsector is split over several calls. ``overview=False`` asks for the
    companies only (the later batches of a big subsector)."""
    info = info_for(slug) or {}
    context = " ".join(x for x in (info.get("what"), info.get("drivers")) if x)
    table = "\n".join(_facts_line(r) for r in rows)
    symbols = ", ".join(r["symbol"] for r in rows)
    peer_block = ""
    if peers and len(peers) > len(rows):
        peer_block = ("\n\nFor comparison, the whole group of {n} (largest first); use it for vs_peers, but write up only the "
                      "companies listed above:\n{t}").format(n=len(peers), t="\n".join(_facts_line(p) for p in peers))
    head = ('  "overview": "3-4 sentences: what this subsector is, what drives it, and how the companies differ",\n'
            if overview else "")
    tail = (',\n  "compare_tips": ["3-4 bullets: how to compare these companies and what to look at first"],\n'
            '  "watch": ["2-3 bullets: current themes or events worth following for this subsector"]' if overview else "")
    return f"""You are an equity research assistant writing a plain-English briefing for a retail investor who is learning.

Subsector: {sub_name} (sector: {sector_name}). {context}

Companies to cover ({len(rows)} of the {total} tracked, largest by market cap first). Figures are from our own data feed; "n/a" means missing, never zero:
{table}{peer_block}

Use Google Search to check what each company actually does today and what sets it apart (recent products, segments, moat, strategy, notable risks). Prefer recent, reputable sources. If you cannot confirm something, say so rather than guess. Do not invent numbers: when you cite a figure, it must come from the table above or a source you found.

Write for a beginner: short sentences, define jargon in passing. This is education, NOT advice: no buy/sell/hold calls, no price targets, no predictions of returns.

Return ONLY one JSON object (no markdown fences, no commentary) with exactly this shape:
{{
{head}  "companies": [
    {{
      "symbol": "one of: {symbols}",
      "unique_proposition": "1-2 sentences: what it does and what makes it different from the others here",
      "strengths": ["2-3 short points"],
      "risks": ["2-3 short points"],
      "vs_peers": "1 sentence using the figures above (e.g. richer or cheaper valuation than the group, faster or slower growth)",
      "bull_case": "1 sentence",
      "bear_case": "1 sentence",
      "suits": "who this kind of stock tends to suit, e.g. growth, income, turnaround, defensive, speculative"
    }}
  ]{tail}
}}
Include every company listed, in the same order."""


# ── Gemini call ───────────────────────────────────────────────────
def _targets() -> list[tuple[str, str]]:
    """(label, url-prefix) endpoints to try, best guess first.

    The AI Studio API (generativelanguage) goes first: it also accepts the "AQ." keys Google now issues,
    while the Vertex API needs its own API enabled on the key's Cloud project (a 403 otherwise). Vertex is
    the fallback.
    """
    if settings.gemini_api_base:
        return [("custom", settings.gemini_api_base.rstrip("/"))]
    return [("studio", STUDIO), ("vertex", VERTEX)]


def _models() -> list[str]:
    """Primary model first, then the fallback(s). Gemma is a second, separately rate-limited pool."""
    seen: dict[str, None] = {}
    for m in (settings.gemini_model, settings.gemini_fallback_model, "gemma-4-26b-a4b-it"):
        if m:
            seen[m] = None
    return list(seen)


def _err_info(resp: httpx.Response) -> tuple[str, float | None]:
    """(short reason, seconds Google says to wait). The reason names the quota that was hit when Google says so."""
    try:
        err = resp.json().get("error", {})
    except Exception:  # noqa: BLE001 — an HTML error page (e.g. a network filter) is not JSON
        err = {}
    msg = err.get("message")
    if not msg:
        ctype = resp.headers.get("content-type", "")
        return ("blocked by a proxy or filter (non-JSON response)" if "html" in ctype else (resp.text or "")[:120]), None
    msg = " ".join(str(msg).split())
    msg = re.split(r"(?<=[.!?])\s", msg, maxsplit=1)[0][:150]        # first sentence only
    delay, quotas = None, []
    for d in err.get("details") or []:
        if not isinstance(d, dict):
            continue
        if str(d.get("@type", "")).endswith("RetryInfo"):
            m = re.match(r"([\d.]+)s", str(d.get("retryDelay", "")))
            delay = float(m.group(1)) if m else None
        for v in d.get("violations") or []:
            q = (v or {}).get("quotaId") or (v or {}).get("quotaMetric")
            if q:
                quotas.append(str(q).split("/")[-1][:70])
    extra = []
    if quotas:
        extra.append("quota: " + ", ".join(dict.fromkeys(quotas)))
    if delay is not None:
        extra.append(f"retry in {delay:.0f}s")
    return msg + (f" [{'; '.join(extra)}]" if extra else ""), delay


def _err_text(resp: httpx.Response) -> str:
    return _err_info(resp)[0]


class GeminiError(Exception):
    def __init__(self, message: str, rate_limited: bool = False):
        super().__init__(message)
        self.rate_limited = rate_limited      # Google capped or throttled the key: slow down, don't hammer


_PREAMBLE = "You write careful, factual, educational research briefings. Output valid JSON only.\n\n"
_NO_SEARCH_NOTE = ("\n\nNote: live web search is unavailable for this request. Use only what you reliably know, "
                   "say \"not confirmed\" when unsure, and do not present anything as current news.")


def _body(prompt: str, grounded: bool) -> dict[str, Any]:
    # The system text rides in the prompt itself: not every model on this API accepts systemInstruction.
    body: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": _PREAMBLE + prompt + ("" if grounded else _NO_SEARCH_NOTE)}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 16000},
    }
    if grounded:
        body["tools"] = [{"google_search": {}}]
    return body


RETRY_MAX_WAIT = 20.0      # wait at most this long for a "retry in Ns" before moving to the next model


async def _post(client: httpx.AsyncClient, url: str, headers: dict, body: dict) -> httpx.Response:
    """POST, retrying once after a short wait when Google says it is briefly busy (503) or rate-limited with a
    small retry delay (429). A daily-quota 429 carries a long or no delay, so it moves on immediately."""
    resp = await client.post(url, headers=headers, json=body)
    if resp.status_code in (429, 503):
        _msg, delay = _err_info(resp)
        wait = delay if delay is not None else (4.0 if resp.status_code == 503 else None)
        if wait is not None and wait <= RETRY_MAX_WAIT:
            await asyncio.sleep(wait + 0.5)
            resp = await client.post(url, headers=headers, json=body)
    return resp


async def _call_gemini(prompt: str) -> dict[str, Any]:
    """Returns {"text", "sources", "queries", "model", "grounded"}. Raises GeminiError with a short, key-free reason.

    Order: for each endpoint, each model in turn (Gemini 3.5 Flash-Lite, then Gemma 4). A model is skipped on
    404 / 429 / 5xx; a 400 is retried once without Google Search (a model that can't do grounding still
    writes the briefing, from its own knowledge, and the page says so). 401/403 means the key or project
    is the problem, so other models are not tried on that endpoint.
    """
    headers = {"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"}
    problems: list[str] = []
    rate_limited = False
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
        for label, prefix in _targets():
            stop_endpoint = False
            key_accepted = False         # Google answered 400/429/5xx: the key works here, so another endpoint won't help
            for model in _models():
                for grounded in (True, False):
                    try:
                        resp = await _post(client, f"{prefix}/{model}:generateContent", headers, _body(prompt, grounded))
                    except httpx.HTTPError as e:
                        problems.append(f"{label}: {type(e).__name__}")
                        stop_endpoint = True
                        break
                    if resp.status_code == 200:
                        parsed = _read_response(resp.json())
                        if parsed:
                            return {**parsed, "model": model, "grounded": grounded}
                        problems.append(f"{label}/{model}: empty answer")
                        break
                    reason = _err_text(resp)
                    problems.append(f"{label}/{model}: {resp.status_code} {reason}")
                    key_accepted = key_accepted or resp.status_code in (400, 429, 500, 503)
                    if grounded and (resp.status_code == 400
                                     or (resp.status_code == 429 and re.search(r"search|ground", reason, re.I))):
                        continue                                  # retry the same model without Google Search
                    rate_limited = rate_limited or resp.status_code == 429
                    stop_endpoint = resp.status_code in (401, 403)
                    break
                if stop_endpoint:
                    break
            if key_accepted:
                break
    detail = "; ".join(dict.fromkeys(problems))[:900]
    if rate_limited and detail:
        raise GeminiError(f"Google rate-limited or capped this key. {detail}", rate_limited=True)
    raise GeminiError(detail or "no response from Gemini")


def _read_response(data: dict) -> dict[str, Any] | None:
    cands = data.get("candidates") or []
    if not cands:
        return None
    cand = cands[0]
    # Skip "thought" parts (some models return their reasoning alongside the answer).
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", [])
                   if isinstance(p, dict) and not p.get("thought"))
    if not text.strip():
        return None
    gm = cand.get("groundingMetadata") or {}
    sources: dict[str, dict] = {}
    for ch in gm.get("groundingChunks") or []:
        web = ch.get("web") or {}
        if web.get("uri"):
            sources.setdefault(web["uri"], {"url": web["uri"], "title": (web.get("title") or "")[:120]})
    queries = [q for q in (gm.get("webSearchQueries") or []) if isinstance(q, str)][:8]
    return {"text": text, "sources": list(sources.values())[:15], "queries": queries}


# ── Parse / validate ──────────────────────────────────────────────
def _s(v: Any, limit: int = 600) -> str:
    return " ".join(str(v).split())[:limit] if v not in (None, "") else ""


def _list(v: Any, n: int = 4, limit: int = 240) -> list[str]:
    items = v if isinstance(v, list) else ([v] if v else [])
    return [t for t in (_s(i, limit) for i in items) if t][:n]


def parse_summary(text: str, allowed: dict[str, str], allow_empty: bool = False) -> dict[str, Any]:
    """Pull the JSON object out of the model's answer and keep only what we render.

    ``allowed`` maps each covered symbol to its name; companies the model made up are dropped.
    """
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        raise GeminiError("the model did not return JSON")
    try:
        raw = json.loads(t[start:end + 1])
    except json.JSONDecodeError as e:
        raise GeminiError(f"the model returned malformed JSON ({e.msg})") from None
    companies, seen = [], set()
    for c in raw.get("companies") or []:
        sym = _s(c.get("symbol"), 20).upper() if isinstance(c, dict) else ""
        if sym not in allowed or sym in seen:
            continue
        seen.add(sym)
        companies.append({
            "symbol": sym, "name": allowed[sym],
            "unique_proposition": _s(c.get("unique_proposition")),
            "strengths": _list(c.get("strengths"), 3), "risks": _list(c.get("risks"), 3),
            "vs_peers": _s(c.get("vs_peers")), "bull_case": _s(c.get("bull_case")),
            "bear_case": _s(c.get("bear_case")), "suits": _s(c.get("suits"), 120),
        })
    if not companies and not allow_empty:
        raise GeminiError("the model's answer had no usable company entries")
    return {
        "overview": _s(raw.get("overview"), 1200),
        "companies": companies,
        "compare_tips": _list(raw.get("compare_tips"), 5, 300),
        "watch": _list(raw.get("watch"), 4, 300),
    }


# ── State, limits and storage ─────────────────────────────────────
def _state_key(slug: str) -> str:
    return f"aisum:state:{slug}"


async def _stored(slug: str) -> dict[str, Any] | None:
    async with AsyncSessionLocal() as db:
        row = await db.get(SubsectorSummary, slug)
    if not row:
        return None
    data = json.loads(row.payload)
    gen = row.generated_at
    age_days = (datetime.now(timezone.utc) - gen).days if gen else None
    return {**data, "model": row.model, "generated_by": row.generated_by,
            "generated_at": gen.isoformat() if gen else None,
            "stale": bool(age_days is not None and age_days >= STALE_AFTER_DAYS)}


async def status(slug: str) -> dict[str, Any]:
    out: dict[str, Any] = {"slug": slug, "enabled": enabled(), "status": "none", "summary": await _stored(slug)}
    if out["summary"]:
        out["status"] = "ready"
    try:
        r = await get_redis()
        raw = await r.get(_state_key(slug))
        if raw:
            st = json.loads(raw)
            if st.get("status") == "generating":
                out["status"] = "generating"
            elif st.get("status") == "error":
                out["error"] = st.get("error")
                out["status"] = "error" if not out["summary"] else "ready"
    except Exception as e:  # noqa: BLE001 — Redis down: report what is stored
        logger.warning("ai_summary_state_read_failed", error=str(e))
    return out


async def _consume_quota(user: str) -> None:
    limit = settings.ai_summary_daily_limit
    r = await get_redis()
    key = f"aisum:quota:{user}:{datetime.now(timezone.utc):%Y%m%d}"
    used = await r.incr(key)
    if used == 1:
        await r.expire(key, 60 * 60 * 26)
    if used > limit:
        await r.decr(key)
        raise Refused(f"Daily limit of {limit} AI snapshots reached; try again tomorrow.", 429)


async def start(slug: str, user: str, is_admin: bool, force: bool = False) -> dict[str, Any]:
    """Begin generating a snapshot in the background.

    A subsector that already has one is left alone: a plain request just returns it, so nobody pays for a
    rewrite by accident. Only an admin can replace it (``force``)."""
    if not enabled():
        raise Refused("AI snapshots are not configured on this server (no GEMINI_API_KEY).", 503)
    if await _stored(slug):
        if not force:
            return await status(slug)
        if not is_admin:
            raise Refused("A snapshot already exists; only an admin can replace it.", 403)
    async with AsyncSessionLocal() as db:
        known = (await db.execute(select(Subsector.id).where(Subsector.slug == slug))).first()
    if not known:
        raise Refused("Unknown subsector.", 404)
    r = await get_redis()
    # A stored failure must not block a retry: only an in-flight job holds the slot.
    try:
        prev = json.loads(await r.get(_state_key(slug)) or "{}")
    except (ValueError, TypeError):
        prev = {}
    if prev.get("status") == "error":
        await r.delete(_state_key(slug))
    locked = await r.set(_state_key(slug), json.dumps({"status": "generating", "by": user, "at": time.time()}),
                         ex=STATE_TTL, nx=True)
    if locked:
        if not is_admin:
            try:
                await _consume_quota(user)
            except Refused:
                await r.delete(_state_key(slug))
                raise
        from app.tasks import dispatch  # lazy: avoid a circular import at module load
        dispatch(generate(slug, user))
    return await status(slug)


async def _load_rows(slug: str) -> tuple[str, str, list[dict]]:
    """(subsector name, sector name, every company's figures, largest by market cap first)."""
    async with AsyncSessionLocal() as db:
        sub = (await db.execute(
            select(Subsector).where(Subsector.slug == slug)
            .options(selectinload(Subsector.members), selectinload(Subsector.sector))
        )).scalars().first()
        if not sub:
            raise GeminiError("unknown subsector")
        syms = [m.symbol for m in sub.members]
        name, sector_name = sub.name, sub.sector.name
    perf, _err = await svc.get_performance(syms, max_age=svc.DEFAULT_MAX_AGE)
    metrics, _pending = await svc.get_metrics(syms)
    rows = svc.build_rows(syms, perf, metrics)
    rows.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)
    return name, sector_name, rows


def _merge_unique(old: list[dict], new: list[dict], key: str) -> list[dict]:
    seen = {x.get(key) for x in old}
    return old + [x for x in new if x.get(key) not in seen]


async def generate(slug: str, user: str, topup: bool = False) -> Exception | None:
    """Background job: gather data, call Gemini, validate, store. Returns the error (None on success).

    Every company is written up, in batches of ``BATCH_SIZE`` (one call each; the first also writes the
    overview, tips and themes). ``topup=True`` only writes the names an existing snapshot lacks and merges
    them in, leaving what is already there untouched. If a later batch fails, what was written so far is
    kept (the snapshot then covers fewer names than the subsector has, and a top-up can finish it)."""
    r = await get_redis()
    try:
        name, sector_name, rows = await _load_rows(slug)
        if not rows:
            raise GeminiError("this subsector has no companies yet")
        existing = await _stored(slug) if topup else None
        have = {c["symbol"] for c in (existing or {}).get("companies", [])}
        gave_up = set((existing or {}).get("gave_up", []))
        todo = [x for x in rows if x["symbol"] not in have and x["symbol"] not in gave_up]
        if not todo:
            await r.delete(_state_key(slug))
            return None
        names = {x["symbol"]: x.get("name") or x["symbol"] for x in rows}

        base = {k: v for k, v in (existing or {}).items() if k not in ("model", "generated_by", "generated_at", "stale")}
        companies: list[dict] = list(base.get("companies", []))
        sources: list[dict] = list(base.get("sources", []))
        searches: list[dict] = list(base.get("searches", []))
        overview, tips, watch = base.get("overview", ""), base.get("compare_tips", []), base.get("watch", [])
        grounded, model, wrote, failure = bool(base.get("grounded", True)), None, 0, None
        for i in range(0, len(todo), BATCH_SIZE):
            batch = todo[i:i + BATCH_SIZE]
            try:
                result = await _call_gemini(build_prompt(name, sector_name, slug, batch, len(rows), peers=rows,
                                                         overview=existing is None and i == 0))
                parsed = parse_summary(result["text"], {x["symbol"]: names[x["symbol"]] for x in batch},
                                       allow_empty=existing is not None)   # a top-up may legitimately add nothing
            except GeminiError as e:
                if not wrote:
                    raise
                failure = e              # keep the batches already written; a top-up finishes the rest
                logger.warning("ai_summary_partial", slug=slug, written=wrote, error=str(e)[:200])
                break
            if existing is None and i == 0:
                overview, tips, watch = parsed["overview"], parsed["compare_tips"], parsed["watch"]
            companies += parsed["companies"]
            wrote += len(parsed["companies"])
            model = model or result["model"]
            grounded = grounded and result["grounded"]
            sources = _merge_unique(sources, result["sources"], "url")
            searches = _merge_unique(searches, [{"q": q, "url": f"https://www.google.com/search?q={quote_plus(q)}"}
                                                for q in result["queries"]], "q")
            await r.expire(_state_key(slug), STATE_TTL)        # long subsectors take several calls: keep the marker alive
        order = {x["symbol"]: n for n, x in enumerate(rows)}
        companies.sort(key=lambda c: order.get(c["symbol"], len(order)))
        if topup and failure is None:                          # a name asked for twice and still missing is skipped from now on
            gave_up |= {x["symbol"] for x in todo} - {c["symbol"] for c in companies}
        payload = {
            "overview": overview, "companies": companies, "compare_tips": tips, "watch": watch,
            "covered": len(companies), "total": len(rows),
            "grounded": grounded, "sources": sources[:15], "searches": searches[:12],
            **({"gave_up": sorted(gave_up)} if gave_up else {}),
        }
        async with AsyncSessionLocal() as db:
            row = await db.get(SubsectorSummary, slug)
            if row:
                row.payload = json.dumps(payload)
                if existing is None:
                    row.model, row.generated_by, row.generated_at = model, user, datetime.now(timezone.utc)
            else:
                db.add(SubsectorSummary(slug=slug, payload=json.dumps(payload), model=model, generated_by=user))
            await db.commit()
        await r.delete(_state_key(slug))
        logger.info("ai_summary_done", slug=slug, companies=len(companies), total=len(rows), model=model, topup=topup)
        return failure
    except Exception as e:  # noqa: BLE001 — surface a short, key-free reason to the page
        msg = str(e) if isinstance(e, GeminiError) else f"unexpected error ({type(e).__name__})"
        if settings.gemini_api_key:
            msg = msg.replace(settings.gemini_api_key, "[key]")
        logger.error("ai_summary_failed", slug=slug, error=msg)
        await r.set(_state_key(slug), json.dumps({"status": "error", "error": msg}), ex=ERROR_TTL)
        return e


# ── Background pre-warm ───────────────────────────────────────────
PAUSE_KEY = "aisum:prewarm:pause"


async def _next_candidate() -> tuple[str, bool] | None:
    """The next subsector to work on: one with no snapshot first (biggest first), then snapshots that
    cover fewer names than the subsector now has. Skips any in flight, recently failed or on cooldown."""
    r = await get_redis()
    async with AsyncSessionLocal() as db:
        subs = (await db.execute(select(Subsector).options(selectinload(Subsector.members)))).scalars().all()
        rows = {s.slug: s for s in (await db.execute(select(SubsectorSummary))).scalars().all()}
    fresh, partial = [], []
    for s in subs:
        members = {m.symbol for m in s.members}
        if not members:
            continue
        if await r.exists(_state_key(s.slug), f"aisum:prewarm:skip:{s.slug}"):
            continue
        row = rows.get(s.slug)
        if row is None:
            fresh.append((len(members), s.slug))
            continue
        try:
            data = json.loads(row.payload)
        except (ValueError, TypeError):
            continue
        missing = members - {c.get("symbol") for c in data.get("companies", [])} - set(data.get("gave_up", []))
        if missing:
            partial.append((len(missing), s.slug))
    if fresh:
        return max(fresh)[1], False
    if partial:
        return max(partial)[1], True
    return None


async def prewarm_next() -> None:
    """Scheduler tick: write up one subsector in the background so visitors never wait for it.

    Gentle on purpose: one subsector per tick, a daily cap, and a pause when Google reports a rate or
    daily limit, so it never uses up the quota that a person clicking Generate needs."""
    if not (enabled() and settings.ai_summary_prewarm):
        return
    try:
        r = await get_redis()
        if await r.exists(PAUSE_KEY):
            return
        day = f"aisum:prewarm:count:{datetime.now(timezone.utc):%Y%m%d}"
        if int(await r.get(day) or 0) >= settings.ai_summary_prewarm_daily:
            return
        nxt = await _next_candidate()
        if not nxt:
            return
        slug, topup = nxt
        if not await r.set(_state_key(slug), json.dumps({"status": "generating", "by": "system", "at": time.time()}),
                           ex=STATE_TTL, nx=True):
            return                                              # someone else is already on it
        if await r.incr(day) == 1:
            await r.expire(day, 60 * 60 * 26)
        err = await generate(slug, "system", topup=topup)
        if err is None:
            return
        if getattr(err, "rate_limited", False):
            hours = 6 if re.search(r"day", str(err), re.I) else 1
            await r.set(PAUSE_KEY, "1", ex=hours * 3600)
            logger.warning("ai_summary_prewarm_paused", hours=hours)
        else:
            await r.set(f"aisum:prewarm:skip:{slug}", "1", ex=6 * 3600)   # try the others; come back to this one later
    except Exception as e:  # noqa: BLE001 — a scheduler job must never raise
        logger.error("ai_summary_prewarm_error", error=type(e).__name__)


async def prewarm_progress() -> dict[str, Any]:
    """How far the background fill has got (for the admin status)."""
    async with AsyncSessionLocal() as db:
        subs = (await db.execute(select(Subsector).options(selectinload(Subsector.members)))).scalars().all()
        rows = {s.slug: s for s in (await db.execute(select(SubsectorSummary))).scalars().all()}
    done = partial = 0
    for s in subs:
        members = {m.symbol for m in s.members}
        row = rows.get(s.slug)
        if not row or not members:
            continue
        data = json.loads(row.payload)
        if members - {c.get("symbol") for c in data.get("companies", [])} - set(data.get("gave_up", [])):
            partial += 1
        else:
            done += 1
    r = await get_redis()
    return {"enabled": enabled() and settings.ai_summary_prewarm, "subsectors": len(subs), "complete": done,
            "partial": partial, "missing": len(subs) - done - partial, "paused": bool(await r.exists(PAUSE_KEY))}
