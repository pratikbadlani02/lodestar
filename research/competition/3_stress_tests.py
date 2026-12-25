"""Stress tests: vs random picks, hindsight removal (drop the best ex-post winners), and transaction costs.

Run from the repo root:  PYTHONPATH=. python research/competition/3_stress_tests.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sys, numpy as np, pandas as pd
from sim import *
u=U(sp=True); u.set_liquidity(150)
S0=260; a=u.idx("2019-01-01"); b=u.T-1
def cagr(eq): 
    x=eq[b]/eq[a-1]; yrs=(b-a)/252; return x**(1/yrs)-1
def yearly(eq): return [eq[u.idx(f"{y+1}-01-01")-1 if y<2026 else b]/eq[u.idx(f"{y}-01-01")-1]-1 for y in range(2019,2027)]
def w_random(u,N=5,R=21,seed=0):
    rng=np.random.default_rng(seed); W=np.full((u.T,u.N),np.nan); m=u.getmask()&(u.age>=300)
    for t in range(300,u.T-1):
        if (t-300)%R: continue
        row=np.zeros(u.N); el=np.where(m[t])[0]
        if len(el)>=N: row[rng.choice(el,N,replace=False)]=1.0/N
        W[t]=row
    return W
cands={"mom L189 S5 N5 R21":dict(L=189,S=5,N=5,R=21),"mom L126 S5 N5 R21":dict(L=126,S=5,N=5,R=21),"mom L252 S5 N5 R21":dict(L=252,S=5,N=5,R=21),"mom L189 S5 N10 R21":dict(L=189,S=5,N=10,R=21)}
print("== 1) vs RANDOM picks (same universe, same N and rebalance) — geometric yearly return 2019-2026")
eqEW,_,_=run(u,w_equal_universe(u),S0,b); print(f"  EW liquid-150: {cagr(eqEW)*100:.1f}%/yr")
for nm,p in cands.items():
    eq,_,_=run(u,w_momentum(u,p["L"],p["S"],p["N"],p["R"],None),S0,b)
    nulls=np.array([cagr(run(u,w_random(u,p["N"],p["R"],sd),S0,b)[0]) for sd in range(60)])
    print(f"  {nm:22s} {cagr(eq)*100:5.1f}%/yr | random N={p['N']}: mean {nulls.mean()*100:.1f}%  95th pct {np.percentile(nulls,95)*100:.1f}%  max {nulls.max()*100:.1f}%  -> momentum beats {(nulls<cagr(eq)).mean()*100:.0f}% of random portfolios")
print("\n== 2) HINDSIGHT REMOVAL: delete the best-performing stocks of 2019-2026 from the universe")
tot=np.where(u.stock,np.nan,np.nan); 
rets=np.array([ (u.C[b,k]/u.C[u.idx("2019-01-01"),k]) if (u.valid[b,k] and u.valid[u.idx("2019-01-01"),k]) else np.nan for k in range(u.N)])
rets[~u.stock]=np.nan
order=np.argsort(-np.nan_to_num(rets,nan=-1)); 
for drop in (0,10,20,40):
    base=u.dmask.copy(); u.dmask=base.copy(); u.dmask[:,order[:drop]]=False; u.cache={}
    ew,_,_=run(u,w_equal_universe(u),S0,b)
    row=[f"EW {cagr(ew)*100:.1f}%"]
    for nm in ("mom L189 S5 N5 R21","mom L126 S5 N5 R21","mom L189 S5 N10 R21"):
        p=cands[nm]; eq,_,_=run(u,w_momentum(u,p["L"],p["S"],p["N"],p["R"],None),S0,b); row.append(f"{nm.split(' ',1)[1]} {cagr(eq)*100:.1f}%")
    nul=np.mean([cagr(run(u,w_random(u,5,21,sd),S0,b)[0]) for sd in range(25)])
    print(f"  drop top {drop:2d} ex-post winners ({', '.join(u.syms[k] for k in order[:min(drop,5)])}{'...' if drop>5 else ''}): "+" | ".join(row)+f" | random N5 {nul*100:.1f}%")
    u.dmask=base
print("\n== 3) COST STRESS (per-side cost: slippage+commission)  mom L189 S5 N5 R21")
Wm=w_momentum(u,189,5,5,21,None)
for c in (0.0005,0.0010,0.0020,0.0030,0.0050):
    eq,turn,_=run(u,Wm,S0,b,cost=c); print(f"  {c*1e4:3.0f} bps: {cagr(eq)*100:5.1f}%/yr   yearly "+" ".join(f"{x*100:+.0f}" for x in yearly(eq)))
