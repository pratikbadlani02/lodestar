"""Shared risk metrics for completed simulations."""
import math
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import numpy as np


def trade_return_pct(net_pnl: float, basis: float) -> Decimal:
    """Net P/L relative to entry notional, or opening cycle equity for options."""
    if not math.isfinite(basis) or basis <= 0:
        raise ValueError('A positive trade return basis is required.')
    return Decimal(str(round(net_pnl * 100 / basis, 4)))


def session_equity(curve: list[dict], timezone: str) -> dict[str, float]:
    """Map stored daily observations to exchange dates, preserving date-only labels."""
    zone = ZoneInfo(timezone)
    balances = {}
    for point in curve:
        try:
            stamp = datetime.fromisoformat(point["t"])
            equity = float(point["equity"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(equity):
            continue
        if stamp.tzinfo is not None:
            stamp = stamp.astimezone(zone)
        balances[stamp.date().isoformat()] = equity
    return balances


def compare_benchmark(curve: list[dict], closes: dict[str, float], timezone: str) -> dict:
    """Rebase both series at the first shared close, not the requested start date."""
    balances = session_equity(curve, timezone)
    dates = sorted(day for day in balances.keys() & closes.keys()
                   if math.isfinite(closes[day]) and closes[day] > 0)
    result = {"observations": len(balances), "points": [], "excess_pp": None}
    if len(dates) < 2 or balances[dates[0]] <= 0:
        return result
    initial = balances[dates[0]]
    base = closes[dates[0]]
    for day in dates:
        strategy = (balances[day] - initial) * 100 / initial
        benchmark = (closes[day] - base) * 100 / base
        result["points"].append({
            "date": day, "strategy": round(strategy, 4), "benchmark": round(benchmark, 4),
        })
    result["excess_pp"] = round(strategy - benchmark, 4)
    return result


def simulate_portfolio(weights: dict[str, float], prices: dict[str, dict[str, float]],
                       benchmark: str, capital: float, cost_bps: float) -> dict:
    """Fractional buy-and-hold, uninvested cash, and a price-only benchmark."""
    valid = [{day for day, close in history.items() if math.isfinite(close) and close > 0}
             for history in prices.values()]
    dates = sorted(set.intersection(*valid))
    if len(dates) < 2:
        raise ValueError('At least two closing dates must match across every holding and the benchmark.')
    first, last = dates[0], dates[-1]
    rate = cost_bps / 10000
    cash = capital * (1 - sum(weights.values()) / 100)
    shares = {}
    holdings = []
    costs = 0.0
    for symbol, weight in weights.items():
        allocation = capital * weight / 100
        invested = allocation / (1 + rate)
        shares[symbol] = invested / prices[symbol][first]
        gross = shares[symbol] * prices[symbol][last]
        proceeds = gross * (1 - rate)
        costs += allocation - invested + gross * rate
        holdings.append({'symbol': symbol, 'weight': weight, 'proceeds': round(proceeds, 2),
                         'contribution_pp': round((proceeds - allocation) * 100 / capital, 4)})
    peak = capital
    peak_day = None
    drawdown_window = None
    drawdown = 0.0
    points = []
    for day in dates:
        mark = sum(quantity * prices[symbol][day] for symbol, quantity in shares.items())
        equity = cash + mark * (1 - rate if day == last else 1)
        if equity > peak:
            peak, peak_day = equity, day
        loss = (peak - equity) / peak * 100
        if loss > drawdown:
            drawdown = loss
            drawdown_window = {'peak': peak_day, 'trough': day}
        portfolio_return = (equity / capital - 1) * 100
        market_return = (prices[benchmark][day] / prices[benchmark][first] - 1) * 100
        points.append({'date': day, 'strategy': round(portfolio_return, 4), 'benchmark': round(market_return, 4)})
    return {'points': points, 'observations': len(set.union(*valid)), 'benchmark': benchmark,
            'drawdown_window': drawdown_window,
            'holdings': holdings, 'cash': round(cash, 2), 'total_costs': round(costs, 2),
            'final_equity': round(equity, 2), 'total_return_pct': round(portfolio_return, 4),
            'excess_pp': round(portfolio_return - market_return, 4), 'max_drawdown_pct': round(drawdown, 4)}


def stored_curve(curve: list[dict]) -> list[dict]:
    """Bound chart storage without truncating the end of a long simulation."""
    limit = 5000
    if len(curve) <= limit:
        return curve
    return [curve[index * (len(curve) - 1) // (limit - 1)] for index in range(limit)]


def settle_curve(curve: list[dict], initial: float, final: float) -> tuple[float, float]:
    """Replace the last mark with settled cash and return Sharpe and peak loss in percent."""
    if not curve:
        return 0.0, 0.0
    curve[-1]["equity"] = round(final, 2)
    curve[-1]['simulation_version'] = 2
    balances = np.array([initial, *(point["equity"] for point in curve)], dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        returns = np.diff(balances) / balances[:-1]
    returns = returns[np.isfinite(returns)]
    volatility = returns.std() if returns.size > 1 else 0.0
    sharpe = returns.mean() / volatility * math.sqrt(252) if volatility > 0 else 0.0
    peaks = np.maximum.accumulate(balances)
    losses = (peaks - balances) / peaks
    trough = int(np.argmax(losses))
    drawdown = losses[trough] * 100
    if drawdown > 0:
        peak = int(np.argmax(balances[:trough]))
        curve[-1]['drawdown_window'] = {'peak': curve[peak - 1]['t'] if peak else None,
                                        'trough': curve[trough - 1]['t']}
    return float(sharpe), float(drawdown)