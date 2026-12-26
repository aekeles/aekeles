#!/usr/bin/env python3
"""BTC/USDT 1 saatlik grafikte FVG olusursa Telegram'a sematik metin mesaji atar.

Mesaj icinde: FVG yonu/bolgesi, aktif kill zone ve SuperTrend yonu.
Binance acik API kullanir, hesap/API anahtari gerekmez.
Ayrica gunde bir 'calisiyorum' mesaji ve uzun bir aradan sonra 'geri dondum' mesaji atar.

Gizli bilgiler koda yazilmaz, ortam degiskeninden okunur:
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

SYMBOL = os.getenv("FVG_SYMBOL", "BTC/USDT")
TIMEFRAME = os.getenv("FVG_TIMEFRAME", "1h")
MIN_GAP_PCT = float(os.getenv("FVG_MIN_GAP_PCT", "0.05"))
ST_PERIOD = int(os.getenv("ST_PERIOD", "10"))
ST_MULT = float(os.getenv("ST_MULT", "3"))

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()

STATE_FILE = Path(os.getenv("FVG_STATE_FILE", Path.home() / ".local/state/fvg-alert/state.json"))

NY = ZoneInfo("America/New_York")
LOCAL = ZoneInfo("Europe/Istanbul")

# ICT kill zone'lari, New York saatiyle (yaz/kis saati otomatik) [baslangic, bitis)
KILL_ZONES = [
    ("Asya", 20, 24),
    ("Londra", 2, 5),
    ("New York", 7, 10),
    ("Londra Kapanis", 10, 12),
]


def kill_zone(ts_ms):
    """Mum kapanis zamanina gore aktif kill zone adini dondurur."""
    h = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).astimezone(NY).hour
    for name, start, end in KILL_ZONES:
        if start <= h < end:
            return name
    return None


def supertrend(candles, period, mult):
    """Son mum icin SuperTrend yonunu (+1 yukari, -1 asagi) ve cizgi degerini dondurur."""
    highs = [c[2] for c in candles]
    lows = [c[3] for c in candles]
    closes = [c[4] for c in candles]
    n = len(candles)

    tr = [highs[0] - lows[0]]
    for i in range(1, n):
        tr.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))

    # Wilder ATR (TradingView ile ayni mantik)
    atr = [None] * n
    atr[period - 1] = sum(tr[:period]) / period
    for i in range(period, n):
        atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period

    final_upper = final_lower = None
    direction = 1
    line = None
    for i in range(period - 1, n):
        hl2 = (highs[i] + lows[i]) / 2
        upper = hl2 + mult * atr[i]
        lower = hl2 - mult * atr[i]
        if final_upper is None:
            final_upper, final_lower = upper, lower
            direction = 1 if closes[i] >= hl2 else -1
        else:
            prev_close = closes[i - 1]
            final_upper = upper if (upper < final_upper or prev_close > final_upper) else final_upper
            final_lower = lower if (lower > final_lower or prev_close < final_lower) else final_lower
            if direction == 1 and closes[i] < final_lower:
                direction = -1
            elif direction == -1 and closes[i] > final_upper:
                direction = 1
        line = final_lower if direction == 1 else final_upper
    return direction, line


def load_state():
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state))


def send_telegram(text):
    r = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text},
        timeout=15,
    )
    r.raise_for_status()


def fmt_local(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone(LOCAL).strftime("%d.%m %H:%M")


def build_message(kind_bull, low, high, gap_pct, c3, price, kz, st_dir, st_line, sembol=SYMBOL, hane=2):
    arrow = "🟢 BULLISH FVG" if kind_bull else "🔴 BEARISH FVG"
    st_icon = "📈" if st_dir == 1 else "📉"
    st_txt = "🟢 YUKARI (alış baskısı)" if st_dir == 1 else "🔴 AŞAĞI (satış baskısı)"
    kz_txt = f"✅ {kz}" if kz else "⏸ Kill zone dışı"

    # SuperTrend ile FVG yonu uyumlu mu?
    aligned = (kind_bull and st_dir == 1) or (not kind_bull and st_dir == -1)
    uyum = "Trend ile UYUMLU" if aligned else "Trend ile TERS"

    return (
        f"{arrow}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📌 {sembol} · {TIMEFRAME}\n"
        f"📊 Bölge : {low:,.{hane}f} → {high:,.{hane}f}\n"
        f"📏 Boşluk: %{gap_pct:.2f}\n"
        f"💰 Fiyat : {price:,.{hane}f}\n"
        f"🕐 Mum   : {fmt_local(c3[0])}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🎯 Kill Zone : {kz_txt}\n"
        f"{st_icon} SuperTrend: {st_txt}\n"
        f"   📍 Çizgi: {st_line:,.{hane}f}\n"
        f"⚖️ {uyum}"
    )


HEARTBEAT_HOUR = int(os.getenv("FVG_HEARTBEAT_HOUR", "9"))  # Istanbul saati
GAP_ALERT_HOURS = float(os.getenv("FVG_GAP_ALERT_HOURS", "3"))


def heartbeat(state, now):
    """Uzun aradan sonra 'geri dondum' ve gunde bir 'calisiyorum' mesaji atar."""
    last_run = state.get("last_run")
    if last_run:
        gap_h = (now.timestamp() - last_run) / 3600
        if gap_h >= GAP_ALERT_HOURS:
            prev = datetime.fromtimestamp(last_run, tz=timezone.utc).astimezone(LOCAL)
            send_telegram(
                "🔄 Trade Asistan yeniden çalışıyor\n"
                f"Son çalışma: {prev:%d.%m %H:%M}\n"
                f"Ara: {gap_h:.0f} saat (bilgisayar kapalı ya da uykudaydı).\n"
                "Bu sürede oluşan FVG'ler bildirilmedi."
            )
    state["last_run"] = now.timestamp()
    state["runs"] = state.get("runs", 0) + 1

    local = now.astimezone(LOCAL)
    today = local.strftime("%Y-%m-%d")
    if local.hour >= HEARTBEAT_HOUR and state.get("hb_date") != today:
        send_telegram(
            "💓 Trade Asistan çalışıyor\n"
            f"Son rapordan beri {state['runs']} kontrol, {state.get('fvgs', 0)} FVG bildirimi.\n"
            f"Sonraki rapor yarın {HEARTBEAT_HOUR:02d}:00 sonrası ilk kontrolde. "
            "Gelmezse bilgisayarı kontrol et."
        )
        state["hb_date"] = today
        state["runs"] = 0
        state["fvgs"] = 0


def check_fvg(state):
    import ccxt  # yalniz bilgisayardaki surum kullanir; bulut.py kendi verisini ceker

    exchange = ccxt.binance({"enableRateLimit": True})
    candles = exchange.fetch_ohlcv(SYMBOL, TIMEFRAME, limit=200)

    # Son eleman henuz kapanmamis mum, onu atla.
    closed = candles[:-1]
    c1, c2, c3 = closed[-3], closed[-2], closed[-1]

    if state.get("last_candle") == c3[0]:
        return

    bull = None
    if c1[2] < c3[3]:
        low, high, bull = c1[2], c3[3], True
    elif c1[3] > c3[2]:
        low, high, bull = c3[2], c1[3], False

    if bull is not None:
        gap_pct = (high - low) / c2[4] * 100
        if gap_pct >= MIN_GAP_PCT:
            # Mum kapanis zamani = acilis + 1 saat; kill zone'u kapanis aninda olc
            kz = kill_zone(c3[0] + 3600 * 1000 - 1)
            st_dir, st_line = supertrend(closed, ST_PERIOD, ST_MULT)
            send_telegram(build_message(bull, low, high, gap_pct, c3, c3[4], kz, st_dir, st_line))
            state["fvgs"] = state.get("fvgs", 0) + 1

    state["last_candle"] = c3[0]


def main():
    now = datetime.now(timezone.utc)
    state = load_state()
    heartbeat(state, now)
    save_state(state)
    check_fvg(state)
    save_state(state)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Hata: {e}", file=sys.stderr)
        sys.exit(1)
