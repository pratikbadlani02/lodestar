import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, time, random, sys, copy
import numpy as np, pandas as pd
from engine import *

bars = pickle.load(open(DATA+"bars.pkl", "rb")); D = {s: Data(b) for s, b in bars.items()}
def last_year(s):
    d = D[s]; a = d.idx_from(pd.Timestamp(d.t[-1]) - pd.Timedelta(days=365)); return (s, "last", d, a, d.n - 1)
def prior_year(s):
    d = D[s]; a = d.idx_from(pd.Timestamp(d.t[-1]) - pd.Timedelta(days=365)); b = d.idx_from(pd.Timestamp(d.t[a]) - pd.Timedelta(days=365)); return (s, "prior", d, b, a - 1)
TRAIN = [last_year("QBTS"), prior_year("QBTS"), last_year("IONQ"), prior_year("IONQ")]
HOLD  = [last_year("RGTI"), prior_year("RGTI"), last_year("QUBT"), prior_year("QUBT")]       # symbols never seen in training
BH = lambda t: (t[2].c[t[4]] / t[2].o[t[3]] - 1) * 100
print("train windows (buy&hold %):", {f"{t[0]}-{t[1]}": round(BH(t)) for t in TRAIN})
print("HOLDOUT windows (buy&hold %):", {f"{t[0]}-{t[1]}": round(BH(t)) for t in HOLD})

def multi_score(g, tasks, min_trades=3):
    rets = []
    for (_, _, d, a, b) in tasks:
        try: r = simulate(d, g, a, b)
        except Exception: return -1e9, []
        rr = r["ret"] if r["trades"] >= min_trades else r["ret"] - 150
        rets.append(max(-100.0, min(200.0, rr)))
    return 0.5 * float(np.mean(rets)) + 0.5 * float(np.min(rets)), rets

def evolve_multi(tasks, pop=400, gens=40, seed=1, elite=6):
    rng = random.Random(seed); P = [random_genome(rng) for _ in range(pop)]
    sc = [(*multi_score(g, tasks), g) for g in P]
    for gen in range(gens):
        sc.sort(key=lambda x: -x[0]); nxt = [copy.deepcopy(s[2]) for s in sc[:elite]]
        pick = lambda: max(rng.sample(sc, 5), key=lambda x: x[0])[2]
        while len(nxt) < pop:
            r = rng.random()
            nxt.append(mutate(pick(), rng) if r < 0.55 else (mutate(crossover(pick(), pick(), rng), rng, 0.2) if r < 0.85 else random_genome(rng)))
        sc = sc[:elite] + [(*multi_score(g, tasks), g) for g in nxt[elite:]]
    sc.sort(key=lambda x: -x[0]); return sc

SEEDS = int(sys.argv[1]) if len(sys.argv) > 1 else 16
t0 = time.time(); hof = []
for seed in range(1, SEEDS + 1):
    sc = evolve_multi(TRAIN, seed=seed)
    for s in sc[:4]: hof.append((s[0], s[1], s[2]))
print(f"\nB: {SEEDS} seeds, robust objective (0.5·mean + 0.5·worst window, windows = QBTS & IONQ × last/prior year), {time.time()-t0:.0f}s")
hof.sort(key=lambda x: -x[0])
seen = set(); top = []
def key(g): return (g["r1"]["fam"], g["r2"]["fam"] if g["r2"] else None, g["mode"], g["sizing"])
for f, rets, g in hof:
    if key(g) in seen: continue
    seen.add(key(g)); top.append((f, rets, g))
    if len(top) >= 12: break

# random-genome baseline on the holdout (what chance looks like)
rng = random.Random(99); rand = [random_genome(rng) for _ in range(5000)]
rh = np.array([multi_score(g, HOLD)[1] for g in rand if multi_score(g, HOLD)[1]])
rh_mean = rh.mean(axis=1); rh_min = rh.min(axis=1)
bh_hold = np.array([BH(t) for t in HOLD])
print(f"\nrandom-genome baseline on HOLDOUT (5000 draws): mean-window return  median {np.median(rh_mean):.1f}%  p90 {np.percentile(rh_mean,90):.1f}% | worst-window median {np.median(rh_min):.0f}%")
print(f"buy&hold on HOLDOUT windows: {np.round(bh_hold,0)}  mean {bh_hold.mean():.1f}%")

print(f"\n{'#':>2} {'train mean':>10} {'train worst':>11} | HOLDOUT: RGTI-last RGTI-prior QUBT-last QUBT-prior | mean  worst | %ile vs random | strategy")
rows = []
for i, (f, tr, g) in enumerate(top):
    _, ho = multi_score(g, HOLD, min_trades=0)
    hm, hw = float(np.mean(ho)), float(np.min(ho)); pct = 100 * float(np.mean(rh_mean < hm))
    rows.append(dict(g=g, train=tr, hold=ho, hm=hm, hw=hw, pct=pct))
    print(f"{i+1:>2} {np.mean(tr):10.1f} {np.min(tr):11.1f} | {ho[0]:9.0f} {ho[1]:10.0f} {ho[2]:9.0f} {ho[3]:10.0f} | {hm:6.1f} {hw:6.0f} | {pct:5.0f} | {describe(g)}")
pickle.dump(dict(rows=rows, rh_mean=rh_mean, bh_hold=bh_hold), open(DATA+"B_top.pkl", "wb"))
pos = [r for r in rows if r["hm"] > 0 and r["hw"] > -30]
print(f"\n{len(pos)}/{len(rows)} robust candidates have positive mean holdout return with worst window better than -30%")
print(f"holdout mean-window return of the {len(rows)} candidates: median {np.median([r['hm'] for r in rows]):.1f}%  (random median {np.median(rh_mean):.1f}%, buy&hold mean {bh_hold.mean():.1f}%)")
