"""ICT + Drive (kondisyon) birlesik strateji motoru.
YON   : ust zaman dilimi kondisyonu (kapanisla kirilim, korunan dip/tepe, 2. kirilim = teyit)  [Drive]
KURULUM: likidite alimi (onceki dip/tepe, onceki gun, Asya) -> MSS kapanisi + FVG             [ICT]
GIRIS : FVG'ye donuste limit emir; hedef = karsi taraftaki alinmamis likidite, RR>=1
"""
import numpy as np, pandas as pd, zipfile, glob, os
from numba import njit
D=os.path.dirname(os.path.abspath(__file__))
def load5(sym):
    fr=[]
    for z in sorted(glob.glob(f"{D}/data5/{sym}-5m-*.zip")):
        with zipfile.ZipFile(z) as f: d=pd.read_csv(f.open(f.namelist()[0]),header=None,usecols=range(5))
        d[0]=np.where(d[0]>1e14,d[0]//1000,d[0]); fr.append(d)
    d=pd.concat(fr); d.columns=["t","open","high","low","close"]; d.index=pd.to_datetime(d.t,unit="ms",utc=True)
    d=d.drop(columns="t").astype(float).sort_index(); return d[~d.index.duplicated()]
def rs(d,r): return d.resample(r,label="left",closed="left").agg({"open":"first","high":"max","low":"min","close":"last"}).dropna()
@njit(cache=True)
def atr(h,l,c,n=14):
    a=np.empty(len(c)); a[0]=h[0]-l[0]
    for i in range(1,len(c)):
        tr=max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])); a[i]=a[i-1]+(tr-a[i-1])/n
    return a
@njit(cache=True)
def kondisyon(h,l,c,p=3):
    n=len(c); st=np.zeros(n,np.int64); d=0;cnt=0;prot=0.;PH=np.nan;PL=np.nan;iH=0;iL=0
    for i in range(2*p,n):
        j=i-p
        if h[j]==h[j-p:i+1].max(): PH=h[j];iH=j
        if l[j]==l[j-p:i+1].min(): PL=l[j];iL=j
        if d==1 and c[i]<prot: d=-1;cnt=1;prot=h[max(iH,0):i+1].max();PL=np.nan
        elif d==-1 and c[i]>prot: d=1;cnt=1;prot=l[max(iL,0):i+1].min();PH=np.nan
        elif c[i]>PH and d!=-1: cnt=cnt+1 if d==1 else 1; d=1; prot=l[iH:i+1].min(); PH=np.nan
        elif c[i]<PL and d!=1: cnt=cnt+1 if d==-1 else 1; d=-1; prot=h[iL:i+1].max(); PL=np.nan
        st[i]=d*min(cnt,2)
    return st
@njit(cache=True)
def signals(h,l,c,day,asia,p,W,minrr,ce):
    """yalniz LONG; short icin seri ters cevrilir. donus: i, giris, supurulen dip, hedef"""
    n=len(c); out=[]
    lows=np.full(40,np.nan); highs=np.full(60,np.nan); nl=0; nh=0
    pdl=np.nan;pdh=np.nan;dl=1e18;dh=-1e18;al=np.nan;ah=np.nan;cl=1e18;ch=-1e18
    sb=-1;sl=0.;ref=np.nan;lastPH=np.nan
    for i in range(2*p+2,n):
        if day[i]!=day[i-1]:
            pdl=dl;pdh=dh;dl=1e18;dh=-1e18
            lows[nl%40]=pdl;nl+=1;highs[nh%60]=pdh;nh+=1
        dl=min(dl,l[i]);dh=max(dh,h[i])
        if asia[i]: cl=min(cl,l[i]);ch=max(ch,h[i])
        elif asia[i-1]:
            lows[nl%40]=cl;nl+=1;highs[nh%60]=ch;nh+=1;cl=1e18;ch=-1e18
        j=i-p
        if h[j]==h[j-p:i+1].max(): highs[nh%60]=h[j];nh+=1
        if l[j]==l[j-p:i+1].min(): lows[nl%40]=l[j];nl+=1
        k=i-2
        if h[k]==h[k-2:i+1].max(): lastPH=h[k]
        for q in range(60):
            if h[i]>=highs[q]: highs[q]=np.nan
        sw=False
        for q in range(40):
            if l[i]<lows[q]: lows[q]=np.nan; sw=True
        if sw:
            if sb<0 or i-sb>W: ref=lastPH
            sb=i; sl=l[i] if (sl==0. or True) else sl
        if sb>=0:
            if l[i]<sl: sl=l[i]; sb=i
            if i-sb>W: sb=-1; continue
            if i>sb and c[i]>ref:
                e=np.nan
                for q in range(i,sb,-1):
                    if q-2>=sb-1 and l[q]>h[q-2]:
                        e=(l[q]+h[q-2])/2 if ce else l[q]; break
                if e==e and e>sl:
                    e=min(e,c[i]); t=np.inf
                    for q in range(60):
                        if highs[q]>e and (highs[q]-e)>=minrr*(e-sl) and highs[q]>h[i] and highs[q]<t: t=highs[q]
                    if t<1e17: out.append((i,e,sl,t))
                    sb=-1
    return out
