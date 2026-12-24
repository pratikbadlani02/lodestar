"""Seed default strategies — creates 3 paused strategies on first run."""
import sys
from pathlib import Path

# Allow `python scripts/<name>.py` from the repo root (puts the repo on sys.path).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import asyncio
from decimal import Decimal

from sqlalchemy import select

from app.core.db import AsyncSessionLocal
from app.core.models import Strategy, StrategyStatus


DEFAULTS = [
    {
        "name": "SMA 20/50 — Large Cap Tech",
        "strategy_type": "sma_crossover",
        "symbols": ["AAPL", "MSFT", "GOOGL", "NVDA"],
        "params": {"short_window": 20, "long_window": 50, "min_volume": 100000},
        "position_size_pct": Decimal("5.00"),
    },
    {
        "name": "RSI Mean Reversion — ETFs",
        "strategy_type": "rsi_mean_reversion",
        "symbols": ["SPY", "QQQ", "IWM"],
        "params": {"rsi_period": 14, "oversold": 30, "overbought": 70, "min_volume": 1000000},
        "position_size_pct": Decimal("3.00"),
    },
    {
        # Validated on stocks it was never fitted to — see research/README.md.
        "name": "Dip Buy — Volatile Stocks",
        "strategy_type": "dip_buy",
        "symbols": ["AMD", "TSLA", "PLTR", "SHOP", "COIN"],
        "params": {},   # defaults: 7-day window, buy < -1.2σ, sell on recovery
        "position_size_pct": Decimal("3.00"),
        # Exit rules the live position monitor enforces (same as the backtest).
        "max_hold_days": 7,
        "stop_loss_pct": Decimal("25"),
    },
]


async def main() -> None:
    async with AsyncSessionLocal() as db:
        for cfg in DEFAULTS:
            existing = await db.execute(select(Strategy).where(Strategy.name == cfg["name"]))
            if existing.scalar_one_or_none():
                print(f"  skip (exists): {cfg['name']}")
                continue
            s = Strategy(**cfg, status="paused")
            db.add(s)
            print(f"  created (paused): {cfg['name']}")
        await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
