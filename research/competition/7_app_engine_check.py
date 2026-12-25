"""Run xs_trend_momentum through the app's own PortfolioBacktestEngine on universes frozen at each era's start.

Run from the repo root:  PYTHONPATH=. python research/competition/7_app_engine_check.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sys, pickle, time, numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
from decimal import Decimal
from sim import *
from app.services.portfolio_backtester import PortfolioBacktestEngine
u=U(sp="long"); u.set_liquidity(150); dyn=u.dmask.copy()
bars=pickle.load(open(D+"bars_long.pkl","rb"))
out=[]
def era(start,end,label,params={},verbose=False):
    t0=u.idx(start); t1=u.idx(end) if end else u.T-1
    names=[u.syms[k] for k in np.where(dyn[t0]&(u.age[t0]>=300)&u.stock)[0]]
    data={s:bars[s].reset_index().rename(columns={"Date":"time","index":"time"}) for s in names+["SPY"]}
    for s,d in data.items(): d.columns=["time"]+list(d.columns[1:])
    # trim to the era (+ engine warm-up comes from before `start`)
    data={s:d[d["time"]<=u.dates[t1]].reset_index(drop=True) for s,d in data.items()}
    t=time.time()
    r=PortfolioBacktestEngine("xs_trend_momentum",params,Decimal(100000),slippage_bps=10).run(data,eval_start=u.dates[t0])
    eq=np.array([e["equity"] for e in r["equity_curve"]])/100000
    yrs=(len(eq))/252; g=eq[-1]**(1/yrs)-1; dd=(eq/np.maximum.accumulate(eq)-1).min()
    # references on the same frozen universe, same dates (my simulator, monthly-rebalanced equal weight; SPY buy&hold)
    mask=np.zeros_like(dyn); mask[:,[u.i[s] for s in names]]=True; u.dmask=mask; u.cache={}
    ew=run(u,w_equal_universe(u),t0,t1)[0]; sp=run(u,w_hold(u,[u.spy]),t0,t1)[0]
    gg=lambda e:(e[t1])**(252/(t1-t0+1))-1; dd2=lambda e:(e[t0:t1+1]/np.maximum.accumulate(e[t0:t1+1])-1).min()
    out.append((label,g,dd,eq[-1],gg(ew),gg(sp),dd2(ew)));
    if verbose: print(f"{label:34s} {len(names):3d} names | strategy (app engine) {g*100:5.1f}%/yr  maxDD {dd*100:4.0f}%  total {eq[-1]:5.2f}x  trades {r['total_trades']:3d} costs ${float(r['total_costs']):,.0f} | EW {gg(ew)*100:5.1f}%/yr dd {dd2(ew)*100:4.0f}% | SPY {gg(sp)*100:5.1f}%/yr dd {dd2(sp)*100:4.0f}%  [{time.time()-t:.0f}s]")
    u.dmask=dyn; u.cache={}
    return r

eras=[("2005-01-03","2018-12-31","2005-18"),("2019-01-02",None,"2019-26"),("2023-01-03",None,"2023-26"),("2025-01-02",None,"2025-26")]
print(f"{'variant':36s} | "+" | ".join(f"{e[2]:^22s}" for e in eras))
refs={}
for lab,pr in (("DEFAULT: top_n 3, L126, slope switch",{}),
               ("top_n 4",{"top_n":4}),("top_n 5",{"top_n":5}),
               ("top_n 3, lookback 63",{"lookback":63}),("top_n 3, lookback 189",{"lookback":189}),
               ("top_n 3, plain 200d switch",{"regime_mode":"ma"}),("top_n 3, no switch",{"benchmark":""})):
    cells=[]
    for st,en,tag in eras:
        era(st,en,lab,pr); r=out[-1]; refs[tag]=(r[4],r[5]); cells.append(f"{r[1]*100:5.1f}%/yr dd{r[2]*100:4.0f}%")
    print(f"{lab:36s} | "+" | ".join(f"{c:^22s}" for c in cells))
print(f"{'EW universe / SPY  (%/yr)':36s} | "+" | ".join(f"{refs[t][0]*100:5.1f}% / {refs[t][1]*100:5.1f}%".center(22) for _,_,t in eras))
