"""
Checks for the xs_trend_momentum strategy (no database or network; synthetic prices).

    python scripts/check_xs_trend_momentum.py

Covers: the risk-off switch (both modes), sleeve staggering being stateless and consistent
with ranking at an earlier bar, weights (never the benchmark, never negative-momentum names,
never more than 100%), and a full run through PortfolioBacktestEngine with costs.
"""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.services.portfolio_backtester import PortfolioBacktestEngine  # noqa: E402
from app.strategies.cross_sectional import get_xs_strategy  # noqa: E402

failures = 0


def check(name: str, ok: bool, info: str = "") -> None:
    global failures
    failures += 0 if ok else 1
    print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info else ""))


def frame(close: np.ndarray) -> pd.DataFrame:
    n = len(close)
    t = pd.date_range("2022-01-03", periods=n, freq="B", tz="UTC")
    return pd.DataFrame({"time": t, "open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1e6})


def basket(n=500, spy_path="up", seed=0):
    """12 stocks (4 clear winners, 3 clear losers) that share the market's moves (beta 1.3), plus SPY."""
    r = np.random.default_rng(seed)
    t = np.arange(n)
    if spy_path == "up":
        spy_ret = r.normal(0.0006, 0.007, n)
    elif spy_path == "bear":                    # long rise, then a sustained decline: below a falling 200d average
        spy_ret = np.r_[r.normal(0.001, 0.006, 300), r.normal(-0.003, 0.006, n - 300)]
    else:                                       # "dip in an uptrend": 10 sharp down days under a still-RISING average
        spy_ret = np.r_[np.full(n - 10, 0.0015), np.full(10, -0.025)]
    data = {}
    for i in range(12):
        drift = 0.003 if i < 4 else (-0.002 if i > 8 else 0.0)
        ret = drift + 1.3 * spy_ret + r.normal(0, 0.012, n)
        data[f"S{i}"] = frame(50 * np.exp(np.cumsum(ret)))
    data["SPY"] = frame(100 * np.exp(np.cumsum(spy_ret)))
    return data


# 1) risk-off switch --------------------------------------------------------------------
s_slope = get_xs_strategy("xs_trend_momentum", {})
s_ma = get_xs_strategy("xs_trend_momentum", {"regime_mode": "ma"})
s_off = get_xs_strategy("xs_trend_momentum", {"benchmark": ""})
up, bear, dip = basket(spy_path="up"), basket(spy_path="bear"), basket(spy_path="dip")
check("bull market: invested", len(s_slope.target_weights(up)) > 0)
check("sustained bear (below a falling average): cash", s_slope.target_weights(bear) == {})
b, ma = dip["SPY"]["close"], 200
below = float(b.iloc[-1]) <= float(b.iloc[-ma:].mean()); rising = float(b.iloc[-ma:].mean()) >= float(b.iloc[-ma - 21:-21].mean())
check("(setup) dip scenario is below a rising average", below and rising, f"below={below} rising={rising}")
check("dip in an uptrend: slope mode stays invested", len(s_slope.target_weights(dip)) > 0)
check("dip in an uptrend: plain 'ma' mode goes to cash", s_ma.target_weights(dip) == {})
check("benchmark='' disables the switch", len(s_off.target_weights(bear)) > 0)

# 2) weights ----------------------------------------------------------------------------
w = s_slope.target_weights(up)
check("weights sum to <= 100%", sum(w.values()) <= 1.0 + 1e-9, f"{sum(w.values()):.3f}")
check("benchmark is never held", "SPY" not in w)
check("only names with positive momentum", all(up[s]["close"].iloc[-6] / up[s]["close"].iloc[-127] - 1 > 0 for s in w))
check("held names are the winners (S0-S3 dominate)", sum(v for k, v in w.items() if int(k[1:]) < 4) > 0.5, str({k: round(v, 2) for k, v in w.items()}))

# 3) staggering: stateless and equal to ranking at earlier bars ---------------------------
p = s_slope.params
step, sleeves, topn = p["rebalance_days"], p["sleeves"], p["top_n"]
n = len(up["S0"])
expected: dict[str, float] = {}
closes = {k: v["close"] for k, v in up.items() if k != "SPY"}
for j in range(sleeves):
    for sym in s_slope._picks(closes, step * j):          # sleeve j was last ranked j*step bars ago
        expected[sym] = expected.get(sym, 0.0) + 1.0 / (topn * sleeves)
check("book == average of the sleeves' picks", expected == w)
w2 = s_slope.target_weights({k: v.copy() for k, v in up.items()})
check("deterministic (no hidden state)", w2 == w)
# the book must not depend on how many bars of history the caller passes (it used to, via len % cycle)
for trim in (0, 1, 2, 3, 4):
    wt = s_slope.target_weights({k: v.iloc[trim:].reset_index(drop=True) for k, v in up.items()})
    check(f"same book with {trim} fewer old bars of history", wt == w)
# advancing 5 bars brings the next sleeve's rebalance: weights may only change by whole sleeve steps
w_next = s_slope.target_weights({k: v.iloc[: n - 5].reset_index(drop=True) for k, v in up.items()})
changed = {k for k in set(w) | set(w_next) if abs(w.get(k, 0) - w_next.get(k, 0)) > 1e-12}
check("one weekly step changes at most one sleeve's picks", sum(abs(w.get(k, 0) - w_next.get(k, 0)) for k in changed) <= 2.0 / sleeves + 1e-9)

# 4) engine ------------------------------------------------------------------------------
res = PortfolioBacktestEngine("xs_trend_momentum", {}, Decimal(100000), slippage_bps=10, commission_pct=0.02).run(up, eval_start=up["S0"]["time"].iloc[260])
check("engine run completes with positive equity", float(res["final_equity"]) > 0 and res["total_trades"] > 0, f"final {res['final_equity']} trades {res['total_trades']}")
check("engine charged costs", float(res["total_costs"]) > 0, str(res["total_costs"]))
check("equity curve starts at eval_start", len(res["equity_curve"]) == len(up["S0"]) - 260, f"{len(res['equity_curve'])} bars")
res_bear = PortfolioBacktestEngine("xs_trend_momentum", {}, Decimal(100000), slippage_bps=10).run(bear, eval_start=bear["S0"]["time"].iloc[260])
res_off = PortfolioBacktestEngine("xs_trend_momentum", {"benchmark": ""}, Decimal(100000), slippage_bps=10).run(bear, eval_start=bear["S0"]["time"].iloc[260])
check("switch reduces the loss in a bear market", float(res_bear["total_return_pct"]) > float(res_off["total_return_pct"]),
      f"with switch {res_bear['total_return_pct']}% vs without {res_off['total_return_pct']}%")

print(f"\n{'all checks passed' if not failures else str(failures) + ' check(s) FAILED'}")
raise SystemExit(1 if failures else 0)
