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
        [(str(t["entry_time"]), str(t["entry_price"]), str(t["exit_price"]), str(t["qty"]), t["reason"]) for t in res["trades"]],
        [e["equity"] for e in res["equity_curve"]],
    )


def main() -> int:
    capital, failures, total = Decimal(100000), 0, 0
    for seed in range(1, 7):
        df = synthetic_bars(seed)
        eval_start = df["time"].iloc[120]          # leaves 120 warm-up bars
        for strategy, params in STRATEGIES:
            for costs in COSTS:
                total += 1
                single = BacktestEngine(strategy, dict(params), capital, **costs).run("X", df, eval_start=eval_start)
                multi = SignalPortfolioEngine(strategy, dict(params), capital, **costs).run({"X": df}, eval_start=eval_start)
                if fingerprint(single) != fingerprint(multi):
                    failures += 1
                    print(f"MISMATCH seed={seed} {strategy} {params} {costs}: "
                          f"{single['final_equity']} vs {multi['final_equity']}")
    print(f"{total - failures}/{total} one-symbol runs identical across both engines")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
