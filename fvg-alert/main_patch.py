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
