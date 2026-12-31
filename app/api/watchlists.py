"""Watchlist CRUD — create, read, update, delete, and fetch live quotes."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.models import Sector, Subsector, SubsectorSymbol, Watchlist
from app.core.schemas import WatchlistCreate, WatchlistItem, WatchlistRead, WatchlistUpdate
from app.core.security import get_current_user
from app.services.broker import AlpacaError, get_broker

router = APIRouter(prefix="/watchlists", tags=["Watchlists"])


def _clean_symbols(symbols: list[str]) -> list[str]:
    """Upper-case, trim and de-duplicate while keeping the user's order."""
    out: list[str] = []
    for raw in symbols:
        sym = raw.strip().upper()
        if sym and sym not in out:
            out.append(sym)
    return out


def _clean_items(items: dict[str, WatchlistItem], symbols: list[str]) -> dict:
    """Keep only extras for symbols still on the list; drop empty entries."""
    keep = set(symbols)
    out: dict = {}
    for sym, item in items.items():
        sym = sym.strip().upper()
        data = {k: v for k, v in item.model_dump().items() if v not in (None, "")}
        if sym in keep and data:
            out[sym] = data
    return out


@router.post("", response_model=WatchlistRead, status_code=201)
async def create_watchlist(
    payload: WatchlistCreate,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> Watchlist:
    symbols = _clean_symbols(payload.symbols)
    wl = Watchlist(
        name=payload.name,
        owner=user,
        symbols=symbols,
        items=_clean_items(payload.items, symbols),
    )
    db.add(wl)
    await db.flush()
    await db.refresh(wl)
    return wl


@router.get("", response_model=list[WatchlistRead])
async def list_watchlists(
    market: str = "us",
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> list[Watchlist]:
    """List watchlists for the user, filtered by market (US-only or India-only)."""
    from app.core.markets import Market, detect_market
    result = await db.execute(
        select(Watchlist).where(Watchlist.owner == user).order_by(Watchlist.created_at.asc())
    )
    all_watchlists = list(result.scalars().all())
    if market == "in":
        return [w for w in all_watchlists if w.symbols and all(detect_market(s) == Market.IN for s in w.symbols)]
    else:
        # Empty lists belong to the US view so a freshly created list doesn't vanish.
        return [w for w in all_watchlists if all(detect_market(s) == Market.US for s in (w.symbols or []))]


@router.get("/{watchlist_id}", response_model=WatchlistRead)
async def get_watchlist(
    watchlist_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> Watchlist:
    result = await db.execute(select(Watchlist).where(Watchlist.id == watchlist_id))
    wl = result.scalar_one_or_none()
    if not wl or wl.owner != user:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    return wl


@router.patch("/{watchlist_id}", response_model=WatchlistRead)
async def update_watchlist(
    watchlist_id: UUID,
    payload: WatchlistUpdate,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> Watchlist:
    result = await db.execute(select(Watchlist).where(Watchlist.id == watchlist_id))
    wl = result.scalar_one_or_none()
    if not wl or wl.owner != user:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    if payload.name is not None:
        wl.name = payload.name
    if payload.symbols is not None:
        wl.symbols = _clean_symbols(payload.symbols)
    if payload.items is not None:
        wl.items = _clean_items(payload.items, wl.symbols)
    elif payload.symbols is not None and wl.items:
        wl.items = {k: v for k, v in wl.items.items() if k in set(wl.symbols)}
    await db.flush()
    await db.refresh(wl)
    return wl


@router.delete("/{watchlist_id}", status_code=204)
async def delete_watchlist(
    watchlist_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> None:
    result = await db.execute(select(Watchlist).where(Watchlist.id == watchlist_id))
    wl = result.scalar_one_or_none()
    if not wl or wl.owner != user:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    await db.delete(wl)
    await db.flush()


async def _quotes_for(symbols: list[str]) -> dict:
    """Live snapshot quotes keyed by symbol, routed per market (Alpaca US, yfinance India)."""
    from app.core.markets import Market, detect_market
    from app.services import india_market as india
    syms = [s.upper() for s in symbols]
    in_syms = [s for s in syms if detect_market(s) == Market.IN]
    us_syms = [s for s in syms if detect_market(s) == Market.US]
    snapshots: dict = {}
    if in_syms:
        snapshots.update(await india.get_snapshots(in_syms))
    if us_syms:
        try:
            snapshots.update(await get_broker().get_snapshots(us_syms))
        except AlpacaError as e:
            raise HTTPException(status_code=502, detail=f"Broker error: {e}")

    quotes = {}
    for sym, snap in snapshots.items():
        latest_trade = snap.get("latestTrade") or {}
        latest_quote = snap.get("latestQuote") or {}
        daily_bar = snap.get("dailyBar") or {}
        quotes[sym] = {
            "price": latest_trade.get("p"),
            "bid": latest_quote.get("bp"),
            "ask": latest_quote.get("ap"),
            "quote_time": latest_quote.get("t"),
            "trade_time": latest_trade.get("t"),
            "volume": daily_bar.get("v"),
            "open": daily_bar.get("o"),
            "high": daily_bar.get("h"),
            "low": daily_bar.get("l"),
            "close": daily_bar.get("c"),
            "change_pct": (
                round((latest_trade.get("p", 0) - daily_bar.get("o", 0))
                      / daily_bar.get("o", 1) * 100, 2)
                if daily_bar.get("o") else None
            ),
        }
    return quotes


async def _overview_for(db: AsyncSession, symbols: list[str]) -> dict:
    """Performance / market cap / valuation / trend / subsector links per symbol."""
    from app.core.markets import Market, detect_market
    from app.services import subsectors as svc

    syms = [s.upper() for s in symbols]
    us = [s for s in syms if detect_market(s) == Market.US]
    perf, perf_error = await svc.get_performance(us, max_age=300)   # a watchlist wants near-live prices
    metrics, pending = await svc.get_metrics(us, budget_s=5.0)
    rows = {r["symbol"]: r for r in svc.build_rows(us, perf, metrics)}

    links: dict[str, list[dict]] = {}
    if us:
        res = await db.execute(
            select(SubsectorSymbol.symbol, Subsector.slug, Subsector.name, Sector.slug)
            .join(Subsector, Subsector.id == SubsectorSymbol.subsector_id)
            .join(Sector, Sector.id == Subsector.sector_id)
            .where(SubsectorSymbol.symbol.in_(us))
            .order_by(Sector.sort_order, Subsector.sort_order)
        )
        for sym, slug, name, sector_slug in res.all():
            links.setdefault(sym, []).append({"slug": slug, "name": name, "sector": sector_slug})

    return {
        "rows": [{**rows.get(s, {"symbol": s}), "subsectors": links.get(s, [])} for s in syms],
        "price_error": perf_error,
        "fundamentals_pending": pending,
    }


async def _all_lists(db: AsyncSession, user: str) -> list[Watchlist]:
    res = await db.execute(select(Watchlist).where(Watchlist.owner == user).order_by(Watchlist.created_at.asc()))
    return list(res.scalars().all())


# "all" routes must precede the /{watchlist_id} ones so the literal wins.
@router.get("/all/quotes")
async def get_all_quotes(db: AsyncSession = Depends(get_db), user: str = Depends(get_current_user)) -> dict:
    """Live quotes for every symbol across the user's lists, with the lists each belongs to."""
    lists = await _all_lists(db, user)
    membership: dict[str, list[str]] = {}
    for wl in lists:
        for sym in wl.symbols or []:
            membership.setdefault(sym.upper(), []).append(wl.name)
    quotes = await _quotes_for(list(membership)) if membership else {}
    return {"name": "All lists", "quotes": quotes, "lists": membership}


@router.get("/all/overview")
async def get_all_overview(db: AsyncSession = Depends(get_db), user: str = Depends(get_current_user)) -> dict:
    lists = await _all_lists(db, user)
    syms: list[str] = []
    for wl in lists:
        syms.extend(s.upper() for s in (wl.symbols or []) if s.upper() not in syms)
    return {"watchlist_id": "all", **(await _overview_for(db, syms))}


class AdhocSymbols(BaseModel):
    symbols: list[str] = Field(default_factory=list, max_length=300)


# The side-panel ("Default") list lives in the browser, not the database, so the app sends its symbols here
# to get the same quotes / overview a saved list gets. Registered before the /{watchlist_id} routes.
@router.post("/adhoc/quotes")
async def adhoc_quotes(payload: AdhocSymbols, user: str = Depends(get_current_user)) -> dict:
    syms = _clean_symbols(payload.symbols)
    return {"watchlist_id": "default", "quotes": await _quotes_for(syms) if syms else {}}


@router.post("/adhoc/overview")
async def adhoc_overview(
    payload: AdhocSymbols,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> dict:
    syms = _clean_symbols(payload.symbols)
    return {"watchlist_id": "default", **(await _overview_for(db, syms))}


@router.get("/{watchlist_id}/quotes")
async def get_watchlist_quotes(
    watchlist_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> dict:
    """Return live snapshots (price, bid, ask, volume) for all symbols in a watchlist."""
    result = await db.execute(select(Watchlist).where(Watchlist.id == watchlist_id))
    wl = result.scalar_one_or_none()
    if not wl or wl.owner != user:
        raise HTTPException(status_code=404, detail="Watchlist not found")

    if not wl.symbols:
        return {"watchlist_id": str(watchlist_id), "quotes": {}}
    return {"watchlist_id": str(watchlist_id), "name": wl.name, "quotes": await _quotes_for(wl.symbols)}


@router.get("/{watchlist_id}/overview")
async def get_watchlist_overview(
    watchlist_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> dict:
    """Performance, market cap, valuation, trend and subsector for every symbol.

    Complements ``/quotes`` (live intraday snapshot): this is the slower, cached
    daily-bar view. US symbols only; others come back without data. Fundamentals
    load in the background (``fundamentals_pending`` > 0 -> ask again shortly).
    """
    result = await db.execute(select(Watchlist).where(Watchlist.id == watchlist_id))
    wl = result.scalar_one_or_none()
    if not wl or wl.owner != user:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    return {"watchlist_id": str(watchlist_id), **(await _overview_for(db, wl.symbols or []))}
