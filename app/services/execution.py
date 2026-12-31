"""
Execution Service — orchestrates the full order lifecycle.

Flow:
  1. Strategy produces signal → calls execute_signal()
  2. Risk manager validates → stores order as pending_risk / risk_rejected
  3. If approved, submit to broker → store broker_order_id, status=submitted
  4. Poll broker for fills → update filled_qty, avg_fill_price, status
"""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.markets import Market, detect_market
from app.core.models import Order, OrderSide, OrderStatus, OrderType, Position, TradingMode
from app.services.audit import audit
from app.services.broker import AlpacaError, OrderRefused, get_broker
from app.services.risk import risk_manager
from app.services.strategy_positions import account_identity, clear_flat_book, managed_positions, record_fill

logger = get_logger(__name__)

WORKING_STATUSES = (OrderStatus.SUBMITTED, OrderStatus.ACCEPTED, OrderStatus.PARTIALLY_FILLED)
SUBMITTED_STATUSES = (*WORKING_STATUSES, OrderStatus.FILLED)
UNCERTAIN_REASONS = ("awaiting_broker", "broker_outcome_unknown")
BROKER_STATES = {
    "new": OrderStatus.ACCEPTED,
    "pending_new": OrderStatus.SUBMITTED,
    **{state.value: state for state in (*SUBMITTED_STATUSES, OrderStatus.CANCELED, OrderStatus.EXPIRED, OrderStatus.REJECTED)},
}


class DuplicateOrder(Exception):
    pass


async def _pending_orders(db: AsyncSession, order: Order) -> list[Order]:
    """Serialize buy approvals per book and sales per symbol until intent commits."""
    market = detect_market(order.symbol)
    book = market.value if order.side == OrderSide.BUY else order.symbol
    scope = f"lodestar:order:{order.mode}:{book}:{order.side.value}"
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(scope))))
    pending = select(Order).where(
        Order.mode == order.mode, Order.side == order.side,
        Order.status.in_(WORKING_STATUSES) | Order.reason.in_(UNCERTAIN_REASONS),
    )
    if order.side == OrderSide.SELL:
        pending = pending.where(Order.symbol == order.symbol)
    return [item for item in await db.scalars(pending) if detect_market(item.symbol) == market]


def _apply_broker_state(order: Order, data: dict[str, Any]) -> None:
    status = BROKER_STATES.get(str(data.get("status", "")).lower())
    if status is None:
        raise ValueError("Unrecognized broker state")
    filled = Decimal(str(data.get("filled_qty") or 0))
    if not filled.is_finite() or not 0 <= filled <= order.qty or (status == OrderStatus.FILLED and filled != order.qty):
        raise ValueError("Invalid broker fill quantity")
    if filled < (order.filled_qty or 0):
        return
    if order.status == OrderStatus.ACCEPTED and status == OrderStatus.SUBMITTED:
        return
    if order.status == OrderStatus.PARTIALLY_FILLED and status in (OrderStatus.SUBMITTED, OrderStatus.ACCEPTED):
        return
    price = Decimal(str(data["filled_avg_price"])) if data.get("filled_avg_price") else None
    if price is not None and (not price.is_finite() or price <= 0):
        raise ValueError("Invalid broker fill price")
    if status == OrderStatus.FILLED and data.get("filled_at"):
        order.filled_at = datetime.fromisoformat(data["filled_at"].replace("Z", "+00:00"))
    order.status = status
    order.filled_qty = filled
    if price is not None or status == OrderStatus.FILLED:
        order.avg_fill_price = price
    order.reason = "broker_rejected" if status == OrderStatus.REJECTED else None


async def execute_automated_order(
    *, symbol: str, side: OrderSide, qty: Decimal, reference_price: Decimal,
    strategy_id: uuid.UUID | None, actor: str,
) -> Order:
    """Keep a broker dispatch independent of the surrounding strategy or monitoring transaction."""
    async with AsyncSessionLocal() as session:
        order = await execute_order(
            db=session, symbol=symbol, side=side, qty=qty, reference_price=reference_price,
            strategy_id=strategy_id, actor=actor,
        )
        await session.commit()
        return order


