"""
Cross-sectional (portfolio-level) strategies.

These overcome the core limitation of the per-symbol BacktestEngine: a normal
strategy only ever sees ONE symbol's bars via generate_signal(), so it cannot
*rank* names against each other. Sector rotation, cross-sectional momentum, and
factor long-only books all require seeing the whole basket at once.

A CrossSectionalStrategy instead implements `target_weights(data)`, where
`data` is {symbol: DataFrame-up-to-now}, and returns target portfolio weights
{symbol: weight} (summing to ≤ 1; the remainder is cash). It is driven by the
PortfolioBacktestEngine, not the per-symbol engine.
"""
from abc import ABC, abstractmethod
from statistics import mean, pstdev
from typing import Any

import pandas as pd


class CrossSectionalStrategy(ABC):
    name: str = "base_xs"
    description: str = ""
    required_bars: int = 70
    default_params: dict[str, Any] = {}
    is_portfolio: bool = True
    long_short: bool = False   # may return negative (short) weights

    def __init__(self, params: dict[str, Any] | None = None):
        self.params = {**self.default_params, **(params or {})}

    @abstractmethod
    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        """Return {symbol: weight} (sum ≤ 1). Empty dict = go fully to cash."""
        ...


class XSMomentumStrategy(CrossSectionalStrategy):
    """Cross-sectional momentum / rotation — the *real* sector rotation.

    Ranks the basket by lookback return and holds the top-N (only those with
    momentum above a threshold), equal-weighted, rebalancing every
    `rebalance_days`. Use sector ETFs for sector rotation, or any basket for
    cross-sectional equity momentum.
    """
    name = "xs_momentum"
    description = "Cross-sectional momentum rotation — hold top-N names by lookback return"
    required_bars = 70
    default_params = {
        "lookback": 63,            # ~3 months
        "top_n": 3,
        "rebalance_days": 21,      # ~monthly
        "momentum_threshold": 0.0,  # only hold names with return above this
    }

    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        lb = int(self.params["lookback"])
        topn = int(self.params["top_n"])
        thr = float(self.params["momentum_threshold"])
        scores: dict[str, float] = {}
        for s, df in data.items():
            c = df["close"]
            if len(c) < lb + 1:
                continue
            base = float(c.iloc[-lb - 1])
            if base > 0:
                scores[s] = float(c.iloc[-1]) / base - 1.0
        elig = [s for s, v in scores.items() if v > thr]
        ranked = sorted(elig, key=lambda s: scores[s], reverse=True)[:topn]
        if not ranked:
            return {}
        w = 1.0 / len(ranked)
        return {s: w for s in ranked}


class XSMultiFactorStrategy(CrossSectionalStrategy):
    """Cross-sectional multi-factor book — rank by a momentum + low-volatility
    composite (z-scored across the basket), hold the top-N positive-momentum
    names equal-weighted. A price-based factor sleeve (no fundamentals)."""
    name = "xs_multifactor"
    description = "Cross-sectional factor rank (momentum + low-vol), hold top-N"
    required_bars = 80
    default_params = {
        "lookback": 63,
        "vol_window": 20,
        "top_n": 3,
        "rebalance_days": 21,
        "w_momentum": 0.6,
        "w_lowvol": 0.4,
    }

    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        lb = int(self.params["lookback"])
        vw = int(self.params["vol_window"])
        topn = int(self.params["top_n"])
        wm, wv = float(self.params["w_momentum"]), float(self.params["w_lowvol"])

        mom: dict[str, float] = {}
        vol: dict[str, float] = {}
        for s, df in data.items():
            c = df["close"]
            if len(c) < max(lb, vw) + 1:
                continue
            base = float(c.iloc[-lb - 1])
            if base <= 0:
                continue
            mom[s] = float(c.iloc[-1]) / base - 1.0
            vol[s] = float(c.pct_change().iloc[-vw:].std())

        common = [s for s in mom if s in vol]
        if len(common) < 2:
            return {}

        def zscore(d: dict[str, float]) -> dict[str, float]:
            vals = [d[s] for s in common]
            m = mean(vals)
            sd = pstdev(vals) or 1.0
            return {s: (d[s] - m) / sd for s in common}

        zm, zv = zscore(mom), zscore(vol)
        # Higher momentum good, lower vol good (so subtract the vol z-score).
        score = {s: wm * zm[s] - wv * zv[s] for s in common}
        ranked = sorted(common, key=lambda s: score[s], reverse=True)[:topn]
        ranked = [s for s in ranked if mom[s] > 0]  # absolute-momentum guard
        if not ranked:
            return {}
        w = 1.0 / len(ranked)
        return {s: w for s in ranked}


