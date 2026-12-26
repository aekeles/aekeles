# Kullanici kurallariyla portfoy: 0.10 ATR stop payi, 0.10 ATR TP payi, islem basi %0.10 risk
import pandas as pd, numpy as np
R=pd.read_pickle("kombo2.pkl"); q=R[(R.slb==.1)&(R.tpb==.1)&(R.src=="bin")&R.tf.isin(["15min","1h"])].dropna(subset=["net"]).sort_values("t")
b=R[(R.slb==0)&(R.tpb==0)&(R.src=="bin")&R.tf.isin(["15min","1h"])].dropna(subset=["net"])
m=q.groupby(q.t.dt.strftime("%Y-%m")).net.agg(["size","sum"]); eq=q.net.cumsum()
print("35 ay, 5 enstruman; islem",len(q),"aylik",round(len(q)/35),"isabet",round((q.g>0).mean(),3),"brut",round(q.g.mean(),3),"net",round(q.net.mean(),3))
print("toplam % (risk 0.1)",round(q.net.sum()*.1,1),"en derin dusus %",round((eq.cummax()-eq).max()*.1,1),"artida ay",(m["sum"]>0).sum(),"/",len(m))
print("masrafsiz toplam %",round(q.g.sum()*.1,1),"| paysiz net",round(b.net.mean(),3),"brut",round(b.g.mean(),3))
print(q.groupby(["tf","sym"]).agg(n=("net","size"),brut=("g","mean"),net=("net","mean")).round(3))
print(q.groupby(q.t.dt.year).agg(n=("net","size"),brut=("g","mean"),net=("net","mean")).round(3))
