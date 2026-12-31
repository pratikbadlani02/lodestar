"""Backtest API — create (async, in-process), list, get results, list trades."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.markets import detect_market, meta
from app.core.models import Backtest, BacktestStatus, BacktestTrade
from app.core.schemas import BacktestCreate, BacktestRead, BacktestTradeRead
from app.core.security import get_current_user, require_admin
from app.services.audit import audit
from app.services.backtest_metrics import compare_benchmark, session_equity
from app.services.costs import COST_PARAM_KEYS, CostModel
from app.services.event_backtester import EVENT_REGISTRY
from app.services.market_data import benchmark_closes
from app.services.options_backtester import OPTIONS_REGISTRY, OptionAssumptions
from app.strategies.cross_sectional import CROSS_SECTIONAL_REGISTRY
from app.strategies.registry import STRATEGY_REGISTRY

router = APIRouter(prefix="/backtests", tags=["Backtests"])


@router.post("", response_model=BacktestRead, status_code=202)
async def create_backtest(
    payload: BacktestCreate,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(require_admin),
) -> Backtest:
    if (payload.strategy_type not in STRATEGY_REGISTRY
            and payload.strategy_type not in CROSS_SECTIONAL_REGISTRY
            and payload.strategy_type not in OPTIONS_REGISTRY
            and payload.strategy_type not in EVENT_REGISTRY):
        raise HTTPException(status_code=400, detail="Unknown strategy_type.")
    if len(set(payload.symbols)) != len(payload.symbols):
        raise HTTPException(400, 'Each backtest symbol must be unique.')
    if payload.strategy_type in OPTIONS_REGISTRY or payload.strategy_type in EVENT_REGISTRY:
        if len(payload.symbols) != 1:
            raise HTTPException(400, 'This strategy requires exactly one symbol.')
    if payload.strategy_type in CROSS_SECTIONAL_REGISTRY and len(payload.symbols) < 2:
        raise HTTPException(400, 'Portfolio ranking requires at least two symbols.')
    if payload.end_date <= payload.start_date:
        raise HTTPException(status_code=400, detail="end_date must be after start_date")
    # Reject bad cost settings now (400) instead of failing later in the background task.
    try:
        costs = CostModel.from_params(payload.params)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if payload.strategy_type in OPTIONS_REGISTRY and any(payload.params.get(k) not in (None, "") for k in COST_PARAM_KEYS):
        raise HTTPException(status_code=400, detail="Options backtests don't model slippage or commission yet; remove those settings.")

    if payload.strategy_type in OPTIONS_REGISTRY:
        try:
            params = OptionAssumptions.model_validate(payload.params).model_dump()
        except ValidationError as exc:
            issue = exc.errors()[0]
            raise HTTPException(400, f"{issue['loc'][0]}: {issue['msg']}") from exc
    else:
        params = {**payload.params, **costs.engine_kwargs()}

    bt = Backtest(
        name=payload.name,
        strategy_type=payload.strategy_type,
        symbols=[s.upper() for s in payload.symbols],
        params=params,
        start_date=payload.start_date,
        end_date=payload.end_date,
        initial_capital=payload.initial_capital,
        status=BacktestStatus.PENDING,
    )
    db.add(bt)
    await db.flush()
    await audit(
        db, actor=user, action="backtest_created",
        resource=f"backtest:{bt.id}",
        details={"name": bt.name, "symbols": bt.symbols},
    )
    await db.commit()

    # Dispatch in-process (no Celery): runs as a background asyncio task.
    from app.tasks import dispatch, run_backtest
    dispatch(run_backtest(bt.id))

    return bt


@router.get("", response_model=list[BacktestRead])
async def list_backtests(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> list[Backtest]:
    result = await db.execute(
        select(Backtest).order_by(Backtest.created_at.desc()).limit(limit)
    )
    return list(result.scalars().all())


@router.get("/{backtest_id}", response_model=BacktestRead)
async def get_backtest(
    backtest_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> Backtest:
    result = await db.execute(select(Backtest).where(Backtest.id == backtest_id))
    bt = result.scalar_one_or_none()
    if not bt:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return bt


@router.get("/{backtest_id}/benchmark")
def get_benchmark(run: Backtest = Depends(get_backtest)) -> dict:
    """Compare one completed run against its market's daily price benchmark."""
    markets = {detect_market(symbol) for symbol in run.symbols if symbol.strip()}
    if run.status != BacktestStatus.COMPLETED or len(markets) != 1:
        raise HTTPException(422, "Select a completed single-market backtest.")
    market = meta(markets.pop())
    symbol = market["benchmark"]
    balances = session_equity(run.equity_curve or [], market["timezone"])
    if len(balances) < 2:
        raise HTTPException(422, "At least two dated equity values are required.")
    if run.final_equity is None or abs(balances[max(balances)] - float(run.final_equity)) >= 0.005:
        raise HTTPException(422, "Rerun this simulation to reconcile closing equity before comparing.")
    try:
        closes = benchmark_closes(symbol, min(balances), max(balances))
    except Exception as exc:
        raise HTTPException(503, "Benchmark prices are temporarily unavailable.") from exc
    result = compare_benchmark(run.equity_curve, closes, market["timezone"])
    return {"symbol": symbol, **result}


@router.get("/{backtest_id}/trades", response_model=list[BacktestTradeRead])
async def get_trades(
    backtest_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> list[BacktestTrade]:
    result = await db.execute(
        select(BacktestTrade)
        .where(BacktestTrade.backtest_id == backtest_id)
        .order_by(BacktestTrade.entry_time.asc())
    )
    return list(result.scalars().all())


@router.delete("/{backtest_id}", status_code=204)
async def delete_backtest(
    backtest_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(require_admin),
) -> None:
    result = await db.execute(select(Backtest).where(Backtest.id == backtest_id))
    bt = result.scalar_one_or_none()
    if not bt:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await db.delete(bt)
    await audit(db, actor=user, action="backtest_deleted", resource=f"backtest:{backtest_id}")
