import pandas as pd, numpy as np
from multiprocessing import Pool
from kombo import *
from v16_bt import load_yahoo
R=pd.read_pickle("kombo2.pkl")
print("Eslestirilmis fark (brut R), stop payi x ATR vs 0; TP payi 0")
key=["src","tf","sym","pos","s"]
for tf in("5min","15min","1h","hepsi"):
    q=R[(R.tpb==0)&((R.tf==tf)|(tf=="hepsi"))]; b=q[q.slb==0].set_index(key).g; s=[]
    for x in(.1,.25,.5,1.):
        d=(q[q.slb==x].set_index(key).g-b).dropna(); s.append(f"{x}: {d.mean():+.3f} (t={d.mean()/(d.std()/len(d)**.5):+.1f})")
    print(tf,len(b.dropna())," | ".join(s))
C={"GC=F":lambda p:.4,"EURUSD=X":lambda p:1e-4,"GBPUSD=X":lambda p:1.3e-4,"SI=F":lambda p:.03,"PL=F":lambda p:2.,"HG=F":lambda p:.002,"CL=F":lambda p:.04,"NQ=F":lambda p:2.,"ES=F":lambda p:.6,"YM=F":lambda p:4.,"USDJPY=X":lambda p:.012}
def job(a):
    s,flt=a; d=load_yahoo(s,"1h"); T=build(d,"1h","1D",base="1h"); T=T[T.kon>=flt].reset_index(drop=True)
    E=evaluate(d,T,60,.25,.10,C[s](d.close.median())/d.close.median(),base=60,placebo=10); E["sym"]=s;E["flt"]=flt; return E
if __name__=="__main__":
    with Pool(4) as p: Q=pd.concat(p.map(job,[(s,f) for s in C for f in(1,-9)],chunksize=1)).dropna(subset=["g"])
    Q.to_pickle("kombo3.pkl")
    f=lambda g:pd.Series(dict(n=len(g),isabet=(g.g>0).mean(),brut=g.g.mean(),plasebo=g.pl.mean(),net=g.net.mean(),long=g.net[g.s>0].mean(),short=g.net[g.s<0].mean(),yari1=g.net.iloc[:len(g)//2].mean(),yari2=g.net.iloc[len(g)//2:].mean(),t=g.net.mean()/(g.net.std()/len(g)**.5)))
    pd.set_option("display.width",200)
    for flt in(1,-9):
        q=Q[Q.flt==flt]; print("\nfiltre",flt); print(q.groupby("sym",sort=False).apply(f,include_groups=False).round(3).to_string())
        g=["GC=F","EURUSD=X","GBPUSD=X"]
        print("ilk 3:",f(q[q.sym.isin(g)].sort_values("t")).round(3).to_dict()); print("gorulmemis 8:",f(q[~q.sym.isin(g)].sort_values("t")).round(3).to_dict())
