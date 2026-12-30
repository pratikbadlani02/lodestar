"""Sector → subsector watchlists with performance and valuation comparison.

Subsector watchlists are shared (one set for the whole app), seeded from
``app/services/subsector_taxonomy.py`` by migration 0007.
Reads: any logged-in user.  Writes (edit constituents): admin only.
"""
import asyncio
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.db import get_db
from app.core.markets import Market, detect_market
from app.core.models import Sector, Subsector, SubsectorSymbol
from app.core.security import get_current_user, require_admin
from app.services import subsectors as svc
from app.services.audit import audit
from app.services import fundamentals as fund
from app.services import ai_summary, sec_financials, stock_card
from app.services.classify import classify
from app.services.subsector_blurbs import SECTORS as SECTOR_BLURBS, info_for
from app.services.subsector_taxonomy import SYMBOL_NAMES, default_symbols

router = APIRouter(prefix="/subsectors", tags=["Subsectors"])

_TICKER = re.compile(r"^[A-Z]{1,5}([.-][A-Z])?$")


class AddSymbols(BaseModel):
    symbols: list[str] = Field(..., min_length=1, max_length=50)


class PlaceStocks(BaseModel):
    """Add stocks and let the app put each in its correct subsector."""
    symbols: list[str] = Field(..., min_length=1, max_length=10)
    target: str | None = Field(default=None, description="Subsector the user was looking at / chose")
    auto: bool = Field(default=True, description="Move a stock to its correct subsector when sure; "
                                                 "false = put everything in `target`")


# ── Helpers ──────────────────────────────────────────────────────
def _sub_dict(sub: Subsector, sector: Sector) -> dict:
    return {
        "slug": sub.slug,
        "name": sub.name,
        "group": sub.group_name,
        "adjacent": sub.is_adjacent,
        "gics_sector": sub.gics_sector,
        "sector_slug": sector.slug,
        "sector_name": sector.name,
        "symbol_count": len(sub.members),
        "thematic": (sub.group_name or "").startswith("Emerging"),
    }


async def _load_subsector(db: AsyncSession, slug: str) -> Subsector:
    res = await db.execute(
        select(Subsector).where(Subsector.slug == slug)
        .options(selectinload(Subsector.members), selectinload(Subsector.sector))
    )
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subsector not found")
    return sub


async def _load_sectors(db: AsyncSession) -> list[Sector]:
    res = await db.execute(
        select(Sector).order_by(Sector.sort_order)
        .options(selectinload(Sector.subsectors).selectinload(Subsector.members))
    )
    return list(res.scalars().unique().all())


def _feed_meta(perf_error: str | None, pending: int, data_ts: float | None = None, max_age: int | None = None) -> dict:
    # data_ts: epoch seconds of the stalest cached figure used, so the page can say "data from 3h ago".
    return {"price_error": perf_error, "fundamentals_pending": pending, "data_ts": data_ts, "max_age": max_age}


def _age(max_age: int, refresh: bool) -> int:
    """How old cached prices may be: the caller's choice, or 0 to force a refetch."""
    return 0 if refresh else max_age


MAX_AGE_Q = Query(default=svc.DEFAULT_MAX_AGE, ge=60, le=svc.MAX_MAX_AGE,
                  description="How old (seconds) cached prices/fundamentals may be; default 24h, max 7d")


