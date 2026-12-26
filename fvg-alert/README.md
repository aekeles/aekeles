# fvg-alert (Trade Asistan)

BTC/USDT 1 saatlik grafikte FVG oluşunca Telegram'a mesaj atan bot.
Ubuntu dizüstünde (`~/.local/share/fvg-alert/`) systemd kullanıcı zamanlayıcısıyla saat başı çalışır.

- `fvg_alert.py`: botun yedeği. Token koda yazılmaz; `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` ortam değişkenlerinden okunur.
  `send_telegram` gövdesi orijinal dosyadan filtrelenerek alındığı için yeniden yazıldı (Telegram `sendMessage` çağrısı).
- `main_patch.py`: bilgisayardaki dosyada `def main():` ve sonrasının yerine konan kısım.

## Bulut sürümü (bilgisayar gerekmez)

`bulut.py`, `.github/workflows/fvg-bot.yml` ile GitHub üzerinde çalışır. EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD,
BTC/USDT, spot altın (XAU/USD), Nasdaq 100 ve US30 1 saatlik mumlarına bakar; mesaj şablonu `fvg_alert.py` ile ortaktır.

1. Depoda Settings → Secrets and variables → Actions → New repository secret ile `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` eklenir.
2. Actions → "FVG bildirim botu" → Run workflow deneme mesajı atar.
3. Bilgisayardaki eski bot kapatılır, yoksa BTC mesajı iki kez gelir: `systemctl --user disable --now fvg-alert.timer`

Altın, Nasdaq ve US30 mumları vadeli kontrattan (GC, NQ, YM) gelir, spot ile arasındaki fark ölçülüp düşülür.

Depoda 60 gün hiç değişiklik olmazsa GitHub zamanlayıcıyı kapatır; Actions sayfasından tekrar açılır.

## Mesajlar

- FVG bildirimi: bölge, boşluk %, kill zone, SuperTrend yönü ve uyumu.
- 🔄 Günlük rapor: her gün 09:00 (İstanbul) sonrası ilk kontrolde. Gelmediyse bilgisayar kapalı ya da uykudadır.
- 🔄 Geri döndüm: iki çalışma arası 3 saatten uzunsa, aradaki süreyi bildirir.

Ayarlar: `FVG_HEARTBEAT_HOUR` (varsayılan 9), `FVG_GAP_ALERT_HOURS` (varsayılan 3).

## Kontrol

```bash
systemctl --user list-timers fvg-alert.timer
journalctl --user -u fvg-alert.service -n 20 --no-pager
```
