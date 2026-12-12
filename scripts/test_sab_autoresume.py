#!/usr/bin/env python3
"""Tests for sab-autoresume.py's decision logic (no SABnzbd, no Telegram). python3 scripts/test_sab_autoresume.py"""
import importlib.util, os

spec = importlib.util.spec_from_file_location("sar", os.path.join(os.path.dirname(os.path.abspath(__file__)), "sab-autoresume.py"))
sar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sar)
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


DISK = {"text": "Too little diskspace forcing PAUSE", "time": 1000}
OTHER = {"text": "/downloads/complete is not writable with special character filenames.", "time": 1000}
P = lambda free: {"paused": True, "pause_int": "0", "diskspace1": str(free), "diskspace2": str(free)}  # noqa: E731

a, _, st = sar.decide({"paused": False}, [], {}, 900)
check(a == "none" and st["last_running"] == 900, "corriendo: debería anotar last_running")
a, r, _ = sar.decide(P(50), [DISK], {"last_running": 900}, 1200)
check(a == "resume", f"pausa por disco con 50 GB: {a} ({r})")
a, r, _ = sar.decide(P(50), [OTHER], {"last_running": 900}, 1200)
check(a == "none" and "manual" in r, "pausa sin aviso de disco no se toca")
a, r, _ = sar.decide(P(50), [DISK], {"last_running": 1100}, 1200)
check(a == "none", "aviso de disco viejo (antes de la última vez que corría) = pausa manual posterior")
a, r, _ = sar.decide(P(3), [DISK], {"last_running": 900}, 1200)
check(a == "none" and "poco lugar" in r, "con poco lugar no reanuda")
a, r, _ = sar.decide({**P(50), "pause_int": "30"}, [DISK], {"last_running": 900}, 1200)
check(a == "none" and "timer" in r, "pausa con timer no se toca")
st = {"last_running": 900, "resumes": [1100, 1150, 1180]}
a, r, st2 = sar.decide(P(50), [DISK], st, 1200)
check(a == "give_up" and st2.get("gave_up"), "4ª vez en 24 h: deja de reanudar y avisa")
a, _, _ = sar.decide(P(50), [DISK], st2, 1300)
check(a == "none", "después de rendirse no avisa de nuevo")
a, _, _ = sar.decide(P(50), [DISK], {"last_running": 900, "resumes": [1100 - 90000]}, 1200)
check(a == "resume", "resumes de hace más de 24 h no cuentan")

print("\n".join(f"✗ {f}" for f in fails) or "✓ sab-autoresume ok")
raise SystemExit(1 if fails else 0)