# ── Taxonomy ─────────────────────────────────────────────────────
@router.get("/taxonomy")
async def taxonomy(
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> dict:
    """Sector → (industry group) → subsector tree with symbol counts and beginner explanations
    (`about` per sector, `info` per subsector — see services/subsector_blurbs.py)."""
    sectors = await _load_sectors(db)
    return {"names": SYMBOL_NAMES, "sectors": [
        {
            "slug": sec.slug, "name": sec.name, "about": SECTOR_BLURBS.get(sec.slug),
            "subsectors": [
                {**_sub_dict(sub, sec), "info": info_for(sub.slug), "symbols": [m.symbol for m in sub.members]}
                for sub in sec.subsectors
            ],
        }
        for sec in sectors
    ]}


async def _memberships(db: AsyncSession, symbol: str) -> list[dict]:
    res = await db.execute(
        select(Subsector.slug, Subsector.name, Sector.slug, Sector.name)
        .join(SubsectorSymbol, SubsectorSymbol.subsector_id == Subsector.id)
        .join(Sector, Sector.id == Subsector.sector_id)
        .where(SubsectorSymbol.symbol == symbol)
        .order_by(Sector.sort_order, Subsector.sort_order)
    )
    return [{"slug": a, "name": b, "sector": c, "sector_name": d} for a, b, c, d in res.all()]


@router.get("/stock/{symbol}")
async def stock(
    symbol: str,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> dict:
    """Company snapshot for hover cards and the search panel: profile, analyst consensus and
    targets, key stats, the subsectors it is in, and where it *would* belong if it is in none."""
    sym = symbol.strip().upper()
    if not _TICKER.match(sym) or detect_market(sym) != Market.US:
        raise HTTPException(status_code=400, detail=f"'{symbol}' is not a valid US ticker")
    card = await stock_card.get_card(sym)
    profile = card.pop("_profile")
    suggestion = classify(profile)
    if not (card["name"] or card["price"] or card["sector"]):
        raise HTTPException(status_code=404, detail=f"No data found for {sym}")
    return {**card, "memberships": await _memberships(db, sym), "suggestion": suggestion}


@router.get("/stock/{symbol}/financials")
async def stock_financials(
    symbol: str,
    _user: str = Depends(get_current_user),
) -> dict:
    """Income statement, balance sheet and cash-flow figures (latest quarters and years, TTM).

    SEC EDGAR first (works on Render), Yahoo statements as the fallback for foreign filers."""
    sym = symbol.strip().upper()
    if not _TICKER.match(sym) or detect_market(sym) != Market.US:
        raise HTTPException(status_code=400, detail=f"'{symbol}' is not a valid US ticker")
    data = await sec_financials.get_financials(sym)
    if not data:
        return {"symbol": sym, "available": False}
    if not data.get("currency"):
        try:
            data["currency"] = (await fund.get_profile(sym, full=False)).get("financialCurrency")
        except Exception:  # noqa: BLE001
            pass
    return {"symbol": sym, "available": True, **data}


@router.post("/stocks", status_code=201)
async def place_stocks(
    payload: PlaceStocks,
    db: AsyncSession = Depends(get_db),
    admin: str = Depends(require_admin),
) -> dict:
    """Add stocks, putting each in its correct subsector.

    With ``auto`` (default) a stock whose industry clearly maps to a subsector goes there even if
    the user was looking at another one; otherwise it goes to ``target``. A stock whose sector
    contradicts ``target`` and that cannot be placed precisely is returned in ``needs_choice``
    instead of being dumped in the wrong place.
    """
    res = await db.execute(
        select(Subsector).options(selectinload(Subsector.members), selectinload(Subsector.sector))
    )
    subs = {sub.slug: sub for sub in res.scalars().unique().all()}
    target = subs.get(payload.target) if payload.target else None
    if payload.target and not target:
        raise HTTPException(status_code=404, detail="Subsector not found")

    placed, skipped, needs_choice = [], [], []
    for raw in dict.fromkeys(s.strip().upper() for s in payload.symbols if s.strip()):
        if not _TICKER.match(raw) or detect_market(raw) != Market.US:
            skipped.append({"symbol": raw, "reason": "not a valid US ticker"})
            continue
        profile: dict = {}
        for attempt in range(2):            # providers rate-limit; one quick retry is worth it
            try:
                profile = await stock_card.fund.get_profile(raw, full=True)
            except Exception:  # noqa: BLE001
                profile = {}
            if profile.get("industry") or profile.get("sector"):
                break
            await asyncio.sleep(1.0)
        if not (profile.get("industry") or profile.get("sector")):
            from app.services import fmp
            profile = {**profile, **(await fmp.company_profile(raw))}
        verdict = classify(profile)
        dest, reason = None, ""
        if payload.auto and verdict["confidence"] == "none":
            # No industry data at all (provider down or unknown ticker): do not guess a category.
            needs_choice.append({"symbol": raw, "sector": None, "sector_name": None,
                                 "reason": "could not look up its industry — choose a subsector yourself"})
            continue
        if payload.auto and verdict["confidence"] == "high" and verdict["subsector"] in subs:
            dest, reason = subs[verdict["subsector"]], verdict["reason"]
        elif target:
            mismatch = verdict["sector"] and verdict["sector"] != target.sector.slug and verdict["confidence"] != "none"
            if payload.auto and mismatch:
                needs_choice.append({"symbol": raw, "sector": verdict["sector"], "sector_name": verdict["sector_name"],
                                     "reason": verdict["reason"]})
                continue
            dest, reason = target, "chosen subsector" if not payload.auto else "no more specific match"
        elif verdict["subsector"] in subs:
            dest, reason = subs[verdict["subsector"]], verdict["reason"]
        else:
            needs_choice.append({"symbol": raw, "sector": verdict["sector"], "sector_name": verdict["sector_name"],
                                 "reason": verdict["reason"]})
            continue
        if any(m.symbol == raw for m in dest.members):
            skipped.append({"symbol": raw, "reason": f"already in {dest.name}"})
            continue
        db.add(SubsectorSymbol(subsector_id=dest.id, symbol=raw, added_by=admin))
        placed.append({"symbol": raw, "slug": dest.slug, "subsector": dest.name, "sector": dest.sector.slug,
                       "reason": reason, "moved": bool(target and dest.slug != target.slug)})
    await db.flush()
    if placed:
        await audit(db, admin, "subsector.place_stocks", resource=payload.target,
                    details={"placed": [(p["symbol"], p["slug"]) for p in placed]})
    return {"placed": placed, "skipped": skipped, "needs_choice": needs_choice}


# ── Per-subsector summary (performance + valuation/growth medians) ──
@router.get("/summary")
async def summary(
    sector: str | None = Query(default=None, description="Sector slug; omit for every sector"),
    subsectors: str | None = Query(default=None, description="Comma-separated subsector slugs (overrides sector)"),
    max_age: int = MAX_AGE_Q,
    refresh: bool = Query(default=False, description="Ignore the cache and refetch"),
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> dict:
    """One summary per subsector: equal-weight average % change (1D/1W/1M/3M/YTD),
    name count, total and median market cap, and median valuation / growth metrics.

    Fundamentals load in the background; ``fundamentals_pending`` > 0 means some
    names are still loading, so medians may be partial — ask again in a few seconds.
    """
    wanted = {s.strip() for s in subsectors.split(",") if s.strip()} if subsectors else None
    chosen: list[tuple[Sector, Subsector]] = []
    for sec in await _load_sectors(db):
        if sector and sec.slug != sector:
            continue
        for sub in sec.subsectors:
            if wanted is None or sub.slug in wanted:
                chosen.append((sec, sub))
    if sector and not chosen and wanted is None:
        raise HTTPException(status_code=404, detail="Sector not found")

    all_syms = sorted({m.symbol for _sec, sub in chosen for m in sub.members})
    # Refresh refetches prices; fundamentals move slowly and are slow to fetch, so they keep max_age.
    perf, perf_error = await svc.get_performance([*all_syms, svc.BENCHMARK], max_age=_age(max_age, refresh))
    metrics, pending = await svc.get_metrics(all_syms, max_age=max_age)
    bench = perf.get(svc.BENCHMARK) or {}
    bench_perf = {k: bench.get(f"change_{k}") for k in svc.PERIODS}

    out = []
    for sec, sub in chosen:
        syms = [m.symbol for m in sub.members]
        rows = svc.build_rows(syms, perf, metrics)
        summ = svc.summarize(rows)
        out.append({
            **_sub_dict(sub, sec), **summ,
            "relative": svc.relative_to(summ["performance"], bench_perf),
            "spark": svc.index_series(syms, perf),
        })
    as_of = max((p.get("as_of") for p in perf.values() if p.get("as_of")), default=None)
    return {
        "subsectors": out,
        "benchmark": {"symbol": svc.BENCHMARK, "performance": bench_perf},
        "as_of": as_of,
        **_feed_meta(perf_error, pending, svc.oldest_ts(perf, metrics), max_age),
    }


# ── One subsector: watchlist + sortable constituents ────────────
@router.get("/ai-summary-progress")
async def ai_summary_progress(_admin: str = Depends(require_admin)) -> dict:
    """How far the background snapshot fill has got: complete / partial / missing subsectors, and whether it is paused."""
    return await ai_summary.prewarm_progress()


@router.get("/{slug}")
async def get_subsector(
    slug: str,
    sort: str = Query(default="market_cap", description="symbol | price | market_cap | change_1d|1w|1m|3m|ytd | pe | fwd_pe | ps | ev_ebitda | rev_growth | eps_growth | gross_margin | op_margin"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    max_age: int = MAX_AGE_Q,
    refresh: bool = Query(default=False, description="Ignore the cache and refetch"),
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> dict:
    """The subsector's watchlist with performance, market cap and valuation per
    constituent, sorted by any field (e.g. ``sort=change_1m`` or ``sort=market_cap``)."""
    if sort not in svc.SORT_FIELDS:
        raise HTTPException(status_code=400, detail=f"sort must be one of {sorted(svc.SORT_FIELDS)}")
    sub = await _load_subsector(db, slug)
    syms = [m.symbol for m in sub.members]
    perf, perf_error = await svc.get_performance([*syms, svc.BENCHMARK], max_age=_age(max_age, refresh))
    metrics, pending = await svc.get_metrics(syms, max_age=max_age)
    rows = svc.build_rows(syms, perf, metrics)
    defaults = set(default_symbols(sub.slug))
    for r in rows:
        r["is_default"] = r["symbol"] in defaults
    bench = perf.get(svc.BENCHMARK) or {}
    summ = svc.summarize(rows)
    return {
        **_sub_dict(sub, sub.sector),
        "sort": sort, "order": order,
        "constituents": svc.sort_rows(rows, sort, order == "desc"),
        "summary": {
            **summ,
            "relative": svc.relative_to(summ["performance"], {k: bench.get(f"change_{k}") for k in svc.PERIODS}),
            "spark": svc.index_series(syms, perf),
        },
        "removed_defaults": sorted(defaults - set(syms)),
        **_feed_meta(perf_error, pending, svc.oldest_ts(perf, metrics), max_age),
    }


# ── AI company snapshot (Gemini + Google Search grounding) ───────
async def _is_admin(user: str) -> bool:
    try:
        await require_admin(user)
        return True
    except HTTPException:
        return False


@router.get("/{slug}/ai-summary")
async def get_ai_summary(
    slug: str,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> dict:
    """The stored AI snapshot for a subsector, plus the generation state (none | generating | ready | error)."""
    await _load_subsector(db, slug)
    return await ai_summary.status(slug)


@router.post("/{slug}/ai-summary", status_code=202)
async def generate_ai_summary(
    slug: str,
    force: bool = Query(default=False, description="Replace an existing snapshot (admin only)"),
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> dict:
    """Start the snapshot in the background; poll GET for the result. Does nothing when one already exists
    unless `force=true` (admin only). Non-admins are capped per day (`AI_SUMMARY_DAILY_LIMIT`)."""
    await _load_subsector(db, slug)
    try:
        out = await ai_summary.start(slug, user, await _is_admin(user), force=force)
    except ai_summary.Refused as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    await audit(db, user, "subsector.ai_summary", resource=slug, details={})
    return out


@router.get("/{slug}/earnings")
async def subsector_earnings(
    slug: str,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> dict:
    """Upcoming earnings dates for the subsector's names (soonest first).

    Separate from the main payload because the lookups are slow (one per symbol)."""
    from app.services import fundamentals as fund

    sub = await _load_subsector(db, slug)
    rows = await fund.get_earnings_calendar([m.symbol for m in sub.members])
    return {"slug": slug, "earnings": [
        {"symbol": r.get("symbol"), "date": (r.get("earnings_date") or "")[:10] or None,
         "eps_estimate": r.get("eps_estimate")}
        for r in rows if r.get("symbol")
    ]}


# ── Edit constituents (admin) ────────────────────────────────────
@router.post("/{slug}/symbols", status_code=201)
async def add_symbols(
    slug: str,
    payload: AddSymbols,
    db: AsyncSession = Depends(get_db),
    admin: str = Depends(require_admin),
) -> dict:
    sub = await _load_subsector(db, slug)
    existing = {m.symbol for m in sub.members}
    added, skipped = [], []
    for raw in payload.symbols:
        sym = raw.strip().upper()
        if not _TICKER.match(sym) or detect_market(sym) != Market.US:
            raise HTTPException(status_code=400, detail=f"'{raw}' is not a valid US ticker")
        if sym in existing or sym in added:
            skipped.append(sym)
            continue
        db.add(SubsectorSymbol(subsector_id=sub.id, symbol=sym, added_by=admin))
        added.append(sym)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Symbol already in this subsector")
    await audit(db, admin, "subsector.add_symbols", resource=slug, details={"added": added})
    return {"slug": slug, "added": added, "skipped": skipped}


@router.delete("/{slug}/symbols/{symbol}", status_code=204)
async def remove_symbol(
    slug: str,
    symbol: str,
    db: AsyncSession = Depends(get_db),
    admin: str = Depends(require_admin),
) -> None:
    sub = await _load_subsector(db, slug)
    sym = symbol.upper()
    member = next((m for m in sub.members if m.symbol == sym), None)
    if not member:
        raise HTTPException(status_code=404, detail="Symbol not in this subsector")
    await db.delete(member)
    await audit(db, admin, "subsector.remove_symbol", resource=slug, details={"symbol": sym})


@router.post("/{slug}/restore-defaults")
async def restore_defaults(
    slug: str,
    db: AsyncSession = Depends(get_db),
    admin: str = Depends(require_admin),
) -> dict:
    """Re-add any default constituents that were removed (custom additions stay)."""
    sub = await _load_subsector(db, slug)
    have = {m.symbol for m in sub.members}
    restored = [s for s in default_symbols(slug) if s not in have]
    for sym in restored:
        db.add(SubsectorSymbol(subsector_id=sub.id, symbol=sym, added_by=None))
    await db.flush()
    if restored:
        await audit(db, admin, "subsector.restore_defaults", resource=slug, details={"restored": restored})
    return {"slug": slug, "restored": restored}
