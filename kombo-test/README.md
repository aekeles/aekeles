# kombo-test: ICT + kondisyon kağıt testi

Sanal parayla çalışır, gerçek emir açmaz. 15 dakikada bir 10 sembole bakar, sonucu Telegram'a yazar.

## Kurallar

1. **Yön (Drive notları):** üst zaman dilimi kondisyonu. Kapanışla kırılım yönü belirler; korunan dip/tepe kapanışla kırılırsa yön döner. 15m girişte 4h, 1h girişte 1d yönü.
2. **Kurulum (ICT):** önceki dip/tepe, önceki gün veya Asya seansı likiditesi alınır, en fazla 20 mum içinde ters yönde yapı kapanışla kırılır (MSS) ve FVG bırakır.
3. **Giriş:** FVG'nin yakın kenarına limit emir, 20 mum geçerli.
4. **Stop:** süpürülen dibin/tepenin 0.10 ATR ötesi.
5. **TP:** en yakın alınmamış karşı likiditenin 0.10 ATR önü. Hedef en az 1R uzakta olmalı.
6. **Risk:** 10.000$ sanal kasada işlem başına %0.10 (10$).

Her sinyalde üç sonuç tutulur: A strateji, B paysız stop/TP, C yazı tura yönü.

## Kurulum

```bash
bash kur.sh
```

Mevcut `fvg-alert` botunun venv'ini ve `send_telegram` fonksiyonunu kullanır; token bu klasöre yazılmaz.
Durdurmak: `systemctl --user disable --now kombo-test.timer`

## Geriye dönük sonuç (5 enstrüman, 2024-01 - 2026-11, 15m + 1h)

2.311 işlem, isabet %38, masrafsız +0.007R, masraf sonrası -0.116R. Kanıtlanmış avantaj yok; canlı test ölçüm içindir.
`backtest/` araştırma kodudur, veri dosyaları depoda değildir.
