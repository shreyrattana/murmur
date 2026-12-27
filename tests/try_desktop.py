"""Checks the orb and pointer on the real screen, then real clicks in live_window.py once the PC is idle.
Run by hand: python tests/try_desktop.py [minutes to wait for idle]"""
import ctypes, json, os, subprocess, sys, tempfile, threading, time
from ctypes import wintypes
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication
from pilot.app import Bridge
from pilot.desktop import Desktop
from pilot.orb import Orb, Pointer, user32
from pilot.safety import Gate, Inspector, Reader, _window
app = QApplication([]); d = Desktop(); look = Inspector(); fails = 0
def check(what, good, extra=""):
    global fails; fails += not good; print("ok  " if good else "FAIL", what, extra, flush=True)
def spin(s, until=lambda: False):
    e = time.time() + s
    while time.time() < e and not until(): app.processEvents(); time.sleep(0.004)
    return until()
def warm(img):  # our amber, wherever it shows
    px = img.convert("RGB").tobytes(); return sum(px[i] > 225 and 130 < px[i + 1] < 215 and px[i + 2] < 125 for i in range(0, len(px), 3))
class L(ctypes.Structure): _fields_ = [("n", wintypes.UINT), ("t", wintypes.DWORD)]
def tick(): i = L(8, 0); user32.GetLastInputInfo(ctypes.byref(i)); return i.t
def idle(): return (ctypes.windll.kernel32.GetTickCount() - tick()) / 1000

front = user32.GetForegroundWindow(); orb, ptr = Orb(), Pointer(); orb.place(); orb._label("Checking"); b = orb.box(); area = (b.left(), b.top(), b.right(), b.bottom()); was = warm(d.grab(area))
orb.working("Checking"); spin(0.7)
b = orb.box(); hid = warm(d.grab(area))
user32.SetWindowDisplayAffinity(int(orb.winId()), 0); spin(0.25); seen = warm(d.grab(area)); user32.SetWindowDisplayAffinity(int(orb.winId()), 0x11)
check("orb is hidden from screenshots", abs(hid - was) < 40 < seen - was, f"amber dots: {was} before, {hid} hidden, {seen} if shown")
check("orb doesn't take the keyboard", user32.GetForegroundWindow() == front)
me = os.getpid(); mid = (b.center().x(), b.top() + 41); empty = (b.left() - 60, b.top() + 41)
check("orb itself is ours, empty space beside it isn't", _window(user32.WindowFromPoint(wintypes.POINT(*mid))).pid == me and _window(user32.WindowFromPoint(wintypes.POINT(*empty))).pid != me)
br = Bridge(); br.glide_wanted.connect(lambda p: ptr.go(*p)); ptr.arrived.connect(br.arrived.set); took = []
def fly():
    for p in ((700, 500), (1900, 900), (1300, 700)): t = time.time(); br.glide(p, ""); took.append(time.time() - t)
th = threading.Thread(target=fly); th.start(); spin(4, lambda: not th.is_alive())
check("pointer glides quickly", len(took) == 3 and max(took) < 0.6, [f"{t:.2f}s" for t in took])
spin(0.1); t = look.at((1302, 706)); check("clicks pass through the pointer", t.pid not in (0, me), t.app)
check("pointer is hidden from screenshots", ptr.hidden_from_capture)
end = time.time() + 60 * float(sys.argv[1] if len(sys.argv) > 1 else 0.7); orb.rest(); ptr.rest()
if not spin(end - time.time(), lambda: idle() > 8): print("SKIPPED clicks: the PC is in use"); print("FAILURES", fails); os._exit(fails)
out = os.path.join(tempfile.mkdtemp(), "s.json"); p = subprocess.Popen([sys.executable, str(Path(__file__).with_name("live_window.py")), out]); spin(8, lambda: os.path.exists(out)); spin(0.5)
state = lambda: (spin(0.35), json.load(open(out)))[1]
try:
    home = d.cursor(); s = state(); pt = tuple(s["pos"]["Search"]); g = Gate(look, reader=Reader(d.grab, d.width, d.height))
    v = [g.check("left_click", {}, [tuple(s["pos"][n])]).action for n in ("Search", "Send", "Name")]; check("approvals", v == ["allow", "ask", "allow"], v)
    r = Reader(d.grab, d.width, d.height); check("reads buttons on the real screen", "Send" in (r.near(tuple(s["pos"]["Send"])) or ""), repr(r.near(tuple(s["pos"]["Send"]))))
    d.click(pt); check("click lands, and your pointer comes back", state()["hits"] == {"Send": 0, "Search": 1} and d.cursor() == home, (home, d.cursor()))
    d.move(tuple(s["pos"]["Send"])); d.give_back(); d.click(); check("click with no position uses PC Pilot's pointer", state()["hits"]["Send"] == 1 and d.cursor() == home)
finally:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True); d.give_back(); user32.SetForegroundWindow(front)
print("FAILURES", fails, flush=True); os._exit(fails)
