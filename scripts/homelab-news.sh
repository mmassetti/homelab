#!/bin/bash
# Novedades del homelab — semanal, solo al admin por Telegram (@masa_server_bot).
# Claude Code en modo headless investiga la semana (WebSearch/WebFetch) con el prompt de
# homelab-news-prompt.md, filtra por el stack real (lee ~/homelab/CLAUDE.md) y devuelve JSON
# {"message", "links"}. Los links enviados se guardan para no repetirlos.
#
# Crontab: 30 19 * * 5  → 16:30 ART los viernes, media hora después del Viernes de Novedades de pelis.
# DRY_RUN=1 ./homelab-news.sh   → corre la investigación e imprime el mensaje, no envía ni guarda historial.
#
# Secretos: ~/.config/secrets/homelab_bots.env (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID). No se commitean.

set -uo pipefail
export PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:/usr/bin:/bin"

SECRETS="$HOME/.config/secrets/homelab_bots.env"
[ -f "$SECRETS" ] || { echo "Falta $SECRETS" >&2; exit 1; }
set -a; source "$SECRETS"; set +a

DIR="$(cd "$(dirname "$0")" && pwd)"
STATE="$HOME/.local/state/homelab-news"
HISTORY="$STATE/sent-links.txt"
mkdir -p "$STATE"
touch "$HISTORY"
DRY_RUN="${DRY_RUN:-0}"
FECHA=$(TZ="America/Argentina/Buenos_Aires" date '+%d/%m/%Y')
OUT="$STATE/last-run.json"

PROMPT=$(sed -e "s|__HISTORY_FILE__|$HISTORY|g" -e "s|__FECHA__|$FECHA|g" "$DIR/homelab-news-prompt.md")

echo "=== $(date '+%F %T') investigando…"
cd "$HOME/homelab" || exit 1
timeout 1800 claude -p "$PROMPT" \
    --allowedTools "WebSearch,WebFetch,Read" \
    --output-format text < /dev/null > "$OUT" 2> "$STATE/last-run.err"
rc=$?
if [ $rc -ne 0 ]; then
    echo "claude falló (rc=$rc): $(tail -3 "$STATE/last-run.err")" >&2
    exit 1
fi

python3 - "$OUT" "$HISTORY" "$DRY_RUN" <<'PY'
import json, os, re, sys, urllib.parse, urllib.request
out, history, dry = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
raw = open(out, encoding="utf-8").read().strip()
m = re.search(r"\{.*\}", raw, re.S)  # tolera texto suelto alrededor del JSON
if not m:
    sys.exit(f"La respuesta no trae JSON:\n{raw[:500]}")
data = json.loads(m.group(0))
msg, links = data.get("message", "").strip(), data.get("links", [])
if not msg:
    print("Nada relevante esta semana: no se envía.")
    sys.exit(0)
if dry:
    print(msg); print("\nlinks:", links); sys.exit(0)

token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
# Telegram corta en 4096: partir por bloques (ítems separados por línea en blanco)
parts, cur = [], ""
for block in msg.split("\n\n"):
    if len(cur) + len(block) + 2 > 3900:
        parts.append(cur); cur = ""
    cur += ("\n\n" if cur else "") + block
parts.append(cur)
for p in parts:
    body = urllib.parse.urlencode({"chat_id": chat, "text": p, "disable_web_page_preview": "true"}).encode()
    r = json.loads(urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body, timeout=30).read())
    if not r.get("ok"):
        sys.exit(f"Telegram rechazó el mensaje: {r}")
with open(history, "a") as f:
    for l in links:
        f.write(l.strip() + "\n")
print(f"Enviado ({len(parts)} mensaje/s, {len(links)} links guardados).")
PY
