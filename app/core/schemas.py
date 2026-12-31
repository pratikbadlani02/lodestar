"""Pydantic v2 schemas for API I/O."""
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.markets import Market, detect_market
from app.core.models import (
    BacktestStatus,
    OrderSide,
    OrderStatus,
    OrderType,
    StrategyStatus,
    TradingMode,
)



# ── Auth ────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ── Strategy ────────────────────────────────────────────────────────────────
class StrategyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    strategy_type: str  # see GET /api/strategies/available
    symbols: list[str] = Field(..., min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    position_size_pct: Decimal = Field(default=Decimal("5.00"), gt=0, le=100)
    schedule_cron: str = "*/5 9-16 * * 1-5"
    # Exit rules enforced by the live position monitor. Optional: when omitted,
    # the strategy's own defaults apply (e.g. dip_buy: 7-day max hold, 25% stop).
    stop_loss_pct: Optional[Decimal] = Field(default=None, gt=0, le=100)
    take_profit_pct: Optional[Decimal] = Field(default=None, gt=0)
    trailing_stop_pct: Optional[Decimal] = Field(default=None, gt=0, le=100)
    max_hold_days: Optional[int] = Field(default=None, gt=0)


class StrategyUpdate(BaseModel):
    paper_reviewed: bool = Field(default=False, strict=True)
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    status: Optional[StrategyStatus] = None
    symbols: Optional[list[str]] = None
    params: Optional[dict[str, Any]] = None
    position_size_pct: Optional[Decimal] = None
    schedule_cron: Optional[str] = None
    stop_loss_pct: Optional[Decimal] = None
    take_profit_pct: Optional[Decimal] = None
    trailing_stop_pct: Optional[Decimal] = None
    max_hold_days: Optional[int] = None
    timeframe: Optional[str] = None


class StrategyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    strategy_type: str
    status: StrategyStatus
    symbols: list[str]
    params: dict[str, Any]
    position_size_pct: Decimal
    schedule_cron: str
    stop_loss_pct: Optional[Decimal]
    take_profit_pct: Optional[Decimal]
    trailing_stop_pct: Optional[Decimal]
    max_hold_days: Optional[int]
    timeframe: str
    created_at: datetime
    updated_at: datetime


# ── Orders ──────────────────────────────────────────────────────────────────
class OrderCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=16, pattern=r"^[A-Z0-9][A-Z0-9.&-]*$")
    request_id: UUID = Field(default_factory=uuid4)
    expected_mode: TradingMode = TradingMode.PAPER
    side: OrderSide
    qty: Decimal = Field(..., gt=0, max_digits=20, decimal_places=8)
    order_type: OrderType = OrderType.MARKET
    limit_price: Optional[Decimal] = Field(default=None, gt=0, max_digits=20, decimal_places=8)
    stop_price: Optional[Decimal] = Field(default=None, gt=0, max_digits=20, decimal_places=8)
    time_in_force: str = Field(default="day", pattern="^(day|gtc|ioc|fok|opg)$")
    extended_hours: bool = False

    @field_validator("symbol", mode="before")
    @classmethod
    def normalize_symbol(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_terms(self) -> "OrderCreate":
        needs_limit = self.order_type in (OrderType.LIMIT, OrderType.STOP_LIMIT)
        needs_stop = self.order_type in (OrderType.STOP, OrderType.STOP_LIMIT)
        if needs_limit != (self.limit_price is not None) or needs_stop != (self.stop_price is not None):
            raise ValueError("Prices must match the selected order type")
        if self.extended_hours and (self.order_type != OrderType.LIMIT or self.time_in_force not in ("day", "gtc")):
            raise ValueError("Extended hours require a day or GTC limit order")
        if needs_stop and self.time_in_force not in ("day", "gtc"):
            raise ValueError("Stop orders require day or GTC duration")
        if detect_market(self.symbol) == Market.IN and (needs_stop or self.extended_hours or self.time_in_force != "day"):
            raise ValueError("The India simulator supports day market and limit orders only")
        return self


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_order_id: str
    broker_order_id: Optional[str]
    strategy_id: Optional[UUID]
    mode: TradingMode
    symbol: str
    side: OrderSide
    order_type: OrderType
    qty: Decimal
    limit_price: Optional[Decimal]
    filled_qty: Decimal
    avg_fill_price: Optional[Decimal]
    time_in_force: str
    status: OrderStatus
    reason: Optional[str]
    submitted_at: datetime
    filled_at: Optional[datetime]


# ── Positions ───────────────────────────────────────────────────────────────
class PositionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    qty: Decimal
    avg_entry_price: Decimal
    current_price: Optional[Decimal]
    unrealized_pl: Optional[Decimal]
    realized_pl: Decimal
    opened_at: datetime


# ── Account ─────────────────────────────────────────────────────────────────
class AccountRead(BaseModel):
    mode: TradingMode
    market: str = "us"
    currency: str = "USD"
    cash: Decimal
    equity: Decimal
    buying_power: Decimal
    positions_count: int
    day_pl: Optional[Decimal]
    total_pl: Optional[Decimal]
    trading_enabled: bool
    strategies_enabled: bool


# ── Backtest ────────────────────────────────────────────────────────────────
class BacktestCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    strategy_type: str
    symbols: list[str] = Field(..., min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    start_date: datetime
    end_date: datetime
    initial_capital: Decimal = Field(default=Decimal("100000"), gt=0, max_digits=20, decimal_places=2)

    @field_validator("symbols")
    @classmethod
    def single_currency_basket(cls, symbols: list[str]) -> list[str]:
        normalized = [symbol.upper() for symbol in symbols]
        if not all(normalized):
            raise ValueError("Backtest symbols cannot be blank.")
        if len({detect_market(symbol) for symbol in normalized}) > 1:
            raise ValueError("A backtest must use one currency. Run US and Indian symbols separately.")
        return normalized


class BacktestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    strategy_type: str
    symbols: list[str]
    params: dict[str, Any]
    start_date: datetime
    end_date: datetime
    initial_capital: Decimal
    status: BacktestStatus
    final_equity: Optional[Decimal]
    total_return_pct: Optional[Decimal]
    sharpe_ratio: Optional[Decimal]
    max_drawdown_pct: Optional[Decimal]
    win_rate_pct: Optional[Decimal]
    total_trades: int
    total_costs: Optional[Decimal] = None
    equity_curve: list[dict[str, Any]]
    error: Optional[str]
    created_at: datetime
    completed_at: Optional[datetime]


class BacktestTradeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    side: OrderSide
    entry_time: datetime
    exit_time: Optional[datetime]
    entry_price: Decimal
    exit_price: Optional[Decimal]
    qty: Decimal
    pnl: Optional[Decimal]
    pnl_pct: Optional[Decimal]
    reason: Optional[str]


# ── Control ─────────────────────────────────────────────────────────────────
class MonitorCoverage(BaseModel):
    checked: int
    positions: int
    last_run_at: datetime


class ControlState(BaseModel):
    trading_enabled: bool
    strategies_enabled: bool
    mode: TradingMode
    is_live: bool
    monitor_coverage: MonitorCoverage | None = None


class KillSwitchRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)


class LiquidationRequest(KillSwitchRequest):
    expected_mode: TradingMode = TradingMode.PAPER


# ── Health ──────────────────────────────────────────────────────────────────
class HealthCheck(BaseModel):
    status: str
    service: str
    latency_ms: Optional[float] = None
    last_run_at: Optional[datetime] = None


class HealthOverview(BaseModel):
    status: str
    timestamp: datetime
    checks: dict[str, HealthCheck]


# ── Watchlists ───────────────────────────────────────────────────────────────
class WatchlistItem(BaseModel):
    """Per-symbol extras kept alongside a watchlist's ordered symbol list."""
    note: Optional[str] = Field(default=None, max_length=500)
    target: Optional[float] = Field(default=None, gt=0)
    tag: Optional[str] = Field(default=None, max_length=30)


class WatchlistCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    symbols: list[str] = Field(default_factory=list)
    items: dict[str, WatchlistItem] = Field(default_factory=dict)


class WatchlistUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    symbols: Optional[list[str]] = None
    items: Optional[dict[str, WatchlistItem]] = None


class WatchlistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    owner: str
    symbols: list[str]
    items: dict[str, WatchlistItem] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime

    @field_validator("items", mode="before")
    @classmethod
    def _items_none_to_empty(cls, v):  # rows created before migration 0009 have NULL
        return v or {}


# ── Price Alerts ─────────────────────────────────────────────────────────────
class PriceAlertCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=20, pattern=r'^\S+$')
    alert_type: str = Field(default="price", pattern="^(price|volume|pct_change)$")
    condition: str = Field(..., pattern="^(above|below)$")
    threshold: Decimal = Field(..., max_digits=20, decimal_places=8)
    message: Optional[str] = None

    @model_validator(mode='after')
    def check_threshold(self):
        if self.alert_type == 'pct_change':
            if self.threshold <= -100:
                raise ValueError('Change from open must exceed -100%.')
        elif self.threshold <= 0:
            raise ValueError('Price and volume thresholds must be positive.')
        return self


class PriceAlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    owner: str
    symbol: str
    alert_type: str
    condition: str
    threshold: Decimal
    message: Optional[str]
    triggered: bool
    triggered_at: Optional[datetime]
    last_evaluated_at: Optional[datetime] = None
    created_at: datetime


# ── Users ────────────────────────────────────────────────────────────────────
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=6)
    role: str = Field(default="viewer", pattern="^(admin|viewer)$")


class PasswordReset(BaseModel):
    password: str = Field(..., min_length=6)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    role: str
    is_active: bool
    created_at: datetime
