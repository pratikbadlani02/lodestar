"""
Async task coroutines — formerly Celery tasks in app/worker.py.

These are now plain async functions invoked by APScheduler (periodic) or
asyncio.create_task() (on-demand). No event-loop reset is needed because we
always run inside the FastAPI app's single, long-lived event loop — unlike
the old Celery setup where each task call spun up a fresh loop.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pandas as pd
from sqlalchemy import select

from app.core.config import settings
from app.core.db import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.markets import Market, detect_market, meta
from app.services import india_market
from app.core.schemas import HealthCheck, MonitorCoverage
from app.core.models import (
    AccountSnapshot, Backtest, BacktestStatus, BacktestTrade,
    Order, OrderSide, OrderStatus, Position, PriceAlert, Strategy,
    StrategyPerformance, StrategyRun, StrategyStatus, TradingMode,
)
from app.services.alerts import emit_alert
from app.services.backtester import create_engine
from app.services.costs import CostModel
from app.services.broker import AlpacaError, get_broker
from app.services.control import is_strategies_enabled
from app.services.execution import SUBMITTED_STATUSES, UNCERTAIN_REASONS, WORKING_STATUSES, execute_automated_order, sync_order_status
from app.services.market_calendar import is_market_open, is_trading_day
from app.services.market_data import fetch_and_store_bars, get_bars_df
from app.services.optimizer import run_optimization
from app.services.position_monitor import monitor_positions
from app.services.backtest_metrics import stored_curve
from app.services.websocket import emit as ws_emit
from app.strategies.base import SignalType
from app.strategies.registry import get_strategy

logger = get_logger(__name__)


# ─── STRATEGY EXECUTION ─────────────────────────────────────────────────────
async def completed_signal_bars(frame: pd.DataFrame, timeframe: str, market: str, now: datetime,
                                sessions: dict | None = None) -> pd.DataFrame:
    """Only use the most recent completed interval while the market is open."""
    empty = frame.iloc[:0]
    if frame.empty or 'time' not in frame:
        return empty
    stamps = pd.to_datetime(frame['time'], utc=True, errors='coerce')
    if stamps.isna().any() or not stamps.is_monotonic_increasing or stamps.duplicated().any():
        return empty
    zone = meta(market)['timezone']
    today = pd.Timestamp(now).tz_convert(zone).date()
    if timeframe == '1d':
        cache = sessions if sessions is not None else {}
        if (market, today) not in cache:
            previous = today - timedelta(days=1)
            for _ in range(7):
                if previous.weekday() < 5 and await is_trading_day(market, previous):
                    cache[market, today] = previous
                    break
                previous -= timedelta(days=1)
        days = stamps.dt.tz_convert(zone).dt.date
        completed = days[days < today]
        if completed.empty or completed.iloc[-1] != cache.get((market, today)):
            return empty
        return frame.iloc[:len(completed)]
    minutes = {'1m': 1, '5m': 5, '15m': 15, '1h': 60}.get(timeframe)
    if not minutes:
        return empty
    interval = timedelta(minutes=minutes)
    completed = stamps[stamps + interval <= now]
    if completed.empty or now - completed.iloc[-1] >= 2 * interval or completed.iloc[-1].tz_convert(zone).date() != today:
        return empty
    return frame.iloc[:len(completed)]


async def run_active_strategies() -> dict:
    if settings.is_live_trading:
        return {"status": "paper_only"}
    if not await is_strategies_enabled():
        return {"status": "paused"}

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Strategy).where(Strategy.status == StrategyStatus.ACTIVE)
        )
        strategies = list(result.scalars().all())
        if not strategies:
            return {"status": "ok", "count": 0}

        total_signals = 0
        total_orders = 0
        # Cache per-market equity + open-state so we hit each broker once.
        _equity_cache: dict[str, Decimal] = {}
        _open_cache: dict[str, bool] = {}
        previous_sessions = {}

        async def _market_equity(mkt: str) -> Decimal | None:
            if mkt in _equity_cache:
                return _equity_cache[mkt]
            try:
                acct = await get_broker(mkt).get_account()
                eq = Decimal(acct.get("equity", "0"))
            except AlpacaError as e:
                logger.error("acct_fetch_failed", market=mkt, error=str(e))
                eq = None
            _equity_cache[mkt] = eq
            return eq

        async def _market_open(mkt: str) -> bool:
            if mkt not in _open_cache:
                _open_cache[mkt] = (
                    await is_market_open(mkt) and await is_trading_day(mkt)
                )
            return _open_cache[mkt]

        for strat in strategies:
            run = StrategyRun(strategy_id=strat.id)
            db.add(run)
            await db.flush()

            try:
                # Market is inferred from the strategy's symbols (suffix → IN).
                strat_market = (
                    detect_market(strat.symbols[0]).value if strat.symbols else "us"
                )
                if not await _market_open(strat_market):
                    run.completed_at = datetime.now(timezone.utc)
                    run.details = {"skipped": "market_closed", "market": strat_market}
                    await db.flush()
                    continue
                equity = await _market_equity(strat_market)
                if equity is None:
                    run.error = "broker_unavailable"
                    await db.flush()
                    continue

                strategy = get_strategy(strat.strategy_type, strat.params)
                signals_count = 0
                orders_count = 0
                skipped = []

                for symbol in strat.symbols:
                    if detect_market(symbol).value != strat_market:
                        skipped.append(symbol)
                        continue
                    df = await get_bars_df(
                        db, symbol=symbol, timeframe=strat.timeframe,
                        limit=strategy.required_bars + 10,
                    )
                    df = await completed_signal_bars(df, strat.timeframe, strat_market, datetime.now(timezone.utc), previous_sessions)
                    if len(df) < strategy.required_bars:
                        skipped.append(symbol)
                        continue

                    signal = strategy.generate_signal(symbol, df)
                    if signal is None or signal.signal == SignalType.HOLD:
                        continue

                    # Strategies are long-only with one position per symbol (the
                    # same assumption the backtest engine makes): never stack a
                    # BUY onto an open position, and never turn a SELL/CLOSE into
                    # a short when there is nothing to close. Strategies such as
                    # dip_buy emit CLOSE on most days, so this matters.
                    held_row = (await db.execute(
                        select(Position).where(Position.symbol == symbol.upper())
                    )).scalar_one_or_none()
                    held_qty = held_row.qty if held_row is not None and held_row.qty > 0 else 0
                    is_exit = signal.signal in (SignalType.SELL, SignalType.CLOSE)
                    if is_exit and (not held_row or held_row.strategy_id != strat.id or held_qty <= 0):
                        continue
                    if signal.signal == SignalType.BUY and held_qty > 0:
                        continue
                    signals_count += 1

                    if is_exit:
                        qty = held_qty                      # close the whole position
                    else:
                        pos_value = equity * (strat.position_size_pct / Decimal("100"))
                        qty = int(pos_value / signal.price)
                    if qty <= 0:
                        continue

                    side = OrderSide.BUY if signal.signal == SignalType.BUY else OrderSide.SELL
                    order = await execute_automated_order(
                        symbol=symbol, side=side, qty=Decimal(qty),
                        reference_price=signal.price, strategy_id=strat.id,
                        actor=f"strategy:{strat.name}",
                    )
                    if order.status in SUBMITTED_STATUSES:
                        orders_count += 1
                        await asyncio.sleep(0.1)
                        await ws_emit("strategy_signal", {
                            "strategy": strat.name, "symbol": symbol,
                            "signal": signal.signal.value, "reason": signal.reason,
                        })

                run.signals_generated = signals_count
                if skipped:
                    run.details = {'ineligible_input': skipped}
                run.orders_submitted = orders_count
                run.completed_at = datetime.now(timezone.utc)
                total_signals += signals_count
                total_orders += orders_count

            except Exception as e:
                run.error = str(e)
                logger.error("strategy_run_failed", strategy=strat.name, error=str(e))

            await db.flush()

        await db.commit()
        return {"status": "ok", "strategies": len(strategies),
                "signals": total_signals, "orders": total_orders}


# ─── POSITION MONITOR (stop loss / take profit) ─────────────────────────────
_last_monitor_run: HealthCheck | None = None
_last_monitor_coverage: MonitorCoverage | None = None


def monitor_coverage() -> MonitorCoverage | None:
    return _last_monitor_coverage


def monitor_health(now: datetime) -> HealthCheck:
    last = _last_monitor_run
    if not last or not last.last_run_at:
        return HealthCheck(status="unknown", service="position_monitor")
    if not timedelta(0) <= now - last.last_run_at <= timedelta(seconds=90):
        return last.model_copy(update={"status": "stale"})
    return last


async def monitor_open_positions() -> dict:
    global _last_monitor_run, _last_monitor_coverage
    status = "fail"
    result = {}
    try:
        async with AsyncSessionLocal() as db:
            result = await monitor_positions(db)
        if result.get("status") == "ok":
            status = "ok"
        return result
    finally:
        now = datetime.now(timezone.utc)
        _last_monitor_run = HealthCheck(status=status, service="position_monitor", last_run_at=now)
        _last_monitor_coverage = MonitorCoverage(
            checked=result["checked"], positions=result["positions"], last_run_at=now,
        ) if status == "ok" else None


# ─── ORDER SYNC ─────────────────────────────────────────────────────────────
async def sync_open_orders() -> dict:
    async with AsyncSessionLocal() as db:
        now = datetime.now(timezone.utc)
        recent_unknown = Order.reason.in_(UNCERTAIN_REASONS) & Order.submitted_at.between(
            now - timedelta(minutes=15), now - timedelta(minutes=1),
        )
        order_ids = (await db.scalars(
            select(Order.id).where(Order.status.in_(WORKING_STATUSES) | recent_unknown)
        )).all()
    synced = 0
    for order_id in order_ids:
        try:
            async with AsyncSessionLocal() as db:
                order = await db.get(Order, order_id)
                if order is None:
                    continue
                previous = (order.status, order.filled_qty)
                await sync_order_status(db, order)
                await db.commit()
                synced += 1
                if (order.status, order.filled_qty) != previous:
                    await ws_emit("order_update", {
                        "id": str(order_id), "symbol": order.symbol,
                        "status": order.status.value,
                        "filled_qty": str(order.filled_qty),
                    })
        except Exception as failure:
            logger.error("order_sync_failed", order_id=str(order_id), error_type=type(failure).__name__)
    return {"synced": synced}


# ─── ACCOUNT SNAPSHOT ───────────────────────────────────────────────────────
async def snapshot_account() -> dict:
    async with AsyncSessionLocal() as db:
        broker = get_broker()
        try:
            acct = await broker.get_account()
            positions = await broker.get_positions()
        except AlpacaError as e:
            return {"status": "error", "error": str(e)}

        equity = Decimal(acct.get("equity", "0"))
        last_equity = Decimal(acct.get("last_equity", "0"))
        day_pl = equity - last_equity if last_equity > 0 else None

        snap = AccountSnapshot(
            mode=TradingMode.LIVE if settings.is_live_trading else TradingMode.PAPER,
            cash=Decimal(acct.get("cash", "0")),
            equity=equity,
            buying_power=Decimal(acct.get("buying_power", "0")),
            positions_count=len(positions),
            day_pl=day_pl,
        )
        db.add(snap)
        await db.commit()

        await ws_emit("account_update", {
            "equity": float(equity),
            "cash": float(snap.cash),
            "day_pl": float(day_pl) if day_pl else None,
            "positions_count": len(positions),
        })

        if day_pl is not None and last_equity > 0:
            day_pl_pct = float(day_pl / last_equity * 100)
            if day_pl_pct <= -settings.max_daily_loss_pct:
                await emit_alert(
                    db, severity="critical", category="risk",
                    title=f"Daily loss limit reached: {day_pl_pct:.2f}%",
                    message=f"Day P/L: ${float(day_pl):.2f}",
                    metadata={"day_pl_pct": day_pl_pct},
                )
                await db.commit()

        return {"status": "ok", "equity": str(equity)}


# ─── MARKET DATA REFRESH ────────────────────────────────────────────────────
async def fetch_market_data() -> dict:
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Strategy))
        strategies = list(result.scalars().all())
        symbols = set()
        for s in strategies:
            symbols.update(s.symbols)

        total = 0
        for sym in symbols:
            try:
                n = await fetch_and_store_bars(
                    db, symbol=sym, timeframe="1Day", lookback_days=365,
                )
                total += n
            except Exception as e:
                logger.error("fetch_failed", symbol=sym, error=str(e))
        await db.commit()
        return {"symbols": len(symbols), "bars_stored": total}


# ─── STRATEGY P&L ───────────────────────────────────────────────────────────
async def compute_strategy_pnl() -> dict:
    today = date.today()
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Strategy))
        strategies = list(result.scalars().all())

        for strat in strategies:
            since = datetime.combine(today, datetime.min.time()).replace(tzinfo=timezone.utc)
            orders_result = await db.execute(
                select(Order).where(
                    Order.strategy_id == strat.id,
                    Order.status == OrderStatus.FILLED,
                    Order.filled_at >= since,
                )
            )
            orders = list(orders_result.scalars().all())
            trades_count = len(orders)

            existing = await db.execute(
                select(StrategyPerformance).where(
                    StrategyPerformance.strategy_id == strat.id,
                    StrategyPerformance.date == today,
                )
            )
            perf = existing.scalar_one_or_none()
            if not perf:
                perf = StrategyPerformance(strategy_id=strat.id, date=today)
                db.add(perf)
            perf.trades_count = trades_count

        await db.commit()
        return {"status": "ok", "strategies": len(strategies)}


# ─── PRICE ALERTS ───────────────────────────────────────────────────────────
async def check_price_alerts() -> dict:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(PriceAlert).where(PriceAlert.triggered == False)
        )
        alerts = list(result.scalars().all())
        if not alerts:
            return {"checked": 0, "triggered": 0}

        symbols = list({a.symbol for a in alerts})
        snapshots = {}
        for market in (Market.US, Market.IN):
            batch = [symbol for symbol in symbols if detect_market(symbol) == market]
            if not batch:
                continue
            try:
                source = india_market if market == Market.IN else get_broker()
                snapshots.update(await source.get_snapshots(batch))
            except Exception as exc:
                logger.warning('price_alert_snapshot_failed', market=market.value, error=type(exc).__name__)

        checked = 0
        triggered_count = 0
        now = datetime.now(timezone.utc)
        for alert in alerts:
            snap = snapshots.get(alert.symbol)
            if not snap:
                continue
            daily_bar = snap.get('dailyBar') or {}
            price = (snap.get('latestTrade') or {}).get('p')
            try:
                if alert.alert_type == 'volume':
                    compare_val = Decimal(str(daily_bar.get('v')))
                    if not compare_val.is_finite() or compare_val < 0:
                        continue
                else:
                    price = Decimal(str(price))
                    if not price.is_finite() or price <= 0:
                        continue
                    compare_val = price
                    if alert.alert_type == 'pct_change':
                        open_price = Decimal(str(daily_bar.get('o')))
                        if not open_price.is_finite() or open_price <= 0:
                            continue
                        compare_val = (price - open_price) / open_price * 100
            except ArithmeticError:
                continue
            checked += 1
            alert.last_evaluated_at = now

            fired = (
                (alert.condition == "above" and compare_val >= alert.threshold)
                or (alert.condition == "below" and compare_val <= alert.threshold)
            )
            if fired:
                alert.triggered = True
                alert.triggered_at = now
                triggered_count += 1
                msg = alert.message or f"{alert.symbol} {alert.alert_type} {compare_val} reached {alert.condition} {alert.threshold}"
                observation = {
                    'symbol': alert.symbol, 'condition': alert.condition, 'alert_type': alert.alert_type,
                    'threshold': str(alert.threshold), 'observed': str(compare_val),
                    'price': str(price) if price is not None else None,
                }
                await emit_alert(
                    db, severity="info", category="order",
                    title=f"Price Alert: {alert.symbol}", message=msg,
                    metadata=observation,
                )
                await ws_emit("price_alert_triggered", observation)

        await db.commit()
        return {"checked": checked, "triggered": triggered_count}


# ─── BACKTEST (on-demand, long-running) ─────────────────────────────────────
async def run_backtest(backtest_id: UUID) -> dict:
    """
    Long-running backtest. Dispatched via asyncio.create_task() from the API.
    CPU-heavy numpy/pandas work runs in a thread to avoid blocking the loop.
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Backtest).where(Backtest.id == backtest_id))
        bt = result.scalar_one_or_none()
        if not bt:
            return {"error": "not_found"}

        bt.status = BacktestStatus.RUNNING
        await db.commit()

        try:
            # ── Cross-sectional (portfolio) strategies: separate engine that
            #    ranks the whole basket and rotates capital (true sector rotation).
            from app.strategies.cross_sectional import CROSS_SECTIONAL_REGISTRY, get_xs_strategy
            if bt.strategy_type in CROSS_SECTIONAL_REGISTRY:
                from app.services.portfolio_backtester import PortfolioBacktestEngine
                data: dict = {}
                # Ranking needs 70-110 bars of history: load warm-up before start_date and
                # trade only from start_date (without it these strategies sat out the first
                # third to half of a one-year backtest).
                warm_days = int(get_xs_strategy(bt.strategy_type, bt.params).required_bars * 1.6) + 10
                fetch_start = bt.start_date - timedelta(days=max(60, warm_days))
                eval_from = pd.Timestamp(bt.start_date)
                eval_from = eval_from.tz_localize("UTC") if eval_from.tzinfo is None else eval_from.tz_convert("UTC")
                for symbol in bt.symbols:
                    await fetch_and_store_bars(db, symbol=symbol, timeframe="1Day", start=fetch_start)
                    df = await get_bars_df(
                        db, symbol=symbol, timeframe="1d",
                        start=fetch_start, end=bt.end_date,
                    )
                    if int((pd.to_datetime(df["time"], utc=True) >= eval_from).sum()) >= 50:
                        data[symbol] = df
                if len(data) < 2:
                    bt.status = BacktestStatus.FAILED
                    bt.error = "Cross-sectional backtest needs ≥2 symbols with data"
                    await db.commit()
                    return {"status": "failed"}

                engine = PortfolioBacktestEngine(bt.strategy_type, bt.params, bt.initial_capital,
                                                 **CostModel.from_params(bt.params).engine_kwargs())
                res = await asyncio.to_thread(lambda: engine.run(data, eval_start=bt.start_date))
                for t in res["trades"]:
                    db.add(BacktestTrade(backtest_id=bt.id, **t))
                bt.status = BacktestStatus.COMPLETED
                bt.final_equity = res["final_equity"]
                bt.total_return_pct = res["total_return_pct"]
                bt.sharpe_ratio = res["sharpe_ratio"]
                bt.max_drawdown_pct = res["max_drawdown_pct"]
                bt.win_rate_pct = res["win_rate_pct"]
                bt.total_trades = res["total_trades"]
                bt.total_costs = res.get("total_costs")
                bt.equity_curve = stored_curve(res["equity_curve"])
                bt.completed_at = datetime.now(timezone.utc)
                await db.commit()
                await ws_emit("backtest_completed", {
                    "id": str(bt.id),
                    "return_pct": float(bt.total_return_pct),
                    "trades": bt.total_trades,
                })
                return {"status": "completed", "return_pct": float(bt.total_return_pct)}

            async def _persist(res):
                for t in res["trades"]:
                    db.add(BacktestTrade(backtest_id=bt.id, **t))
                bt.status = BacktestStatus.COMPLETED
                bt.final_equity = res["final_equity"]
                bt.total_return_pct = res["total_return_pct"]
                bt.sharpe_ratio = res["sharpe_ratio"]
                bt.max_drawdown_pct = res["max_drawdown_pct"]
                bt.win_rate_pct = res["win_rate_pct"]
                bt.total_trades = res["total_trades"]
                bt.total_costs = res.get("total_costs")
                bt.equity_curve = stored_curve(res["equity_curve"])
                bt.completed_at = datetime.now(timezone.utc)
                await db.commit()
                await ws_emit("backtest_completed", {
                    "id": str(bt.id), "return_pct": float(bt.total_return_pct), "trades": bt.total_trades,
                })

            # ── Options / volatility strategies (single underlying, BS-priced) ──
            from app.services.options_backtester import OPTIONS_REGISTRY
            if bt.strategy_type in OPTIONS_REGISTRY:
                from app.services.options_backtester import OptionsBacktestEngine
                sym = bt.symbols[0]
                await fetch_and_store_bars(db, symbol=sym, timeframe="1Day", start=bt.start_date - timedelta(days=60))
                df = await get_bars_df(db, symbol=sym, timeframe="1d", start=bt.start_date, end=bt.end_date)
                if len(df) < 65:
                    bt.status = BacktestStatus.FAILED; bt.error = "Not enough data"; await db.commit(); return {"status": "failed"}
                engine = OptionsBacktestEngine(bt.strategy_type, bt.params, bt.initial_capital)
                res = await asyncio.to_thread(lambda: engine.run(sym, df))
                await _persist(res)
                return {"status": "completed", "return_pct": float(bt.total_return_pct)}

            # ── Event-driven (PEAD) — needs the symbol's earnings surprises ──
            from app.services.event_backtester import EVENT_REGISTRY
            if bt.strategy_type in EVENT_REGISTRY:
                from app.services.event_backtester import EventBacktestEngine
                from app.services.fundamentals import get_earnings_surprise
                sym = bt.symbols[0]
                await fetch_and_store_bars(db, symbol=sym, timeframe="1Day", start=bt.start_date - timedelta(days=60))
                df = await get_bars_df(db, symbol=sym, timeframe="1d", start=bt.start_date, end=bt.end_date)
                if len(df) < 10:
                    bt.status = BacktestStatus.FAILED; bt.error = "Not enough data"; await db.commit(); return {"status": "failed"}
                surp = await get_earnings_surprise(sym)
                events = [{"quarter": h.get("quarter"), "surprise_pct": h.get("surprise_pct")} for h in (surp.get("history") or [])]
                engine = EventBacktestEngine(bt.strategy_type, bt.params, bt.initial_capital,
                                             **CostModel.from_params(bt.params).engine_kwargs())
                res = await asyncio.to_thread(lambda: engine.run(sym, df, events))
                await _persist(res)
                return {"status": "completed", "return_pct": float(bt.total_return_pct)}

            # ── Multi-symbol regular strategies: shared-capital portfolio ──
            # One cash pool across tickers (buying one doesn't require selling
            # another; freed cash is redeployed). Single-symbol keeps the
            # original isolated path below for backward compatibility.
            from app.strategies.registry import STRATEGY_REGISTRY as _REG
            if bt.strategy_type in _REG and len(bt.symbols) > 1:
                from app.services.signal_portfolio_backtester import SignalPortfolioEngine
                data: dict = {}
                # Load indicator warm-up before start_date (as the single-symbol path does) so
                # trading starts on start_date instead of wasting the first `required_bars` bars.
                warm_days = int(get_strategy(bt.strategy_type, bt.params).required_bars * 1.6) + 10
                fetch_start = bt.start_date - timedelta(days=max(60, warm_days))
                eval_from = pd.Timestamp(bt.start_date)
                eval_from = eval_from.tz_localize("UTC") if eval_from.tzinfo is None else eval_from.tz_convert("UTC")
                for symbol in bt.symbols:
                    await fetch_and_store_bars(db, symbol=symbol, timeframe="1Day", start=fetch_start)
                    sdf = await get_bars_df(db, symbol=symbol, timeframe="1d", start=fetch_start, end=bt.end_date)
                    if int((pd.to_datetime(sdf["time"], utc=True) >= eval_from).sum()) >= 50:
                        data[symbol] = sdf
                if len(data) < 2:
                    bt.status = BacktestStatus.FAILED; bt.error = "Need ≥2 symbols with data"; await db.commit(); return {"status": "failed"}
                engine = SignalPortfolioEngine(bt.strategy_type, bt.params, bt.initial_capital,
                                               **CostModel.from_params(bt.params).engine_kwargs())
                res = await asyncio.to_thread(lambda: engine.run(data, eval_start=bt.start_date))
                await _persist(res)
                return {"status": "completed", "return_pct": float(bt.total_return_pct)}

            # Indicators need history before the first trading day: load enough
            # warm-up bars (calendar days ≈ 1.6 × bars) and let the engine trade
            # only from start_date. Without it the first N bars were thrown away.
            warmup_days = int(get_strategy(bt.strategy_type, bt.params).required_bars * 1.6) + 10
            symbol, = bt.symbols
            fetch_start = bt.start_date - timedelta(days=max(60, warmup_days))
            await fetch_and_store_bars(db, symbol=symbol, timeframe="1Day", start=fetch_start)
            df = await get_bars_df(db, symbol=symbol, timeframe="1d", start=fetch_start, end=bt.end_date)
            eval_from = pd.to_datetime(bt.start_date, utc=True)
            if df.empty or int((pd.to_datetime(df["time"], utc=True) >= eval_from).sum()) < 50:
                bt.status = BacktestStatus.FAILED
                bt.error = "No symbols had sufficient data"
                await db.commit()
                return {"status": "failed"}

            engine = create_engine(strategy_type=bt.strategy_type, params=bt.params, initial_capital=bt.initial_capital)
            res = await asyncio.to_thread(engine.run, symbol=symbol, df=df, eval_start=bt.start_date)
            await _persist(res)
            return {"status": "completed", "return_pct": float(bt.total_return_pct)}

        except Exception as e:
            logger.error("backtest_failed", error=str(e))
            bt.status = BacktestStatus.FAILED
            bt.error = str(e)
            await db.commit()
            return {"status": "failed", "error": str(e)}


# ─── OPTIMIZER (on-demand, long-running) ────────────────────────────────────
async def run_optimizer(run_id: UUID) -> dict:
    async with AsyncSessionLocal() as db:
        return await run_optimization(db, run_id)


# ─── Dispatch helper for on-demand tasks ────────────────────────────────────
# Holds strong references so the GC doesn't cancel orphan tasks.
_background_tasks: set[asyncio.Task] = set()


def dispatch(coro) -> asyncio.Task:
    """Fire-and-forget an awaitable on the running event loop.

    Replaces Celery's `task.delay(args)`. The returned Task is kept alive
    until completion; failures are logged.
    """
    task = asyncio.create_task(coro)
    _background_tasks.add(task)

    def _done(t: asyncio.Task) -> None:
        _background_tasks.discard(t)
        if t.cancelled():
            return
        exc = t.exception()
        if exc is not None:
            logger.error("background_task_failed", error=str(exc))

    task.add_done_callback(_done)
    return task
