import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, random, copy, sys
import numpy as np, pandas as pd
import engine as disco
from engine import *

bars = pickle.load(open(DATA+"bars.pkl", "rb")); bars.update(pickle.load(open(DATA+"bars_extra.pkl", "rb")))
D = {s: Data(b) for s, b in bars.items()}
def wins(s):
    d = D[s]; a = d.idx_from(pd.Timestamp(d.t[-1]) - pd.Timedelta(days=365)); b = d.idx_from(pd.Timestamp(d.t[a]) - pd.Timedelta(days=365))
    return [(s, "last", d, a, d.n - 1), (s, "prior", d, b, a - 1)]
HOLD = wins("RGTI") + wins("QUBT")
EXTRA = [w for s in ["TSLA","PLTR","AMD","NVDA","SMCI","COIN","MARA","SOFI","HOOD","AFRM","RIVN","MU"] for w in wins(s)]
TRAIN = wins("QBTS") + wins("IONQ")
BH = lambda t: (t[2].c[t[4]] / t[2].o[t[3]] - 1) * 100

B = pickle.load(open(DATA+"B_top.pkl", "rb")); rows = B["rows"]
cands = [r["g"] for r in rows[:6]]            # ranked by TRAIN fitness only (hof order)
def run(g, W):
    return [simulate(t[2], g, t[3], t[4]) for t in W]
def mean_ret(g, W): return float(np.mean([r["ret"] for r in run(g, W)]))

# ── 1. cost stress ──
print("1) COST STRESS — mean return per window on the 4 HOLDOUT windows (RGTI/QUBT × last/prior year)")
print(f"{'':36}" + "".join(f"{f'slip {s}bps':>13}" for s in (2, 10, 20, 40)))
for bor in (0.05, 0.15):
    for i, g in enumerate(cands):
        line = []
        for s in (2, 10, 20, 40):
            disco.SLIP = s / 10000; disco.BORROW = bor; line.append(mean_ret(g, HOLD))
        print(f"  cand {i+1}  borrow {int(bor*100):>2}%/yr".ljust(36) + "".join(f"{x:13.1f}" for x in line))
disco.SLIP = 0.0002; disco.BORROW = 0.05
trades = [np.mean([r["trades"] for r in run(g, HOLD)]) for g in cands]
print("  avg trades per window (turnover):", [round(x) for x in trades])

# ── 2. parameter perturbation ──
def jitter(g, rng, amt=0.15):
    g = copy.deepcopy(g)
    def jr(r):
        if r is None: return None
        for k, spec in FAMILIES[r["fam"]].items():
            lo, hi = spec; v = r["p"][k]
            if isinstance(lo, int) and isinstance(hi, int): v = int(min(hi, max(lo, round(v * (1 + rng.uniform(-amt, amt))) + rng.choice([-1, 0, 1]))))
            else: v = round(min(hi, max(lo, v * (1 + rng.uniform(-amt, amt)))), 3)
            r["p"][k] = v
        return r
    g["r1"] = jr(g["r1"]); g["r2"] = jr(g["r2"])
    if g["stop"]: g["stop"] = max(1.0, round(g["stop"] * (1 + rng.uniform(-amt, amt)), 2))
    if g["tp"]: g["tp"] = max(1.0, round(g["tp"] * (1 + rng.uniform(-amt, amt)), 2))
    if g["maxhold"]: g["maxhold"] = max(2, int(round(g["maxhold"] * (1 + rng.uniform(-amt, amt)))))
    return g
print("\n2) PARAMETER PERTURBATION — 60 random ±15% neighbours of each candidate, mean return on the 4 HOLDOUT windows")
rng = random.Random(5)
for i, g in enumerate(cands):
    base = mean_ret(g, HOLD); nb = np.array([mean_ret(jitter(g, rng), HOLD) for _ in range(60)])
    print(f"  cand {i+1}: base {base:6.1f}% | neighbours median {np.median(nb):6.1f}%  p10 {np.percentile(nb,10):6.1f}%  p90 {np.percentile(nb,90):6.1f}% | {100*np.mean(nb>0):3.0f}% of neighbours profitable")

# ── 3. other-sector volatile stocks (never used in training or in picking) ──
print("\n3) UNSEEN UNIVERSE — 12 volatile non-quantum stocks × (last, prior year) = 24 windows")
rng = random.Random(77); rand = [random_genome(rng) for _ in range(3000)]
rand_m = np.array([np.mean([r["ret"] for r in run(g, EXTRA)]) for g in rand])
bh_extra = np.array([BH(t) for t in EXTRA])
print(f"  buy&hold mean {bh_extra.mean():.1f}% (median {np.median(bh_extra):.1f}%) | random-genome mean-return median {np.median(rand_m):.1f}%  p90 {np.percentile(rand_m,90):.1f}%")
print(f"{'cand':>5} {'mean%':>7} {'median%':>8} {'%windows>0':>10} {'worst%':>7} {'best%':>7} {'beat B&H':>9} {'pctile vs random':>16}")
for i, g in enumerate(cands):
    rs = np.array([r["ret"] for r in run(g, EXTRA)])
    print(f"{i+1:>5} {rs.mean():7.1f} {np.median(rs):8.1f} {100*np.mean(rs>0):9.0f}% {rs.min():7.0f} {rs.max():7.0f} {100*np.mean(rs>bh_extra):8.0f}% {100*np.mean(rand_m<rs.mean()):15.0f}")
# per-stock for the best two
print("\n  per-window detail, candidate 1 and 2 (last / prior year):")
for ci in (0, 1):
    rs = run(cands[ci], EXTRA); out = []
    for k in range(0, len(EXTRA), 2):
        out.append(f"{EXTRA[k][0]} {rs[k]['ret']:.0f}/{rs[k+1]['ret']:.0f}")
    print(f"   cand {ci+1}: " + " | ".join(out))
