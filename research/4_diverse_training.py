import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, random, copy, sys, time
import numpy as np, pandas as pd
import engine as disco
from engine import *
bars = pickle.load(open(DATA+"bars.pkl","rb")); bars.update(pickle.load(open(DATA+"bars_extra.pkl","rb")))
D = {s: Data(b) for s,b in bars.items()}
def wins(s):
    d=D[s]; a=d.idx_from(pd.Timestamp(d.t[-1])-pd.Timedelta(days=365)); b=d.idx_from(pd.Timestamp(d.t[a])-pd.Timedelta(days=365))
    return [(s,"last",d,a,d.n-1),(s,"prior",d,b,a-1)]
TR_S=["QBTS","IONQ","TSLA","PLTR","AMD","COIN","SOFI","RIVN"]; HO_S=["RGTI","QUBT","NVDA","SMCI","MARA","HOOD","AFRM","MU"]
TRAIN=[w for s in TR_S for w in wins(s)]; HOLD=[w for s in HO_S for w in wins(s)]
BH=lambda t:(t[2].c[t[4]]/t[2].o[t[3]]-1)*100
def score(g,W,min_trades=2):
    rets=[]
    for (_,_,d,a,b) in W:
        try: r=simulate(d,g,a,b)
        except Exception: return -1e9,[]
        rr=r["ret"] if r["trades"]>=min_trades else r["ret"]-100
        rets.append(max(-100.0,min(200.0,rr)))
    rets=np.array(rets); return 0.6*rets.mean()+0.4*np.percentile(rets,20), rets
def evolve_multi(W,pop,gens,seed,elite=6):
    rng=random.Random(seed); P=[random_genome(rng) for _ in range(pop)]
    sc=[(*score(g,W),g) for g in P]
    for _ in range(gens):
        sc.sort(key=lambda x:-x[0]); nxt=[copy.deepcopy(s[2]) for s in sc[:elite]]
        pick=lambda: max(rng.sample(sc,5),key=lambda x:x[0])[2]
        while len(nxt)<pop:
            r=rng.random(); nxt.append(mutate(pick(),rng) if r<0.55 else (mutate(crossover(pick(),pick(),rng),rng,0.2) if r<0.85 else random_genome(rng)))
        sc=sc[:elite]+[(*score(g,W),g) for g in nxt[elite:]]
    sc.sort(key=lambda x:-x[0]); return sc
SEEDS=int(sys.argv[1]) if len(sys.argv)>1 else 8
print("train B&H mean %.1f%% | holdout B&H mean %.1f%% (median %.1f%%)"%(np.mean([BH(t) for t in TRAIN]),np.mean([BH(t) for t in HOLD]),np.median([BH(t) for t in HOLD])))
t0=time.time(); hof=[]
for seed in range(1,SEEDS+1):
    sc=evolve_multi(TRAIN,300,30,seed); hof+= [(s[0],s[1],s[2]) for s in sc[:3]]
    print(f" seed {seed}: train fitness {sc[0][0]:.1f} (mean {sc[0][1].mean():.1f}%)  [{time.time()-t0:.0f}s]",flush=True)
hof.sort(key=lambda x:-x[0])
rng=random.Random(11); rand=[random_genome(rng) for _ in range(2500)]
rand_h=np.array([score(g,HOLD,min_trades=0)[1].mean() for g in rand]); rand_t=np.array([score(g,TRAIN,min_trades=0)[1].mean() for g in rand])
bh_h=np.array([BH(t) for t in HOLD])
print(f"\nrandom genomes: TRAIN mean-return median {np.median(rand_t):.1f}% p90 {np.percentile(rand_t,90):.1f}% | HOLDOUT median {np.median(rand_h):.1f}% p90 {np.percentile(rand_h,90):.1f}% p99 {np.percentile(rand_h,99):.1f}%")
print(f"{'#':>2} {'train mean':>10} {'train %>0':>9} | {'HOLD mean':>9} {'median':>7} {'%>0':>5} {'worst':>6} {'beatB&H':>8} {'pctile':>6} | strategy")
rows=[]; seen=set()
for f,tr,g in hof:
    k=(g["r1"]["fam"],g["r2"]["fam"] if g["r2"] else None,g["mode"])
    if k in seen: continue
    seen.add(k); _,ho=score(g,HOLD,min_trades=0); rows.append((g,tr,ho))
    print(f"{len(rows):>2} {tr.mean():10.1f} {100*np.mean(tr>0):8.0f}% | {ho.mean():9.1f} {np.median(ho):7.1f} {100*np.mean(ho>0):4.0f}% {ho.min():6.0f} {100*np.mean(ho>bh_h):7.0f}% {100*np.mean(rand_h<ho.mean()):6.0f} | {describe(g)}")
    if len(rows)>=10: break
ho_means=np.array([r[2].mean() for r in rows])
print(f"\nholdout mean-return of top candidates: median {np.median(ho_means):.1f}% (random median {np.median(rand_h):.1f}%, B&H mean {bh_h.mean():.1f}% / median {np.median(bh_h):.1f}%); {int((ho_means>0).sum())}/{len(rows)} positive")
pickle.dump(dict(rows=rows,rand_h=rand_h),open(DATA+"D_top.pkl","wb"))
