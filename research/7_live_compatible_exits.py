import os
DATA = os.path.join(os.environ.get("DIP_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")), "")
os.makedirs(DATA, exist_ok=True)
import pickle, copy
import numpy as np, pandas as pd
import engine as disco
from engine import *
bars=pickle.load(open(DATA+"bars.pkl","rb")); bars.update(pickle.load(open(DATA+"bars_extra.pkl","rb"))); bars.update(pickle.load(open(DATA+"bars_final.pkl","rb")))
D={s:Data(b) for s,b in bars.items()}
def wins(s):
    d=D[s]; a=d.idx_from(pd.Timestamp(d.t[-1])-pd.Timedelta(days=365)); b=d.idx_from(pd.Timestamp(d.t[a])-pd.Timedelta(days=365))
    return [(s,"last",d,a,d.n-1),(s,"prior",d,b,a-1)]
TR=[w for s in ["QBTS","IONQ","TSLA","PLTR","AMD","COIN","SOFI","RIVN"] for w in wins(s)]
HO=[w for s in ["RGTI","QUBT","NVDA","SMCI","MARA","HOOD","AFRM","MU"] for w in wins(s)]
FE=[w for s in ["SHOP","SNOW","DKNG","UPST","PLUG","ROKU","CVNA","ENPH","RIOT","CLSK","NET","DDOG"] for w in wins(s)]
BH=lambda W:np.mean([(t[2].c[t[4]]/t[2].o[t[3]]-1)*100 for t in W])
m=lambda g,W: np.mean([simulate(t[2],g,t[3],t[4])["ret"] for t in W])
rule=dict(fam="zrev",p=dict(n=7,k=1.175,ex=1.0))
base=dict(r1=rule,r2=None,mode="long",stop=0,trail=False,tp=0,maxhold=0,cooldown=0,sizing="full",vt=1.0)
B=dict(base,stop=6,trail=True,maxhold=5,cooldown=3)   # the research candidate (ATR trail 6x, 5 bars, cooldown 3)
print(f"buy&hold mean: train {BH(TR):.1f}  holdout {BH(HO):.1f}  final-exam {BH(FE):.1f}")
print(f"research B (ATR trail, 5 bars, cooldown 3):          train {m(B,TR):6.1f}  holdout {m(B,HO):6.1f}  final {m(B,FE):6.1f}")
rows=[]
for trail in (0,0.10,0.15,0.20,0.25,0.30,0.40):
    for mhd in (0,5,7,10,14):
        g=dict(base,trail_pct=trail,maxhold_days=mhd); rows.append((m(g,TR),trail,mhd))
rows.sort(reverse=True)
print("\nlive-compatible exits (percent trailing stop, calendar-day max hold), ranked by TRAIN mean return only:")
for tr_,trail,mhd in rows[:8]:
    g=dict(base,trail_pct=trail,maxhold_days=mhd); print(f"  trail {int(trail*100):>2}%  max-hold {mhd:>2}d : train {tr_:6.1f} | holdout {m(g,HO):6.1f} | final exam {m(g,FE):6.1f}")
tr_,trail,mhd=rows[0]; best=dict(base,trail_pct=trail,maxhold_days=mhd)
print(f"\nchosen on train alone: trail {int(trail*100)}%, max hold {mhd} calendar days")
print("ablation on the chosen config (train / holdout / final):")
for name,g in (("chosen",best),("no max-hold",dict(best,maxhold_days=0)),("no trailing stop",dict(best,trail_pct=0)),("no exits at all (signal exit only)",dict(base,trail_pct=0,maxhold_days=0))):
    print(f"  {name:36} {m(g,TR):6.1f} / {m(g,HO):6.1f} / {m(g,FE):6.1f}")
pickle.dump(best,open(DATA+"G_best.pkl","wb"))
print("\nchosen config details per-window stats on final exam:")
rs=[simulate(t[2],best,t[3],t[4]) for t in FE]; r=np.array([x["ret"] for x in rs])
print(f"  mean {r.mean():.1f}%  median {np.median(r):.1f}%  %>0 {100*np.mean(r>0):.0f}%  worst {r.min():.0f}%  avg trades {np.mean([x['trades'] for x in rs]):.0f}  avg DD {np.mean([x['dd'] for x in rs]):.0f}%")
