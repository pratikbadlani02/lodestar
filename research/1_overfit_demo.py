import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, time, random, json, sys, copy
import numpy as np, pandas as pd
from engine import *

bars = pickle.load(open(DATA+"bars.pkl", "rb"))
D = {s: Data(b) for s, b in bars.items()}
q = D["QBTS"]; i1 = q.n - 1
i0 = q.idx_from(pd.Timestamp(q.t[-1]) - pd.Timedelta(days=365))
split = i0 + int((i1 - i0) * 0.75)               # train = first 75% (≈9 months), test = last ≈3 months
print(f"QBTS window {str(q.t[i0])[:10]} → {str(q.t[i1])[:10]} ({i1-i0+1} bars) | train {i0}..{split-1}  test {split}..{i1}")

def win(s, back_days_end=0, length=365):
    d = D[s]; end = d.n - 1 - back_days_end
    st = d.idx_from(pd.Timestamp(d.t[end]) - pd.Timedelta(days=length)); return d, st, end
def peer_year(s): d, st, en = win(s); return d, st, en
def prior_year(s):
    d = D[s]; st_last = d.idx_from(pd.Timestamp(d.t[-1]) - pd.Timedelta(days=365)); st = d.idx_from(pd.Timestamp(d.t[st_last]) - pd.Timedelta(days=365)); return d, st, st_last - 1

bh = lambda d, a, b: (d.c[b] / d.o[a] - 1) * 100
print("buy&hold last year:", {s: round(bh(*peer_year(s)), 1) for s in ("QBTS", "IONQ", "RGTI", "QUBT", "SPY")})
print("buy&hold prior year:", {s: round(bh(*prior_year(s)), 1) for s in ("QBTS", "IONQ", "RGTI", "QUBT", "SPY")})

SEEDS = int(sys.argv[1]) if len(sys.argv) > 1 else 24
POP, GENS = 400, 40

def uniq_key(g): return (g["r1"]["fam"], g["r2"]["fam"] if g["r2"] else None, g["mode"], bool(g["stop"]), g["sizing"])

# ───────────── A1: maximize FULL last-year return on QBTS (literal brief) ─────────────
t0 = time.time(); hof = []; convergence = []
for seed in range(1, SEEDS + 1):
    sc, hist, n = evolve(q, i0, i1, pop=POP, gens=GENS, seed=seed)
    convergence.append([round(h[1], 1) for h in hist])
    for s in sc[:5]: hof.append((s[1]["ret"], s[0], s[2], seed))
print(f"\nA1: {SEEDS} seeds × {POP} pop × {GENS} gens = {SEEDS*POP*(GENS+1):,} evaluations in {time.time()-t0:.0f}s")
print("best-so-far return by generation (median across seeds):", [round(float(np.median([c[g] for c in convergence])), 0) for g in (0, 4, 9, 19, 29, 39)])
hof.sort(key=lambda x: -x[1])
# de-duplicate by structure
seen = set(); top = []
for r, f, g, seed in hof:
    k = uniq_key(g)
    if k in seen: continue
    seen.add(k); top.append((r, f, g, seed))
    if len(top) >= 15: break

def peers_eval(g):
    out = {}
    for s in ("IONQ", "RGTI", "QUBT", "SPY"):
        d, a, b = peer_year(s); out[s] = simulate(d, g, a, b)["ret"]
    return out
def prior_eval(g):
    d, a, b = prior_year("QBTS"); r = simulate(d, g, a, b); return r["ret"]
def prior_peers(g):
    o = {}
    for s in ("IONQ", "RGTI", "QUBT"):
        d, a, b = prior_year(s); o[s] = simulate(d, g, a, b)["ret"]
    return o

print("\nTop distinct strategies evolved to maximize QBTS last-year return (IN-SAMPLE):")
print(f"{'#':>2} {'ret%':>7} {'maxDD':>6} {'sharpe':>6} {'trd':>4} {'win%':>5} | {'prior-yr QBTS':>13} | peers (IONQ,RGTI,QUBT) last yr | strategy")
rowsA = []
for i, (r, f, g, seed) in enumerate(top):
    res = simulate(q, g, i0, i1); pe = peers_eval(g); pr = prior_eval(g)
    rowsA.append(dict(g=g, res=res, peers=pe, prior=pr, seed=seed))
    print(f"{i+1:>2} {res['ret']:7.1f} {res['dd']:6.1f} {res['sharpe']:6.2f} {res['trades']:4d} {res['win']:5.0f} | {pr:13.1f} | {pe['IONQ']:6.0f} {pe['RGTI']:6.0f} {pe['QUBT']:6.0f} | {describe(g)}")
