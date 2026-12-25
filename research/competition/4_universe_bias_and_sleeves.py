"""How much does the universe rule (dynamic vs yearly snapshot vs frozen) inflate momentum results?

Run from the repo root:  PYTHONPATH=. python research/competition/4_universe_bias_and_sleeves.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sys, numpy as np, pandas as pd
from sim import *
u=U(sp=True); u.set_liquidity(150); S0=260; b=u.T-1
dyn=u.dmask.copy()
def annual(snap_dates):
    m=np.zeros_like(dyn); 
    idxs=[u.idx(d) for d in snap_dates]+[u.T]
    for j,i0 in enumerate(idxs[:-1]):
        row=dyn[i0]&(u.age[i0]>=300); m[i0:idxs[j+1]]=row[None,:]
    return m
modes={"dynamic (names enter when they become liquid)":dyn,
       "re-snapshot every Jan 1 (150 most liquid, frozen for the year)":annual([f"{y}-01-02" for y in range(2018,2027)]),
       "frozen at 2019-01-02 for the whole period":annual(["2019-01-02"])}
def geo(eq,lo,hi): return (eq[hi]/eq[lo-1])**(252/(hi-lo+1))-1
def yearly(eq): return [eq[u.idx(f"{y+1}-01-01")-1 if y<2026 else b]/eq[u.idx(f"{y}-01-01")-1]-1 for y in range(2019,2027)]
print(f"{'universe rule':64s} | geo/yr 2019-26:  EW   mom1  mom4-sleeve  | by year for 4-sleeve momentum")
for nm,m in modes.items():
    u.dmask=m; u.cache={}
    a=u.idx("2019-01-03"); 
    ew=run(u,w_equal_universe(u),S0,b)[0]
    m1=run(u,w_momentum(u,126,5,5,21,None,start=300),S0,b)[0]
    m4=run(u,combine([w_momentum(u,126,5,5,21,None,start=300+j*5) for j in range(4)]),S0,b)[0]
    print(f"{nm:64s} |  {geo(ew,a,b)*100:5.1f}%  {geo(m1,a,b)*100:5.1f}%  {geo(m4,a,b)*100:5.1f}%     | "+" ".join(f"{x*100:+4.0f}" for x in yearly(m4)))
