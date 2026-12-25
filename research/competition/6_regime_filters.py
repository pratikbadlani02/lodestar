"""Crash-protection filters across eras (SPY below 200d MA, falling MA, death cross, drawdown triggers).

Run from the repo root:  PYTHONPATH=. python research/competition/6_regime_filters.py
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
u=U(sp="long"); u.set_liquidity(150); dyn=u.dmask.copy()
def annual(snaps):
    m=np.zeros_like(dyn); idxs=[u.idx(d) for d in snaps]+[u.T]
    for j,i0 in enumerate(idxs[:-1]): m[i0:idxs[j+1]]=(dyn[i0]&(u.age[i0]>=300))[None,:]
    return m
u.dmask=annual([f"{y}-01-02" for y in range(2004,2027)]); u.cache={}    # annual re-snapshot: the middle-of-the-road universe rule
spyc=u.C[:,u.spy]
def mkreg(kind):
    if kind=="none": return np.ones(u.T,bool)
    if kind=="spy200": return spyc>u.sma(200)[:,u.spy]
    if kind=="spy100": return spyc>u.sma(100)[:,u.spy]
    if kind=="spy6m": return pd.Series(spyc).pct_change(126).values>0
    if kind=="ma_slope":
        sm=pd.Series(u.sma(200)[:,u.spy]); return ~((spyc<sm.values)&(sm.values<sm.shift(21).values))
    if kind=="deathx": return ~(u.sma(50)[:,u.spy]<u.sma(200)[:,u.spy])
    if kind=="dd20":
        r=pd.Series(spyc); return ((r/r.rolling(252,min_periods=20).max()-1)>-0.20).values
    if kind=="dd12":
        r=pd.Series(spyc); return ((r/r.rolling(252,min_periods=20).max()-1)>-0.12).values
    if kind=="dd15": r=pd.Series(spyc); return ((r/r.rolling(126,min_periods=20).max()-1)>-0.15).values   # SPY less than 15% below its 6-month high
def w_reg(L,N,start,kind,rebal=21):
    W=w_momentum(u,L,5,N,rebal,None,start=start); ok=mkreg(kind)
    for t in range(u.T-1):
        if np.isnan(W[t,0]): continue
        if not ok[t]: W[t]=0.0
    return W
def block(a,b): 
    return lambda eq:((eq[b]/eq[a-1])**(252/(b-a+1))-1,(eq[a:b+1]/np.maximum.accumulate(eq[a:b+1])-1).min())

eras={"2005-2018":(u.idx("2005-01-03"),u.idx("2019-01-01")-1),"2019-2026":(u.idx("2019-01-02"),u.T-1),"2008":(u.idx("2008-01-02"),u.idx("2008-12-31")),"2009":(u.idx("2009-01-02"),u.idx("2009-12-31")),"2020":(u.idx("2020-01-02"),u.idx("2020-12-31")),"2022":(u.idx("2022-01-03"),u.idx("2022-12-30"))}
START=u.idx("2004-01-02")
print(f"{'filter':9s} L126 N4 | "+" | ".join(f"{e:^17s}" for e in list(eras)[:2])+" | "+" ".join(f"{e:>6s}" for e in list(eras)[2:]))
for kind in ("none","spy200","ma_slope","deathx","dd12","dd20"):
    eq=run(u,combine([w_reg(126,4,START+j*5,kind) for j in range(4)]),u.idx("2004-06-01"),u.T-1)[0]
    c=[]
    for e,(a,b) in list(eras.items())[:2]:
        g=(eq[b]/eq[a-1])**(252/(b-a+1))-1; d=(eq[a:b+1]/np.maximum.accumulate(eq[a:b+1])-1).min(); c.append(f"{g*100:5.1f}%/yr dd{d*100:5.0f}%")
    y=[eq[b]/eq[a-1]-1 for e,(a,b) in list(eras.items())[2:]]
    print(f"{kind:9s}         | "+" | ".join(f"{x:^17s}" for x in c)+" | "+" ".join(f"{v*100:+5.0f}%" for v in y))