pickle.dump(rowsA, open(DATA+"A1_top.pkl", "wb"))
allbest = [r for r, *_ in hof]
print(f"\nbest in-sample return across all seeds: {max(allbest):.0f}%  | median of per-seed best: {np.median([max(c) for c in convergence]):.0f}% | worst seed best: {min(max(c) for c in convergence):.0f}%")

# ───────────── A2: honest split — evolve on TRAIN only, report TEST ─────────────
res_tt = []
for seed in range(1, SEEDS + 1):
    sc, _, _ = evolve(q, i0, split - 1, pop=POP, gens=GENS, seed=100 + seed)
    for s in sc[:5]:
        g = s[2]; tr = s[1]; te = simulate(q, g, split, i1); res_tt.append((tr["ret"], te["ret"], te["trades"], g))
tr = np.array([x[0] for x in res_tt]); te = np.array([x[1] for x in res_tt])
bh_te = bh(q, split, i1); bh_tr = bh(q, i0, split - 1)
print(f"\nA2 (train 9m → test 3m, {len(res_tt)} top genomes from {SEEDS} seeds): buy&hold train {bh_tr:.1f}% test {bh_te:.1f}%")
print(f"   train return: median {np.median(tr):.0f}%  |  TEST return: median {np.median(te):.1f}%  mean {te.mean():.1f}%  | % with positive test return: {100*np.mean(te>0):.0f}%  | beat buy&hold on test: {100*np.mean(te>bh_te):.0f}%")
print(f"   correlation(train, test) = {np.corrcoef(tr, te)[0,1]:.2f}")
pickle.dump(res_tt, open(DATA+"A2_tt.pkl", "wb"))

# ───────────── A3: null control — same optimizer on structureless (day-shuffled) QBTS ─────────────
def shuffled(d: Data, seed):
    rng = np.random.default_rng(seed)
    # work in relative day-blocks inside the evaluation window only (keep warm-up history real)
    df = d.df.copy(); idx = np.arange(i0, i1 + 1)
    rel = pd.DataFrame({"g": d.o[idx] / d.c[idx - 1], "h": d.h[idx] / d.o[idx], "l": d.l[idx] / d.o[idx], "c": d.c[idx] / d.o[idx], "v": d.v[idx]})
    order = rng.permutation(len(rel)); rel = rel.iloc[order].reset_index(drop=True)
    price = d.c[i0 - 1]; rows = []
    for _, r in rel.iterrows():
        o = price * r.g; rows.append(dict(open=o, high=o * r.h, low=o * r.l, close=o * r.c, volume=r.v)); price = o * r.c
    new = df.copy()
    for k in ("open", "high", "low", "close", "volume"): new.loc[i0:i1, k] = [x[k] for x in rows]
    return Data(new)
null_best = []
t0 = time.time()
for s in range(1, 13):
    ds = shuffled(q, 1000 + s); best = -1e9
    for seed in range(1, 5):
        sc, _, _ = evolve(ds, i0, i1, pop=POP, gens=GENS, seed=seed); best = max(best, sc[0][1]["ret"])
    null_best.append(best)
print(f"\nA3 null control: same optimizer, {4} seeds each, on {len(null_best)} day-shuffled versions of QBTS's year (same daily moves, same total drift, no real structure): {time.time()-t0:.0f}s")
print(f"   best in-sample return the optimizer finds on PURE NOISE: median {np.median(null_best):.0f}%  min {min(null_best):.0f}%  max {max(null_best):.0f}%")
real_best_4 = [max(c) for c in convergence[:4]]
print(f"   best on the REAL series (first 4 seeds, same budget): {max(real_best_4):.0f}%  → exceeds noise-best in {100*np.mean([max(real_best_4) > nb for nb in null_best]):.0f}% of null runs")
json.dump(dict(null_best=null_best, real_best=[max(c) for c in convergence]), open(DATA+"A3_null.json", "w"))
