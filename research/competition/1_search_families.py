"""Search momentum / dip-buy / Donchian / trend-pullback families on a point-in-time liquid S&P universe and save every equity curve.
Usage: ... 1_search_families.py sp150   (or sp50)

Run from the repo root:  PYTHONPATH=. python research/competition/1_search_families.py
"""
import os, sys, itertools, time, pickle, numpy as np, pandas as pd
from sim import *
which=sys.argv[1]
if which.startswith("sp"):
    u=U(sp=True); u.set_liquidity(int(which[2:]))
else:
    u=U(); u.set_universe(which)
S0=260
metas=[]; eqs=[]
def add(name,fam,params,W):
    eq,turn,n=run(u,W,S0,u.T-1); metas.append(dict(name=name,fam=fam,**{f"p_{k}":v for k,v in params.items()},turn=turn)); eqs.append(eq.astype("float32"))
add("SPY","bench",{},w_hold(u,[u.spy])); add("EW","bench",{},w_equal_universe(u))
for L,S,N,R,reg,va in itertools.product([21,63,126,189,252],[0,5,21],[3,5,10,20],[5,21,63],[None,"spy200"],[False,True]):
    if S>=L: continue
    add(f"mom L{L} S{S} N{N} R{R} {reg} va{int(va)}","mom",dict(L=L,S=S,N=N,R=R,reg=reg,va=va),w_momentum(u,L,S,N,R,reg,vol_adj=va))
for win,ez,xz,mh,st,N in itertools.product([5,7,10,20],[1.0,1.5,2.0,2.5],[0.5,1.0],[5,10,20],[0,0.15],[5,10,20]):
    add(f"dip w{win} ez{ez} xz{xz} mh{mh} st{st} N{N}","dip",dict(win=win,ez=ez,xz=xz,mh=mh,st=st,N=N),w_dip(u,win,ez,xz,mh,st,N))
for nhi,nlo,N,reg in itertools.product([20,55,100],[10,20,50],[5,10,20],[None,"spy200"]):
    if nlo>=nhi: continue
    add(f"don hi{nhi} lo{nlo} N{N} {reg}","don",dict(nhi=nhi,nlo=nlo,N=N,reg=reg),w_donchian(u,nhi,nlo,N,regime=reg))
for L,K,win,ez,xz,mh,N,reg in itertools.product([63,126,252],[10,20,40],[5,10],[0.5,1.0,1.5],[0.0,0.5],[5,10,20],[3,5,10],[None,"spy200"]):
    add(f"tpull L{L} K{K} w{win} ez{ez} xz{xz} mh{mh} N{N} {reg}","tpull",dict(L=L,K=K,win=win,ez=ez,xz=xz,mh=mh,N=N,reg=reg),w_trendpull(u,L,K,win,ez,xz,mh,N,regime=reg))
pd.DataFrame(metas).to_pickle(D+f"meta2_{which}.pkl"); np.save(D+f"eq2_{which}.npy",np.vstack(eqs)); print(which,len(metas),"configs saved")
