import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from sim import *
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","data","competition")+os.sep
dates=pd.read_pickle(D+"bars_sp.pkl")["SPY"].index
def idx(d): return int(dates.searchsorted(pd.Timestamp(d)))
SEL0=idx("2018-07-02")
def yr(eq,y):
    a=idx(f"{y}-01-01"); b=idx(f"{y+1}-01-01")-1 if y<2026 else len(dates)-1
    return eq[:,b]/eq[:,a-1]-1
def seltotal(eq,y):  # total return over selection window
    a=SEL0; b=idx(f"{y}-01-01")-1; return eq[:,b]/eq[:,a-1]-1
def selmed12(eq,y,win=252,step=21):
    b=idx(f"{y}-01-01")-1; out=[]
    st=list(range(SEL0,b-win,step)); 
    R=np.stack([eq[:,s+win]/eq[:,s-1]-1 for s in st],1); return np.nanmedian(R,1)
def selsharpe(eq,y):
    a=SEL0; b=idx(f"{y}-01-01")-1; x=eq[:,a-1:b+1]; r=np.diff(x,axis=1)/x[:,:-1]; return np.nanmean(r,1)/np.nanstd(r,1)
YEARS=list(range(2021,2027))
def walk(which,fam=None,crit="med12",N=1):
    meta=pd.read_pickle(D+f"meta2_{which}.pkl"); eq=np.load(D+f"eq2_{which}.npy").astype("float64")
    m=(meta.fam==fam) if fam else (meta.fam!="bench")
    ids=np.where(m)[0]; out=[]
    for y in YEARS:
        e=eq[ids]; sc={"med12":selmed12,"total":seltotal,"sharpe":selsharpe}[crit](e,y)
        sc=np.where(np.isfinite(sc),sc,-9); top=np.argsort(-sc)[:N]; r=yr(e,y)
        out.append((y,np.mean(r[top]),np.nanmean(r),np.nanmedian(r)))   # chosen, family-average config, family-median config
    return out
def bench(which,name):
    meta=pd.read_pickle(D+f"meta2_{which}.pkl"); eq=np.load(D+f"eq2_{which}.npy").astype("float64"); i=int(np.where(meta.name==name)[0][0])
    return [float(yr(eq[i:i+1],y)[0]) for y in YEARS]
if __name__=="__main__":
    for which in sys.argv[1:]:
        print("="*20,which); spy=bench(which,"SPY"); ew=bench(which,"EW")
        print(f"{'year':8s}"+"".join(f"{y:>8d}" for y in YEARS)+"   | compounded")
        comp=lambda r: np.prod(1+np.array(r))-1
        print(f"{'SPY':8s}"+"".join(f"{x*100:+7.0f}%" for x in spy)+f"   | {comp(spy)*100:+.0f}%")
        print(f"{'EW univ':8s}"+"".join(f"{x*100:+7.0f}%" for x in ew)+f"   | {comp(ew)*100:+.0f}%")
        for fam in ("mom","dip","don","tpull"):
            for crit in ("med12","total"):
                w=walk(which,fam,crit); ch=[x[1] for x in w]; av=[x[2] for x in w]
                print(f"{fam+'/'+crit:8s}"+"".join(f"{x*100:+7.0f}%" for x in ch)+f"   | {comp(ch)*100:+.0f}%   (avg config of family: {comp(av)*100:+.0f}%)")
