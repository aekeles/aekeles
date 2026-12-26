import pandas as pd, numpy as np
from multiprocessing import Pool
from kombo import *
from kombo2 import COST
def job(a):
    sym,(tf,htf,m)=a; d=load5(sym); T=build(d,tf,htf); T=T[T.kon>=1].reset_index(drop=True)
    return pd.DataFrame({x:evaluate(d,T,m,x,0,COST[sym]).g for x in(0,.01,.03,.05,.1,.15,.2)}).assign(sym=sym,tf=tf,t=T.t)
if __name__=="__main__":
    with Pool(4) as p: Q=pd.concat(p.map(job,[(s,t) for t in[("5min","1h",5),("15min","4h",15),("1h","1D",60)] for s in list(COST)[:5]],chunksize=1)).dropna()
    for x in(.01,.03,.05,.1,.15,.2):
        e=Q[x]-Q[0]; w=e.groupby([Q.sym,Q.t.dt.strftime("%G%V")]).sum(); n=len(e); t=w.sum()/(w.std()*len(w)**.5)
        print(x,f"fark {e.mean():+.3f} haftalik kume t={t:+.1f}","2024",round(e[Q.t<"2025"].mean(),3),"2025",round(e[(Q.t>="2025")&(Q.t<"2026")].mean(),3),"2026",round(e[Q.t>="2026"].mean(),3)," sembol:",e.groupby(Q.sym).mean().round(3).to_dict())
    print("brut 0:",round(Q[0].mean(),3),"brut .1:",round(Q[.1].mean(),3),"brut .01:",round(Q[.01].mean(),3))
