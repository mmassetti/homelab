#!/bin/bash
# Novedades del homelab — semanal, solo al admin por Telegram (@masa_server_bot).
# Claude Code en modo headless investiga la semana (WebSearch/WebFetch) con el prompt de
# homelab-news-prompt.md, filtra por el stack real (lee ~/homelab/CLAUDE.md) y devuelve JSON
# {"items": [{category, title, text, url, cta: {kind, label}}], "tip", "tip_url"}.
# Cada tanda se guarda para siempre en Centro de control (~/Code/centro-control/news.py → data/control.db,
# tabla news_items): ahí se ven las anteriores y los botones de acción (CTA). Los links ya guardados no se repiten.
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
NEWS_PY="$HOME/Code/centro-control/news.py"
LEGACY="$STATE/sent-links.txt"   # links de antes de la base (hasta 2026-12-11); ya no se escribe
HISTORY="$STATE/history-links.txt"
mkdir -p "$STATE"
{ cat "$LEGACY" 2>/dev/null; python3 "$NEWS_PY" urls; } | sort -u > "$HISTORY"
FEEDBACK="$STATE/feedback.txt"    # lo que guardó / hizo / descartó en Control → el prompt aprende el gusto
python3 "$NEWS_PY" feedback > "$FEEDBACK"
SOURCES="$STATE/sources.md"       # lo más votado de la semana: Hacker News (+ Reddit si hay credenciales), news-sources.py
python3 "$DIR/news-sources.py" > "$SOURCES" 2> "$STATE/sources.err" || echo "(no se pudieron traer las fuentes)" > "$SOURCES"
DRY_RUN="${DRY_RUN:-0}"
FECHA=$(TZ="America/Argentina/Buenos_Aires" date '+%d/%m/%Y')
RUN=$(TZ="America/Argentina/Buenos_Aires" date '+%F')
OUT="$STATE/last-run.json"

PROMPT=$(sed -e "s|__HISTORY_FILE__|$HISTORY|g" -e "s|__FEEDBACK_FILE__|$FEEDBACK|g" -e "s|__SOURCES_FILE__|$SOURCES|g" -e "s|__FECHA__|$FECHA|g" "$DIR/homelab-news-prompt.md")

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

python3 - "$OUT" "$NEWS_PY" "$DRY_RUN" "$FECHA" "$RUN" <<'PY'
import importlib.util, json, os, re, sys, urllib.parse, urllib.request
out, news_py, dry, fecha, run = sys.argv[1], sys.argv[2], sys.argv[3] == "1", sys.argv[4], sys.argv[5]
spec = importlib.util.spec_from_file_location("news", news_py)
news = importlib.util.module_from_spec(spec); spec.loader.exec_module(news)

raw = open(out, encoding="utf-8").read().strip()
m = re.search(r"\{.*\}", raw, re.S)  # tolera texto suelto alrededor del JSON
if not m:
    sys.exit(f"La respuesta no trae JSON:\n{raw[:500]}")
data = json.loads(m.group(0))
items = [i for i in data.get("items") or [] if news.normalize(i)]
if not items:
    print("Nada relevante esta semana: no se envía.")
    sys.exit(0)
msg = news.telegram_text(items, data.get("tip"), fecha)
if dry:
    print(msg)
    print("\nCTAs:", [(news.normalize(i)["cta_kind"], news.normalize(i)["cta_label"]) for i in items])
    sys.exit(0)

# Primero se guarda (aunque Telegram falle, la tanda queda en Control)
print(f"{news.ingest(items, run, data.get('tip'), data.get('tip_url'))} ítems guardados en control.db ({run}).")
token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
msg += "\n\n👉 Botones y archivo: https://control.matiasmassetti.com"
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
print(f"Enviado ({len(parts)} mensaje/s).")
PY
