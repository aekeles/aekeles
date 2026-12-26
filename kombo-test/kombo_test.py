#!/usr/bin/env python3
"""ICT + kondisyon birlesik strateji: kagit (sanal para) testi. Gercek emir ACMAZ.

Her sinyalde uc sonuc yan yana tutulur:
  A  strateji: stop likiditenin 0.10 ATR altinda, TP hedefin 0.10 ATR onunde
  B  ayni islem, paysiz: stop tam dipte, TP tam hedefte
  C  yazi tura: ayni an, ayni mesafeler, rastgele yon
"""
import argparse, csv, json, os, random, sys, time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

from kombo_motor import atr, kondisyon, signals

HOME = Path(os.environ.get("KOMBO_DIR", Path.home() / ".local/share/kombo-test"))
STATE = HOME / "islemler.json"
TR = ZoneInfo("Europe/Istanbul")
KASA, RISK = 10_000, 0.001              # sanal kasa, islem basina %0.10
PAY = 0.10                              # stop ve TP payi (ATR carpani)
SAAT_OZET = 21
# ad: (kaynak, kod, gidis-donus masraf [oran], veri gecikme payi dk)
SEMBOL = {
    "BTC": ("bin", "BTCUSDT", .0010, 0), "ETH": ("bin", "ETHUSDT", .0010, 0), "SOL": ("bin", "SOLUSDT", .0010, 0),
    "EURUSD": ("yah", "EURUSD=X", .00009, 5), "GBPUSD": ("yah", "GBPUSD=X", .00010, 5),
    "USDJPY": ("yah", "USDJPY=X", .00008, 5), "AUDUSD": ("yah", "AUDUSD=X", .00015, 5),
    "US30": ("yah", "YM=F", .00010, 20), "GUMUS": ("yah", "SI=F", .00060, 20), "ALTIN": ("yah", "GC=F", .00012, 20),
}
DK = {"15m": 15, "1h": 60, "4h": 240, "1d": 1440}
PLAN = [("15m", "4h"), ("1h", "1d")]    # (giris, yon)
GECERLI, TUT = 20, 200                  # emir gecerliligi / en uzun tutma (giris mumu sayisi)
KOL = ["open", "high", "low", "close"]


def binance(kod, tf, adet):
    son, parca = None, []
    while adet > 0:
        p = {"symbol": kod, "interval": tf, "limit": min(1000, adet)}
        if son:
            p["endTime"] = son - 1
        r = requests.get("https://data-api.binance.vision/api/v3/klines", params=p, timeout=20)
        r.raise_for_status()
        j = r.json()
        if not j:
            break
        parca = j + parca
        son, adet = j[0][0], adet - len(j)
    d = pd.DataFrame([x[:5] for x in parca], columns=["t"] + KOL).astype(float)
    d.index = pd.to_datetime(d.t, unit="ms", utc=True)
    return d[KOL]


def yahoo(kod, tf):
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{kod}",
                     params={"interval": tf, "range": "58d" if tf == "15m" else "720d"},
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    j = r.json()["chart"]["result"][0]
    q = j["indicators"]["quote"][0]
    d = pd.DataFrame({k: q[k] for k in KOL}, index=pd.to_datetime(j["timestamp"], unit="s", utc=True)).dropna()
    return d[(d.high >= d.low) & (d.high > 0)]


