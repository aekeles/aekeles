#!/usr/bin/env python3
"""FVG botunun bulut surumu: GitHub Actions uzerinde calisir, bilgisayar gerekmez.

Forex (Yahoo), BTC (Binance), spot altin, Nasdaq 100 ve US30'un 1 saatlik mumlarinda FVG olusunca Telegram'a bildirir.
Mesaj sablonu, kill zone ve SuperTrend fvg_alert.py'den gelir.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from statistics import median

import requests

if not (os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")):
    print("::notice::TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID henuz eklenmemis, bot beklemede.")
    sys.exit(0)

from fvg_alert import (LOCAL, MIN_GAP_PCT, ST_MULT, ST_PERIOD, build_message, kill_zone,
                       load_state, save_state, send_telegram, supertrend)

# ad: (kaynak, kod, fiyat hanesi)
# "vadeli": mumlar vadeli kontrattan gelir, spot ile arasindaki fark olculup dusulur (bkz. fark_altin, fark_endeks)
SEMBOL = {
    "EUR/USD": ("yahoo", "EURUSD=X", 5),
    "GBP/USD": ("yahoo", "GBPUSD=X", 5),
    "USD/JPY": ("yahoo", "USDJPY=X", 3),
    "AUD/USD": ("yahoo", "AUDUSD=X", 5),
    "USD/CAD": ("yahoo", "USDCAD=X", 5),
    "BTC/USDT": ("binance", "BTCUSDT", 2),
    "XAU/USD": ("vadeli", "GC=F", 2),
    "NAS100": ("vadeli", "NQ=F", 2),
    "US30": ("vadeli", "YM=F", 2),
}
SAAT = 3600 * 1000
ENDEKS = {"NQ=F": "%5ENDX", "YM=F": "%5EDJI"}
GECIKME = {"vadeli": 20 * 60 * 1000}     # borsa verisi ~10 dk gecikmeli; mum tamamlanmadan bakma
ENGEC = 6 * SAAT        # GitHub gecikirse en cok 6 saat oncesine kadar kacan mumlara bak
HATA_SINIR = 8          # bu kadar ust uste hatada bir kez haber ver
RAPOR_SAATI = int(os.getenv("FVG_HEARTBEAT_HOUR", "9"))


def binance(kod):
    r = requests.get("https://data-api.binance.vision/api/v3/klines",
                     params={"symbol": kod, "interval": "1h", "limit": 200}, timeout=20)
    r.raise_for_status()
    return [[int(x[0])] + [float(v) for v in x[1:5]] for x in r.json()]


def yahoo_ham(kod, aralik, sure):
    for i, sunucu in enumerate(("query1", "query2", "query1")):
        try:
            r = requests.get(f"https://{sunucu}.finance.yahoo.com/v8/finance/chart/{kod}",
                             params={"interval": aralik, "range": sure},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
            r.raise_for_status()
            j = r.json()["chart"]["result"][0]
            break
        except Exception:
            if i == 2:
                raise
            time.sleep(3)
    q = j["indicators"]["quote"][0]
    m = zip(j["timestamp"], q["open"], q["high"], q["low"], q["close"])
    return [[t * 1000, o, h, l, c] for t, o, h, l, c in m if None not in (o, h, l, c)]


def yahoo(kod):
    return [m for m in yahoo_ham(kod, "1h", "1mo") if m[0] % SAAT == 0]


def saatlik(m5):
    """5 dk mumlardan saat basina hizali 1 saatlik mum (Yahoo yarim gunlerde 1s mumlari kaydiriyor)"""
    out = []
    for t, o, h, l, c in m5:
        s = t - t % SAAT
        if out and out[-1][0] == s:
            out[-1][2:] = [max(out[-1][2], h), min(out[-1][3], l), c]
        else:
            out.append([s, o, h, l, c])
    return out


def fark_endeks(m5, endeks):
    """vadeli - endeks: son seansin ayni andaki kapanislari"""
    e = {m[0]: m[4] for m in yahoo_ham(endeks, "5m", "5d")}
    f = [m[4] - e[m[0]] for m in m5 if m[0] in e][-78:]
    return median(f)


def spot_altin():
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", timeout=15)
        r.raise_for_status()
        return float(r.json()["price"])
    except Exception:
        r = requests.get("https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/XAU/USD", timeout=15)
        r.raise_for_status()
        q = r.json()[0]["spreadProfilePrices"][0]
        return (q["bid"] + q["ask"]) / 2


def fark_altin(m5, durum, simdi):
    """vadeli - spot: her calismada spot fiyat not edilir, vadeli verisi gelince ayni ana ait fark alinir"""
    try:
        durum["altin"] = (durum.get("altin", []) + [[simdi, spot_altin()]])[-12:]
    except Exception as e:
        print("spot altin alinamadi:", type(e).__name__)
    son = m5[-1][0] + 300_000
    f = []
    for t, spot in durum.get("altin", []):
        if t <= son or simdi - son > SAAT:               # vadeli verisi o ani kapsiyor ya da piyasa kapali
            f.append([m for m in m5 if m[0] <= t][-1][4] - spot)
    return median(f) if f else m5[-1][4] - durum["altin"][-1][1]


def vadeli(kod, durum, simdi):
    m5 = yahoo_ham(kod, "5m", "1mo")
    f = fark_altin(m5, durum, simdi) if kod == "GC=F" else fark_endeks(m5, ENDEKS[kod])
    if abs(f) > .03 * m5[-1][4]:
        raise ValueError("vadeli-spot farki anormal")
    print(f"{kod} vadeli-spot farki {f:.2f}")
    return [[m[0]] + [v - f for v in m[1:]] for m in saatlik(m5)]

def fvg(c1, c3):
    """(alt, ust, yukari_mi) ya da None"""
    if c1[2] < c3[3]:
        return c1[2], c3[3], True
    if c1[3] > c3[2]:
        return c3[2], c1[3], False
    return None


def kontrol(ad, durum, simdi):
    kaynak, kod, hane = SEMBOL[ad]
    ham = vadeli(kod, durum, simdi) if kaynak == "vadeli" else {"binance": binance, "yahoo": yahoo}[kaynak](kod)
    mum = [m for m in ham if m[0] + SAAT + GECIKME.get(kaynak, 0) <= simdi]      # yalniz kapanmis mumlar
    if len(mum) < 50:
        raise ValueError("yetersiz veri")
    son = durum["son"].get(ad, mum[-2][0])              # ilk calismada yalniz son mum
    for i in range(max(2, len(mum) - 48), len(mum)):
        c3 = mum[i]
        if c3[0] <= son or c3[0] + SAAT < simdi - ENGEC:
            continue
        g = fvg(mum[i - 2], c3)
        if g:
            bosluk = (g[1] - g[0]) / mum[i - 1][4] * 100
            if bosluk >= MIN_GAP_PCT:
                yon, cizgi = supertrend(mum[:i + 1], ST_PERIOD, ST_MULT)
                send_telegram(build_message(g[2], g[0], g[1], bosluk, c3, c3[4],
                                            kill_zone(c3[0] + SAAT - 1), yon, cizgi, ad, hane))
                durum["fvg"] += 1
        durum["son"][ad] = c3[0]
        save_state(durum)
    return f"{mum[-1][4]:,.{hane}f}"


def main():
    now = datetime.now(timezone.utc)
    simdi = int(now.timestamp() * 1000)
    durum = {"son": {}, "hata": {}, "kontrol": 0, "fvg": 0, **load_state()}
    durum["kontrol"] += 1
    fiyat = {}
    for ad in SEMBOL:
        try:
            fiyat[ad] = kontrol(ad, durum, simdi)
            durum["hata"][ad] = 0
        except Exception as e:                          # adres/token gorunmesin diye yalniz hata turu
            durum["hata"][ad] = durum["hata"].get(ad, 0) + 1
            print(f"{ad}: {type(e).__name__} {getattr(getattr(e, 'response', None), 'status_code', '')}")
            if durum["hata"][ad] == HATA_SINIR:
                send_telegram(f"⚠️ {ad} verisi alınamıyor, bu paritede bildirim gelmeyebilir.")
        save_state(durum)
    print("Fiyatlar:", fiyat)

    if os.getenv("FVG_DENEME") == "1":
        send_telegram("✅ Trade Asistan bulutta çalışıyor\n" +
                      "\n".join(f"{ad}: {fiyat.get(ad, 'veri alınamadı')}" for ad in SEMBOL))
    yerel = now.astimezone(LOCAL)
    gun = yerel.strftime("%Y-%m-%d")
    if yerel.hour >= RAPOR_SAATI and durum.get("rapor") != gun:
        send_telegram("🔄 Trade Asistan çalışıyor (bulut)\n"
                      f"Son rapordan beri {durum['kontrol']} kontrol, {durum['fvg']} FVG bildirimi.\n"
                      f"Sonraki rapor yarın {RAPOR_SAATI:02d}:00 sonrası. Gelmezse GitHub'daki botu kontrol et.")
        durum.update(rapor=gun, kontrol=0, fvg=0)
    save_state(durum)
    if not fiyat:
        sys.exit("Hicbir sembolden veri alinamadi")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        sys.exit(f"Hata: {type(e).__name__} {getattr(getattr(e, 'response', None), 'status_code', '')}")
