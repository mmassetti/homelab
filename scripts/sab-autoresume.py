#!/usr/bin/env python3
"""Auto-resume SABnzbd after it force-pauses on low disk space (TODO 2026-09-08).

SABnzbd pauses the whole queue when free space drops under `download_free` and never un-pauses by itself. This runs
from cron every 10 min and resumes ONLY when:
  - the queue is paused with no timer (pause_int == "0"),
  - the pause was caused by low disk: SAB logged a "diskspace" warning AFTER the last time we saw the queue running
    (a manual pause — yours, or Control's "Pausar descargas" — produces no such warning, so it is never undone),
  - both download folders have at least MARGIN_GB free,
  - fewer than MAX_PER_DAY resumes in the last 24 h (if it keeps filling up, it stops and tells you instead of looping).
Each resume (or giving up) sends a Telegram to the admin chat (@masa_server_bot).

  DRY_RUN=1 python3 sab-autoresume.py   → prints the decision, changes nothing, sends nothing
Cron: */10 * * * * python3 ~/homelab/scripts/sab-autoresume.py >> ~/.local/state/sab-autoresume/log 2>&1
Tests: python3 ~/homelab/scripts/test_sab_autoresume.py
"""
import configparser, json, os, re, sys, time, urllib.parse, urllib.request

INI = "/opt/docker/configs/sabnzbd/sabnzbd.ini"
SAB = "http://localhost:8085/api"
STATE_DIR = os.path.expanduser("~/.local/state/sab-autoresume")
STATE = os.path.join(STATE_DIR, "state.json")
SECRETS = os.path.expanduser("~/.config/secrets/homelab_bots.env")
MARGIN_GB = 10
MAX_PER_DAY = 3
DISK_RE = re.compile(r"disk\s*space", re.I)


def decide(queue, warnings, state, now):
    """Pure logic. Returns (action, reason, new_state); action in {"none", "resume", "give_up"}."""
    st = dict(state)
    st["resumes"] = [t for t in st.get("resumes", []) if now - t < 86400]
    if not queue.get("paused"):
        st["last_running"] = now
        st.pop("gave_up", None)
        return "none", "corriendo", st
    if str(queue.get("pause_int", "0")) not in ("0", ""):
        return "none", f"pausa con timer ({queue.get('pause_int')}): la decidió alguien", st
    last_running = st.get("last_running", 0)
    disk = [w for w in warnings if DISK_RE.search(w.get("text", "")) and w.get("time", 0) >= last_running]
    if not disk:
        return "none", "pausado sin aviso de disco: pausa manual, no la toco", st
    free = min(float(queue.get("diskspace1") or 0), float(queue.get("diskspace2") or 0))
    if free < MARGIN_GB:
        return "none", f"pausado por disco y todavía hay poco lugar ({free:.1f} GB < {MARGIN_GB} GB)", st
    if len(st["resumes"]) >= MAX_PER_DAY:
        if st.get("gave_up"):
            return "none", "ya avisé que dejo de reanudar", st
        st["gave_up"] = now
        return "give_up", f"ya reanudé {len(st['resumes'])} veces en 24 h y se vuelve a llenar", st
    st["resumes"].append(now)
    return "resume", f"pausado por falta de disco y ya hay {free:.1f} GB libres", st


def _key():
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.read_string("[top]\n" + open(INI).read())
    return cp.get("misc", "api_key")


def _sab(mode, key, **kw):
    q = urllib.parse.urlencode({"mode": mode, "output": "json", "apikey": key, **kw})
    return json.loads(urllib.request.urlopen(f"{SAB}?{q}", timeout=20).read())


def _telegram(text):
    env = {}
    for line in open(SECRETS):
        m = re.match(r"\s*([A-Z_]+)=(.*)", line)
        if m:
            env[m[1]] = m[2].strip().strip("\"'")
    body = urllib.parse.urlencode({"chat_id": env["TELEGRAM_CHAT_ID"], "text": text}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{env['TELEGRAM_BOT_TOKEN']}/sendMessage", body, timeout=20)


def main():
    dry = os.environ.get("DRY_RUN") == "1"
    os.makedirs(STATE_DIR, exist_ok=True)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    key = _key()
    queue = _sab("queue", key, limit=1)["queue"]
    warnings = _sab("warnings", key).get("warnings", [])
    now = int(time.time())
    action, reason, new_state = decide(queue, warnings, state, now)
    stamp = time.strftime("%F %T")
    if action != "none" or dry:
        print(f"{stamp} {action}: {reason}")
    if dry:
        return
    if action == "resume":
        _sab("resume", key)
        _telegram(f"▶️ SABnzbd se había pausado por falta de espacio. Lo reanudé: {reason}.")
    elif action == "give_up":
        _telegram(f"⚠️ SABnzbd se sigue pausando por falta de espacio: {reason}. Lo dejo pausado; "
                  "liberá lugar en el NAS y reanudalo a mano (o desde Control).")
    json.dump(new_state, open(STATE, "w"))


if __name__ == "__main__":
    try:
        main()
    except Exception as ex:  # noqa: BLE001 — cron log; never crash loudly every 10 min
        print(f"{time.strftime('%F %T')} error: {type(ex).__name__}: {ex}", file=sys.stderr)
        sys.exit(1)
