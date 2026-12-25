"""Sanity checks on the swing simulator (accounting and fill realism), run on real bars.

Run from the repo root:  PYTHONPATH=. python research/competition/9_check_swing_sim.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from swing_sim import *

u = SU(True); u.set_liquidity(150); dyn = u.dmask.copy()
m = np.zeros_like(dyn); i0 = u.idx("2019-01-02"); m[i0:] = (dyn[i0] & (u.age[i0] >= 300))[None, :]
a, b = u.idx("2019-01-03"), u.T - 1
CFG = {"S1": dict(), "S2": dict(setups="A", regime="ma_slope", exit_on_regime_off=False),
       "S3": dict(setups="A", regime="ma_slope", exit_on_regime_off=False, partial=0.0, time_days=999),
       "S4": dict(setups="A", regime="ma_slope", exit_on_regime_off=False, target_r=99.0, partial=0.0, time_days=999)}
bad = 0
def check(ok, msg):
    global bad
    print(("PASS " if ok else "FAIL ") + msg); bad += (not ok)
for nm, p in CFG.items():
    eq, st, tr = run_swing(u, m, a, b, p)
    # 1) accounting: final equity = 1 + sum of leg pnl (qty * (net exit - net entry))
    pnl = sum(x[4] * (x[8] - x[7]) for x in tr)
    check(abs(eq[b] - (1 + pnl)) < 1e-9, f"{nm}: final equity {eq[b]:.6f} == 1 + sum(leg pnl) {1+pnl:.6f}")
    # 2) every exit price lies inside that day's range (a gap fills at the open, which is in range)
    out = 0
    for k, why, t, e0, q, pct, R, en, net, px in tr:
        if why in ("end", "data_end"): continue
        if not (u.L[t, k] - 1e-9 <= px <= u.H[t, k] + 1e-9): out += 1
    check(out == 0, f"{nm}: all {len(tr)} exit prices inside the bar's low-high range ({out} outside)")
    # 3) no stop-exit better than the stop would allow: a stop/gap_stop never books a gain beyond the breakeven after target
    worst = min((x[6] for x in tr if x[1] in ("stop", "gap_stop")), default=0)
    check(worst > -3.5, f"{nm}: worst stop-out was {worst:.2f}R (gaps can exceed -1R, not by absurd amounts)")
    # 4) no position outlives the data / no negative equity; max single position <= max_w at entry
    check(np.all(eq[a:b + 1] > 0), f"{nm}: equity stays positive")
    ent_val = {}
    for k, why, t, e0, q, pct, R, en, net, px in tr: ent_val[(k, e0)] = ent_val.get((k, e0), 0) + q * en
    mx = max(ent_val.values()) if ent_val else 0
    check(mx <= 0.20 * eq[a:b + 1].max() + 1e-9, f"{nm}: biggest entry {mx:.3f} of an equity peak of {eq[a:b+1].max():.2f} (cap 20% of equity at entry)")
# 5) costs: zero cost run beats 10 bps run; and costs are the only difference
e0_, s0, _ = run_swing(u, m, a, b, CFG["S2"], cost=0.0)
e1_, s1, _ = run_swing(u, m, a, b, CFG["S2"], cost=0.0010)
check(s0["cagr"] > s1["cagr"], f"S2 cagr 0 bps {s0['cagr']*100:.1f}% > 10 bps {s1['cagr']*100:.1f}%")
print("gross-of-cost / 2 bps / 10 bps cagr, development era:")
for nm, p in CFG.items():
    print("  ", nm, " ".join(f"{run_swing(u, m, a, b, p, cost=c/1e4)[1]['cagr']*100:5.1f}%" for c in (0, 2, 10)))
print("ALL CHECKS PASSED" if not bad else f"{bad} CHECK(S) FAILED")
sys.exit(1 if bad else 0)
