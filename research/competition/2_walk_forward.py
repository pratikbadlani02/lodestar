"""Walk-forward selection: each year pick the best config using only earlier data, then trade it.

Run from the repo root (after 1_search_families.py sp150):  PYTHONPATH=. python research/competition/2_walk_forward.py sp150
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf_lib import *

import sys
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
