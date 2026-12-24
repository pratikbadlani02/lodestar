import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from decimal import Decimal
from app.services.backtester import BacktestEngine as E
R=DATA
bars={}
for f in ("bars.pkl","bars_extra.pkl","bars_final.pkl"): bars.update(pickle.load(open(R+f,"rb")))
CAP=Decimal(100000)
TR=["QBTS","IONQ","TSLA","PLTR","AMD","COIN","SOFI","RIVN"]; HO=["RGTI","QUBT","NVDA","SMCI","MARA","HOOD","AFRM","MU"]; FE=["SHOP","SNOW","DKNG","UPST","PLUG","ROKU","CVNA","ENPH","RIOT","CLSK","NET","DDOG"]
def m(params,S):
    out=[]
    for s in S:
        df=bars[s]
        for back in (0,365):
            end=df["time"].iloc[-1]-pd.Timedelta(days=back); st=end-pd.Timedelta(days=365); full=df[df["time"]<=end].reset_index(drop=True)
            out.append(float(E("dip_buy",params,CAP,0.0,2.0).run(s,full,eval_start=st)["total_return_pct"]))
    return np.mean(out),np.median(out),100*np.mean(np.array(out)>0)
print(f"{'rearm_bars':>11} {'max_hold':>8} | TRAIN mean | holdout | final exam (mean / median / %>0)")
rows=[]
for rb in (0,2,3,4,5,6,8,10):
    for mh in (0,5,7):
        t=m({"rearm_bars":rb,"max_hold_days":mh},TR); rows.append((t[0],rb,mh))
rows.sort(reverse=True)
for tr,rb,mh in rows[:8]:
    h=m({"rearm_bars":rb,"max_hold_days":mh},HO); f=m({"rearm_bars":rb,"max_hold_days":mh},FE)
    print(f"{rb:>11} {mh:>8} | {tr:10.1f} | {h[0]:7.1f} | {f[0]:6.1f} / {f[1]:5.1f} / {f[2]:3.0f}%")
print("\nchosen on TRAIN alone: rearm_bars=%d, max_hold_days=%d"%(rows[0][1],rows[0][2]))
