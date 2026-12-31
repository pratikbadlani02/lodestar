"""Analytics, alerts, optimizer, equity history routes."""
import math
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.logging import get_logger
from app.core.markets import detect_market, meta
from app.core.models import AccountSnapshot, Alert, OptimizerRun, StrategyPerformance
from app.core.schemas import BacktestCreate
from app.core.security import get_current_user, require_admin
from app.services.audit import audit
from app.services import market_data
from app.services.backtest_metrics import simulate_portfolio
from app.services.risk_analytics import compute_portfolio_risk
from app.strategies.registry import STRATEGY_REGISTRY, list_strategies

logger = get_logger(__name__)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


# ── Equity history ───────────────────────────────────────────────────────────
@router.get("/equity-curve")
async def equity_curve(
    days: int = Query(default=30, ge=1, le=730),
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> dict:
    """Return account equity over time from snapshots."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(
        select(AccountSnapshot)
        .where(AccountSnapshot.timestamp >= since)
        .order_by(AccountSnapshot.timestamp.asc())
    )
    rows = result.scalars().all()
    return {
        "days": days,
        "points": len(rows),
        "data": [
            {
                "t": r.timestamp.isoformat(),
                "equity": float(r.equity),
                "cash": float(r.cash),
                "buying_power": float(r.buying_power),
                "positions": r.positions_count,
                "day_pl": float(r.day_pl) if r.day_pl else None,
            }
            for r in rows
        ],
    }


# ── Risk analytics ───────────────────────────────────────────────────────────
@router.get("/portfolio-risk")
async def portfolio_risk(
    lookback_days: int = Query(default=90, ge=10, le=365),
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> dict:
    return await compute_portfolio_risk(db, lookback_days=lookback_days)


# ── Strategy P&L ─────────────────────────────────────────────────────────────
@router.get("/strategy-pnl")
async def strategy_pnl(
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> list[dict]:
    """Filled order counts only; no reconciled lot ledger is available."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date()
    result = await db.execute(
        select(StrategyPerformance)
        .where(StrategyPerformance.date >= since)
        .order_by(StrategyPerformance.date.desc())
    )
    rows = result.scalars().all()
    return [
        {
            "strategy_id": str(r.strategy_id),
            "date": r.date.isoformat(),
            "reconciled": False,
            "realized_pl": None,
            "unrealized_pl": None,
            "trades_count": r.trades_count,
            "win_count": None,
            "loss_count": None,
        }
        for r in rows
    ]


# ── Alerts ───────────────────────────────────────────────────────────────────
alerts_router = APIRouter(prefix="/alerts", tags=["Alerts"])


@alerts_router.get("")
async def list_alerts(
    limit: int = Query(default=50, le=500),
    severity: str | None = None,
    unack_only: bool = False,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> list[dict]:
    q = select(Alert).order_by(Alert.timestamp.desc()).limit(limit)
    if severity:
        q = q.where(Alert.severity == severity)
    if unack_only:
        q = q.where(Alert.acknowledged == False)
    result = await db.execute(q)
    return [
        {
            "id": str(r.id),
            "timestamp": r.timestamp.isoformat(),
            "severity": r.severity,
            "category": r.category,
            "title": r.title,
            "message": r.message,
            "acknowledged": r.acknowledged,
            "metadata": r.metadata_json,
        }
        for r in result.scalars().all()
    ]


@alerts_router.post("/{alert_id}/ack")
async def acknowledge_alert(
    alert_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> dict:
    await db.execute(
        update(Alert).where(Alert.id == alert_id).values(acknowledged=True)
    )
    return {"ok": True}


# ── Optimizer ────────────────────────────────────────────────────────────────
class ResearchWindow(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    symbols: list[str] = Field(min_length=1, max_length=10)
    start_date: datetime
    end_date: datetime
    initial_capital: Decimal = Field(default=Decimal('100000'), gt=0, max_digits=20, decimal_places=2)

    @model_validator(mode='after')
    def check_window(self):
        self.symbols = BacktestCreate.single_currency_basket(self.symbols)
        if not all(re.fullmatch(r'[A-Z0-9][A-Z0-9&-]{0,20}(?:\.NS|\.BO)?', symbol) for symbol in self.symbols):
            raise ValueError('Enter valid equity tickers.')
        if len(set(self.symbols)) != len(self.symbols):
            raise ValueError('Remove duplicate symbols.')
        self.start_date = datetime.combine(self.start_date.date(), datetime.min.time(), timezone.utc)
        self.end_date = datetime.combine(self.end_date.date(), datetime.min.time(), timezone.utc)
        if not 0 < (self.end_date - self.start_date).days <= 3660 or self.end_date > datetime.now(timezone.utc):
            raise ValueError('Choose a historical range of up to ten years, with start before end.')
        return self


class PortfolioCreate(ResearchWindow):
    weights: list[Decimal] = Field(min_length=1, max_length=10)
    cost_bps: Decimal = Field(default=Decimal('2'), ge=0, le=500, decimal_places=2)

    @model_validator(mode='after')
    def check_weights(self):
        if len(self.weights) != len(self.symbols) or any(not 0 < weight <= 100 for weight in self.weights):
            raise ValueError('Each symbol needs one positive weight in percent.')
        if sum(self.weights) > 100:
            raise ValueError('Total allocation cannot exceed 100%.')
        return self


@router.post('/portfolio-simulation')
def portfolio_simulation(payload: PortfolioCreate, user: str = Depends(get_current_user)) -> dict:
    market = meta(detect_market(payload.symbols[0]))
    benchmark = market['benchmark']
    prices = {}
    for symbol in dict.fromkeys([*payload.symbols, benchmark]):
        try:
            prices[symbol] = market_data.benchmark_closes(
                symbol, payload.start_date.date().isoformat(), payload.end_date.date().isoformat(),
            )
        except Exception as exc:
            raise HTTPException(503, f'{symbol}: daily prices unavailable. Try again later.') from exc
        if not prices[symbol]:
            raise HTTPException(422, f'{symbol}: no daily prices for this period.')
    try:
        return simulate_portfolio(dict(zip(payload.symbols, map(float, payload.weights))), prices,
                                  benchmark, float(payload.initial_capital), float(payload.cost_bps))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class OptimizerCreate(ResearchWindow):
    name: str = Field(min_length=1, max_length=200)
    strategy_type: str
    param_grid: dict[str, list[int | float | bool]] = Field(min_length=1)

    @model_validator(mode='after')
    def check_grid(self):
        strategy = STRATEGY_REGISTRY.get(self.strategy_type)
        if not strategy:
            raise ValueError('Choose a supported signal strategy.')
        trials = math.prod(len(values) for values in self.param_grid.values())
        if trials * len(self.symbols) > 100:
            raise ValueError('Limit the grid to 100 combinations multiplied by the symbol count.')
        for key, values in self.param_grid.items():
            default = strategy.default_params.get(key)
            if default is None or not values or len(set(values)) != len(values):
                raise ValueError(f'{key}: use a supported parameter with distinct values.')
            for value in values:
                if isinstance(default, bool) and isinstance(value, bool):
                    continue
                if (isinstance(default, bool) or isinstance(value, bool) or not math.isfinite(value)
                        or (isinstance(default, int) and not isinstance(value, int))
                        or (default > 0 and value <= 0) or abs(value) > 1e10):
                    raise ValueError(f'{key}: invalid parameter value.')
        ordered = {
            'sma_crossover': ('short_window', 'long_window'),
            'macd_crossover': ('fast_period', 'slow_period'),
            'rsi_mean_reversion': ('oversold', 'overbought'),
        }.get(self.strategy_type)
        if ordered:
            lower, upper = ordered
            lows = self.param_grid.get(lower, [strategy.default_params[lower]])
            highs = self.param_grid.get(upper, [strategy.default_params[upper]])
            if max(lows) >= min(highs):
                raise ValueError(f'Every {lower} must be smaller than every {upper}.')
            if self.strategy_type == 'rsi_mean_reversion' and max(highs) >= 100:
                raise ValueError('RSI thresholds must be strictly between 0 and 100.')
        return self


optimizer_router = APIRouter(prefix="/optimizer", tags=["Optimizer"])


@optimizer_router.post("", status_code=202)
async def create_optimizer_run(
    payload: OptimizerCreate,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(require_admin),
) -> dict:
    run = OptimizerRun(
        name=payload.name,
        strategy_type=payload.strategy_type,
        symbols=[s.upper() for s in payload.symbols],
        param_grid=payload.param_grid,
        start_date=payload.start_date,
        end_date=payload.end_date,
        initial_capital=payload.initial_capital,
        status="pending",
    )
    db.add(run)
    await db.flush()
    await audit(
        db, actor=f"user:{user}", action="optimizer_created",
        resource=f"optimizer:{run.id}",
    )
    await db.commit()

    from app.tasks import dispatch, run_optimizer
    dispatch(run_optimizer(run.id))

    return {"id": str(run.id), "status": "pending"}


@optimizer_router.get("")
async def list_optimizer_runs(
    limit: int = Query(default=20),
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> list[dict]:
    result = await db.execute(
        select(OptimizerRun).order_by(OptimizerRun.created_at.desc()).limit(limit)
    )
    return [
        {
            "id": str(r.id),
            "name": r.name,
            "strategy_type": r.strategy_type,
            "symbols": r.symbols,
            "status": r.status,
            "best_params": r.best_params,
            "best_sharpe": float(r.best_sharpe) if r.best_sharpe is not None else None,
            "trials": len(r.results or []),
            "holdout_return_pct": ((r.results or [{}])[0].get('validation') or {}).get('total_return_pct'),
            "created_at": r.created_at.isoformat(),
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        }
        for r in result.scalars().all()
    ]


@optimizer_router.get('/available')
async def optimizer_strategies(user: str = Depends(get_current_user)) -> list[dict]:
    return list_strategies()


@optimizer_router.get("/{run_id}")
async def get_optimizer_run(
    run_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> dict:
    result = await db.execute(select(OptimizerRun).where(OptimizerRun.id == run_id))
    r = result.scalar_one_or_none()
    if not r:
        raise HTTPException(404, "Not found")
    return {
        "id": str(r.id),
        "name": r.name,
        "strategy_type": r.strategy_type,
        "symbols": r.symbols,
        "param_grid": r.param_grid,
        "start_date": r.start_date.isoformat(),
        "end_date": r.end_date.isoformat(),
        "initial_capital": float(r.initial_capital),
        "status": r.status,
        "results": r.results,
        "best_params": r.best_params,
        "best_sharpe": float(r.best_sharpe) if r.best_sharpe is not None else None,
        "error": r.error,
        "created_at": r.created_at.isoformat(),
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
    }


# ── Export endpoints (CSV) ───────────────────────────────────────────────────
export_router = APIRouter(prefix="/export", tags=["Export"])


@export_router.get("/orders.csv")
async def export_orders_csv(
    days: int = Query(default=30),
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> Response:
    from app.core.models import Order
    import csv
    import io

    since = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(
        select(Order).where(Order.submitted_at >= since).order_by(Order.submitted_at.desc())
    )
    orders = result.scalars().all()

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "id", "submitted_at", "symbol", "side", "qty", "filled_qty",
        "avg_fill_price", "status", "mode", "reason",
        "client_order_id", "broker_order_id", "filled_at", "market", "currency",
    ])
    for o in orders:
        w.writerow([
            o.id, o.submitted_at.isoformat(), o.symbol, o.side.value, o.qty,
            o.filled_qty, o.avg_fill_price or "", o.status.value, o.mode.value,
            (o.reason or "").replace("\n", " "),
            o.client_order_id, o.broker_order_id or '', o.filled_at.isoformat() if o.filled_at else '',
            detect_market(o.symbol).value, meta(detect_market(o.symbol))['currency'],
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=orders.csv"},
    )


@export_router.get("/backtest/{backtest_id}/trades.csv")
async def export_backtest_csv(
    backtest_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: str = Depends(get_current_user),
) -> Response:
    from app.core.models import BacktestTrade
    import csv
    import io

    result = await db.execute(
        select(BacktestTrade)
        .where(BacktestTrade.backtest_id == backtest_id)
        .order_by(BacktestTrade.entry_time.asc())
    )
    trades = result.scalars().all()

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["symbol", "side", "entry_time", "exit_time", "entry_price",
                "exit_price", "qty", "pnl", "pnl_pct", "reason"])
    for t in trades:
        w.writerow([
            t.symbol, t.side.value,
            t.entry_time.isoformat(),
            t.exit_time.isoformat() if t.exit_time else "",
            t.entry_price, t.exit_price, t.qty,
            t.pnl, t.pnl_pct, t.reason,
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=backtest_{backtest_id}.csv"},
    )
