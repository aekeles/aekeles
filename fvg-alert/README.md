# fvg-alert (Trade Asistan)

BTC/USDT 1 saatlik grafikte FVG oluşunca Telegram'a mesaj atan bot.
Ubuntu dizüstünde (`~/.local/share/fvg-alert/`) systemd kullanıcı zamanlayıcısıyla saat başı çalışır.

- `fvg_alert.py`: botun yedeği. Token koda yazılmaz; `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` ortam değişkenlerinden okunur.
  `send_telegram` gövdesi orijinal dosyadan filtrelenerek alındığı için yeniden yazıldı (Telegram `sendMessage` çağrısı).
- `main_patch.py`: bilgisayardaki dosyada `def main():` ve sonrasının yerine konan kısım.

## Mesajlar

- FVG bildirimi: bölge, boşluk %, kill zone, SuperTrend yönü ve uyumu.
- 💓 Günlük rapor: her gün 09:00 (İstanbul) sonrası ilk kontrolde. Gelmediyse bilgisayar kapalı ya da uykudadır.
- 🔄 Geri döndüm: iki çalışma arası 3 saatten uzunsa, aradaki süreyi bildirir.

Ayarlar: `FVG_HEARTBEAT_HOUR` (varsayılan 9), `FVG_GAP_ALERT_HOURS` (varsayılan 3).

## Kontrol

```bash
systemctl --user list-timers fvg-alert.timer
journalctl --user -u fvg-alert.service -n 20 --no-pager
```
