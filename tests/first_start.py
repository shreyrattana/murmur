"""Starts Murmur for real, as someone who has just installed it, and checks that the guided setup opens.
Made for a clean PC (GitHub runs it). Don't run it on a PC where Murmur is already set up: python tests/first_start.py"""
import ctypes
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG, SETTINGS = ROOT / "data" / "murmur.log", ROOT / "data" / "settings.json"
if SETTINGS.exists():
    sys.exit("Murmur has been used here, so this isn't a first start.")

p = subprocess.Popen([sys.executable, str(ROOT / "Murmur.pyw")], cwd=ROOT)
find = ctypes.windll.user32.FindWindowW


def wait(what, until, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if until():
            print("ok  ", what, flush=True)
            return
        if p.poll() is not None:
            break
        time.sleep(0.5)
    print(LOG.read_text(encoding="utf-8") if LOG.exists() else "no log")
    sys.exit(f"FAILED: {what}" + (f" (Murmur closed with code {p.returncode})" if p.poll() is not None else ""))


try:
    log = lambda: LOG.read_text(encoding="utf-8") if LOG.exists() else ""
    wait("the guided setup opens", lambda: find(None, "Set up Murmur"), 90)
    wait("hotkeys are on", lambda: "hotkeys:" in log(), 30)
    wait("the drawing board loads", lambda: "board ready" in log(), 60)
    time.sleep(5)
    wait("it is still running", lambda: p.poll() is None, 1)
    wait("no speech model is fetched before asking", lambda: "Whisper" not in log(), 1)
    bad = [x for x in log().splitlines() if " ERROR " in x or "Traceback" in x or " CRITICAL " in x]
    print("errors in the log:", bad or "none")
    if bad:
        print(log())
        sys.exit(1)
finally:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
