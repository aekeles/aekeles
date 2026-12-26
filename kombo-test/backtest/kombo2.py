import pandas as pd, numpy as np
from multiprocessing import Pool
from kombo import *
from v16_bt import load_yahoo
COST={"BTCUSDT":.0010,"ETHUSDT":.0010,"SOLUSDT":.0010,"PAXGUSDT":.00012,"EURUSDT":.00010,"GC=F":.00012,"EURUSD=X":.00009,"GBPUSD=X":.0001}
SL=[0,.1,.25,.5,1.,2.]; TP=[0,.1,.25,.5]
def job(a):
    sym,(tf,htf,m),src=a
    if src=="bin": d=load5(sym);b=5;bs="5min"
    elif m==60: d=load_yahoo(sym,"1h");b=60;bs="1h"
    else: d=load_yahoo(sym,"5m");b=5;bs="5min"
    T=build(d,tf,htf,base=bs); T=T[T.kon>=1].reset_index(drop=True); out=[]
    for s in SL:
        for t in TP:
            E=evaluate(d,T,m,s,t,COST[sym],base=b); E["slb"]=s;E["tpb"]=t;E["sym"]=sym;E["tf"]=tf;E["src"]=src; out.append(E)
    return pd.concat(out)
if __name__=="__main__":
    TF=[("5min","1h",5),("15min","4h",15),("1h","1D",60)]
    J=[(s,t,"bin") for t in TF for s in list(COST)[:5]]+[(s,t,"yah") for t in TF for s in list(COST)[5:]]
    with Pool(4) as p: R=pd.concat(p.map(job,J,chunksize=1))
    R.to_pickle("kombo2.pkl")
    ok=R.dropna(subset=["g"]); pd.set_option("display.width",200)
    for src in("bin","yah"):
        for tf in("5min","15min","1h"):
            q=ok[(ok.src==src)&(ok.tf==tf)]; b=q[(q.slb==0)&(q.tpb==0)]
            print(f"\n=== {src} {tf} n={len(b)}")
            for nm,f in(("brut R","g"),("net R","net")): print(nm);print(q.pivot_table(index="slb",columns="tpb",values=f).round(3).to_string())
            w=q.assign(w=q.g>0).pivot_table(index="slb",columns="tpb",values="w").round(3); print("isabet");print(w.to_string())
            st=b[b.ty.isin([2,2.5])]; rr=(st.tp-st.e)/(st.e-st.sl)
            print("stop sonrasi hedefe giden",round((st.ty==2.5).mean(),3),"rastgele beklenti",round((1/(rr+2)).mean(),3))