async def execute_order(
    db: AsyncSession,
    symbol: str,
    side: OrderSide,
    qty: Decimal,
    order_type: OrderType = OrderType.MARKET,
    limit_price: Decimal | None = None,
    stop_price: Decimal | None = None,
    time_in_force: str = "day",
    reference_price: Decimal | None = None,
    strategy_id: uuid.UUID | None = None,
    actor: str = "manual",
    extended_hours: bool = False,
    market: Market | str | None = None,
    request_id: uuid.UUID | None = None,
) -> Order:
    """Create and submit an order through the risk gate using a dedicated session.

    Approval and intent are committed before dispatch. The caller commits the result.
    The market is derived from the symbol's suffix (``.NS``/``.BO`` → India)
    unless given explicitly. US orders route to Alpaca; Indian orders route to
    the simulated broker and fill immediately.
    """
    client_order_id = f"manual-{request_id.hex}" if request_id else f"qp-{uuid.uuid4().hex[:16]}"
    market = detect_market(symbol) if market is None else market
    # Simulated (non-US) markets are always paper.
    is_live = settings.is_live_trading and detect_market(symbol) == Market.US
    mode = TradingMode.LIVE.value if is_live else TradingMode.PAPER.value

    # Persist as pending_risk first
    order = Order(
        client_order_id=client_order_id,
        strategy_id=strategy_id,
        mode=mode,
        symbol=symbol.upper(),
        side=side,
        order_type=order_type,
        qty=qty,
        limit_price=limit_price,
        time_in_force=time_in_force,
        status=OrderStatus.PENDING_RISK,
    )
    db.add(order)
    try:
        await db.flush()
    except IntegrityError as failure:
        if not request_id:
            raise
        await db.rollback()
        existing = await db.scalar(select(Order.id).where(Order.client_order_id == client_order_id))
        if existing is None:
            raise
        raise DuplicateOrder(client_order_id) from failure

    # Risk check
    pending = await _pending_orders(db, order)
    owned_entry = None
    if strategy_id and side == OrderSide.SELL:
        owned_entry = await db.scalar(managed_positions(mode).with_only_columns(Order).where(
            Position.symbol == order.symbol, Position.strategy_id == strategy_id, Position.qty == qty,
        ))
    result = await risk_manager.check_order(
        symbol=symbol.upper(),
        side=side.value,
        qty=qty,
        reference_price=stop_price or reference_price,
        limit_price=limit_price,
        market=market,
        pending_orders=pending,
        strategy_order=strategy_id is not None,
        owned_entry=owned_entry,
    )

    order.risk_check = {"approved": result.approved, "reason": result.reason, **result.details}
    if stop_price is not None:
        order.risk_check["stop_price"] = str(stop_price)

    if not result.approved:
        order.status = OrderStatus.RISK_REJECTED
        order.reason = result.reason
        await audit(
            db, actor=actor, action="order_rejected",
            resource=f"order:{order.id}",
            details={"symbol": symbol, "qty": str(qty), "reason": result.reason, **result.details},
            success=False,
        )
        await db.flush()
        logger.warning(
            "order_risk_rejected", symbol=symbol, side=side.value,
            qty=str(qty), reason=result.reason, details=result.details,
        )
        return order

    order.broker_account_id = result.broker_account_id
    order.reason = "awaiting_broker"
    await audit(db, actor=actor, action="order_dispatch_pending", resource=f"order:{order.id}",
                details={"client_order_id": client_order_id, "mode": mode, "extended_hours": extended_hours})
    await db.commit()

    # Submit to broker (market-aware: Alpaca for US, simulated for IN)
    broker = get_broker(market)
    failure = None
    try:
        resp = await broker.submit_order(
            symbol=symbol.upper(),
            qty=qty,
            side=side.value,
            order_type=order_type.value,
            time_in_force=time_in_force,
            limit_price=limit_price,
            stop_price=stop_price,
            client_order_id=client_order_id,
            extended_hours=extended_hours,
        )
    except (AlpacaError, httpx.HTTPError, ValueError, ArithmeticError, TypeError, AttributeError) as exc:
        failure = exc

    await db.refresh(order, with_for_update=True)
    if order.reason != "awaiting_broker":
        return order
    try:
        if failure is not None:
            raise failure
        if not isinstance(resp, dict) or not resp.get("id"):
            raise ValueError("Missing broker order reference")
        if resp.get("client_order_id", client_order_id) != client_order_id or resp.get("symbol", order.symbol) != order.symbol:
            raise ValueError("Mismatched broker response")
        order.broker_order_id = resp["id"]
        _apply_broker_state(order, resp)
    except OrderRefused:
        order.status = OrderStatus.REJECTED
        order.reason = "broker_rejected"
        await audit(db, actor=actor, action="order_rejected", resource=f"order:{order.id}", success=False,
                    details={"client_order_id": client_order_id, "reason": order.reason})
    except (AlpacaError, httpx.HTTPError, ValueError, ArithmeticError, TypeError, AttributeError) as exc:
        order.status = OrderStatus.ERROR
        order.reason = "broker_outcome_unknown"
        await audit(
            db, actor=actor, action="order_broker_error",
            resource=f"order:{order.id}",
            details={"reason": order.reason, "client_order_id": client_order_id, "error_type": type(exc).__name__}, success=False,
        )
        logger.error("order_broker_error", client_order_id=client_order_id, symbol=symbol)
    else:
        await record_fill(db, order, Decimal(0))
        success = order.status in SUBMITTED_STATUSES
        action = "order_submitted" if success else "order_" + order.status.value
        await audit(
            db, actor=actor, action=action, success=success,
            resource=f"order:{order.id}",
            details={
                "symbol": symbol, "side": side.value, "qty": str(qty),
                "broker_order_id": order.broker_order_id, "mode": mode,
                "client_order_id": client_order_id, "status": order.status.value,
            },
        )
        logger.info(
            action, symbol=symbol, side=side.value, qty=str(qty),
            broker_order_id=order.broker_order_id, mode=mode,
        )

    await db.flush()
    return order


