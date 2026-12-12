#!/usr/bin/env bash
# Runs ON THE SERVER (install.sh calls it). Saves the token, does the first run, adds the cron job.
set -euo pipefail
APP_DIR="$HOME/homelab/scripts/x-weekly-reader"
ENV_DIR="$HOME/.config/x-weekly-reader"
STATE_DIR="$HOME/.local/state/x-weekly-reader"
CRON_LINE="0 12 * * 1 $APP_DIR/run.sh >> $STATE_DIR/log.txt 2>&1"

chmod +x "$APP_DIR/run.sh" "$APP_DIR/x_weekly_reader.py"
mkdir -p "$STATE_DIR"
mkdir -p -m 700 "$ENV_DIR"

# 1. Token (never echoed, never in shell history)
if [ -s "$ENV_DIR/env" ]; then
  read -rp "Ya hay un token guardado. ¿Reemplazarlo? [s/N] " ans
else
  ans=s
fi
if [[ "$ans" =~ ^[sS]$ ]]; then
  read -rsp "Pegá el Bearer Token (no se muestra): " token; echo
  [ -n "$token" ] || { echo "Token vacío, corto acá." >&2; exit 1; }
  (umask 077; printf 'X_BEARER_TOKEN=%s\n' "$token" > "$ENV_DIR/env")
  unset token
  echo "Token guardado en $ENV_DIR/env (solo lo lee tu usuario)."
fi

# 2. First run (asks first: it spends credits)
read -rp "¿Hago la primera corrida ahora? Trae los últimos 7 días, ~\$0.55 [s/N] " ans
if [[ "$ans" =~ ^[sS]$ ]]; then
  "$APP_DIR/run.sh" 2>&1 | tee -a "$STATE_DIR/log.txt"
  echo
  echo "Primeros posts guardados:"
  ls -1t "$STATE_DIR"/posts-*.jsonl 2>/dev/null | head -1 | xargs -r head -n 3 | cut -c1-200
fi

# 3. Cron: Mondays 09:00 ART (12:00 UTC), added once
if crontab -l 2>/dev/null | grep -qF "$APP_DIR/run.sh"; then
  echo "El cron ya estaba instalado."
else
  read -rp "¿Agrego el cron semanal (lunes 09:00 ART)? [s/N] " ans
  if [[ "$ans" =~ ^[sS]$ ]]; then
    (crontab -l 2>/dev/null; echo "# X: lectura semanal de 4 cuentas — lunes 09:00 ART (12:00 UTC) — $APP_DIR"; echo "$CRON_LINE") | crontab -
    echo "Cron agregado."
  fi
fi
echo "Listo. Log: $STATE_DIR/log.txt"
