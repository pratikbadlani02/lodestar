"""
Stop-loss / take-profit / trailing-stop / max-hold monitor.

Runs every 30 seconds during market hours. For each open position
that has stop/target prices set, checks if the trigger condition is met
and submits a closing order.

Trailing stop: tracks highest_price seen, sells if current drops by trailing_pct.
"""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.markets import Market
from app.core.models import Order, OrderSide, OrderStatus, Position, Strategy, TradingMode
from app.services.alerts import emit_alert
from app.services.broker import AlpacaError, get_broker
from app.services.execution import SUBMITTED_STATUSES, execute_automated_order
from app.services.strategy_positions import account_identity, managed_positions
from app.services.websocket import emit as ws_emit

logger = get_logger(__name__)


async def monitor_positions(db: AsyncSession) -> dict:
    """Check every position for stop/target hits. Returns summary dict."""
    broker = get_broker()

    try:
        broker_positions = await broker.get_positions()
        account_id = account_identity(await broker.get_account(), Market.US) if broker_positions else None
    except AlpacaError as e:
        logger.error("monitor_broker_error", error=str(e))
        return {"status": "broker_error", "error": str(e)}

    mode = TradingMode.LIVE if settings.is_live_trading else TradingMode.PAPER
    triggered = 0
    checked = 0
    failed = 0

    for bp in broker_positions:
        symbol = bp.get("symbol")
        current_price = Decimal(str(bp.get("current_price", 0)))
        qty = Decimal(str(bp.get("qty", 0)))

        if not account_id or current_price <= 0 or qty <= 0 or bp.get("side") == "short":
            continue

        # Find local position record (for our stop/target prices)
        result = await db.execute(managed_positions(mode).where(
            Position.symbol == symbol, Order.broker_account_id == account_id,
        ))
        pos = result.scalar_one_or_none()

        if (not pos or not pos.strategy_id or pos.qty != qty or not bp.get("avg_entry_price")
            or pos.avg_entry_price != Decimal(str(bp["avg_entry_price"]))):
            continue

        # Get strategy for trailing stop config
        strat_result = await db.execute(select(Strategy).where(Strategy.id == pos.strategy_id))
        strategy = strat_result.scalar_one_or_none()

        if not (pos.stop_loss_price or pos.take_profit_price or
                (strategy and (strategy.trailing_stop_pct or (strategy.max_hold_days and pos.opened_at)))):
            continue
        checked += 1
        trigger_reason = None

        # Update highest seen price (for trailing)
        highest = max(pos.highest_price or current_price, current_price)

        # Stop loss
        if pos.stop_loss_price and current_price <= pos.stop_loss_price:
            trigger_reason = f"stop_loss hit at {current_price} (target {pos.stop_loss_price})"

        # Take profit
        elif pos.take_profit_price and current_price >= pos.take_profit_price:
            trigger_reason = f"take_profit hit at {current_price} (target {pos.take_profit_price})"

        # Trailing stop
        elif strategy and strategy.trailing_stop_pct:
            trail_pct = Decimal(str(strategy.trailing_stop_pct)) / Decimal("100")
            trail_price = highest * (Decimal("1") - trail_pct)
            if current_price <= trail_price:
                trigger_reason = (
                    f"trailing_stop hit: current {current_price} <= "
                    f"high*{1-float(trail_pct):.4f}={trail_price:.2f}"
                )

        # Max hold time
        if strategy and strategy.max_hold_days and pos.opened_at:
            held = (datetime.now(timezone.utc) - pos.opened_at).days
            if held >= strategy.max_hold_days:
                trigger_reason = f"max_hold_days reached ({held}/{strategy.max_hold_days})"

        if not trigger_reason:
            pos.highest_price = highest
        else:
            triggered += 1
            logger.warning(
                "position_target_triggered",
                symbol=symbol, reason=trigger_reason,
                current_price=str(current_price),
            )

            # Submit closing order (reverse side)
            try:
                order = await execute_automated_order(
                    symbol=symbol, side=OrderSide.SELL,
                    qty=qty.copy_abs(),
                    reference_price=current_price,
                    strategy_id=pos.strategy_id,
                    actor=f"stop_monitor:{strategy.name if strategy else 'unknown'}",
                )

                closed = order.status == OrderStatus.FILLED and order.filled_qty == qty
                if order.status not in SUBMITTED_STATUSES:
                    failed += 1
                status = order.status.value
                title = "Position closed" if closed else f"Exit order {status.replace('_', ' ')}"
                metadata = {"symbol": symbol, "current_price": str(current_price), "status": status, "id": str(order.id)}
                await emit_alert(
                    db, severity="warning" if order.status in SUBMITTED_STATUSES else "critical", category="risk",
                    title=f"{title}: {symbol}",
                    message=f"{trigger_reason}: {order.reason}" if order.reason else trigger_reason,
                    metadata=metadata,
                )
                await ws_emit("position_closed" if closed else "order_update", {
                    **metadata, "reason": trigger_reason, "price": str(current_price),
                    "filled_qty": str(order.filled_qty),
                })
            except Exception as e:
                failed += 1
                logger.error("auto_close_failed", symbol=symbol, error=str(e))

    await db.commit()
    return {
        "status": "exit_error" if failed else "ok",
        "checked": checked,
        "positions": len(broker_positions),
        "triggered": triggered,
    }