@njit(cache=True)
def sim(o,h,l,c,s,e,sl,tp,valid,hold,market):
    """LONG. ayni mumda stop once. donus: sonuc fiyati, giris idx, cikis idx, tip(0 dolmadi,1 tp,2 sl,3 sure)"""
    n=len(c); f=-1
    if market:
        if s>=n: return 0.,-1,-1,0
        f=s
    else:
        for k in range(s,min(s+valid,n)):
            if l[k]<=e: f=k;break
            if h[k]>=tp: return 0.,-1,-1,0
        if f<0: return 0.,-1,-1,0
    for k in range(f,min(f+hold,n)):
        if l[k]<=sl: return (min(sl,o[k]) if k>f else sl),f,k,2
        if h[k]>=tp and k>f: return tp,f,k,1
    k=min(f+hold,n)-1
    return c[k],f,k,3
@njit(cache=True)
def after_stop(h,l,k,sl,tp,r,hold):
    """stop sonrasi: hedefe mi gitti (1) yoksa 1R daha mi dustu (0); -1 belirsiz"""
    for q in range(k,min(k+hold,len(h))):
        if l[q]<=sl-r: return 0
        if h[q]>=tp and q>k: return 1
    return -1
def build(d5,tf,htf,p=3,W=20,minrr=1.0,ce=False,base="5min"):
    """tum sinyaller (long+short), kendi yonunde cevrilmis fiyatlarla"""
    d=rs(d5,tf) if tf!=base else d5; H=rs(d5,htf); x={k:d[k].values for k in("open","high","low","close")}
    a=atr(x["high"],x["low"],x["close"]); st=kondisyon(H.high.values,H.low.values,H.close.values)
    end=d.index+pd.Timedelta(tf); hi=H.index+pd.Timedelta(htf)
    kk=np.searchsorted(hi.values,end.values,side="right")-1; S=np.where(kk>=0,st[np.maximum(kk,0)],0)
    ny=d.index.tz_convert("America/New_York"); hr=ny.hour.values; asia=(hr>=20)|(hr<0); day=ny.normalize().asi8
    kz=((hr>=2)&(hr<5))|((hr>=7)&(hr<11))
    pos=np.searchsorted(d5.index.values,end.values,side="left"); R=[]
    for s in (1,-1):
        h,l,c=(x["high"],x["low"],x["close"]) if s>0 else (-x["low"],-x["high"],-x["close"])
        for i,e,sl,t in signals(h,l,c,day,asia,p,W,minrr,ce): R.append((d.index[i],i,pos[i],s,e,sl,t,a[i],S[i]*s,kz[i]))
    return pd.DataFrame(R,columns="t i pos s e sl tp atr kon kz".split()).sort_values("pos").reset_index(drop=True)
def evaluate(d5,T,tfm,slb,tpb,cost,base=5,placebo=0,seed=0):
    o,h,l,c=[d5[k].values for k in("open","high","low","close")]; P={1:(o,h,l,c),-1:(-o,-l,-h,-c)}
    mult=tfm//base; valid=20*mult; hold=200*mult; rng=np.random.default_rng(seed); out=[]
    for r in T.itertuples():
        O,H,L,C=P[r.s]; sl=r.sl-slb*r.atr; tp=r.tp-tpb*r.atr
        if tp<=r.e: out.append((np.nan,)*6); continue
        x,f,k,ty=sim(O,H,L,C,r.pos,r.e,sl,tp,valid,hold,False)
        if ty==0: out.append((np.nan,)*6); continue
        R=r.e-sl; g=(x-r.e)/R; cs=cost*abs(r.e)/R; ast=np.nan
        if ty==2: ast=after_stop(H,L,k,sl,tp,R,hold)
        pl=np.nan
        if placebo:
            z=[]
            for q in rng.integers(300,len(C)-hold-1,placebo):
                sc=1.0*abs(C[q])/abs(r.e); z.append((sim(O,H,L,C,q,0.,O[q]-R*sc,O[q]+(tp-r.e)*sc,0,hold,True)[0]-O[q])/(R*sc))
            pl=np.mean(z)
        out.append((g,g-cs,f,k,ty if ast!=1 else 2.5,pl))
    return pd.concat([T,pd.DataFrame(out,columns="g net f k ty pl".split())],axis=1)
