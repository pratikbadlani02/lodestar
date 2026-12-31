"""
Check that the single-symbol and multi-symbol backtest engines agree.

A one-symbol run through BacktestEngine and through SignalPortfolioEngine must give the
same trades, equity curve, final equity and costs — with exit rules, costs and indicator
warm-up all switched on. If someone changes one engine and not the other, this fails.

Needs no database or network (synthetic prices). Run from the repo root:

    python scripts/check_engine_parity.py
"""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.services.backtester import BacktestEngine  # noqa: E402
from app.services.backtest_metrics import stored_curve  # noqa: E402
from app.services.event_backtester import EventBacktestEngine  # noqa: E402
from app.services.options_backtester import OptionsBacktestEngine  # noqa: E402
from app.services.portfolio_backtester import PortfolioBacktestEngine  # noqa: E402
from app.services.signal_portfolio_backtester import SignalPortfolioEngine  # noqa: E402


def synthetic_bars(seed: int, n: int = 500) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(r.normal(0.0004, 0.022, n)))
    open_ = np.r_[100.0, close[:-1]] * (1 + r.normal(0, 0.004, n))
    high = np.maximum(open_, close) * (1 + np.abs(r.normal(0, 0.006, n)))
    low = np.minimum(open_, close) * (1 - np.abs(r.normal(0, 0.006, n)))
    t = pd.date_range("2024-01-02", periods=n, freq="B", tz="UTC")
    return pd.DataFrame({"time": t, "open": open_, "high": high, "low": low, "close": close, "volume": 1e6})


STRATEGIES = [
    ("dip_buy", {}),
    ("dip_buy", {"stop_loss_pct": 3, "take_profit_pct": 4}),
    ("dip_buy", {"trailing_stop_pct": 4, "max_hold_days": 5}),
    ("rsi_mean_reversion", {}),
    ("sma_crossover", {"stop_loss_pct": 5}),
    ("macd_crossover", {"trailing_stop_pct": 6}),
]
COSTS = [
    dict(slippage_bps=2.0, commission_per_trade=0.0, commission_pct=0.0),
    dict(slippage_bps=15.0, commission_per_trade=1.0, commission_pct=0.05),
]


def fingerprint(res: dict) -> tuple:
    return (
        str(res["final_equity"]),
        str(res["total_costs"]),
        [(trade['pnl'], trade['pnl_pct']) for trade in res['trades']],
        [(str(t["entry_time"]), str(t["entry_price"]), str(t["exit_price"]), str(t["qty"]), t["reason"]) for t in res["trades"]],
        [e["equity"] for e in res["equity_curve"]],
    )


def main() -> int:
    capital, failures, total = Decimal(100000), 0, 0
    long_curve = [{"t": index, "equity": 100} for index in range(10001)]
    sampled = stored_curve(long_curve)
    assert len(sampled) == 5000 and sampled[0] == long_curve[0] and sampled[-1] == long_curve[-1]
    assert all(left["t"] < right["t"] for left, right in zip(sampled, sampled[1:]))
    basket = {symbol: synthetic_bars(seed) for seed, symbol in enumerate("ABCDE")}
    bars = basket["A"]
    rebalanced = PortfolioBacktestEngine('risk_parity', {'rebalance_days': 5}, capital, **COSTS[1]).run(basket)
    realized = sum(trade['pnl'] for trade in rebalanced['trades'])
    discrepancy = abs(rebalanced['final_equity'] - capital - realized)
    assert discrepancy <= Decimal('0.005') * (len(rebalanced['trades']) + 1), (discrepancy, realized)
    assert any(trade['reason'] == 'rebalance_trim' for trade in rebalanced['trades'])
    events = [{"quarter": bars.time.iloc[-5].isoformat(), "surprise_pct": 50}]
    for result in (
        PortfolioBacktestEngine("xs_momentum", {}, capital, **COSTS[1]).run(basket),
        EventBacktestEngine("pead", {"report_lag_days": 0}, capital, **COSTS[1]).run("A", bars, events),
        OptionsBacktestEngine("covered_call", {}, capital).run("A", bars),
    ):
        assert result["trades"], "settlement fixture must trade"
        assert Decimal(str(result["equity_curve"][-1]["equity"])) == result["final_equity"]
        for trade in result['trades']:
            if abs(trade['pnl']) >= 1:
                assert trade['pnl'] * trade['pnl_pct'] > 0, trade
    for seed in range(1, 7):
        df = synthetic_bars(seed)
        eval_start = df["time"].iloc[120]          # leaves 120 warm-up bars
        for strategy, params in STRATEGIES:
            for costs in COSTS:
                total += 1
                single = BacktestEngine(strategy, dict(params), capital, **costs).run("X", df, eval_start=eval_start)
                multi = SignalPortfolioEngine(strategy, dict(params), capital, **costs).run({"X": df}, eval_start=eval_start)
                for result in (single, multi):
                    for trade in result['trades']:
                        notional = trade['entry_price'] * trade['qty']
                        implied = notional * trade['pnl_pct'] / 100
                        assert abs(implied - trade['pnl']) < Decimal('0.15'), trade
                    closing = Decimal(str(result["equity_curve"][-1]["equity"]))
                    assert closing == result["final_equity"], (strategy, closing, result["final_equity"])
                    peak = capital
                    worst_loss = Decimal(0)
                    for point in result["equity_curve"]:
                        balance = Decimal(str(point["equity"]))
                        peak = max(peak, balance)
                        worst_loss = max(worst_loss, (peak - balance) * 100 / peak)
                    assert round(worst_loss, 4) == result["max_drawdown_pct"], (strategy, worst_loss, result["max_drawdown_pct"])
                if fingerprint(single) != fingerprint(multi):
                    failures += 1
                    print(f"MISMATCH seed={seed} {strategy} {params} {costs}: "
                          f"{single['final_equity']} vs {multi['final_equity']}")
    print(f"{total - failures}/{total} one-symbol runs identical across both engines")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
