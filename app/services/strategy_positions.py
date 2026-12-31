"""Verified strategy holdings derived from cumulative broker fills."""
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.markets import Market
from app.core.models import Order, OrderSide, OrderStatus, Position, Strategy, TradingMode


def account_identity(account: dict, market: Market | str) -> str | None:
    if market == Market.IN:
        return "sim:in"
    identity = account.get("id")
    return identity if isinstance(identity, str) and identity.strip() and len(identity) <= 128 else None


def managed_positions(mode: TradingMode | str):
    return select(Position).select_from(Position).join(Order, Order.id == Position.entry_order_id).where(
        Order.mode == mode, Order.broker_account_id.is_not(None), Order.side == OrderSide.BUY,
        Order.status == OrderStatus.FILLED, Order.strategy_id == Position.strategy_id,
        Order.symbol == Position.symbol, Order.avg_fill_price == Position.avg_entry_price,
        Position.qty > 0, Position.qty <= Order.filled_qty,
    )


async def clear_flat_book(db: AsyncSession, mode: TradingMode, account_id: str) -> None:
    entries = select(Order.id).where(Order.mode == mode, Order.broker_account_id == account_id)
    await db.execute(delete(Position).where(Position.entry_order_id.in_(entries)))


async def record_fill(db: AsyncSession, order: Order, previous_qty: Decimal) -> None:
    """Update the local holding only for a new fill, in the order's transaction."""
    if not order.broker_account_id or not order.filled_qty or order.filled_qty <= previous_qty:
        return
    position = await db.scalar(select(Position).where(Position.symbol == order.symbol).with_for_update())
    if position is not None:
        if not position.entry_order_id:
            return
        entry = await db.get(Order, position.entry_order_id)
        if not entry or entry.mode != order.mode or entry.broker_account_id != order.broker_account_id:
            return
        if order.side == OrderSide.SELL and order.risk_check.get("entry_order_id") == str(entry.id):
            position.qty -= order.filled_qty - previous_qty
            if position.qty > 0:
                return
        await db.delete(position)
        return

    if (order.side != OrderSide.BUY or order.status != OrderStatus.FILLED or not order.strategy_id
            or not order.avg_fill_price or order.filled_qty != order.qty):
        return
    strategy = await db.get(Strategy, order.strategy_id)
    if not strategy:
        return
    price = order.avg_fill_price
    position = Position(symbol=order.symbol, strategy_id=strategy.id, entry_order_id=order.id,
                        qty=order.filled_qty, avg_entry_price=price, highest_price=price,
                        opened_at=order.filled_at or order.submitted_at)
    if strategy.stop_loss_pct:
        position.stop_loss_price = price * (1 - strategy.stop_loss_pct / 100)
    if strategy.take_profit_pct:
        position.take_profit_price = price * (1 + strategy.take_profit_pct / 100)
    db.add(position)