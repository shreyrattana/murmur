"""Records hotkeys and uses them with real key presses, through Windows. GitHub runs it.
By hand: python tests/try_keys.py [seconds the PC must be idle first]. It presses Ctrl + Shift + F9 and Ctrl + Win."""
import ctypes
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QCoreApplication  # noqa: E402

from app import hotkeys as K  # noqa: E402
from app.config import DEFAULTS  # noqa: E402
from pilot.desktop import VK, _send, _vk  # noqa: E402

user32 = ctypes.windll.user32


class LastInput(ctypes.Structure):
    _fields_ = [("cb", wintypes.UINT), ("t", wintypes.DWORD)]


def idle():
    last = LastInput(ctypes.sizeof(LastInput))
    user32.GetLastInputInfo(ctypes.byref(last))
    return (ctypes.windll.kernel32.GetTickCount() - last.t) / 1000


need, end = float(sys.argv[1]) if len(sys.argv) > 1 else 0, time.time() + 1500
while idle() < need:
    if time.time() > end:
        sys.exit("The PC was in use, so nothing was tested.")
    time.sleep(1)

qt, got, bad = QCoreApplication([]), [], []


def spin(seconds):
    until = time.time() + seconds
    while time.time() < until:
        qt.processEvents()
        time.sleep(0.005)


def press(*names, hold=0.05):
    for n in names:
        _send(_vk(VK[n]))
        spin(0.03)
    spin(hold)
    for n in reversed(names):
        _send(_vk(VK[n], True))
        spin(0.03)
    spin(0.1)


def check(what, want):
    ok = got == want
    print("ok  " if ok else "FAIL", what, got, flush=True)
    if not ok:
        bad.append(what)
    got.clear()


front = user32.GetForegroundWindow()
s = dict(DEFAULTS)
e = K.HotkeyEngine(s)
e.recorded.connect(lambda k: got.append(k))
for name in ("started", "finished"):
    getattr(e, name).connect(lambda mode, n=name: got.append(f"{n} {mode}"))
e.cancelled.connect(lambda quiet: got.append("tap" if quiet else "cancelled"))
e.locked.connect(lambda: got.append("hands-free"))
e.install()
spin(0.3)
try:
    e.record()
    press("ctrl", "shift", "f9")
    e.record()
    press("ctrl", "win")
    check("recording", ["ctrl+shift+f9", "ctrl+windows"])
    s.update(hotkey="ctrl+shift+f9", pilot_hotkey="ctrl+windows", agent_hotkey="")
    e.reload()
    press("ctrl", "shift", "f9", hold=0.5)
    press("ctrl", "win", hold=0.5)
    check("holding", ["started dictate", "finished dictate", "started pilot", "finished pilot"])
    spin(0.6)
    for _ in range(3):
        press("ctrl", "shift", "f9")
    check("double-tap, then once more", ["started dictate", "tap", "started dictate", "hands-free", "finished dictate"])
finally:
    e.uninstall()
stuck = [n for n in ("ctrl", "shift", "win", "alt") if user32.GetAsyncKeyState(VK[n]) & 0x8000]
print("keys left down:", stuck or "none", "| same window still in front:", user32.GetForegroundWindow() == front, flush=True)
os._exit(1 if bad or stuck else 0)
