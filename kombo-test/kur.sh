#!/usr/bin/env bash
# Kagit test botunu kurar: 15 dakikada bir calisir, mevcut FVG botunun venv'ini ve Telegram ayarini kullanir.
set -euo pipefail
K="$(cd "$(dirname "$0")" && pwd)"
H="$HOME/.local/share/kombo-test"
PY="$(ls "$HOME"/.local/share/fvg-alert/{venv,.venv}/bin/python 2>/dev/null | head -1 || true)"
[ -n "$PY" ] || { echo "FVG botunun venv klasoru bulunamadi (~/.local/share/fvg-alert/venv)"; exit 1; }
mkdir -p "$H" "$HOME/.config/systemd/user"
cp "$K/kombo_test.py" "$K/kombo_motor.py" "$H/"
"$PY" -m pip install -q numpy pandas requests
"$PY" -m pip install -q numba || echo "numba kurulamadi, sorun degil: bot daha yavas calisir"
cat > "$HOME/.config/systemd/user/kombo-test.service" <<S
[Unit]
Description=Kombo kagit test

[Service]
Type=oneshot
WorkingDirectory=$H
ExecStart=$PY $H/kombo_test.py
TimeoutStartSec=600
S
cat > "$HOME/.config/systemd/user/kombo-test.timer" <<S
[Unit]
Description=Kombo kagit test, 15 dakikada bir

[Timer]
OnCalendar=*:05/15
Persistent=true

[Install]
WantedBy=timers.target
S
systemctl --user daemon-reload
"$PY" "$H/kombo_test.py"
systemctl --user enable --now kombo-test.timer
echo "Kuruldu. Sonuclar: $PY $H/kombo_test.py --ozet"
