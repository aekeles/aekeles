import pandas as pd, numpy as np, pickle, sys
from multiprocessing import Pool
from kombo import *
COST={"BTCUSDT":.0010,"ETHUSDT":.0010,"SOLUSDT":.0010,"PAXGUSDT":.00012,"EURUSDT":.00010}
TF=[("5min","1h",5),("15min","4h",15),("1h","1D",60)]
def job(a):
    sym,(tf,htf,m),ce=a; d=load5(sym); T=build(d,tf,htf,ce=ce); E=evaluate(d,T,m,0,0,COST[sym],placebo=5); E["sym"]=sym;E["tf"]=tf;E["ce"]=ce; return E
if __name__=="__main__":
    J=[(s,t,ce) for t in TF for s in COST for ce in(False,True)]
    with Pool(4) as p: R=pd.concat(p.map(job,J,chunksize=1))
    R.to_pickle("kombo1.pkl"); R=R.dropna(subset=["g"]); R["oos"]=R.t>="2026-01-01"
    def pr(g): return pd.Series(dict(n=len(g),win=(g.g>0).mean(),rr=((g.tp-g.e)/(g.e-g.sl)).median(),g=g.g.mean(),pl=g.pl.mean(),t=(g.g.mean()-g.pl.mean())/(g.g.std()/len(g)**.5),net=g.net.mean(),netIS=g.net[~g.oos].mean(),netOOS=g.net[g.oos].mean(),stopsonraTP=(g.ty==2.5).sum()/max(((g.ty==2.5)|(g.ty==2)).sum(),1)))
    pd.set_option("display.width",200)
    for nm,f in (("filtresiz",R.kon>-9),("kondisyon yonu",R.kon>=1),("kondisyon teyitli",R.kon==2),("teyitli+killzone",(R.kon==2)&R.kz),("kondisyona ters",R.kon<0)):
        print("==",nm); print(R[f].groupby(["tf","ce"]).apply(pr,include_groups=False).round(3).to_string())
    print("== sembol, kondisyon yonu, ce=False"); print(R[(R.kon>=1)&~R.ce].groupby(["tf","sym"]).apply(pr,include_groups=False).round(3).to_string())
