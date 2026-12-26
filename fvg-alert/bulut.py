#!/usr/bin/env python3
"""FVG botunun bulut surumu: GitHub Actions uzerinde calisir, bilgisayar gerekmez.

Yedi forex majorunun (Yahoo) 1 saatlik mumlarinda FVG olusunca Telegram'a bildirir.
Mesaj sablonu, kill zone ve SuperTrend fvg_alert.py'den gelir.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

if not (os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")):
    print("::notice::TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID henuz eklenmemis, bot beklemede.")
    sys.exit(0)

from fvg_alert import (LOCAL, MIN_GAP_PCT, ST_MULT, ST_PERIOD, build_message, kill_zone,
                       load_state, save_state, send_telegram, supertrend)

# ad: (kaynak, kod, fiyat hanesi)
SEMBOL = {
    # "BTC/USDT": ("binance", "BTCUSDT", 2),   # kapali; acmak icin bastaki # silinir
    "EUR/USD": ("yahoo", "EURUSD=X", 5),
    "GBP/USD": ("yahoo", "GBPUSD=X", 5),
    "USD/JPY": ("yahoo", "USDJPY=X", 3),
    "USD/CHF": ("yahoo", "USDCHF=X", 5),
    "AUD/USD": ("yahoo", "AUDUSD=X", 5),
    "USD/CAD": ("yahoo", "USDCAD=X", 5),
    "NZD/USD": ("yahoo", "NZDUSD=X", 5),
}
SAAT = 3600 * 1000
ENGEC = 6 * SAAT        # GitHub gecikirse en cok 6 saat oncesine kadar kacan mumlara bak
HATA_SINIR = 8          # bu kadar ust uste hatada bir kez haber ver
RAPOR_SAATI = int(os.getenv("FVG_HEARTBEAT_HOUR", "9"))


def binance(kod):
    r = requests.get("https://data-api.binance.vision/api/v3/klines",
                     params={"symbol": kod, "interval": "1h", "limit": 200}, timeout=20)
    r.raise_for_status()
    return [[int(x[0])] + [float(v) for v in x[1:5]] for x in r.json()]


def yahoo(kod):
    for i, sunucu in enumerate(("query1", "query2", "query1")):
        try:
            r = requests.get(f"https://{sunucu}.finance.yahoo.com/v8/finance/chart/{kod}",
                             params={"interval": "1h", "range": "1mo"},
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
    return [[t * 1000, o, h, l, c] for t, o, h, l, c in m if t % 3600 == 0 and None not in (o, h, l, c)]


def fvg(c1, c3):
    """(alt, ust, yukari_mi) ya da None"""
    if c1[2] < c3[3]:
        return c1[2], c3[3], True
    if c1[3] > c3[2]:
        return c3[2], c1[3], False
    return None


def kontrol(ad, durum, simdi):
    kaynak, kod, hane = SEMBOL[ad]
    ham = {"binance": binance, "yahoo": yahoo}[kaynak](kod)
    mum = [m for m in ham if m[0] + SAAT <= simdi]      # yalniz kapanmis mumlar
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
