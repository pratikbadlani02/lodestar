"""
Risk Manager — the gate between strategy signals and broker orders.

Every order MUST pass through check_order() before submission.
Rules enforced:
  1. Global trading_enabled flag
    2. Available long shares for sales
  3. Max daily loss
  4. Max position size as % of equity
  5. Max open positions
  6. Rate limiting (max orders per minute)
  7. Market must be open (for equities)
  8. Sufficient buying power
"""
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.core.markets import Market, detect_market
from app.core.models import Order
from app.services.strategy_positions import account_identity
from app.services.broker import AlpacaError, get_broker
from app.services.control import is_trading_enabled

logger = get_logger(__name__)


@dataclass
class RiskCheckResult:
    approved: bool
    reason: str
    details: dict[str, Any]
    broker_account_id: str | None = None


class RateLimiter:
    """Simple sliding-window rate limiter (in-memory)."""

    def __init__(self, max_per_minute: int):
        self.max = max_per_minute
        self._timestamps: list[float] = []

    def allow(self) -> bool:
        now = time.time()
        cutoff = now - 60.0
        self._timestamps = [t for t in self._timestamps if t > cutoff]
        if len(self._timestamps) >= self.max:
            return False
        self._timestamps.append(now)
        return True


_rate_limiter = RateLimiter(settings.max_orders_per_minute)
MAX_ASK_AGE_SECONDS = 60


def _amount(value: Any) -> Decimal:
    amount = Decimal(str(value))
    if not amount.is_finite():
        raise ValueError("Invalid broker amount")
    return amount


async def _buy_price(broker: Any, symbol: str, market: Market | str, limit: Decimal | None,
                     reference: Decimal | None) -> Decimal:
    if limit is not None:
        return _amount(limit)
    if market == Market.IN:
        from app.services.market_data import get_last_price
        return _amount(await get_last_price(symbol))
    snapshots = await broker.get_snapshots([symbol])
    quote = snapshots[symbol]["latestQuote"]
    stamp = datetime.fromisoformat(quote["t"].replace("Z", "+00:00"))
    age = (datetime.now(timezone.utc) - stamp).total_seconds()
    ask = _amount(quote["ap"])
    if not 0 <= age <= MAX_ASK_AGE_SECONDS or ask <= 0:
        raise ValueError("Missing or stale ask")
    return max(ask, _amount(reference)) if reference is not None else ask


