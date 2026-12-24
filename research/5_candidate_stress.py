import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, random, copy
import numpy as np, pandas as pd
import engine as disco
from engine import *
bars=pickle.load(open(DATA+"bars.pkl","rb")); bars.update(pickle.load(open(DATA+"bars_extra.pkl","rb")))
D={s:Data(b) for s,b in bars.items()}
def wins(s):
    d=D[s]; a=d.idx_from(pd.Timestamp(d.t[-1])-pd.Timedelta(days=365)); b=d.idx_from(pd.Timestamp(d.t[a])-pd.Timedelta(days=365))
    return [(s,"last",d,a,d.n-1),(s,"prior",d,b,a-1)]
HO_S=["RGTI","QUBT","NVDA","SMCI","MARA","HOOD","AFRM","MU"]; HOLD=[w for s in HO_S for w in wins(s)]
BH=lambda t:(t[2].c[t[4]]/t[2].o[t[3]]-1)*100
Dd=pickle.load(open(DATA+"D_top.pkl","rb")); rows=Dd["rows"]
picks=[("A",rows[0][0]),("B",rows[1][0]),("C",rows[6][0])]    # zrev AND zrev | zrev | pullback  (top by TRAIN fitness within families)
run=lambda g,W:[simulate(t[2],g,t[3],t[4]) for t in W]
print("candidates:"); [print(f"  {n}: {describe(g)}") for n,g in picks]

print("\n1) COST STRESS (HOLDOUT mean return per window; 16 windows)   |  avg trades/window | avg hold (bars)")
for bor in (0.05,0.15):
    print(f"  borrow {int(bor*100)}%/yr")
    for n,g in picks:
        out=[]
        for s in (2,10,20,30,50):
            disco.SLIP=s/10000; disco.BORROW=bor; out.append(np.mean([r["ret"] for r in run(g,HOLD)]))
        disco.SLIP=0.0002; disco.BORROW=0.05; rr=run(g,HOLD); tr=np.mean([r["trades"] for r in rr])
        print(f"   {n}: "+"  ".join(f"{s}bps:{v:6.1f}%" for s,v in zip((2,10,20,30,50),out))+f"   | {tr:.0f} trades/window")
# breakeven
g=picks[0][1]
for s in range(0,120,5):
    disco.SLIP=s/10000
    if np.mean([r["ret"] for r in run(g,HOLD)])<=0: print(f"\n  candidate A breaks even at ≈{s} bps slippage per fill (round-trip ≈{2*s} bps)"); break
disco.SLIP=0.0002

print("\n2) SUB-PERIOD STABILITY (HOLDOUT, 8 stocks): return in each half of each year-window, candidate A and B")
for n,g in picks[:2]:
    h1=[];h2=[]
    for (s,tag,d,a,b) in HOLD:
        mid=(a+b)//2; h1.append(simulate(d,g,a,mid)["ret"]); h2.append(simulate(d,g,mid+1,b)["ret"])
    print(f"   {n}: first-half mean {np.mean(h1):5.1f}% (%>0 {100*np.mean(np.array(h1)>0):.0f}) | second-half mean {np.mean(h2):5.1f}% (%>0 {100*np.mean(np.array(h2)>0):.0f})")

print("\n3) PER-STOCK (HOLDOUT) last yr / prior yr — candidate A vs buy&hold")
rs=run(picks[0][1],HOLD)
for k in range(0,len(HOLD),2):
    print(f"   {HOLD[k][0]:5} A: {rs[k]['ret']:6.0f}% / {rs[k+1]['ret']:6.0f}% (DD {rs[k]['dd']:.0f}/{rs[k+1]['dd']:.0f})   buy&hold: {BH(HOLD[k]):6.0f}% / {BH(HOLD[k+1]):6.0f}%")

print("\n4) THE ORIGINAL ASK — QBTS last year (never in the holdout; QBTS WAS in training for these)")
q=wins("QBTS")
for n,g in picks:
    r=simulate(q[0][2],g,q[0][3],q[0][4]); p=simulate(q[1][2],g,q[1][3],q[1][4])
    print(f"   {n}: last yr {r['ret']:6.1f}% (DD {r['dd']:.0f}%, {r['trades']} trades, sharpe {r['sharpe']:.2f}) | prior yr {p['ret']:6.1f}%  | buy&hold {BH(q[0]):.0f}% / {BH(q[1]):.0f}%")

print("\n5) PERTURBATION (A, B): 80 neighbours (±15%) mean HOLDOUT return")
rng=random.Random(3)
def jitter(g,amt=0.15):
    g=copy.deepcopy(g)
    for key in ("r1","r2"):
        r=g[key]
        if r is None: continue
        for k,(lo,hi) in FAMILIES[r["fam"]].items():
            v=r["p"][k]
            r["p"][k]=int(min(hi,max(lo,round(v*(1+rng.uniform(-amt,amt)))+rng.choice([-1,0,1])))) if isinstance(lo,int) and isinstance(hi,int) else round(min(hi,max(lo,v*(1+rng.uniform(-amt,amt)))),3)
    if g["tp"]: g["tp"]=max(1.0,round(g["tp"]*(1+rng.uniform(-amt,amt)),2))
    if g["stop"]: g["stop"]=max(1.0,round(g["stop"]*(1+rng.uniform(-amt,amt)),2))
    if g["maxhold"]: g["maxhold"]=max(2,int(round(g["maxhold"]*(1+rng.uniform(-amt,amt)))))
    return g
for n,g in picks[:2]:
    nb=np.array([np.mean([r["ret"] for r in run(jitter(g),HOLD)]) for _ in range(80)])
    print(f"   {n}: base {np.mean([r['ret'] for r in run(g,HOLD)]):.1f}% | neighbours median {np.median(nb):.1f}% p10 {np.percentile(nb,10):.1f}% p90 {np.percentile(nb,90):.1f}% | {100*np.mean(nb>0):.0f}% profitable")
