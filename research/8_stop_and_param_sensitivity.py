import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle
import numpy as np, pandas as pd
from engine import *
bars=pickle.load(open(DATA+"bars.pkl","rb")); bars.update(pickle.load(open(DATA+"bars_extra.pkl","rb"))); bars.update(pickle.load(open(DATA+"bars_final.pkl","rb")))
D={s:Data(b) for s,b in bars.items()}
def wins(s):
    d=D[s]; a=d.idx_from(pd.Timestamp(d.t[-1])-pd.Timedelta(days=365)); b=d.idx_from(pd.Timestamp(d.t[a])-pd.Timedelta(days=365))
    return [(s,"last",d,a,d.n-1),(s,"prior",d,b,a-1)]
TR=[w for s in ["QBTS","IONQ","TSLA","PLTR","AMD","COIN","SOFI","RIVN"] for w in wins(s)]
HO=[w for s in ["RGTI","QUBT","NVDA","SMCI","MARA","HOOD","AFRM","MU"] for w in wins(s)]
FE=[w for s in ["SHOP","SNOW","DKNG","UPST","PLUG","ROKU","CVNA","ENPH","RIOT","CLSK","NET","DDOG"] for w in wins(s)]
ALL=TR+HO+FE
base=dict(r1=dict(fam="zrev",p=dict(n=7,k=1.175,ex=1.0)),r2=None,mode="long",stop=0,trail=False,tp=0,maxhold=0,cooldown=0,sizing="full",vt=1.0,maxhold_days=5)
def stats(g,W):
    rs=[simulate(t[2],g,t[3],t[4]) for t in W]; r=np.array([x["ret"] for x in rs]); return r.mean(),np.median(r),100*np.mean(r>0),r.min(),np.mean([x["dd"] for x in rs])
print(f"{'stop-loss':>10} | {'train':>6} {'hold':>6} {'final':>6} | all-56 windows: mean  median  %>0  worst  avgDD")
for sp in (0,0.08,0.10,0.15,0.20,0.25,0.35):
    g=dict(base,stop_pct=sp); a=stats(g,ALL)
    print(f"{('none' if not sp else f'{int(sp*100)}%'):>10} | {stats(g,TR)[0]:6.1f} {stats(g,HO)[0]:6.1f} {stats(g,FE)[0]:6.1f} | {a[0]:11.1f} {a[1]:7.1f} {a[2]:4.0f}% {a[3]:6.0f} {a[4]:6.1f}")
print("\nentry threshold sensitivity (n=7, ex=1.0, 5d hold, no stop): k →", end=" ")
for k in (0.8,1.0,1.175,1.4,1.7,2.0):
    g=dict(base,r1=dict(fam="zrev",p=dict(n=7,k=k,ex=1.0))); print(f"k={k}: {stats(g,HO+FE)[0]:.1f}%", end="  ")
print("\nwindow n sensitivity:", end=" ")
for n in (5,6,7,8,10,14):
    g=dict(base,r1=dict(fam="zrev",p=dict(n=n,k=1.175,ex=1.0))); print(f"n={n}: {stats(g,HO+FE)[0]:.1f}%", end="  ")
print()