class RiskParityStrategy(CrossSectionalStrategy):
    """Inverse-volatility risk parity — weight each name by 1/volatility so every
    holding contributes roughly equal risk (the All-Weather sizing principle).
    Optional trend filter (skip downtrending names) and portfolio vol target
    (scale total exposure down, holding cash, when basket vol runs hot)."""
    name = "risk_parity"
    description = "Inverse-vol risk parity sizing across the basket (optional vol target)"
    required_bars = 110
    default_params = {
        "vol_window": 20,
        "rebalance_days": 21,
        "trend_filter": True,
        "trend_ma": 100,
        "vol_target": 0.0,   # annualized % portfolio target; 0 = no scaling
    }

    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        import math
        vw = int(self.params["vol_window"])
        use_trend = bool(self.params["trend_filter"])
        ma_n = int(self.params["trend_ma"])
        vt = float(self.params["vol_target"])

        inv, vol = {}, {}
        for s, df in data.items():
            c = df["close"]
            need = max(vw, ma_n if use_trend else 0) + 1
            if len(c) < need:
                continue
            v = float(c.pct_change().iloc[-vw:].std()) * math.sqrt(252)
            if v <= 0:
                continue
            if use_trend and float(c.iloc[-1]) < float(c.rolling(ma_n).mean().iloc[-1]):
                continue  # don't allocate to downtrending names
            vol[s] = v
            inv[s] = 1.0 / v
        if not inv:
            return {}
        tot = sum(inv.values())
        w = {s: inv[s] / tot for s in inv}
        if vt > 0:  # scale exposure to hit a portfolio vol target (lever down only)
            port_vol = sum(w[s] * vol[s] for s in w)  # ignores correlation (conservative)
            scale = min(1.0, (vt / 100.0) / port_vol) if port_vol > 0 else 1.0
            w = {s: wi * scale for s, wi in w.items()}
        return w


class XSSharpeMomentumStrategy(CrossSectionalStrategy):
    """Risk-adjusted (Sharpe) momentum — rank by lookback return divided by
    lookback volatility, holding the top-N. Favors names rising *smoothly*,
    which historically improves both return and stability vs raw momentum."""
    name = "xs_sharpe_momentum"
    description = "Cross-sectional risk-adjusted momentum (return/vol), hold top-N"
    required_bars = 80
    default_params = {"lookback": 63, "top_n": 3, "rebalance_days": 21}

    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        import math
        lb = int(self.params["lookback"]); topn = int(self.params["top_n"])
        score = {}
        for s, df in data.items():
            c = df["close"]
            if len(c) < lb + 1:
                continue
            base = float(c.iloc[-lb - 1])
            if base <= 0:
                continue
            mom = float(c.iloc[-1]) / base - 1.0
            vol = float(c.pct_change().iloc[-lb:].std()) * math.sqrt(252)
            if vol > 0 and mom > 0:           # only positive, risk-adjusted
                score[s] = mom / vol
        ranked = sorted(score, key=lambda s: score[s], reverse=True)[:topn]
        if not ranked:
            return {}
        w = 1.0 / len(ranked)
        return {s: w for s in ranked}


class XSAccelMomentumStrategy(CrossSectionalStrategy):
    """Acceleration momentum — rank by the *change* in momentum (recent window
    return minus the prior window return), holding names whose momentum is
    accelerating. Catches emerging leaders earlier than level momentum."""
    name = "xs_accel"
    description = "Cross-sectional acceleration (momentum-of-momentum), hold top-N"
    required_bars = 70
    default_params = {"window": 21, "top_n": 3, "rebalance_days": 21}

    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        w_ = int(self.params["window"]); topn = int(self.params["top_n"])
        score = {}
        for s, df in data.items():
            c = df["close"]
            if len(c) < 2 * w_ + 1:
                continue
            now = float(c.iloc[-1]); mid = float(c.iloc[-w_ - 1]); old = float(c.iloc[-2 * w_ - 1])
            if mid <= 0 or old <= 0:
                continue
            recent = now / mid - 1.0
            prior = mid / old - 1.0
            accel = recent - prior
            if recent > 0 and accel > 0:      # rising and accelerating
                score[s] = accel
        ranked = sorted(score, key=lambda s: score[s], reverse=True)[:topn]
        if not ranked:
            return {}
        w = 1.0 / len(ranked)
        return {s: w for s in ranked}


