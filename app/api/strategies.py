"""Strategy CRUD + trigger-now endpoints."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.markets import detect_market
from app.core.models import Strategy, StrategyStatus
from app.core.schemas import StrategyCreate, StrategyRead, StrategyUpdate
from app.core.security import get_current_user, require_admin
from app.services.audit import audit
from app.services.event_backtester import EVENT_REGISTRY, list_event_strategies
from app.services.options_backtester import OPTIONS_REGISTRY, list_options_strategies
from app.strategies.cross_sectional import CROSS_SECTIONAL_REGISTRY, list_xs_strategies
from app.strategies.registry import STRATEGY_REGISTRY, get_strategy, list_strategies

router = APIRouter(prefix="/strategies", tags=["Strategies"])


def _known_type(stype: str) -> bool:
    return (stype in STRATEGY_REGISTRY or stype in CROSS_SECTIONAL_REGISTRY
            or stype in OPTIONS_REGISTRY or stype in EVENT_REGISTRY)


@router.get("/available")
async def available() -> list[dict]:
    """All strategy types: per-symbol, portfolio, options, event-driven."""
    return (list_strategies() + list_xs_strategies() + list_options_strategies()
            + list_event_strategies())


@router.get("", response_model=list[StrategyRead])
async def list_all(
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> list[Strategy]:
    result = await db.execute(select(Strategy).order_by(Strategy.created_at.desc()))
    return list(result.scalars().all())


@router.post("", response_model=StrategyRead, status_code=201)
async def create(
    payload: StrategyCreate,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(require_admin),
) -> Strategy:
    if not _known_type(payload.strategy_type):
        raise HTTPException(status_code=400, detail="Unknown strategy_type.")

    if (await db.execute(select(Strategy.id).where(Strategy.name == payload.name))).first():
        raise HTTPException(status_code=409, detail="A strategy with this name already exists.")

    # Exit rules: explicit request values win, then the strategy's own defaults
    # (they are also what its backtests simulate), so backtest == live.
    exit_keys = ("stop_loss_pct", "take_profit_pct", "trailing_stop_pct", "max_hold_days")
    exits: dict = {}
    if payload.strategy_type in STRATEGY_REGISTRY:
        merged = get_strategy(payload.strategy_type, payload.params).params
        exits = {k: merged[k] for k in exit_keys if merged.get(k)}
    exits.update({k: getattr(payload, k) for k in exit_keys if getattr(payload, k) is not None})

    strategy = Strategy(
        name=payload.name,
        strategy_type=payload.strategy_type,
        symbols=[s.upper() for s in payload.symbols],
        params=payload.params,
        position_size_pct=payload.position_size_pct,
        schedule_cron=payload.schedule_cron,
        status=StrategyStatus.PAUSED,  # Always start paused
        **exits,
    )
    db.add(strategy)
    await db.flush()
    await audit(
        db, actor=user, action="strategy_created",
        resource=f"strategy:{strategy.id}",
        details={"name": payload.name, "type": payload.strategy_type},
    )
    return strategy


@router.get("/{strategy_id}", response_model=StrategyRead)
async def get_one(
    strategy_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> Strategy:
    result = await db.execute(select(Strategy).where(Strategy.id == strategy_id))
    s = result.scalar_one_or_none()
    if not s:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return s


@router.patch("/{strategy_id}", response_model=StrategyRead)
async def update(
    strategy_id: UUID,
    payload: StrategyUpdate,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(require_admin),
) -> Strategy:
    activating = payload.status == StrategyStatus.ACTIVE
    if activating and (not payload.paper_reviewed or settings.is_live_trading):
        raise HTTPException(status_code=409, detail='Activation requires review and a paper configuration.')
    if payload.status is not None:
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtext('strategy-status'))))
    result = await db.execute(select(Strategy).where(Strategy.id == strategy_id))
    s = result.scalar_one_or_none()
    if not s:
        raise HTTPException(status_code=404, detail="Strategy not found")

    data = payload.model_dump(exclude_unset=True, exclude={'paper_reviewed'})
    if activating:
        if s.strategy_type not in STRATEGY_REGISTRY:
            raise HTTPException(status_code=400, detail='This strategy is not supported for paper signals.')
        if set(data) != {'status'} or not s.symbols or len({detect_market(symbol) for symbol in s.symbols}) != 1:
            raise HTTPException(status_code=400, detail='Review one saved, single-market strategy before activation.')
    elif s.status == StrategyStatus.ACTIVE and set(data) != {'status'}:
        raise HTTPException(status_code=409, detail='Pause the strategy before changing its parameters.')
    if data.get("name") and data["name"] != s.name:
        clash = (await db.execute(
            select(Strategy.id).where(Strategy.name == data["name"], Strategy.id != s.id)
        )).first()
        if clash:
            raise HTTPException(status_code=409, detail="A strategy with this name already exists.")
    if "symbols" in data:
        data["symbols"] = [sym.upper() for sym in data["symbols"]]

    # Only one strategy may be live at a time: activating one pauses the rest.
    if data.get("status") == StrategyStatus.ACTIVE:
        others = (await db.execute(
            select(Strategy).where(Strategy.id != strategy_id, Strategy.status == StrategyStatus.ACTIVE)
        )).scalars().all()
        for o in others:
            o.status = StrategyStatus.PAUSED

    for k, v in data.items():
        setattr(s, k, v)

    await audit(
        db, actor=user, action="strategy_updated",
        resource=f"strategy:{strategy_id}",
        details=payload.model_dump(mode='json', exclude_unset=True),
    )
    await db.flush()
    await db.refresh(s)
    return s


@router.delete("/{strategy_id}", status_code=204)
async def delete(
    strategy_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(require_admin),
) -> None:
    result = await db.execute(select(Strategy).where(Strategy.id == strategy_id))
    s = result.scalar_one_or_none()
    if not s:
        raise HTTPException(status_code=404, detail="Strategy not found")
    await db.delete(s)
    await audit(
        db, actor=user, action="strategy_deleted",
        resource=f"strategy:{strategy_id}",
    )