async def sync_order_status(db: AsyncSession, order: Order) -> Order:
    """Reconcile working or uncertain orders without dispatching a second order."""
    uncertain = order.reason in UNCERTAIN_REASONS
    if not uncertain and order.status not in WORKING_STATUSES:
        return order
    mode = TradingMode.LIVE if settings.is_live_trading else TradingMode.PAPER
    if detect_market(order.symbol) != Market.US or order.mode != mode:
        return order

    broker = get_broker()
    data = await broker.lookup_order(order.broker_order_id, order.client_order_id)
    if not data or data.get("client_order_id") != order.client_order_id or data.get("symbol") != order.symbol:
        return order
    await db.refresh(order, with_for_update=True)
    uncertain = order.reason in UNCERTAIN_REASONS
    if not uncertain and order.status not in WORKING_STATUSES:
        return order
    if not data.get("id") or (order.broker_order_id and data["id"] != order.broker_order_id):
        return order

    previous_qty = order.filled_qty or Decimal(0)
    _apply_broker_state(order, data)
    order.broker_order_id = data["id"]
    await record_fill(db, order, previous_qty)
    if uncertain:
        await audit(db, actor="order_sync", action="order_reconciled", resource=f"order:{order.id}",
                    details={"client_order_id": order.client_order_id, "status": order.status.value})

    await db.flush()
    return order


async def _liquidate_market(market: Market) -> dict:
    failed_steps = []
    remaining = open_orders = failed_closures = None
    try:
        broker = get_broker(market)
    except Exception:
        return {"positions_remaining": None, "open_orders": None, "failed_closures": None,
                "failed_steps": ["broker"], "verified": False}
    try:
        await broker.cancel_all_orders()
    except Exception:
        failed_steps.append("cancel")
    try:
        replies = await broker.close_all_positions(cancel_orders=True)
        if not isinstance(replies, list):
            raise ValueError("Invalid closure response")
        failed_closures = sum(
            item.get("status") != "filled" if market == Market.IN else not 200 <= int(item["status"]) < 300
            for item in replies
        )
    except Exception:
        failed_steps.append("close")
    try:
        open_orders = await broker.has_open_orders()
    except Exception:
        failed_steps.append("verify_orders")
    try:
        positions = await broker.get_positions()
        if not isinstance(positions, list):
            raise ValueError("Invalid positions response")
        remaining = len(positions)
    except Exception:
        failed_steps.append("verify_positions")
    return {
        "positions_remaining": remaining, "open_orders": open_orders, "failed_closures": failed_closures,
        "failed_steps": failed_steps,
        "verified": not failed_steps and failed_closures == 0 and remaining == 0 and open_orders is False,
    }


async def emergency_liquidate_all(db: AsyncSession, actor: str, reason: str) -> dict:
    """Request closure once per book, then verify residual exposure independently."""
    us = await _liquidate_market(Market.US)
    simulated = await _liquidate_market(Market.IN)
    mode = TradingMode.LIVE if settings.is_live_trading else TradingMode.PAPER
    for market, book in ((Market.US, us), (Market.IN, simulated)):
        if not book["verified"]:
            continue
        try:
            account = await get_broker(market).get_account() if market == Market.US else {}
            account_id = account_identity(account, market)
            if not account_id:
                raise ValueError("Missing account identity")
            async with db.begin_nested():
                await clear_flat_book(db, mode if market == Market.US else TradingMode.PAPER, account_id)
        except Exception:
            book["failed_steps"].append("reconcile_positions")
            book["verified"] = False
    verified = us["verified"] and simulated["verified"]
    result = {
        "status": "verified_flat" if verified else "attention_required",
        "us": us, "in_sim": simulated, "reason": reason,
        "mode": "live" if settings.is_live_trading else "paper",
    }
    await audit(db, actor=actor, action="emergency_liquidate", details=result, success=verified)
    logger.critical("emergency_liquidate", status=result["status"], us=us, in_sim=simulated)
    return result
