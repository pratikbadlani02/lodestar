"""
Parameter Optimizer.

Chronological holdout evaluation for strategies. Generates a grid
of parameter combinations from a param_grid spec, runs each as a backtest,
and ranks by Sharpe ratio.

param_grid format:
  {"short_window": [10, 20, 30], "long_window": [50, 100, 200]}
=> 9 combinations
"""
import asyncio
import itertools
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.markets import detect_market, meta
from app.core.models import OptimizerRun
from app.services.backtester import create_engine
from app.services.costs import CostModel
from app.services.market_data import research_history
from app.strategies.registry import get_strategy

logger = get_logger(__name__)


def expand_grid(param_grid: dict[str, list]) -> list[dict[str, Any]]:
    """Expand a parameter grid into all combinations."""
    if not param_grid:
        return [{}]
    keys = list(param_grid.keys())
    values = [param_grid[k] for k in keys]
    return [dict(zip(keys, combo)) for combo in itertools.product(*values)]


def evaluate_grid(strategy_type: str, grid: dict, frames: dict[str, pd.DataFrame], capital: Decimal) -> list[dict]:
    """Rank on the first 80% of sessions; replay only the winner from cash on the rest."""
    dates = None
    for symbol, frame in frames.items():
        zone = meta(detect_market(symbol))['timezone']
        sessions = pd.to_datetime(frame['time'], utc=True).dt.tz_convert(zone).dt.date.tolist()
        if len(sessions) < 100 or sessions != sorted(set(sessions)):
            raise ValueError(f'{symbol}: need at least 100 distinct daily sessions in order.')
        if dates is not None and sessions != dates:
            raise ValueError('Daily histories do not cover the same sessions. Change the symbols or dates.')
        dates = sessions
    if not dates:
        raise ValueError('No daily history available.')
    split = len(dates) * 4 // 5
    costs = CostModel.from_params({}).engine_kwargs()
    candidates = expand_grid(grid)
    warmup = 0
    for candidate in candidates:
        strategy = get_strategy(strategy_type, candidate)
        params = strategy.params
        lookback = max((int(value) for key, value in params.items()
                        if key.endswith(('_window', '_period')) or key == 'window'), default=0)
        if strategy_type == 'macd_crossover':
            lookback = params['slow_period'] + params['signal_period']
        elif strategy_type == 'rsi_mean_reversion':
            lookback += 1
        warmup = max(warmup, strategy.required_bars + 1, lookback + 1)
    if split - warmup < 20:
        raise ValueError('Not enough training history after indicator warm-up. Use a longer range.')

    def score(params, validation=False):
        results = []
        for symbol, frame in frames.items():
            engine = create_engine(strategy_type, {**params, **costs}, capital / len(frames))
            window = frame if validation else frame.iloc[:split]
            start = frame.iloc[split if validation else warmup]['time']
            results.append(engine.run(symbol, window, eval_start=start))
        final = sum(float(result['final_equity']) for result in results)
        return {
            'total_return_pct': round((final / float(capital) - 1) * 100, 4),
            'avg_sharpe': round(sum(float(result['sharpe_ratio']) for result in results) / len(results), 4),
            'total_trades': sum(result['total_trades'] for result in results),
            'total_costs': round(sum(float(result['total_costs']) for result in results), 2),
            'final_equity': round(final, 2),
        }

    rankings = [{'params': params, **score(params)} for params in candidates]
    rankings.sort(key=lambda row: (row['total_trades'] > 0, row['avg_sharpe'], row['total_return_pct']), reverse=True)
    if not rankings or not rankings[0]['total_trades']:
        raise ValueError('No training trades. Try a longer window or different parameters.')
    rankings[0]['validation'] = {
        'warmup_start': dates[0].isoformat(), 'warmup_sessions': warmup,
        'training_start': dates[warmup].isoformat(), 'training_end': dates[split - 1].isoformat(),
        'start': dates[split].isoformat(), 'end': dates[-1].isoformat(),
        'sessions': len(dates) - split, 'training_sessions': split - warmup, 'costs': costs,
        **score(rankings[0]['params'], validation=True),
    }
    return rankings


async def run_optimization(db: AsyncSession, run_id: UUID) -> dict:
    """Execute an OptimizerRun. Updates DB with results."""
    result = await db.execute(select(OptimizerRun).where(OptimizerRun.id == run_id))
    run = result.scalar_one_or_none()
    if not run:
        return {"error": "not_found"}

    run.status = "running"
    await db.commit()

    try:
        frames = {}
        for symbol in run.symbols:
            try:
                history = await asyncio.to_thread(
                    research_history, symbol, run.start_date.date().isoformat(), run.end_date.date().isoformat(),
                )
            except Exception as exc:
                raise ValueError(f'{symbol}: Yahoo Finance history unavailable. Try again later.') from exc
            if history.empty:
                raise ValueError(f'{symbol}: no daily history for the requested dates.')
            prices = history[['Open', 'High', 'Low', 'Close', 'Volume']].rename(columns=str.lower)
            if not np.isfinite(prices.values).all() or (prices.iloc[:, :4] <= 0).any().any():
                raise ValueError(f'{symbol}: missing or invalid prices. Choose a different window.')
            frames[symbol] = prices.rename_axis('time').reset_index()

        all_results = await asyncio.to_thread(evaluate_grid, run.strategy_type, run.param_grid, frames, run.initial_capital)
        run.best_params = all_results[0]['params']
        run.best_sharpe = Decimal(str(all_results[0]['avg_sharpe']))
        run.results = all_results
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        await db.commit()
        return {"status": "completed", "combos_tested": len(all_results)}

    except Exception as e:
        logger.error("optimizer_failed", run_id=str(run_id), error=str(e))
        run.status = "failed"
        run.error = str(e) if isinstance(e, ValueError) else 'Unable to complete the parameter search.'
        run.completed_at = datetime.now(timezone.utc)
        await db.commit()
        return {"status": "failed", "error": run.error}
