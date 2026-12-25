"""Validation of the human-style `swing_leader` idea (leader pullbacks / breakouts, ATR stops, 2R partial, trail).

Protocol: variants were explored on the DEVELOPMENT era (2019-2026, universe frozen at 2019-01-02) only; four
configs were then frozen and run once on the EXAM era (2005-2018, universe frozen at 2005-01-03).
Checks: benchmark comparison, stress years, random-timing / random-entry nulls with the same exits and sizing,
cost stress, start-date luck, rolling 12-month windows.

Run from the repo root:  PYTHONPATH=. python research/competition/8_swing_leader_validation.py [dev|exam|both]
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from swing_sim import *
from sim import run, w_hold, w_equal_universe, w_momentum, combine, rolling

CONFIGS = {   # frozen before the exam era was run
    "S1 spec (A+B, 50/200 regime, 2R half, trail3, time15)": dict(),
    "S2 pullback only, slope regime, 2R half, trail3, time15": dict(setups="A", regime="ma_slope", exit_on_regime_off=False),
    "S3 pullback, slope regime, trail only (no partial/time)": dict(setups="A", regime="ma_slope", exit_on_regime_off=False, partial=0.0, time_days=999),
    "S4 pullback, slope regime, hold to hard stop (no trail)": dict(setups="A", regime="ma_slope", exit_on_regime_off=False, target_r=99.0, partial=0.0, time_days=999),
}


def setup(sp, first_day, pool=150):
    u = SU(sp); u.set_liquidity(pool); dyn = u.dmask.copy()
    m = np.zeros_like(dyn); i0 = u.idx(first_day)
    m[i0:] = (dyn[i0] & (u.age[i0] >= 300))[None, :]
    return u, m


def xs_trend_ref(u, m, a, b):
    """The existing xs_trend_momentum idea in the simulator (top 3 by 126d momentum, 4 sleeves, slope switch)."""
    u.dmask = m; u.cache = {}
    ok = regime_series(u, "ma_slope"); start = a - 320
    Ws = []
    for j in range(4):
        W = w_momentum(u, 126, 5, 3, 20, None, start=start + j * 5)
        for t in range(u.T - 1):
            if not np.isnan(W[t, 0]) and not ok[t]: W[t] = 0.0
        Ws.append(W)
    return run(u, combine(Ws), a - 1, b)[0]


def cg(eq, a, b): return (eq[b] / eq[a - 1]) ** (252 / (b - a + 1)) - 1
def mdd(eq, a, b): x = eq[a:b + 1]; return (x / np.maximum.accumulate(x) - 1).min()


def era(label, sp, first_day, a_date, b_date, years_stress):
    print("=" * 100); print(f"{label}: universe = 150 most liquid on {first_day}, frozen"); print("=" * 100)
    u, m = setup(sp, first_day); a = u.idx(a_date); b = u.idx(b_date) if b_date else u.T - 1
    u.dmask = m
    spy = run(u, w_hold(u, [u.spy]), a - 1, b)[0]
    ew = run(u, w_equal_universe(u), a - 1, b)[0]
    xs = xs_trend_ref(u, m, a, b)
    u.dmask = None
    print(f"{'benchmark':58s}  cagr    maxDD")
    for nm, eq in (("SPY buy&hold", spy), ("equal-weight universe", ew), ("xs_trend_momentum (simulator)", xs)):
        print(f"{nm:58s} {cg(eq,a,b)*100:5.1f}%  {mdd(eq,a,b)*100:5.0f}%")
    sig_cache = {}
    res = {}
    print(f"\n{'config':58s}  cagr    maxDD sharpe  trades expo  win  avgR  hold")
    for nm, p in CONFIGS.items():
        P = {**DEFAULTS, **p}
        key = (P["rs_top"], P["near_high"], P["pb_depth"], P["pb_ema"])
        if key not in sig_cache: sig_cache[key] = signals(u, m, P)
        eq, st, tr = run_swing(u, m, a, b, p, sig=sig_cache[key]); res[nm] = (eq, st, tr)
        print(f"{nm:58s} {st['cagr']*100:5.1f}% {st['dd']*100:5.0f}% {st['sharpe']:5.2f} {st['n']:6d} {st['exposure']:.2f} {st['win']:.2f} {st['avgR']:5.2f} {st['hold']:5.1f}")
    if years_stress:
        print(f"\nstress years (return)             " + "".join(f"{y:>8d}" for y in years_stress))
        def yrs(eq): return [eq[u.idx(f'{y+1}-01-01') - 1] / eq[u.idx(f'{y}-01-01') - 1] - 1 for y in years_stress]
        print(f"{'SPY':34s}" + "".join(f"{x*100:+7.0f}%" for x in yrs(spy)))
        print(f"{'xs_trend_momentum':34s}" + "".join(f"{x*100:+7.0f}%" for x in yrs(xs)))
        for nm, (eq, st, tr) in res.items():
            print(f"{nm[:34]:34s}" + "".join(f"{x*100:+7.0f}%" for x in yrs(eq)))
    # ---- nulls: same exits, sizing and regime; entries replaced by random ones
    print("\nnulls (cagr; 15 draws each; trade count matched to the real run)")
    rng_master = np.random.default_rng(7)
    for nm, (eq, st, tr) in res.items():
        p = CONFIGS[nm]; P = {**DEFAULTS, **p}; sig = sig_cache[(P["rs_top"], P["near_high"], P["pb_depth"], P["pb_ema"])]
        reg = regime_series(u, P["regime"])
        out = {}
        for kind, base in (("leaders, random timing", sig["leaders"]), ("any stock, random entry", sig["elig"])):
            Bm = base & reg[:, None]
            pr = st["n"] / max(1, Bm[a:b].sum()) * 6          # first guess; refined below
            def draw(pp, seed):
                r = np.random.default_rng(seed); sg = dict(sig); sg["L"] = base & (r.random(base.shape) < pp)
                score = r.random(base.shape)
                e2, s2, _ = run_swing(u, m, a, b, p, sig=sg, score=score, kinds="L"); return s2
            for _ in range(3):
                s0 = draw(pr, 0); pr *= st["n"] / max(1, s0["n"])
            runs = [draw(pr, 100 + i) for i in range(15)]
            out[kind] = ([r["cagr"] for r in runs], np.mean([r["n"] for r in runs]))
        print(f"  {nm[:46]:46s} real {st['cagr']*100:5.1f}% | " + " | ".join(f"{k}: mean {np.mean(v[0])*100:5.1f}% [{np.min(v[0])*100:5.1f},{np.max(v[0])*100:5.1f}] n~{v[1]:.0f}" for k, v in out.items()))
    # ---- cost stress
    print("\ncost stress (cagr at 10 / 25 / 50 bps per side)")
    for nm, p in CONFIGS.items():
        P = {**DEFAULTS, **p}; sig = sig_cache[(P["rs_top"], P["near_high"], P["pb_depth"], P["pb_ema"])]
        print(f"  {nm[:58]:58s} " + "  ".join(f"{run_swing(u,m,a,b,p,cost=c/1e4,sig=sig)[1]['cagr']*100:5.1f}%" for c in (10, 25, 50)))
    # ---- start-date luck
    print("\nstart-date luck (cagr when the start moves by 0..120 trading days): min / max")
    for nm, p in CONFIGS.items():
        P = {**DEFAULTS, **p}; sig = sig_cache[(P["rs_top"], P["near_high"], P["pb_depth"], P["pb_ema"])]
        v = [run_swing(u, m, a + d, b, p, sig=sig)[1]["cagr"] for d in (0, 20, 40, 60, 90, 120)]
        print(f"  {nm[:58]:58s} {min(v)*100:5.1f}% / {max(v)*100:5.1f}%")
    # ---- rolling 12m vs SPY
    print("\nrolling 12-month windows: share beating SPY | median | 10th pct | worst   (SPY median %.0f%%)" % (np.median(rolling(spy, a, b)) * 100))
    for nm, (eq, st, tr) in list(res.items()) + [("xs_trend_momentum (simulator)", (xs, None, None))]:
        r, rs = rolling(eq, a, b), rolling(spy, a, b)
        print(f"  {nm[:58]:58s} {np.mean(r>rs)*100:4.0f}% | {np.median(r)*100:+5.0f}% | {np.percentile(r,10)*100:+5.0f}% | {r.min()*100:+5.0f}%")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which in ("dev", "both"):
        era("DEVELOPMENT 2019-2026", True, "2019-01-02", "2019-01-03", None, [2020, 2021, 2022, 2023, 2024, 2025])
    if which in ("exam", "both"):
        era("EXAM 2005-2018", "long", "2005-01-03", "2005-01-04", "2018-12-31", [2006, 2008, 2009, 2011, 2015, 2018])
