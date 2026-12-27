"""A harmless window for try_desktop.py to click and type in."""
import json, os, sys
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QVBoxLayout, QWidget
app = QApplication([]); w = QWidget(None, Qt.WindowType.WindowStaysOnTopHint); w.setWindowTitle("Pilot test window")
col = QVBoxLayout(w); hits = {"Send": 0, "Search": 0}; parts = {}
for n in hits:
    b = QPushButton(n); b.clicked.connect(lambda _=0, n=n: hits.__setitem__(n, hits[n] + 1)); col.addWidget(b); parts[n] = b
for n in ("Name", "Password"):
    e = QLineEdit(); e.setAccessibleName(n); col.addWidget(e); parts[n] = e
parts["Password"].setEchoMode(QLineEdit.EchoMode.Password)
w.resize(320, 220); w.move(700, 380); w.show(); w.raise_(); w.activateWindow()
def save():
    r = w.devicePixelRatio()
    pos = {n: [round(c * r) for c in p.mapToGlobal(p.rect().center()).toTuple()] for n, p in parts.items()}
    json.dump({"pos": pos, "hits": hits, "text": parts["Name"].text(), "pid": os.getpid()}, open(sys.argv[1], "w"))
t = QTimer(); t.timeout.connect(save); t.start(100); QTimer.singleShot(40000, app.quit); app.exec()
