#!/usr/bin/env python3
"""Watch the Synology pool expansion (started 2026-12-11) and report to Telegram (admin chat).

Cron every 30 min. Sends: a daily progress update (~10:00 ART), a message when the step changes,
an alert if a disk/RAID looks wrong, and a final message when it finishes — then goes quiet.
Read-only on the NAS. State in ~/.local/state/nas-expansion/. Test with DRY_RUN=1 (prints only).
"""
import datetime as dt, json, os, ssl, urllib.parse, urllib.request

HOME = os.path.expanduser("~")
STATE = f"{HOME}/.local/state/nas-expansion/state.json"
DRY = os.environ.get("DRY_RUN") == "1"
ART = dt.timezone(dt.timedelta(hours=-3))


def env(path):
    out = {}
    for line in open(path):
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.strip().split("=", 1)
            out[k] = v.strip().strip("\"'")
    return out


SEC = {**env(f"{HOME}/.config/secrets/synology_admin.env"), **env(f"{HOME}/.config/secrets/homelab_bots.env")}
CTX = ssl._create_unverified_context()
BASE = "https://192.168.1.119:5001/webapi/"


def call(path, **q):
    url = BASE + path + "?" + urllib.parse.urlencode(q)
    return json.load(urllib.request.urlopen(url, context=CTX, timeout=60))


def storage():
    sid = call("auth.cgi", api="SYNO.API.Auth", version=6, method="login", account=SEC["SYNOLOGY_USER"],
               passwd=SEC["SYNOLOGY_PASSWORD"], session="Core", format="sid")["data"]["sid"]
    try:
        return call("entry.cgi", api="SYNO.Storage.CGI.Storage", version=1, method="load_info", _sid=sid)["data"]
    finally:
        call("auth.cgi", api="SYNO.API.Auth", version=6, method="logout", session="Core", _sid=sid)


def send(text):
    if DRY:
        print("---\n" + text)
        return
    data = urllib.parse.urlencode({"chat_id": SEC["TELEGRAM_CHAT_ID"], "text": text}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{SEC['TELEGRAM_BOT_TOKEN']}/sendMessage", data, timeout=30)


def tb(b):
    return f"{int(b) / 1024**4:.1f} TB"


def eta(sec):
    if not sec or sec <= 0:
        return ""
    h = sec / 3600
    return f" · faltan ~{h:.0f} h" if h < 48 else f" · faltan ~{h / 24:.1f} días"


BAD = {"crashed", "failing", "abnormal", "degraded", "failed"}
STEPS = {"join_system": "preparando los discos nuevos", "expanding": "expandiendo el RAID",
         "reshaping": "reorganizando el RAID", "waiting": "reorganizando el RAID", "resyncing": "sincronizando", "none": "sin tarea"}


def main():
    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if st.get("done"):
        return
    d = storage()
    p, v = d["storagePools"][0], d["volumes"][0]
    pr = p.get("progress") or {}
    step, pct = pr.get("step", "none"), pr.get("percent", "-1")
    label = STEPS.get(step, step)
    now = dt.datetime.now(ART)
    today = now.date().isoformat()

    bad = [x["name"] for x in d["disks"] if x["status"] in BAD or x.get("smart_status") not in ("normal", None)]
    bad += [f"{r['raidPath']} ({dev['id']})" for r in p.get("raids", []) for dev in r["devices"] if dev["status"] in BAD]
    if p["status"] in BAD:
        bad.append(f"pool {p['status']}")
    if (bad or p.get("disk_failure_number")) and not st.get("alerted"):
        send(f"🚨 NAS: algo no anda bien durante la expansión\nRevisar: {', '.join(bad) or 'disco fallado'}\nEstado del pool: {p['status']}. Entrá a DSM → Storage Manager.")
        st["alerted"] = True

    finished = len(p["disks"]) == 4 and not p.get("is_actioning") and step == "none"
    if finished:
        free = int(v["size"]["total"]) - int(v["size"]["used"])
        send(f"✅ NAS: terminó la expansión\nVolumen 1: {tb(v['size']['total'])} en total, {tb(free)} libres.\n"
             "Si el volumen no creció solo: Storage Manager → Volume 1 → ⋯ → Settings → Allocated size: Max.")
        st["done"] = True
    elif step != st.get("step"):
        if st.get("step"):
            send(f"💽 NAS: nueva etapa de la expansión — {label} ({pct}%){eta(pr.get('remaining_time'))}")
        st["step"] = step
    elif now.hour >= 10 and st.get("daily") != today:
        send(f"💽 NAS expansión: {label}, {pct}%{eta(pr.get('remaining_time'))}")
        st["daily"] = today

    if DRY:
        print(json.dumps({"step": step, "pct": pct, "actioning": p.get("is_actioning"), "disks": p["disks"]}))
        return
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(st, open(STATE, "w"))


if __name__ == "__main__":
    main()
