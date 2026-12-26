"""Strateji motoru: ICT kurulumu (likidite alimi -> MSS + FVG) ve Drive notlarindaki kondisyon yonu.

Geriye donuk testte kullanilan kodun aynisi. numba varsa hizli, yoksa saf Python calisir.
"""
import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(**_):
        return lambda f: f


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
