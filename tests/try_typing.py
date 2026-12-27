"""Types in live_window.py once the PC has been idle for 10 seconds, and shows what arrived."""
import ctypes, json, os, subprocess, sys, tempfile, time
from ctypes import wintypes
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pilot.desktop import Desktop
from pilot.safety import _window, user32
class L(ctypes.Structure): _fields_ = [("n", wintypes.UINT), ("t", wintypes.DWORD)]
def tick(): i = L(8, 0); user32.GetLastInputInfo(ctypes.byref(i)); return i.t
def idle(): return (ctypes.windll.kernel32.GetTickCount() - tick()) / 1000
end = time.time() + 60 * float(sys.argv[1] if len(sys.argv) > 1 else 1)
while idle() < 10:
    if time.time() > end: sys.exit("SKIPPED: the PC stayed in use.")
    time.sleep(0.25)
out = os.path.join(tempfile.mkdtemp(), "s.json"); d = Desktop(); home = d.cursor(); prev = user32.GetForegroundWindow()
p = subprocess.Popen([sys.executable, str(Path(__file__).with_name("live_window.py")), out]); r = []; touched = False
def state():
    for _ in range(20):
        try: return json.load(open(out))
        except (OSError, ValueError): time.sleep(0.03)
def mine(): return _window(user32.GetForegroundWindow()).title == "Pilot test window"
def step(label, fn, want):
    """Do one thing, and stop everything if someone else used the keyboard or mouse meanwhile."""
    global touched
    if touched or not mine(): return r.append(f"skip {label}")
    fn(); mark = tick(); time.sleep(0.4); got = state()["text"]
    if tick() != mark: touched = True; return r.append(f"skip {label}: someone used the PC")
    r.append(f"{'ok  ' if got == want else 'FAIL'} {label}: {ascii(got)}")
try:
    while not os.path.exists(out): time.sleep(0.1)
    time.sleep(0.5); step("click", lambda: d.click(tuple(state()["pos"]["Name"])), "")
    for part, want in (("abc", "abc"), (" 12", "abc 12"), ("é✓", "abc 12é✓")): step(ascii(part), lambda: d.type(part), want)
    step("ctrl+a then BackSpace", lambda: (d.key("ctrl+a"), d.key("BackSpace")), "")
    for line in ("Héllo, wörld 123 ✓", "The quick brown fox jumps over 13 lazy dogs; (yes) & it's FINE! 50% @home #1"):
        step("whole line", lambda: d.type(line), line)
        step("clear", lambda: (d.key("ctrl+a"), d.key("BackSpace")), "")
finally:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True); d.move(home); user32.SetForegroundWindow(prev)
print("\n".join(r))
