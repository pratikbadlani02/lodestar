"""Out-of-time test: the same frozen rules on 2005-2018 (needs bars_long.pkl).

Run from the repo root:  PYTHONPATH=. python research/competition/5_out_of_time_2005_2018.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sys, numpy as np, pandas as pd
from sim import *
def combine(Ws):
    T,N=Ws[0].shape; out=np.full((T,N),np.nan); cur=[np.zeros(N) for _ in Ws]
    for t in range(T):
        ch=False
        for j,W in enumerate(Ws):
            if not np.isnan(W[t,0]): cur[j]=W[t]; ch=True
        if ch: out[t]=np.mean(cur,0)
    return out
u=U(sp="long"); print("calendar",u.dates[0].date(),"->",u.dates[-1].date(),u.T,"days,",u.N,"symbols"); u.set_liquidity(150); dyn=u.dmask.copy()
A,B=u.idx("2005-01-03"),u.idx("2019-01-01")-1; S0=A-1; START=u.idx("2004-01-02")
def annual(snaps):
    m=np.zeros_like(dyn); idxs=[u.idx(d) for d in snaps]+[u.T]
    for j,i0 in enumerate(idxs[:-1]): m[i0:idxs[j+1]]=(dyn[i0]&(u.age[i0]>=300))[None,:]
    return m
modes={"dynamic":dyn,"annual re-snapshot":annual([f"{y}-01-02" for y in range(2004,2020)]),"frozen at 2005-01-03":annual(["2005-01-03"])}
def geo(eq): return (eq[B]/eq[A-1])**(252/(B-A+1))-1
def mdd(eq): x=eq[A:B+1]; return (x/np.maximum.accumulate(x)-1).min()
def yearly(eq): return [eq[u.idx(f"{y+1}-01-01")-1]/eq[u.idx(f"{y}-01-01")-1]-1 for y in range(2005,2019)]
def w_random(N,R,seed):
    rng=np.random.default_rng(seed); W=np.full((u.T,u.N),np.nan); m=u.getmask()&(u.age>=300)
    for t in range(300,u.T-1):
        if (t-300)%R: continue
        row=np.zeros(u.N); el=np.where(m[t])[0]
        if len(el)>=N: row[rng.choice(el,N,replace=False)]=1.0/N
        W[t]=row
    return W
spy=run(u,w_hold(u,[u.spy]),S0,B)[0]; print(f"SPY buy&hold 2005-2018: {geo(spy)*100:.1f}%/yr  maxDD {mdd(spy)*100:.0f}%  years "+" ".join(f"{x*100:+.0f}" for x in yearly(spy)))
for nm,m in modes.items():
    u.dmask=m; u.cache={}
    print("\n###",nm,"| names in pool at start:",int(m[A].sum()))
    ew=run(u,w_equal_universe(u),S0,B)[0]; print(f"  EW universe               {geo(ew)*100:5.1f}%/yr maxDD {mdd(ew)*100:4.0f}%  "+" ".join(f"{x*100:+4.0f}" for x in yearly(ew)))
    for lab,L,N in (("L126 N5",126,5),("L126 N3",126,3),("L189 N5",189,5),("L63 N5",63,5),("L252 N5",252,5),("L126 N10",126,10)):
        eq=run(u,w_momentum(u,L,5,N,21,None,start=START),S0,B)[0]
        e4=run(u,combine([w_momentum(u,L,5,N,21,None,start=START+j*5) for j in range(4)]),S0,B)[0]
        print(f"  mom {lab:9s} 1-sleeve {geo(eq)*100:5.1f}%  4-sleeve {geo(e4)*100:5.1f}%/yr maxDD {mdd(e4)*100:4.0f}%  "+" ".join(f"{x*100:+4.0f}" for x in yearly(e4)))
    nul=[geo(run(u,w_random(5,21,sd),S0,B)[0]) for sd in range(20)]
    print(f"  random N5 (20 draws): mean {np.mean(nul)*100:.1f}%  max {np.max(nul)*100:.1f}%")