def yeniden(d, tf):
    return d.resample(f"{DK[tf]}min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def veri(ad, simdi):
    kay, kod, _, gec = SEMBOL[ad]
    if kay == "bin":
        v = {"15m": binance(kod, "15m", 2000), "1h": binance(kod, "1h", 1000),
             "4h": binance(kod, "4h", 500), "1d": binance(kod, "1d", 300)}
    else:
        v = {"15m": yahoo(kod, "15m"), "1h": yahoo(kod, "1h")}
        v["4h"], v["1d"] = yeniden(v["1h"], "4h"), yeniden(v["1h"], "1d")
    sinir = simdi - pd.Timedelta(minutes=gec)
    # yalnizca kapanmis mumlar
    return {k: d[~d.index.duplicated()][lambda x, k=k: x.index + pd.Timedelta(minutes=DK[k]) <= sinir] for k, d in v.items()}


def sinyaller(v, tf, htf):
    d, H = v[tf], v[htf]
    o, h, l, c = (d[k].values.astype(float) for k in KOL)
    a = atr(h, l, c)
    st = kondisyon(H.high.values.astype(float), H.low.values.astype(float), H.close.values.astype(float))
    son = d.index + pd.Timedelta(minutes=DK[tf])
    kk = np.searchsorted((H.index + pd.Timedelta(minutes=DK[htf])).values, son.values, side="right") - 1
    S = np.where(kk >= 0, st[np.maximum(kk, 0)], 0)
    ny = d.index.tz_convert("America/New_York")
    asya, gun = ny.hour.values >= 20, ny.normalize().asi8
    for yon in (1, -1):
        hh, ll, cc = (h, l, c) if yon > 0 else (-l, -h, -c)
        for i, e, sl, t in signals(hh, ll, cc, gun, asya, 3, 20, 1.0, False):
            if S[i] * yon >= 1:
                yield son[i], yon, e, sl, t, a[i], int(S[i] * yon)


def izle(P, bas, e, sl, tp, mult, piyasa):
    """P: isleme gore cevrilmis (o,h,l,c). Ayni mumda ikisi de gorulurse stop sayilir."""
    o, h, l, c = P
    n, f = len(c), -1
    if piyasa:
        if bas >= n:
            return "bekliyor", None
        f, k0 = bas, o[bas]
        sl, tp, e = k0 - (e - sl), k0 + (tp - e), k0
    else:
        for k in range(bas, min(bas + GECERLI * mult, n)):
            if l[k] <= e:
                f = k
                break
            if h[k] >= tp:
                return "iptal", None
        if f < 0:
            return ("iptal" if n >= bas + GECERLI * mult else "bekliyor"), None
    for k in range(f, min(f + TUT * mult, n)):
        if l[k] <= sl:
            return "stop", ((min(sl, o[k]) if k > f else sl) - e) / (e - sl)
        if h[k] >= tp and k > f:
            return "tp", (tp - e) / (e - sl)
    if n >= f + TUT * mult:
        return "sure", (c[f + TUT * mult - 1] - e) / (e - sl)
    return "acik", (c[-1] - e) / (e - sl)


def guncelle(isl, v, masraf):
    d = v["15m"]
    x = [d[k].values.astype(float) for k in KOL]
    P = {1: x, -1: [-x[0], -x[2], -x[1], -x[3]]}
    bas = int(np.searchsorted(d.index.values, pd.Timestamp(isl["zaman"]).tz_convert(None).to_datetime64(), side="left"))
    if d.index[0] > pd.Timestamp(isl["zaman"]):
        return []                       # veri penceresi disinda kaldi
    mult, y, pay = DK[isl["tf"]] // 15, isl["yon"], PAY * isl["atr"]
    e, sl, tp = isl["e"], isl["sl"], isl["tp"]
    olay = []
    for ad, yy, a, b, piy in (("A", y, sl - pay, tp - pay, False), ("B", y, sl, tp, False), ("C", isl["yazi_tura"], sl - pay, tp - pay, True)):
        s = isl["sonuc"].get(ad, {"durum": "bekliyor"})
        if s["durum"] in ("tp", "stop", "sure", "iptal"):
            continue
        durum, r = izle(P[yy], bas, e, a, b, mult, piy)
        yeni = {"durum": durum}
        if r is not None:
            yeni["R"] = round(r - masraf * abs(e) / (e - a), 3)
        if ad == "A" and durum != s["durum"]:
            olay.append((s["durum"], durum, yeni.get("R")))
        isl["sonuc"][ad] = yeni
    return olay


def telegram(metin):
    """Mevcut FVG botunun send_telegram fonksiyonunu kullanir; token bu dosyaya yazilmaz."""
    yol = Path(os.environ.get("FVG_DIR", Path.home() / ".local/share/fvg-alert"))
    try:
        sys.path.insert(0, str(yol))
        from fvg_alert import send_telegram
        send_telegram(metin)
    except Exception as x:
        print("Telegram gonderilemedi:", type(x).__name__)


def fiyat(p):
    p = abs(p)
    return f"{p:,.5f}" if p < 10 else f"{p:,.2f}"


def ozet(isl):
    bit = ("tp", "stop", "sure")
    out = []
    for ad, ism in (("A", "Strateji"), ("B", "Paysız stop"), ("C", "Yazı tura")):
        R = [i["sonuc"][ad]["R"] for i in isl if i["sonuc"].get(ad, {}).get("durum") in bit]
        if R:
            out.append(f"{ism}: {len(R)} işlem, isabet %{100 * sum(r > 0 for r in R) / len(R):.0f}, "
                       f"işlem başına {sum(R) / len(R):+.2f}R, toplam {sum(R) * KASA * RISK:+.0f}$")
        else:
            out.append(f"{ism}: kapanan işlem yok")
    acik = sum(i["sonuc"].get("A", {}).get("durum") == "acik" for i in isl)
    return "\n".join(out + [f"Açık işlem: {acik}"])


def kaydet(D):
    HOME.mkdir(parents=True, exist_ok=True)
    g = STATE.with_suffix(".tmp")
    g.write_text(json.dumps(D, ensure_ascii=False, indent=1))
    g.replace(STATE)
    with open(HOME / "islemler.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow("zaman sembol tf yon giris dip hedef kondisyon A_durum A_R B_durum B_R C_durum C_R".split())
        for i in D["islemler"]:
            s = i["sonuc"]
            w.writerow([i["zaman"], i["sembol"], i["tf"], "long" if i["yon"] > 0 else "short", abs(i["e"]), abs(i["sl"]), abs(i["tp"]), i["kon"]]
                       + [s.get(a, {}).get(k, "") for a in "ABC" for k in ("durum", "R")])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ozet", action="store_true", help="yalnizca sonuclari yaz")
    ap.add_argument("--geri", type=int, default=0, help="ilk calistirmada kac gun geriden baslasin")
    ap.add_argument("--sessiz", action="store_true", help="Telegram'a yazma")
    A = ap.parse_args()
    simdi = pd.Timestamp.now(tz="UTC")
    if STATE.exists():
        D = json.loads(STATE.read_text())
    else:
        D = {"baslangic": (simdi - pd.Timedelta(days=A.geri)).isoformat(), "islemler": [], "ozet_gun": "", "son": {}}
    if A.ozet:
        print("Başlangıç:", D["baslangic"][:16], "\n" + ozet(D["islemler"]))
        return
    var = {(i["sembol"], i["tf"], i["zaman"], i["yon"]) for i in D["islemler"]}
    mesaj, hata = [], []
    for ad, (_, _, masraf, _) in SEMBOL.items():
        try:
            v = veri(ad, simdi)
            for tf, htf in PLAN:
                # yalnizca son bakilan mumdan sonrakiler: veri penceresi kaydikca eski sinyal eklenmesin
                esik = pd.Timestamp(D["son"].get(f"{ad} {tf}", D["baslangic"]))
                for z, yon, e, sl, tp, a, kon in sinyaller(v, tf, htf):
                    k = (ad, tf, z.isoformat(), yon)
                    if z <= esik or k in var:
                        continue
                    var.add(k)
                    D["islemler"].append(dict(sembol=ad, tf=tf, zaman=k[2], yon=yon, e=float(e), sl=float(sl), tp=float(tp), atr=float(a), kon=kon,
                                              yazi_tura=random.Random("|".join(map(str, k))).choice((1, -1)), sonuc={}))
                D["son"][f"{ad} {tf}"] = max(esik, v[tf].index[-1] + pd.Timedelta(minutes=DK[tf])).isoformat()
            for i in D["islemler"]:
                if i["sembol"] != ad:
                    continue
                for once, durum, R in guncelle(i, v, masraf):
                    bas = f"{ad} {i['tf']} {'LONG' if i['yon'] > 0 else 'SHORT'}"
                    pay = PAY * i["atr"]
                    if once == "bekliyor" and durum != "iptal":
                        mesaj.append(f"🟢 {bas} açıldı\n   giriş {fiyat(i['e'])} | stop {fiyat(i['sl'] - pay)} | TP {fiyat(i['tp'] - pay)}")
                    if durum in ("tp", "stop", "sure"):
                        mesaj.append(f"{'✅' if R > 0 else '❌'} {bas} kapandı: {R:+.2f}R ({R * KASA * RISK:+.1f}$)")
        except Exception as x:
            hata.append(f"{ad}: {type(x).__name__}")
        time.sleep(0.3)
    yerel = simdi.tz_convert(TR)
    if yerel.hour >= SAAT_OZET and D["ozet_gun"] != str(yerel.date()):
        D["ozet_gun"] = str(yerel.date())
        mesaj.append("📊 Kombo test özeti\n" + ozet(D["islemler"]))
    kaydet(D)
    metin = "\n".join(mesaj)
    print(f"{yerel:%d.%m %H:%M} sinyal toplam {len(D['islemler'])}" + (f" | veri hatasi: {', '.join(hata)}" if hata else ""))
    if metin:
        print(metin)
        if not A.sessiz:
            telegram("🧪 KAĞIT TEST\n" + metin[-3500:])


if __name__ == "__main__":
    main()
