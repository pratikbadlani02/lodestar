"""Strategy registry — maps strategy_type string to class."""
from app.strategies.base import BaseStrategy
from app.strategies.dip_buy import DipBuyStrategy
from app.strategies.donchian_breakout import DonchianBreakoutStrategy
from app.strategies.keltner_breakout import KeltnerBreakoutStrategy
from app.strategies.macd_crossover import MACDStrategy
from app.strategies.rsi_mean_reversion import RSIMeanReversionStrategy
from app.strategies.sma_crossover import SMACrossoverStrategy
from app.strategies.supertrend import SupertrendStrategy

STRATEGY_REGISTRY: dict[str, type[BaseStrategy]] = {
    SMACrossoverStrategy.name:       SMACrossoverStrategy,
    RSIMeanReversionStrategy.name:   RSIMeanReversionStrategy,
    MACDStrategy.name:               MACDStrategy,
    # ── Validated additions ──────────────────────────────────────
    DipBuyStrategy.name:             DipBuyStrategy,
    SupertrendStrategy.name:         SupertrendStrategy,
    DonchianBreakoutStrategy.name:   DonchianBreakoutStrategy,
    KeltnerBreakoutStrategy.name:    KeltnerBreakoutStrategy,
}


def get_strategy(strategy_type: str, params: dict | None = None) -> BaseStrategy:
    if strategy_type not in STRATEGY_REGISTRY:
        raise ValueError(
            f"Unknown strategy: {strategy_type}. "
            f"Available: {list(STRATEGY_REGISTRY.keys())}"
        )
    return STRATEGY_REGISTRY[strategy_type](params=params)


def list_strategies() -> list[dict]:
    return [
        {
            "name": cls.name,
            "description": cls.description,
            "required_bars": cls.required_bars,
            "default_params": cls.default_params,
        }
        for cls in STRATEGY_REGISTRY.values()
    ]
