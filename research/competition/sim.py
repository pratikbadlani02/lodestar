"""Fast vectorised long-only portfolio simulator for strategy search.

Decisions use data through close t; trades execute at the NEXT open, paying `cost` per unit of
traded notional (slippage + commission, per side). A target-weight row of NaN means "no trade, let
weights drift"; any other row rebalances to that target (cash = 1 - sum).
"""
import os, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","data","competition")+os.sep

class U:
    def __init__(self,sp=True):
        """sp=True: S&P 500 names 2017-06..now (bars_sp.pkl); sp="long": 2002..now (bars_long.pkl)."""
        bars=pickle.load(open(D+("bars_long.pkl" if sp=="long" else "bars_sp.pkl"),"rb"))
        self.region={x:("ETF" if x in ("SPY","QQQ","SHY") else "US") for x in bars}
        self.dmask=None
        cal=bars["SPY"].index
        syms=sorted(bars); self.syms=syms; self.dates=cal
        O=pd.DataFrame({s:bars[s]["open"].reindex(cal) for s in syms}); C=pd.DataFrame({s:bars[s]["close"].reindex(cal) for s in syms})
        V=pd.DataFrame({s:bars[s]["volume"].reindex(cal) for s in syms})
        # a symbol whose market was closed that day: carry the last close (flat day); before listing: NaN
        Cf=C.ffill()                      # exchange holidays (even 10-day ones) carry the last close
        for sy in syms:                   # ...but never past the end of a symbol's data
            last=bars[sy].index[-1]; Cf.loc[Cf.index>last+pd.Timedelta(days=7),sy]=np.nan
        Of=O.where(O.notna(), Cf)
        self.C=Cf.values; self.O=Of.where(Cf.notna()).values; self.T,self.N=self.C.shape
        self.Cdf=Cf; self.i={s:k for k,s in enumerate(syms)}
        self.spy=self.i["SPY"]
        self.valid=np.isfinite(self.C)&np.isfinite(self.O)
        self.age=np.cumsum(self.valid,axis=0)           # bars of history so far
        self.stock=np.array([self.region[s]!="ETF" for s in syms])
        self.cache={}
        self.mask=self.stock.copy()
        # names that were already large, established companies in early 2018 (no later-IPO / small-cap winners)
        late=set("TSLA AMD MU PLTR SHOP COIN UBER NOW PANW CRWD SNOW DDOG NET ENPH SMCI MRNA RIVN MARA NFLX AVGO".split())
        self.vol_raw=pd.DataFrame({x:bars[x]["volume"].reindex(cal) for x in syms}).fillna(0.0).values
        self.core=np.array([(self.region[x] not in ("ETF",)) and (x not in late) for x in syms])
    def set_universe(self,which):
        us=np.array([self.region[x]=="US" for x in self.syms])
        self.mask=(us&self.core) if which=="uscore" else us.copy()
    def getmask(self):
        if self.dmask is not None: return self.dmask
        return np.broadcast_to(self.mask[None,:],(self.T,self.N))
    def set_liquidity(self,top=150,w=60):
        """Point-in-time universe: at each date, the `top` US stocks by trailing average dollar volume."""
        dv=pd.DataFrame(np.where(self.valid,self.C*self.vol_raw,np.nan)).rolling(w,min_periods=w//2).mean()
        dv.iloc[:,~self.stock]=np.nan
        rk=dv.rank(axis=1,ascending=False); self.dmask=(rk<=top).values&self.valid; self.cache={}
    def idx(self,date): return int(self.dates.searchsorted(pd.Timestamp(date)))
    # ---- features (cached)
    def mom(self,L,S):
        k=("mom",L,S)
        if k not in self.cache:
            c=self.Cdf; self.cache[k]=(c.shift(S)/c.shift(L)-1).values
        return self.cache[k]
    def z(self,w):
        k=("z",w)
        if k not in self.cache:
            c=self.Cdf; m=c.rolling(w).mean(); s=c.rolling(w).std(); self.cache[k]=((c-m)/s).values
        return self.cache[k]
    def vol(self,w=60):
        k=("vol",w)
        if k not in self.cache: self.cache[k]=self.Cdf.pct_change().rolling(w).std().values*np.sqrt(252)
        return self.cache[k]
    def sma(self,w):
        k=("sma",w)
        if k not in self.cache: self.cache[k]=self.Cdf.rolling(w).mean().values
        return self.cache[k]
    def hi(self,w):
        k=("hi",w)
        if k not in self.cache: self.cache[k]=self.Cdf.rolling(w).max().shift(1).values
        return self.cache[k]
    def lo(self,w):
        k=("lo",w)
        if k not in self.cache: self.cache[k]=self.Cdf.rolling(w).min().shift(1).values
        return self.cache[k]

def run(u,W,s,e,cost=0.0010):
    """Equity curve (length T, nan outside [s,e]) holding during days s..e, decisions from W[t-1]."""
    O,C=u.O,u.C; N=u.N
    eq=np.full(u.T,np.nan); E=1.0; w=np.zeros(N); turn_sum=0.0; ntr=0
    Cp=np.where(np.isfinite(C),C,1.0); Op=np.where(np.isfinite(O),O,1.0)
    for t in range(max(s,1),e+1):
        gap=np.where(w>0,Op[t]/Cp[t-1]-1,0.0)
        g=float(w@gap); Eo=E*(1+g); wo=w*(1+gap)/(1+g) if (1+g)>0 else w
        tgt=W[t-1]
        if not np.isnan(tgt[0]):
            tr=np.abs(tgt-wo).sum(); Eo*=1-tr*cost; turn_sum+=tr; ntr+=int((np.abs(tgt-wo)>1e-9).sum()); wo=tgt
        intr=np.where(wo>0,Cp[t]/Op[t]-1,0.0)
        g2=float(wo@intr); E=Eo*(1+g2); w=wo*(1+intr)/(1+g2) if (1+g2)>0 else wo
        eq[t]=E
    return eq,turn_sum,ntr

def stats(eq,s,e):
    x=eq[s:e+1]; x=x[np.isfinite(x)]
    if len(x)<5: return dict(ret=np.nan,dd=np.nan,sharpe=np.nan)
    base=eq[s-1] if s>0 and np.isfinite(eq[s-1]) else 1.0
    r=np.diff(np.r_[base,x])/np.r_[base,x][:-1]
    dd=(x/np.maximum.accumulate(np.r_[base,x])[1:]-1).min()
    return dict(ret=x[-1]/base-1,dd=dd,sharpe=r.mean()/r.std()*np.sqrt(252) if r.std()>0 else 0)

def rolling(eq,s,e,win=252,step=21):
    """returns of every `win`-day window starting every `step` days inside [s,e]"""
    out=[]
    for a in range(s,e-win+1,step):
        b=a+win
        if np.isfinite(eq[b]) and np.isfinite(eq[a-1] if a>0 else 1.0): out.append(eq[b]/(eq[a-1] if a>0 and np.isfinite(eq[a-1]) else 1.0)-1)
    return np.array(out)

# ------------------------------------------------------------ strategy builders -> weight matrices
def w_momentum(u,L=126,S=5,N=5,R=21,regime=None,minage=300,stocks_only=True,vol_adj=False,start=0):
    T,Nn=u.T,u.N; W=np.full((T,Nn),np.nan)
    sc=u.mom(L,S)
    if vol_adj: sc=sc/np.where(u.vol(60)>0,u.vol(60),np.nan)
    elig=u.valid&(u.age>=minage)
    if stocks_only: elig=elig&u.getmask()
    spyc=u.C[:,u.spy]
    for t in range(max(start,L+S+1),T-1):
        if (t-start)%R: continue
        row=np.zeros(Nn)
        on=True
        if regime=="spy200": on=spyc[t]>u.sma(200)[t,u.spy]
        elif regime=="spy100": on=spyc[t]>u.sma(100)[t,u.spy]
        elif regime=="spy50": on=spyc[t]>u.sma(50)[t,u.spy]
        if on:
            s=np.where(elig[t],sc[t],-np.inf); s[~np.isfinite(s)]=-np.inf
            top=np.argsort(-s)[:N]; top=top[np.isfinite(s[top])&(s[top]>0 if regime or True else True)]
            if len(top): row[top]=1.0/N
        W[t]=row
    return W

def w_dip(u,win=7,ez=1.2,xz=1.0,maxhold=7,stop=0.25,N=10,rearm=6,minage=60,stocks_only=True,regime=None):
    T,Nn=u.T,u.N; W=np.full((T,Nn),np.nan)
    z=u.z(win); elig=u.valid&(u.age>=minage)
    if stocks_only: elig=elig&u.getmask()
    held=np.zeros(Nn,bool); entry=np.full(Nn,np.nan); days=np.zeros(Nn,int); sinceRec=np.full(Nn,99)
    spyc=u.C[:,u.spy]; sma=u.sma(200)[:,u.spy]
    for t in range(minage,T-1):
        changed=False
        zt=z[t]
        rec=np.isfinite(zt)&(zt>-xz)          # recovered
        sinceRec=np.where(rec,0,sinceRec+1)
        # exits
        for k in np.where(held)[0]:
            days[k]+=1
            ex=False
            if rec[k] or not elig[t,k]: ex=True
            elif days[k]>=maxhold: ex=True
            elif stop and u.C[t,k]<=entry[k]*(1-stop): ex=True
            if ex: held[k]=False; changed=True
        # entries
        ok=(regime is None) or (spyc[t]>sma[t] if regime=="spy200" else True)
        if ok and held.sum()<N:
            cand=np.where(elig[t]&np.isfinite(zt)&(zt<-ez)&(~held)&(sinceRec<=rearm))[0]
            if len(cand):
                cand=cand[np.argsort(zt[cand])][:N-int(held.sum())]
                for k in cand: held[k]=True; entry[k]=u.C[t,k]; days[k]=0
                changed=True
        if changed:
            row=np.zeros(Nn); row[held]=1.0/N; W[t]=row
    return W

def w_donchian(u,nhi=55,nlo=20,N=8,minage=120,stocks_only=True,regime=None,maxw=None):
    T,Nn=u.T,u.N; W=np.full((T,Nn),np.nan)
    hi,lo=u.hi(nhi),u.lo(nlo); elig=u.valid&(u.age>=max(minage,nhi+5))
    if stocks_only: elig=elig&u.getmask()
    held=np.zeros(Nn,bool); spyc=u.C[:,u.spy]; sma=u.sma(200)[:,u.spy]
    for t in range(nhi+5,T-1):
        c=u.C[t]; changed=False
        for k in np.where(held)[0]:
            if not elig[t,k] or c[k]<lo[t,k]: held[k]=False; changed=True
        ok=(regime is None) or (spyc[t]>sma[t])
        if ok and held.sum()<N:
            cand=np.where(elig[t]&np.isfinite(hi[t])&(c>hi[t])&(~held))[0]
            if len(cand):
                strength=c[cand]/hi[t][cand]-1; cand=cand[np.argsort(-strength)][:N-int(held.sum())]
                held[cand]=True; changed=True
        if not ok and held.any(): held[:]=False; changed=True
        if changed:
            row=np.zeros(Nn); row[held]=1.0/N; W[t]=row
    return W

def w_hold(u,idx_list):
    W=np.zeros((u.T,u.N)); W[:,idx_list]=1.0/len(idx_list); return W
def w_equal_universe(u,R=21,stocks_only=True):
    W=np.full((u.T,u.N),np.nan)
    for t in range(0,u.T-1,R):
        el=u.valid[t]&(u.age[t]>=60)&(u.getmask()[t] if stocks_only else True)
        row=np.zeros(u.N); 
        if el.sum(): row[el]=1.0/el.sum()
        W[t]=row
    return W

def w_trendpull(u,L=126,K=20,win=7,ez=1.0,xz=0.5,maxhold=10,N=5,minage=300,stocks_only=True,regime=None):
    """Buy short-term dips (z<-ez) in stocks that are in the top-K by L-day momentum; sell on recovery / max hold / momentum turning negative."""
    T,Nn=u.T,u.N; W=np.full((T,Nn),np.nan)
    z=u.z(win); mom=u.mom(L,5); elig=u.valid&(u.age>=minage)
    if stocks_only: elig=elig&u.getmask()
    held=np.zeros(Nn,bool); days=np.zeros(Nn,int); spyc=u.C[:,u.spy]; sma=u.sma(200)[:,u.spy]
    for t in range(max(minage,L+10),T-1):
        zt=z[t]; changed=False
        for k in np.where(held)[0]:
            days[k]+=1
            if (np.isfinite(zt[k]) and zt[k]>-xz) or days[k]>=maxhold or not elig[t,k] or not (mom[t,k]>0): held[k]=False; changed=True
        ok=(regime is None) or (spyc[t]>sma[t])
        if ok and held.sum()<N:
            m=np.where(elig[t]&np.isfinite(mom[t]),mom[t],-np.inf); top=np.argsort(-m)[:K]; top=top[m[top]>0]
            cand=[k for k in top if (not held[k]) and np.isfinite(zt[k]) and zt[k]<-ez]
            if cand:
                cand=sorted(cand,key=lambda k:-mom[t,k])[:N-int(held.sum())]
                for k in cand: held[k]=True; days[k]=0
                changed=True
        if changed:
            row=np.zeros(Nn); row[held]=1.0/N; W[t]=row
    return W


def combine(Ws):
    """Average several sleeves' target-weight matrices into one book (each sleeve keeps its last target)."""
    T,N=Ws[0].shape; out=np.full((T,N),np.nan); cur=[np.zeros(N) for _ in Ws]
    for t in range(T):
        ch=False
        for j,W in enumerate(Ws):
            if not np.isnan(W[t,0]): cur[j]=W[t]; ch=True
        if ch: out[t]=np.mean(cur,0)
    return out