class XSAccelSharpeStrategy(CrossSectionalStrategy):
    """Blend of acceleration and risk-adjusted momentum — z-score each across the
    basket, sum, and hold the top-N positive-momentum names. Combines the two
    signals that each held up out-of-sample."""
    name = "xs_accel_sharpe"
    description = "Cross-sectional blend of acceleration + risk-adjusted momentum"
    required_bars = 90
    default_params = {"lookback": 63, "accel_window": 21, "top_n": 2, "rebalance_days": 21}

    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        import math
        from statistics import mean, pstdev
        lb = int(self.params["lookback"]); aw = int(self.params["accel_window"]); topn = int(self.params["top_n"])
        sharpe, accel, mom = {}, {}, {}
        for s, df in data.items():
            c = df["close"]
            if len(c) < max(lb, 2 * aw) + 1:
                continue
            base = float(c.iloc[-lb - 1])
            if base <= 0:
                continue
            m = float(c.iloc[-1]) / base - 1.0
            v = float(c.pct_change().iloc[-lb:].std()) * math.sqrt(252)
            now = float(c.iloc[-1]); mid = float(c.iloc[-aw - 1]); old = float(c.iloc[-2 * aw - 1])
            if v <= 0 or mid <= 0 or old <= 0:
                continue
            mom[s] = m
            sharpe[s] = m / v
            accel[s] = (now / mid - 1.0) - (mid / old - 1.0)
        common = [s for s in sharpe if s in accel and mom[s] > 0]
        if len(common) < 2:
            return {}
        def z(d):
            vals = [d[s] for s in common]; mu = mean(vals); sd = pstdev(vals) or 1.0
            return {s: (d[s] - mu) / sd for s in common}
        zs, za = z(sharpe), z(accel)
        score = {s: zs[s] + za[s] for s in common}
        ranked = sorted(common, key=lambda s: score[s], reverse=True)[:topn]
        w = 1.0 / len(ranked)
        return {s: w for s in ranked}


class XSVolManagedStrategy(CrossSectionalStrategy):
    """Volatility-managed momentum (Barroso & Santa-Clara). Rank by the chosen
    signal — acceleration or level momentum — hold top-N, then scale TOTAL
    exposure so the portfolio targets a constant volatility: full when calm,
    partly cash when volatile. Historically improves momentum's return and
    Sharpe by sidestepping high-vol 'momentum crashes'."""
    name = "xs_volmanaged"
    description = "Volatility-managed momentum/acceleration (target-vol exposure, top-N)"
    required_bars = 90
    default_params = {
        "lookback": 63, "accel_window": 21, "top_n": 3, "rebalance_days": 21,
        "target_vol": 20.0, "signal": "accel",  # "accel" | "momentum"
    }

    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        import math
        lb = int(self.params["lookback"]); aw = int(self.params["accel_window"])
        topn = int(self.params["top_n"]); tv = float(self.params["target_vol"])
        sig = str(self.params["signal"])
        score, vol = {}, {}
        for s, df in data.items():
            c = df["close"]
            need = max(lb, 2 * aw) + 1
            if len(c) < need:
                continue
            base = float(c.iloc[-lb - 1])
            if base <= 0:
                continue
            v = float(c.pct_change().iloc[-lb:].std()) * math.sqrt(252)
            if v <= 0:
                continue
            vol[s] = v
            if sig == "momentum":
                m = float(c.iloc[-1]) / base - 1.0
                if m > 0:
                    score[s] = m
            else:  # acceleration
                now = float(c.iloc[-1]); mid = float(c.iloc[-aw - 1]); old = float(c.iloc[-2 * aw - 1])
                if mid > 0 and old > 0:
                    recent = now / mid - 1.0; prior = mid / old - 1.0
                    if recent > 0 and (recent - prior) > 0:
                        score[s] = recent - prior
        ranked = sorted(score, key=lambda s: score[s], reverse=True)[:topn]
        if not ranked:
            return {}
        base_w = 1.0 / len(ranked)
        # Conservative portfolio vol estimate (weighted avg ≈ high correlation).
        port_vol = sum(base_w * vol[s] for s in ranked)
        scale = min(1.0, (tv / 100.0) / port_vol) if port_vol > 0 else 1.0
        return {s: base_w * scale for s in ranked}


