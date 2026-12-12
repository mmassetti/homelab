#!/usr/bin/env python3
"""How much the mini PC's NVMe has written since the baseline (2026-12-12, after moving subgen's /tmp to RAM).

Reads ~/.local/state/nvme-writes/baseline.txt ("<ISO time> <sectors written>", sectors of 512 B from
/proc/diskstats) and sends the GB/day to the admin Telegram chat. Before the fix it was ~41 GB/day.
/proc/diskstats resets on reboot: if the counter went down, it measures since boot instead and says so.

DRY_RUN=1 prints instead of sending. Cron (one-off, year-guarded): see `crontab -l`.
"""
import datetime as dt
import os
import re
import time
import urllib.parse
import urllib.request

BASELINE = os.path.expanduser("~/.local/state/nvme-writes/baseline.txt")
SECRETS = os.path.expanduser("~/.config/secrets/homelab_bots.env")
BEFORE_GB_DAY = 41  # measured 2026-12-12 before the subgen fix


def sectors_now():
    for line in open("/proc/diskstats"):
        f = line.split()
        if f[2] == "nvme0n1":
            return int(f[9])
    raise RuntimeError("nvme0n1 not in /proc/diskstats")


def boot_time():
    return time.time() - float(open("/proc/uptime").read().split()[0])


def message():
    ts, base = open(BASELINE).read().split()[:2]
    t0, s0 = dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp(), int(base)
    now, s1 = time.time(), sectors_now()
    note = ""
    if s1 < s0:  # rebooted since the baseline
        t0, s0 = boot_time(), 0
        note = " (la mini PC se reinició: medido desde el arranque)"
    days = (now - t0) / 86400
    gb_day = (s1 - s0) * 512 / 1e9 / days
    if gb_day <= BEFORE_GB_DAY * 0.6:
        verdict = "✅ Bajó bien. No hace falta tocar nada más."
    else:
        verdict = "⚠️ Sigue alto. Próximo paso: pasar la carpeta de transcodificación de Jellyfin a RAM."
    return (f"💾 Disco de la mini PC: escrituras en {days:.1f} días{note}\n"
            f"Ahora: {gb_day:.0f} GB/día (antes del arreglo de subgen: ~{BEFORE_GB_DAY} GB/día).\n{verdict}")


def send(text):
    env = {}
    for line in open(SECRETS):
        m = re.match(r"\s*([A-Z_]+)=(.*)", line)
        if m:
            env[m[1]] = m[2].strip().strip("\"'")
    body = urllib.parse.urlencode({"chat_id": env["TELEGRAM_CHAT_ID"], "text": text}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{env['TELEGRAM_BOT_TOKEN']}/sendMessage", body, timeout=20)


if __name__ == "__main__":
    text = message()
    print(text) if os.environ.get("DRY_RUN") == "1" else send(text)
