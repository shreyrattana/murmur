"""A hotkey you can click and replace: press any combination and it is saved."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .config import DEFAULTS
from .hotkeys import AUTO, KINDS, keys_of, problem, said, shown
from .look import Caps, label

GIVE_UP_MS = 10_000


class KeyField(QWidget):
    changed = Signal(str)  # which setting

    def __init__(self, which, settings, engine, save):
        super().__init__()
        self.which, self.settings, self.engine, self.save = which, settings, engine, save
        self.listening = False
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.button = QPushButton()
        self.button.setObjectName("keys")
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setFixedHeight(40)
        self.button.setMinimumWidth(230)
        self.button.clicked.connect(lambda: self.stop() if self.listening else self.start())
        self.inside = QHBoxLayout(self.button)
        self.inside.setContentsMargins(12, 0, 12, 0)
        self.reset = QPushButton("Reset")
        self.off = QPushButton("Turn off")
        for b, act in ((self.reset, lambda: self.use(DEFAULTS[which])), (self.off, lambda: self.use(""))):
            b.setObjectName("ghost")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(act)
        row.addWidget(self.button)
        row.addWidget(self.reset)
        row.addWidget(self.off)
        row.addStretch(1)
        col.addLayout(row)
        self.note = label("", "warnnote", wrap=True)
        self.note.hide()
        col.addWidget(self.note)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.stop)
        engine.recording.connect(self._so_far)
        engine.recorded.connect(self._got)
        self.show_keys()

    # --- recording ---
    def start(self):
        self.listening = True
        self.button.setFocus()
        self._say("")
        self._fill("Press the keys you want", [])
        self.engine.record()
        self.timer.start(GIVE_UP_MS)

    def stop(self):
        if self.listening:
            self.listening = False
            self.timer.stop()
            self.engine.record(False)
            self.show_keys()

    def _so_far(self, keys):
        if self.listening:
            self.timer.start(GIVE_UP_MS)
            self._fill("…", keys_of(keys))

    def _got(self, keys):
        if self.listening:
            self.listening = False
            self.timer.stop()
            self.use(keys) if keys else self.show_keys()

    def use(self, keys):
        self.stop()
        if self.which == "command_hotkey" and keys in (AUTO, shown(self.which, {**self.settings_now(), self.which: AUTO})):
            keys, why = AUTO, None  # back to following the dictation keys
        else:
            why = problem(self.which, keys, self.settings)
        tried = f"{said(keys)} won't work. " if keys else ""
        self._say(tried + why if why else "")
        if not why and keys != self.settings[self.which]:
            self.save(self.which, keys)
            self.changed.emit(self.which)
        self.show_keys()

    def settings_now(self):
        return {k: self.settings[k] for k in ("command_modifier", *KINDS)}

    # --- drawing ---
    def show_keys(self):
        keys = shown(self.which, self.settings)
        self._fill("" if keys else "Off", keys_of(keys))
        self.reset.setVisible(self.settings[self.which] != DEFAULTS[self.which])
        self.off.setVisible(bool(keys) and self.which != "hotkey")
        self.button.setAccessibleName(f"{KINDS[self.which]} hotkey: {said(keys) or 'off'}. Click to change it.")

    def _fill(self, words, keys):
        while self.inside.count():
            w = self.inside.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        if keys:
            self.inside.addWidget(Caps(keys), 0, Qt.AlignVCenter)
        if words:
            self.inside.addWidget(label(words, "sub"))
        self.inside.addStretch(1)
        if not self.listening:
            self.inside.addWidget(label("Change", "rowmeta"))
        for w in self.button.findChildren(QWidget):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.button.setProperty("listening", self.listening)
        self.button.style().unpolish(self.button)
        self.button.style().polish(self.button)

    def _say(self, text):
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def hideEvent(self, e):
        self.stop()
        super().hideEvent(e)
