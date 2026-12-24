import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, random
import numpy as np, pandas as pd
import engine as disco
from engine import *
fin=pickle.load(open(DATA+"bars_final.pkl","rb")); D={s:Data(b) for s,b in fin.items()}
def wins(s):
    d=D[s]; a=d.idx_from(pd.Timestamp(d.t[-1])-pd.Timedelta(days=365)); b=d.idx_from(pd.Timestamp(d.t[a])-pd.Timedelta(days=365))
    return [(s,"last",d,a,d.n-1),(s,"prior",d,b,a-1)]
W=[w for s in D for w in wins(s)]; BH=lambda t:(t[2].c[t[4]]/t[2].o[t[3]]-1)*100
bh=np.array([BH(t) for t in W]); print(f"FINAL EXAM: {len(D)} never-touched stocks × 2 years = {len(W)} windows | buy&hold mean {bh.mean():.1f}% median {np.median(bh):.1f}% | {100*np.mean(bh>0):.0f}% of windows positive")
rows=pickle.load(open(DATA+"D_top.pkl","rb"))["rows"]            # all 7 candidates, frozen before this step
run=lambda g:[simulate(t[2],g,t[3],t[4]) for t in W]
rng=random.Random(2024); rand=[random_genome(rng) for _ in range(3000)]; rm=np.array([np.mean([r["ret"] for r in run(g)]) for g in rand])
print(f"random strategies on the exam: mean-return median {np.median(rm):.1f}%  p90 {np.percentile(rm,90):.1f}%  p99 {np.percentile(rm,99):.1f}%")
print(f"\n{'#':>2} {'mean%':>7} {'median%':>8} {'%win>0':>7} {'worst':>6} {'beat B&H':>8} {'trd/win':>7} {'pctile vs random':>16} | strategy")
names="ABCDEFG"; tot=[]
for i,(g,tr,ho) in enumerate(rows):
    rs=run(g); r=np.array([x["ret"] for x in rs]); tot.append(r.mean())
    print(f"{names[i]:>2} {r.mean():7.1f} {np.median(r):8.1f} {100*np.mean(r>0):6.0f}% {r.min():6.0f} {100*np.mean(r>bh):7.0f}% {np.mean([x['trades'] for x in rs]):7.0f} {100*np.mean(rm<r.mean()):15.0f} | {describe(g)}")
print(f"\nmean over the 7 candidates: {np.mean(tot):.1f}%  ({sum(t>0 for t in tot)}/7 positive); random median {np.median(rm):.1f}%")
# detail for C and by-year, plus cost stress on the exam
g=rows[6][0]
rs=run(g); print("\ncandidate G (= 'C' above) per stock last/prior:")
print("  "+" | ".join(f"{W[k][0]} {rs[k]['ret']:.0f}/{rs[k+1]['ret']:.0f}" for k in range(0,len(W),2)))
last=np.array([rs[k]["ret"] for k in range(0,len(W),2)]); prior=np.array([rs[k]["ret"] for k in range(1,len(W),2)])
print(f"  last-year windows: mean {last.mean():.1f}%  (B&H {np.mean([BH(W[k]) for k in range(0,len(W),2)]):.1f}%) | prior-year windows: mean {prior.mean():.1f}% (B&H {np.mean([BH(W[k]) for k in range(1,len(W),2)]):.1f}%)")
for s in (2,20,50):
    disco.SLIP=s/10000; print(f"  cost {s}bps/fill: mean {np.mean([x['ret'] for x in run(g)]):.1f}%",end=" |")
disco.SLIP=0.0002; print()
pickle.dump(dict(rows=rows),open(DATA+"F_done.pkl","wb"))