class XSTrendMomentumStrategy(CrossSectionalStrategy):
    """Concentrated momentum with staggered sleeves and a market risk-off switch.

    Found by the competition study in `research/competition/` (read its README for the
    evidence and its limits). Each sleeve holds the top `top_n` names by `lookback`-day
    return (skipping the most recent `skip` days, positive returns only), equally weighted;
    the book is `sleeves` such sleeves, each re-ranked every `sleeves * rebalance_days` bars
    but offset from one another by `rebalance_days` (the book = the average of the top-N lists as
    of now, `rebalance_days`, 2x... bars ago), so no single entry date decides the result (a one-sleeve version swung 1.6x-3.4x over four years on start date alone).
    Risk-off switch: when `benchmark` closes below its `regime_ma`-day average AND that average
    is falling (lower than `regime_slope_days` bars ago) the whole book goes to cash. The slope
    condition matters: with price-below-average alone (`regime_mode="ma"`) the switch whipsawed in
    bull markets and gave up about half the 2019-26 return; with the slope it cut the 2008 loss
    from -36% to -12% while keeping most of the upside.

    Basket: put the stocks to rank PLUS the benchmark (default "SPY") in the symbol list;
    the benchmark is read for the regime switch and never held. Run the engine with
    `rebalance_days` equal to this strategy's `rebalance_days` (default 5 = weekly), since
    each call re-derives every sleeve's holdings from history (it keeps no state).
    """
    name = "xs_trend_momentum"
    description = ("Concentrated momentum: top-N by lookback return in staggered weekly sleeves, "
                   "cash when the benchmark is below a falling 200-day average")
    required_bars = 200
    default_params = {
        "lookback": 126,        # ~6 months
        "skip": 5,              # ignore the latest week (short-term reversal)
        "top_n": 3,             # names per sleeve; each held at 1/top_n of its sleeve
        "rebalance_days": 5,    # one sleeve re-ranks every call (weekly)
        "sleeves": 4,           # staggered sleeves -> each name re-ranked every ~month
        "benchmark": "SPY",     # market gauge for the regime switch; never held ("" = no switch)
        "regime_ma": 200,
        "regime_mode": "ma_slope",   # "ma_slope": below a FALLING average; "ma": below the average
        "regime_slope_days": 21,
    }

    def __init__(self, params: dict[str, Any] | None = None):
        super().__init__(params)
        p = self.params
        step, sleeves = max(1, int(p["rebalance_days"])), max(1, int(p["sleeves"]))
        self.required_bars = max(int(p["regime_ma"]) + int(p["regime_slope_days"]) if p["benchmark"] else 0,
                                 int(p["lookback"]) + int(p["skip"]) + step * (sleeves - 1) + 1)

    def _picks(self, closes: dict[str, pd.Series], drop: int) -> list[str]:
        """Top-N names as they would have been ranked `drop` bars ago."""
        lb, skip, topn = int(self.params["lookback"]), int(self.params["skip"]), int(self.params["top_n"])
        scored: dict[str, float] = {}
        for s, c in closes.items():
            c = c.iloc[: len(c) - drop] if drop else c
            if len(c) < lb + skip + 1:
                continue
            base = float(c.iloc[-1 - lb])
            if base > 0:
                scored[s] = float(c.iloc[-1 - skip]) / base - 1.0
        elig = [s for s, v in scored.items() if v > 0]
        return sorted(elig, key=lambda s: scored[s], reverse=True)[:topn]

    def target_weights(self, data: dict[str, pd.DataFrame]) -> dict[str, float]:
        p = self.params
        bench, ma = p["benchmark"], int(p["regime_ma"])
        if bench and bench in data:
            b = data[bench]["close"]
            if len(b) >= ma and float(b.iloc[-1]) <= float(b.iloc[-ma:].mean()):
                if p["regime_mode"] != "ma_slope":
                    return {}                               # risk-off: cash
                k = int(p["regime_slope_days"])
                if len(b) >= ma + k and float(b.iloc[-ma:].mean()) < float(b.iloc[-ma - k: -k].mean()):
                    return {}                               # below a falling average: cash
        closes = {s: df["close"] for s, df in data.items() if s != bench}
        step, sleeves, topn = max(1, int(p["rebalance_days"])), max(1, int(p["sleeves"])), int(p["top_n"])
        weights: dict[str, float] = {}
        # Sleeve j was last re-ranked `j * step` bars ago (sleeve 0 = today), so the book is the
        # average of the top-N rankings as of now, step, 2*step, ... bars ago. Stateless, and it does
        # not depend on how much history the caller happens to pass.
        for j in range(sleeves):
            for s in self._picks(closes, step * j):
                weights[s] = weights.get(s, 0.0) + 1.0 / (topn * sleeves)
        return weights


CROSS_SECTIONAL_REGISTRY: dict[str, type[CrossSectionalStrategy]] = {
    XSMomentumStrategy.name:        XSMomentumStrategy,
    XSMultiFactorStrategy.name:     XSMultiFactorStrategy,
    RiskParityStrategy.name:        RiskParityStrategy,
    XSSharpeMomentumStrategy.name:  XSSharpeMomentumStrategy,
    XSAccelMomentumStrategy.name:   XSAccelMomentumStrategy,
    XSAccelSharpeStrategy.name:     XSAccelSharpeStrategy,
    XSVolManagedStrategy.name:      XSVolManagedStrategy,
    XSTrendMomentumStrategy.name:   XSTrendMomentumStrategy,
}


def get_xs_strategy(strategy_type: str, params: dict | None = None) -> CrossSectionalStrategy:
    return CROSS_SECTIONAL_REGISTRY[strategy_type](params=params)


def list_xs_strategies() -> list[dict]:
    return [
        {
            "name": c.name,
            "description": c.description,
            "required_bars": c.required_bars,
            "default_params": c.default_params,
            "portfolio": True,
            "long_short": c.long_short,
        }
        for c in CROSS_SECTIONAL_REGISTRY.values()
    ]
