"""Murmur: free, local voice dictation for Windows. Double-click to start."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# pythonw has no console; send stray output to the log instead of crashing
if sys.stdout is None or sys.stderr is None:
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    _log = open(os.path.join(HERE, "data", "console.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

try:
    from app.main import run
except ImportError as e:
    import ctypes
    import traceback
    traceback.print_exc()
    ctypes.windll.user32.MessageBoxW(None, f"Murmur isn't fully installed yet ({e.name or e}).\n\nDouble-click \"Install Murmur\" in "
                                     f"this folder, then use the Murmur shortcut it adds:\n{HERE}", "Murmur", 0x30)
    sys.exit(1)

if __name__ == "__main__":
    sys.exit(run())
