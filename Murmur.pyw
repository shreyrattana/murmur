"""Murmur — free, local voice dictation for Windows. Double-click to start."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# pythonw has no console; send stray output to the log instead of crashing
if sys.stdout is None or sys.stderr is None:
    _log = open(os.path.join(HERE, "data", "console.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

from app.main import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run())
