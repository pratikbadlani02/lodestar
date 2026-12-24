import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, importlib.util, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from decimal import Decimal
from app.services.backtester import BacktestEngine as New
spec=importlib.util.spec_from_file_location("bt_old","/tmp/backtester_old.py"); old=importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
R=DATA
bars={}
for f in ("bars.pkl","bars_extra.pkl","bars_final.pkl"): bars.update(pickle.load(open(R+f,"rb")))
CAP=Decimal(100000)
def win(df,back,length=365):
    end=df["time"].iloc[-1]-pd.Timedelta(days=back); st=end-pd.Timedelta(days=length); return df[(df["time"]>st)&(df["time"]<=end)].reset_index(drop=True)
# 1) regression: surviving strategies, exits off, no warm-up -> must be IDENTICAL to the old engine
bad=0; n=0
for strat in ("sma_crossover","rsi_mean_reversion","macd_crossover","supertrend","donchian_breakout","keltner_breakout"):
    for s in ("QBTS","AAPL" if "AAPL" in bars else "TSLA","NVDA","COIN","SHOP","MU"):
        if s not in bars: continue
        for back in (0,365):
            w=win(bars[s],back)
            a=old.BacktestEngine(strat,{},CAP,0.0,2.0).run(s,w); b=New(strat,{},CAP,0.0,2.0).run(s,w); n+=1
            same=(a["final_equity"]==b["final_equity"] and a["total_trades"]==b["total_trades"] and a["equity_curve"]==b["equity_curve"] and [t["pnl"] for t in a["trades"]]==[t["pnl"] for t in b["trades"]])
            if not same: bad+=1; print("MISMATCH",strat,s,back,a["total_return_pct"],b["total_return_pct"])
print(f"regression: {n} strategy×window runs compared to the previous engine → {n-bad} identical, {bad} different")

# 2) dip_buy through the app engine, with warm-up, on the FINAL-EXAM stocks (never used to build it)
FE=["SHOP","SNOW","DKNG","UPST","PLUG","ROKU","CVNA","ENPH","RIOT","CLSK","NET","DDOG"]
rets=[];bh=[];trades=[];dd=[]; rows=[]
for s in FE:
    df=bars[s]
    for back in (0,365):
        end=df["time"].iloc[-1]-pd.Timedelta(days=back); st=end-pd.Timedelta(days=365)
        full=df[df["time"]<=end].reset_index(drop=True)             # includes warm-up history
        res=New("dip_buy",{},CAP,0.0,2.0).run(s,full,eval_start=st)
        w=df[(df["time"]>st)&(df["time"]<=end)]
        rets.append(float(res["total_return_pct"])); trades.append(res["total_trades"]); dd.append(float(res["max_drawdown_pct"])); bh.append((w["close"].iloc[-1]/w["open"].iloc[0]-1)*100)
rets=np.array(rets); bh=np.array(bh)
print(f"\ndip_buy via the APP engine on the 12 untouched stocks × 2 years ({len(rets)} windows):")
print(f"  mean {rets.mean():.1f}%  median {np.median(rets):.1f}%  %>0 {100*np.mean(rets>0):.0f}%  worst {rets.min():.0f}%  avg trades {np.mean(trades):.0f}  avg max-DD {np.mean(dd):.0f}%")
print(f"  buy&hold mean {bh.mean():.1f}%  | beat B&H in {100*np.mean(rets>bh):.0f}% of windows")
print("  (research harness, same stocks, similar params: mean 15.0–15.9%)")
# exits actually fire?
res=New("dip_buy",{},CAP,0.0,2.0).run("MARA",bars["MARA"][bars["MARA"]["time"]<=bars["MARA"]["time"].iloc[-1]].reset_index(drop=True),eval_start=bars["MARA"]["time"].iloc[-1]-pd.Timedelta(days=365))
from collections import Counter
print("  exit reasons on MARA last year:",Counter(t["reason"].split(" (")[0].split(":")[0][:22] for t in res["trades"]).most_common(5))
