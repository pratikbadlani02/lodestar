"""Event-driven simulator for the `swing_leader` strategy (a discretionary-style swing trader).

Unlike sim.py (target weights), this tracks every position: ATR stops, a half-and-half exit at +2R,
a trailing stop on the rest, a time stop and risk-based sizing (a stop-out loses ~1% of equity).

Timing (same as the app engine): decisions use data through close t-1, orders fill on bar t.
A pullback setup is a buy-stop above the setup day's high (fills at the open if it gaps over, else at the
trigger if the day trades through it, else it lapses); a breakout setup buys the next open.
Stops: a gap through the stop fills at the open, otherwise at the stop; if a stop and a target could both
fire in one bar the stop wins. A stop hit on the entry bar counts (conservative).
Every fill pays `cost` (slippage + commission, per side) as a price penalty.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from sim import U, D, stats
import pickle


class SU(U):
    """U plus high/low (so ATR and intrabar stops work)."""
    def __init__(self, sp=True):
        super().__init__(sp)
        bars = pickle.load(open(D + ("bars_long.pkl" if sp == "long" else "bars_sp.pkl"), "rb"))
        cal = self.dates
        Hr = pd.DataFrame({s: bars[s]["high"].reindex(cal) for s in self.syms})
        Lr = pd.DataFrame({s: bars[s]["low"].reindex(cal) for s in self.syms})
        self.Hdf = Hr.where(Hr.notna(), self.Cdf).where(self.Cdf.notna())
        self.Ldf = Lr.where(Lr.notna(), self.Cdf).where(self.Cdf.notna())
        self.H, self.L = self.Hdf.values, self.Ldf.values
        self.Vdf = pd.DataFrame({s: bars[s]["volume"].reindex(cal) for s in self.syms}).fillna(0.0)
        self.f = {}

    def feat(self):
        """Indicator matrices used by the setups (cached)."""
        if self.f:
            return self.f
        C, H, L, V = self.Cdf, self.Hdf, self.Ldf, self.Vdf
        f = {}
        f["sma50"] = C.rolling(50).mean().values
        f["sma200"] = C.rolling(200).mean().values
        f["sma200_21"] = C.rolling(200).mean().shift(21).values
        f["ema20"] = C.ewm(span=20, adjust=False).mean().values
        pc = C.shift(1)
        tr = pd.DataFrame(np.maximum.reduce([(H - L).values, (H - pc).abs().values, (L - pc).abs().values]), index=C.index, columns=C.columns)
        f["atr"] = tr.rolling(14).mean().values
        f["hi252"] = C.rolling(252).max().values
        f["hi10"] = C.rolling(10).max().values
        f["hi20p"] = C.rolling(20).max().shift(1).values            # prior 20 closes (excludes today)
        f["lo20p"] = C.rolling(20).min().shift(1).values
        f["pc"] = pc.values
        f["volr"] = (V / V.rolling(50).mean().shift(1)).values
        f["ret252"] = (C / C.shift(252) - 1).values
        self.f = f
        return f


def regime_series(u, kind):
    spyc = u.C[:, u.spy]
    if kind == "none":
        return np.ones(u.T, bool)
    if kind == "ma50_200":
        return (spyc > u.sma(50)[:, u.spy]) & (spyc > u.sma(200)[:, u.spy])
    if kind == "spy200":
        return spyc > u.sma(200)[:, u.spy]
    if kind == "ma_slope":                                     # same filter as xs_trend_momentum
        sm = pd.Series(u.sma(200)[:, u.spy])
        return ~((spyc < sm.values) & (sm.values < sm.shift(21).values))
    raise ValueError(kind)


DEFAULTS = dict(
    rs_top=0.20,          # leaders: top fraction of the universe by 12-month return
    near_high=0.25,       # within this fraction of the 52-week high
    pb_depth=0.03,        # pullback: at least this far below the 10-day high...
    pb_ema=0.02,          # ...and no more than this far above the 20-day EMA (and still above the 50-day)
    brk_max_ext=0.08,     # breakout: don't chase a close more than this far above the 20-day high
    brk_tight=0.15,       # breakout: prior 20-day close range no wider than this
    brk_vol=1.5,          # breakout: volume at least this multiple of the 50-day average
    setups="AB",          # A = pullback, B = breakout
    regime="ma50_200", exit_on_regime_off=True,
    risk_pct=0.01, max_w=0.20, max_pos=8,
    stop_atr=2.0, target_r=2.0, partial=0.5, trail_atr=3.0, time_days=15, time_r=1.0,
)


def signals(u, mask, P):
    """Boolean setup matrices (T,N): decided at close t, acted on at t+1. Also the leader screen and RS score."""
    f = u.feat(); C = u.C
    with np.errstate(invalid="ignore"):
        elig = mask & u.valid & (u.age >= 300)
        ret = np.where(elig, f["ret252"], np.nan)
        rs_pct = pd.DataFrame(ret).rank(axis=1, pct=True).values
        leaders = elig & (C > f["sma50"]) & (f["sma50"] > f["sma200"]) & (f["sma200"] > f["sma200_21"]) \
            & (C >= (1 - P["near_high"]) * f["hi252"]) & (rs_pct >= 1 - P["rs_top"])
        A = leaders & (C <= f["ema20"] * (1 + P["pb_ema"])) & (C <= f["hi10"] * (1 - P["pb_depth"]))
        rng = (f["hi20p"] - f["lo20p"]) / f["pc"]
        B = leaders & (C > f["hi20p"]) & (C <= f["hi20p"] * (1 + P["brk_max_ext"])) & (rng <= P["brk_tight"]) & (f["volr"] >= P["brk_vol"])
    A = np.where(np.isnan(f["atr"]), False, A); B = np.where(np.isnan(f["atr"]), False, B)
    return dict(A=A, B=B, leaders=leaders, elig=elig, score=np.nan_to_num(ret, nan=-9.0))


def run_swing(u, mask, s, e, P=None, cost=0.0010, sig=None, score=None, kinds=None, trades_out=False):
    """Simulate bars s..e. Returns eq (len T, eq[s-1]=1), stats dict, trade list."""
    P = {**DEFAULTS, **(P or {})}
    f = u.feat(); O, H, L, C = u.O, u.H, u.L, u.C
    Cp = np.where(np.isfinite(C), C, 1.0)
    if sig is None:
        sig = signals(u, mask, P)
    score = sig["score"] if score is None else score
    kinds = kinds or P["setups"]
    reg = regime_series(u, P["regime"])
    N, T = u.N, u.T
    qty = np.zeros(N); stop = np.zeros(N); ent = np.zeros(N); rps = np.zeros(N); tgt = np.zeros(N)
    half = np.zeros(N, bool); hh = np.zeros(N); days = np.zeros(N, int); pend = np.zeros(N, bool); e_day = np.zeros(N, int)
    typ = np.empty(N, dtype="U1")
    cash = 1.0; eq = np.full(T, np.nan); eq[s - 1] = 1.0
    trades = []; invested = []; nfills = 0
    cand = []                                  # (k, kind) decided at close t-1
    sl = lambda px: px * (1 - cost); bu = lambda px: px * (1 + cost)

    def close_part(k, q, px, why, t):
        nonlocal cash
        cash += q * sl(px); qty[k] -= q
        if q <= 0:
            return
        trades.append((k, why, t, e_day[k], q, sl(px) / (ent[k]) - 1, (sl(px) - ent[k]) / rps[k] if rps[k] > 0 else 0.0, ent[k], sl(px), px))

    for t in range(s, e + 1):
        held = np.where(qty > 0)[0]
        # ---- 1) exits during bar t
        for k in held:
            o, h, l = O[t, k], H[t, k], L[t, k]
            if not (np.isfinite(o) and np.isfinite(h)):          # data ended: close at the last price
                close_part(k, qty[k], Cp[t - 1, k], "data_end", t); continue
            if pend[k]:
                close_part(k, qty[k], o, "signal_exit", t); continue
            if o <= stop[k]:
                close_part(k, qty[k], o, "gap_stop", t); continue
            if l <= stop[k]:
                close_part(k, qty[k], stop[k], "stop", t); continue
            if (not half[k]) and h >= tgt[k]:
                px = max(tgt[k], o)
                close_part(k, qty[k] * P["partial"], px, "target", t)
                half[k] = True; stop[k] = max(stop[k], ent[k])      # breakeven from the next bar on
            hh[k] = max(hh[k], h)
        # ---- 2) entries from setups flagged at close t-1
        if cand:
            held = np.where(qty > 0)[0]
            slots = P["max_pos"] - len(held)
            eqty = cash + float((qty * Cp[t - 1]).sum())
            for k, kind in cand:
                if slots <= 0 or cash <= 1e-6: break
                if qty[k] > 0 or not (np.isfinite(O[t, k]) and np.isfinite(H[t, k])): continue
                if kind == "A":
                    trig = H[t - 1, k]
                    if O[t, k] >= trig: fill = O[t, k]
                    elif H[t, k] >= trig: fill = trig
                    else: continue
                else:
                    fill = O[t, k]
                atr = f["atr"][t - 1, k]
                if not (np.isfinite(atr) and atr > 0): continue
                R = P["stop_atr"] * atr
                fp = bu(fill)
                sh = min(P["risk_pct"] * eqty / (R + fp - fill), P["max_w"] * eqty / fp, cash / fp)
                if sh * fp < 0.005 * eqty: continue
                cash -= sh * fp; qty[k] = sh; ent[k] = fp; rps[k] = R + (fp - fill); stop[k] = fill - R
                tgt[k] = fp + P["target_r"] * rps[k]; half[k] = False; hh[k] = H[t, k]; days[k] = 0; pend[k] = False
                e_day[k] = t; typ[k] = kind; slots -= 1; nfills += 1
                if L[t, k] <= stop[k]:                                  # stopped out on the entry bar
                    close_part(k, qty[k], stop[k], "stop", t)
        # ---- 3) mark to close; update trailing stops and exit flags
        eq[t] = cash + float((qty * Cp[t]).sum())
        invested.append(1 - cash / eq[t])
        for k in np.where(qty > 0)[0]:
            days[k] += 1
            if half[k]:
                stop[k] = max(stop[k], hh[k] - P["trail_atr"] * f["atr"][t, k])
            elif days[k] >= P["time_days"] and (Cp[t, k] - ent[k]) < P["time_r"] * rps[k]:
                pend[k] = True
            if P["exit_on_regime_off"] and not reg[t]:
                pend[k] = True
        # ---- 4) setups for tomorrow
        cand = []
        if t < T - 1 and reg[t]:
            heldm = qty > 0
            ks = []
            if "A" in kinds: ks += [(k, "A") for k in np.where(sig["A"][t] & ~heldm)[0]]
            if "B" in kinds: ks += [(k, "B") for k in np.where(sig["B"][t] & ~heldm)[0]]
            if "L" in kinds: ks += [(k, "B") for k in np.where(sig["L"][t] & ~heldm)[0]]   # random-timing nulls
            seen = set(); cand = []
            for k, kind in sorted(ks, key=lambda x: -score[t, x[0]]):
                if k not in seen: seen.add(k); cand.append((k, kind))
    # liquidate whatever is left at the final close
    for k in np.where(qty > 0)[0]:
        close_part(k, qty[k], Cp[e, k], "end", e)
    eq[e] = cash
    return eq, summarize(eq, s, e, trades, invested, nfills), trades


def summarize(eq, s, e, trades, invested, nfills):
    st = stats(eq, s, e)
    st["cagr"] = (eq[e] / eq[s - 1]) ** (252 / (e - s + 1)) - 1
    full = [x for x in trades if x[1] in ("stop", "gap_stop", "signal_exit", "end", "data_end")]   # trade-ending legs
    r = np.array([x[6] for x in trades]) if trades else np.array([0.0])
    st.update(n=nfills, exposure=float(np.mean(invested)) if invested else 0.0,
              win=float(np.mean([x[5] > 0 for x in trades])) if trades else 0.0,
              avgR=float(r.mean()), hold=float(np.mean([x[2] - x[3] for x in full])) if full else 0.0)
    return st
