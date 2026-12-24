import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, sys, time, warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from decimal import Decimal
from app.services.backtester import create_engine
from app.strategies.registry import STRATEGY_REGISTRY
from app.strategies.cross_sectional import CROSS_SECTIONAL_REGISTRY
from app.services.portfolio_backtester import PortfolioBacktestEngine
from app.services.options_backtester import OPTIONS_REGISTRY, OptionsBacktestEngine
from app.services.event_backtester import EVENT_REGISTRY, EventBacktestEngine
from app.services.mm_backtester import MM_REGISTRY, MarketMakingEngine
R=DATA
bars={}
for f in ("bars.pkl","bars_extra.pkl","bars_final.pkl"): bars.update(pickle.load(open(R+f,"rb")))
bars.pop("SPY",None)
CAP=Decimal(100000)
def window(df,days_back_end,length=365):
    end=df["time"].iloc[-1]-pd.Timedelta(days=days_back_end); start=end-pd.Timedelta(days=length)
    w=df[(df["time"]>start)&(df["time"]<=end)].reset_index(drop=True); return w
W={}
for s,df in bars.items():
    W[(s,"last")]=window(df,0); W[(s,"prior")]=window(df,365)
BH={k:(w["close"].iloc[-1]/w["open"].iloc[0]-1)*100 for k,w in W.items() if len(w)>60}
print(f"{len(BH)} windows | buy&hold mean {np.mean(list(BH.values())):.1f}% median {np.median(list(BH.values())):.1f}% | {100*np.mean(np.array(list(BH.values()))>0):.0f}% positive")
def summarize(name,kind,rets,trades):
    r=np.array(rets); b=np.array([BH[k] for k in keys_done]);
    return dict(name=name,kind=kind,mean=r.mean(),median=np.median(r),pos=100*np.mean(r>0),beat=100*np.mean(r>b),trades=np.mean(trades),worst=r.min(),n=len(r),edge=r.mean()-b.mean())
out=[]
only=sys.argv[1] if len(sys.argv)>1 else None
for name in STRATEGY_REGISTRY:
    t0=time.time(); rets=[]; trades=[]; keys_done=[]
    for k,w in W.items():
        if k not in BH: continue
        try:
            r=create_engine(strategy_type=name,params={},initial_capital=CAP).run(symbol=k[0],df=w); rets.append(float(r["total_return_pct"])); trades.append(r["total_trades"]); keys_done.append(k)
        except Exception as e: pass
    out.append(summarize(name,"single-symbol",rets,trades)); print(f"done {name} {time.time()-t0:.0f}s",flush=True)
for name in OPTIONS_REGISTRY:
    rets=[];trades=[];keys_done=[]
    for k,w in W.items():
        if k not in BH: continue
        try: r=OptionsBacktestEngine(name,{},CAP).run(k[0],w); rets.append(float(r["total_return_pct"])); trades.append(r["total_trades"]); keys_done.append(k)
        except Exception: pass
    out.append(summarize(name,"options (modelled)",rets,trades)); print("done",name,flush=True)
for name in MM_REGISTRY:
    rets=[];trades=[];keys_done=[]
    for k,w in W.items():
        if k not in BH: continue
        try: r=MarketMakingEngine(name,{},CAP).run(k[0],w); rets.append(float(r["total_return_pct"])); trades.append(r["total_trades"]); keys_done.append(k)
        except Exception: pass
    out.append(summarize(name,"synthetic sim",rets,trades)); print("done",name,flush=True)
# portfolio (cross-sectional) on the whole basket per year
def basket(tag):
    d={}
    for s,df in bars.items():
        w=W[(s,tag)]
        if len(w)>=50: d[s]=w
    return d
xs=[]
for name in CROSS_SECTIONAL_REGISTRY:
    row={"name":name}
    for tag in ("last","prior"):
        try:
            r=PortfolioBacktestEngine(name,{},CAP).run(basket(tag)); row[tag]=float(r["total_return_pct"]); row[tag+"_trades"]=r["total_trades"]
        except Exception as e: row[tag]=None
    xs.append(row)
pickle.dump((out,xs,BH),open(R+"eval_existing.pkl","wb"))
print(f"\n{'strategy':24}{'kind':20}{'mean%':>7}{'median%':>8}{'%>0':>5}{'beatB&H%':>9}{'edge vs B&H':>12}{'trd':>5}{'worst':>7}{'n':>4}")
for o in sorted(out,key=lambda x:-x['mean']):
    print(f"{o['name']:24}{o['kind']:20}{o['mean']:7.1f}{o['median']:8.1f}{o['pos']:5.0f}{o['beat']:9.0f}{o['edge']:12.1f}{o['trades']:5.0f}{o['worst']:7.0f}{o['n']:4d}")
print("\ncross-sectional (whole 28-stock basket; last year / prior year):")
for r in xs: print(f"  {r['name']:24} last {r['last'] if r['last'] is None else round(r['last'],1)}  prior {r['prior'] if r['prior'] is None else round(r['prior'],1)}")
