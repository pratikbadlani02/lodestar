"""
Risk analytics service.

Computes:
  - Portfolio correlation matrix
  - Value at Risk (VaR) at 95% confidence
  - Beta vs SPY
  - Concentration risk (largest position % of portfolio)
"""
from datetime import datetime, timedelta, timezone
from math import isfinite
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.services.broker import AlpacaError, get_broker
from app.services.market_data import get_bars_df

logger = get_logger(__name__)


async def compute_portfolio_risk(db: AsyncSession, lookback_days: int = 90) -> dict[str, Any]:
    """Compute risk metrics for current portfolio."""
    broker = get_broker()
    try:
        positions = await broker.get_positions()
        account = await broker.get_account()
    except AlpacaError:
        return {"error": "Account unavailable"}

    if not positions:
        return {
            "positions_count": 0,
            "concentration": {},
            "correlation": [],
            "var_95_dollars": 0.0,
            "var_95_pct": 0.0,
            "beta_vs_spy": None,
        }

    equity = float(account.get("equity") or 0)
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=lookback_days)

    weights = {}
    for position in positions:
        value = position.get('market_value')
        weight = float(value) / equity if value is not None and isfinite(equity) and equity > 0 else None
        weights[position['symbol']] = weight if weight is not None and isfinite(weight) else None
    concentration = {symbol: round(weight * 100, 2) if weight is not None else None
                     for symbol, weight in weights.items()}

    closes = {}
    for symbol in dict.fromkeys([*weights, 'SPY']):
        frame = await get_bars_df(db, symbol=symbol, timeframe='1d', start=start, end=end)
        if frame.empty:
            closes[symbol] = pd.Series(dtype=float)
            continue
        days = pd.to_datetime(frame['time'], utc=True).dt.tz_convert('America/New_York').dt.date
        prices = pd.to_numeric(frame['close'], errors='coerce').set_axis(days)
        closes[symbol] = prices.where(np.isfinite(prices) & (prices > 0)).groupby(level=0).last()

    returns = pd.DataFrame(closes).sort_index().pct_change(fill_method=None)
    shared = returns[list(weights)].dropna()
    minimum = 29
    correlation = []
    var_95_dollars = var_95_pct = beta = None
    matched = returns.loc[shared.index, 'SPY'].dropna()
    if len(shared) >= minimum:
        if len(weights) > 1:
            matrix = shared.corr()
            for first in weights:
                for second in weights:
                    value = matrix.loc[first, second]
                    correlation.append({'symbol_a': first, 'symbol_b': second,
                                        'correlation': round(float(value), 4) if isfinite(value) else None})
        if None not in weights.values():
            portfolio = shared.dot(pd.Series(weights))
            loss = max(0.0, float(1.645 * portfolio.std() - portfolio.mean()))
            var_95_pct = round(loss * 100, 4)
            var_95_dollars = round(loss * equity, 2)
            if len(matched) >= minimum and matched.var() > 0:
                beta = round(float(portfolio.loc[matched.index].cov(matched) / matched.var()), 4)

    return {
        "positions_count": len(positions),
        "concentration": concentration,
        "correlation": correlation,
        "var_95_dollars": var_95_dollars,
        "var_95_pct": var_95_pct,
        "beta_vs_spy": beta,
        "lookback_days": lookback_days,
        "shared_returns": len(shared),
        "benchmark_returns": len(matched),
        "minimum_returns": minimum,
        "missing_history": [symbol for symbol in weights if returns[symbol].count() < minimum],
        "last_session": shared.index[-1].isoformat() if len(shared) else None,
    }