class RiskManager:
    """Validates orders against configured risk limits."""

    async def check_order(
        self,
        symbol: str,
        side: str,
        qty: Decimal,
        reference_price: Decimal | None = None,
        market: Any = None,
        limit_price: Decimal | None = None,
        pending_orders: list[Order] | None = None,
        strategy_order: bool = False,
        owned_entry: Order | None = None,
    ) -> RiskCheckResult:
        details: dict[str, Any] = {}
        if market is None:
            market = detect_market(symbol)

        # 1. Global kill switch
        if not await is_trading_enabled():
            return RiskCheckResult(
                approved=False,
                reason="trading_disabled",
                details={"message": "Trading is globally disabled (kill switch active)"},
            )

        pending = pending_orders or []
        if any(order.symbol == symbol for order in pending):
            return RiskCheckResult(False, "order_in_progress", {"symbol": symbol, "side": side})

        # 2. Rate limit
        if not _rate_limiter.allow():
            return RiskCheckResult(
                approved=False,
                reason="rate_limit_exceeded",
                details={"max_per_minute": settings.max_orders_per_minute},
            )

        # 3. Get broker account (market-aware: Alpaca for US, sim for IN)
        broker = get_broker(market)
        try:
            account = await broker.get_account()
            positions = await broker.get_positions()
            equity = _amount(account["equity"])
            last_equity = _amount(account["last_equity"])
            buying_power = _amount(account["buying_power"])
            held = {position["symbol"]: position for position in positions}
        except (AlpacaError, httpx.HTTPError, InvalidOperation, ValueError, KeyError, TypeError):
            logger.warning("risk_check_broker_failure")
            return RiskCheckResult(False, "broker_unavailable", details)
        if side == "buy" and (equity <= 0 or last_equity <= 0):
            return RiskCheckResult(False, "invalid_account_equity", details)
        day_pl = equity - last_equity if last_equity > 0 else Decimal("0")
        day_pl_pct = (day_pl / last_equity * 100) if last_equity > 0 else Decimal("0")

        details["equity"] = str(equity)
        details["buying_power"] = str(buying_power)
        details["day_pl_pct"] = str(round(day_pl_pct, 4))
        details["open_positions"] = len(positions)

        # 4. Market hours (only for equities, BUY orders)
        if side == "buy":
            try:
                clock = await broker.get_clock()
                if clock.get("is_open") is not True:
                    return RiskCheckResult(
                        approved=False,
                        reason="market_closed",
                        details={"next_open": clock.get("next_open")},
                    )
            except (AlpacaError, httpx.HTTPError, ValueError, AttributeError):
                logger.warning("market_clock_check_failed")
                return RiskCheckResult(False, "market_clock_unavailable", details)

        # 5. Daily loss limit
        if day_pl_pct <= -Decimal(str(settings.max_daily_loss_pct)):
            return RiskCheckResult(
                approved=False,
                reason="daily_loss_limit_breached",
                details={
                    "day_pl_pct": float(day_pl_pct),
                    "limit_pct": settings.max_daily_loss_pct,
                },
            )

        position = held.get(symbol)
        account_id = account_identity(account, market)
        if side == "buy" and strategy_order and symbol in held:
            return RiskCheckResult(False, "strategy_position_exists", details)
        if side == "buy" and strategy_order and not account_id:
            return RiskCheckResult(False, "strategy_account_unverified", details)
        if side == "sell":
            try:
                quantity = Decimal(0)
                available = Decimal(0)
                if position:
                    quantity = _amount(position["qty"])
                    available = min(quantity, _amount(position.get("qty_available", quantity)))
            except (InvalidOperation, ValueError, KeyError, TypeError):
                return RiskCheckResult(False, "position_unavailable", details)
            details["available_qty"] = str(available)
            if qty > available or (position and position.get("side") == "short"):
                return RiskCheckResult(False, "insufficient_shares", details)
            if strategy_order:
                try:
                    basis = _amount(position["avg_entry_price"])
                except (InvalidOperation, ValueError, KeyError, TypeError):
                    basis = None
                if (not owned_entry or not account_id or owned_entry.broker_account_id != account_id
                        or quantity != qty or not basis or owned_entry.avg_fill_price != basis):
                    return RiskCheckResult(False, "strategy_ownership_unverified", details)
                details["entry_order_id"] = str(owned_entry.id)

        # 6. Max open positions (for new BUYs)
        if side == "buy":
            reserved_symbols = {order.symbol for order in pending} - held.keys()
            details["reserved_positions"] = len(reserved_symbols)
            if symbol not in held and len(positions) + len(reserved_symbols) >= settings.max_open_positions:
                return RiskCheckResult(
                    approved=False,
                    reason="max_positions_reached",
                    details={
                        **details,
                        "current": len(positions),
                        "max": settings.max_open_positions,
                    },
                )

        # 7. Position size as % of equity (for BUYs)
        if side == "buy":
            try:
                price = await _buy_price(broker, symbol, market, limit_price, reference_price)
                current = abs(_amount(position["market_value"])) if position else Decimal(0)
            except (AlpacaError, httpx.HTTPError, InvalidOperation, ValueError, KeyError, TypeError, AttributeError):
                return RiskCheckResult(False, "price_unavailable", details)
            if price <= 0:
                return RiskCheckResult(False, "price_unavailable", details)
            order_value = qty * price
            pct_of_equity = ((current + order_value) / equity) * 100

            details["reference_price"] = str(price)
            details["existing_value"] = str(current)
            details["order_value"] = str(round(order_value, 2))
            details["pct_of_equity"] = str(round(pct_of_equity, 4))

            if pct_of_equity > Decimal(str(settings.max_position_size_pct)):
                return RiskCheckResult(
                    approved=False,
                    reason="position_size_exceeded",
                    details={**details, "max_pct": settings.max_position_size_pct},
                )

            # 8. Buying power
            reserved = Decimal(0)
            for order in pending:
                try:
                    price_basis = _amount(order.limit_price if order.limit_price is not None else order.risk_check["reference_price"])
                    remaining = _amount(order.qty) - _amount(order.filled_qty)
                    if price_basis <= 0 or not 0 < remaining <= order.qty:
                        raise ValueError("Invalid outstanding order")
                    reserved += remaining * price_basis
                except (ArithmeticError, ValueError, KeyError, TypeError):
                    return RiskCheckResult(False, "reservation_unavailable", {"symbol": order.symbol})
            details["reserved_buying_power"] = str(reserved)
            available_power = max(Decimal(0), buying_power - reserved)
            if order_value > available_power:
                return RiskCheckResult(
                    approved=False,
                    reason="insufficient_buying_power",
                    details={
                        **details,
                        "required": str(order_value),
                        "available": str(available_power),
                    },
                )

        # All checks passed
        return RiskCheckResult(
            approved=True,
            reason="approved",
            details=details,
            broker_account_id=account_id,
        )


# Singleton
risk_manager = RiskManager()
