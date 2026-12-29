"""Runs PC Pilot inside Murmur: takes requests, drives the orb and pointer, and keeps the activity panel."""
from __future__ import annotations

import base64
import ctypes
import re
import threading
import time
from ctypes import wintypes

import anthropic
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPixmap, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import keystore
from .agent import Runner
from .background import ASKED
from .browser import Browser
from .free import PROFILE as SIGNED_OUT
from .config import DATA, LADDER, Settings
from .desktop import ActionError, Desktop
from .ledger import Ledger
from .orb import Orb, Pointer, hide_from_capture
from .router import SIMPLE
from .safety import Gate, Inspector, Reader
from .teach import wants_lesson

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
WM_HOTKEY = 0x0312
CTRL_ALT = 0x1 | 0x2 | 0x4000
STOP_WORDS = re.compile(r"(please )?(stop(ped|s|ping)?|cancel|abort|never ?mind)( (it|that|now|everything|please|pc pilot))*", re.I)

STYLE = """
* { font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 14px; color: #1a1a1a; }
QWidget#root { background: #f5f4f0; }
QTextBrowser, QLineEdit, QDoubleSpinBox, QComboBox {
  background: #ffffff; border: 1px solid #dedacf; border-radius: 9px; padding: 8px; selection-background-color: #1a1a1a;
  selection-color: #ffffff; }
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus { border-color: #1a1a1a; }
QComboBox QAbstractItemView { background: #ffffff; selection-background-color: #eeebe3; selection-color: #1a1a1a; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: url(%down%); width: 14px; height: 14px; }
QCheckBox { spacing: 9px; padding: 6px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #8a867c; border-radius: 4px; background: #ffffff; }
QCheckBox::indicator:checked { background: #ffa946; border-color: #1a1a1a; }
QCheckBox::indicator:focus { border-color: #1a1a1a; }
QPushButton { background: #ffffff; border: 1px solid #dedacf; border-radius: 9px; padding: 8px 15px; }
QPushButton:hover { background: #faf9f6; border-color: #c4bfb2; }
QPushButton:focus { border-color: #1a1a1a; }
QPushButton#go { background: #1a1a1a; border-color: #1a1a1a; color: #ffffff; font-weight: 600; }
QPushButton#go:hover { background: #33322f; }
QLabel#dim { color: #6f6c64; }
"""
COLOURS = {"you": "#1a1a1a", "model": "#6f6c64", "do": "#6f6c64", "say": "#4b4943", "note": "#a85f00", "wait": "#6f6c64",
           "ask": "#a85f00", "done": "#1a1a1a", "error": "#b3261e"}


class Bridge(QObject):
    """Carries requests from the working thread to the screen, and answers back."""
    logged = Signal(str, str)
    approve_wanted = Signal(str, bool, object)
    ask_wanted = Signal(str, bool)
    peek_wanted = Signal(str)
    taking_over = Signal()
    move_wanted = Signal(object)
    glide_wanted = Signal(object)
    lesson_wanted = Signal(object)
    finished = Signal(object)

    def __init__(self):
        super().__init__()
        self.reply: str | None = None
        self.answered, self.moved, self.arrived = threading.Event(), threading.Event(), threading.Event()
        self.box = lambda: None  # where the orb is, in screen pixels
        self.stop = threading.Event()

    def log(self, kind: str, text: str) -> None:
        self.logged.emit(kind, text)

    def _wait(self, signal, *args) -> str | None:
        before = user32.GetForegroundWindow()
        self.reply = None
        self.answered.clear()
        signal.emit(*args)
        self.answered.wait()
        # Typing an answer takes the keyboard away from the app being controlled, so hand it back.
        if before and user32.GetForegroundWindow() != before:
            user32.SetForegroundWindow(before)
            time.sleep(0.25)
        return self.reply

    def approve(self, reason: str, can_trust: bool, at=None) -> str:
        return self._wait(self.approve_wanted, reason, can_trust, at) or "no"

    def ask(self, question: str, quiet: bool = False) -> str | None:
        return self._wait(self.ask_wanted, question, quiet)

    def peek(self, picture: str) -> None:
        self.peek_wanted.emit(picture)

    def take_over(self) -> None:
        self.taking_over.emit()
        time.sleep(0.4)  # Murmur's window moves out of the way

    def clear_way(self, points) -> None:
        r = self.box()
        if r and any(r.left() - 6 <= x <= r.right() + 6 and r.top() - 6 <= y <= r.bottom() + 6 for x, y in points):
            self.moved.clear()
            self.move_wanted.emit(points)
            self.moved.wait(1)
            time.sleep(0.05)

    def glide(self, pt, kind: str) -> None:
        self.arrived.clear()
        self.glide_wanted.emit(pt)
        self.arrived.wait(0.8)

    def lesson(self, step: dict) -> None:
        self.lesson_wanted.emit(step)


BROWSER_IDLE_MS = 10 * 60 * 1000


class _NoKey(Exception):
    pass


class Pilot(QObject):
    task_started = Signal()
    settings_saved = Signal()

    def __init__(self, settings: Settings, ledger: Ledger, make_runner=None, get_board=lambda: None, talk_keys=lambda: ""):
        super().__init__()
        self.settings, self.ledger = settings, ledger
        self.get_board = get_board  # Murmur's full-screen board, where explanations are drawn
        self.board = None
        self.lesson = None  # the last explanation, while it is still on screen
        self.drawing = False  # the current job has started drawing
        self.stop = threading.Event()
        self.worker: threading.Thread | None = None
        self.runner = None
        self.gate = Gate(Inspector(), ask_every_action=settings.ask_every_action)
        self.make_runner = make_runner or self._runner
        self.browser = Browser()  # for jobs in the background
        self.free_browser = Browser(SIGNED_OUT)  # and one that isn't signed in to anything, for the free model
        self.background = False
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.timeout.connect(lambda: self.worker or threading.Thread(target=self._close_browsers, daemon=True).start())
        self.panel = Panel(self)
        self.orb = Orb(settings.orb_spot, self._save_spot, talk_keys)
        self.pointer = Pointer()
        self._esc = 0.0
        b = self.bridge = Bridge()
        b.box = lambda: self.orb.box() if self.orb.isVisible() else None
        b.logged.connect(self._log)
        b.approve_wanted.connect(self._show_approve)
        b.ask_wanted.connect(self._show_ask)
        b.move_wanted.connect(self._dodge)
        b.glide_wanted.connect(lambda pt: self.pointer.go(*pt))
        b.lesson_wanted.connect(self._draw)
        b.peek_wanted.connect(self.panel.peek)
        b.taking_over.connect(self._take_over)
        b.finished.connect(self._finished)
        self.pointer.arrived.connect(b.arrived.set)
        self.orb.stop_clicked.connect(self.request_stop)
        self.orb.answered.connect(self._answer)
        self.orb.typed.connect(self.submit)
        self.orb.panel_wanted.connect(lambda: self.panel.open())

    # --- running a job ----------------------------------------------------------------------------------------
    def _runner(self) -> Runner:
        def client():
            key = keystore.load_key()
            if not key:
                raise _NoKey
            return anthropic.Anthropic(api_key=key, timeout=180)
        desktop = Desktop()
        self.gate.reader = Reader(desktop.grab, desktop.width, desktop.height)
        return Runner(client, desktop, self.gate, self.ledger, self.bridge, self.settings, self.stop, browser=self.browser,
                      free_browser=self.free_browser)

    def submit(self, task: str) -> None:
        if self.worker:
            return
        lesson = self.lesson if self.board_open() and not SIMPLE.match(task) else None
        if self.board_open():
            self.board.follow_up() if lesson else self.board.close_board()
        self.lesson, self.drawing = None, False
        self.follow_up = lesson is not None
        if lesson or wants_lesson(task):
            self._warm_up_board()
        self.stop.clear()
        self.background = bool(ASKED.search(task)) and not lesson
        self.idle.stop()
        self.panel.begin(task)
        self.orb.working("Working in the background" if self.background else "Working", heard=task)
        choice = self.panel.choice.currentData()
        self.runner = runner = self.make_runner()

        def work():
            try:
                result = runner.run(task, choice, **({"lesson": lesson} if lesson else {}))
                out = (result.status, result.text)
                self._next_lesson = result.lesson
            except _NoKey:
                out = ("key", "Add your Claude API key first.")
            except Exception as e:  # keep Murmur alive and say what happened
                out = ("error", f"Something went wrong: {type(e).__name__}: {e}")
            self.bridge.finished.emit(out)

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        if not self.background:  # it won't touch the user's windows, so they can stay where they are
            self.task_started.emit()

    def _take_over(self) -> None:
        self.background = False
        self.task_started.emit()

    def request_stop(self) -> None:
        if self.worker:
            self.stop.set()
            self._answer(None)
            self.orb.thinking("Stopping")
        elif self.board_open():
            self.board.close_board()

    def _finished(self, out) -> None:
        status, text = out
        self.worker = self.runner = None
        self.idle.start(BROWSER_IDLE_MS)
        self.pointer.rest()
        self.orb.place()
        self._log({"done": "done", "stopped": "note"}.get(status, "error"), text)
        if self.drawing and self.board_open():
            self.lesson, self._next_lesson = self._next_lesson, None
            self.board.lesson_done()
            self.orb.rest() if status == "done" else self.orb.note("Stopped") if status == "stopped" else self.orb.done(text, ok=False)
        elif status == "stopped":
            self.orb.note("Stopped")
        else:
            self.orb.done(text, ok=status == "done")
        if status == "key":
            self.panel.open(settings=True)
        self.panel.refresh()

    # --- explaining ------------------------------------------------------------------------------------------
    follow_up = False
    _next_lesson = None

    def board_open(self) -> bool:
        return self.board is not None and self.board.isVisible()

    def _have_board(self) -> bool:
        if self.board is None:
            self.board = self.get_board()
            if self.board is not None:
                self.board.closed.connect(self._board_closed)
        return self.board is not None

    def _warm_up_board(self) -> None:
        """Claude needs a few seconds to write the first step. Get the voice ready meanwhile."""
        if self._have_board():
            self.board.warm_up()

    def _draw(self, step: dict) -> None:
        if self.stop.is_set() or not self._have_board():
            return
        first = not self.drawing and not (self.follow_up and self.board_open())
        if not self.drawing:
            self.orb.rest()
        self.drawing = True
        self.panel.log("say", step["say"])
        self.board.lesson_step(step, first)

    def _board_closed(self) -> None:
        self.lesson = None
        if self.worker and (self.drawing or self.follow_up):
            self.request_stop()

    # --- what the user says and types -------------------------------------------------------------------------
    def listening(self, levels, hands_free: bool = False) -> None:
        if self.board_open():
            self.board.hold(True)  # so it doesn't talk over the user, or hear itself
        self.orb.listening(levels, hands_free)

    def hearing(self) -> None:
        self.orb.thinking()

    def quiet(self) -> None:
        """The recording was dropped, so go back to whatever was on screen."""
        if self.board_open():
            self.board.hold(False)
        self._restore() if self.worker and not self.drawing else self.orb.rest()

    def _restore(self) -> None:
        if self._pending:
            self._pending()
        else:
            self.orb.working(self._step)

    _pending = None  # redraws an open question
    _step = "Working"

    def heard(self, text: str) -> str:
        """Act on something the user said, and return what happened to it."""
        text = text.strip()[:4000]
        stop = bool(STOP_WORDS.fullmatch(re.sub(r"[^\w\s]", "", text).strip()))
        if not self.worker:
            if self.board_open() and (stop or not text):
                self.orb.rest()
                self.board.close_board() if stop else self.board.hold(False)
                return "stopped" if stop else "unsure"
            if not text or stop:
                self.orb.note("Nothing to stop" if stop else "Didn't catch that")
                return "idle" if stop else "unsure"
            self.submit(text)
            return "started"
        if stop:
            self.request_stop()
            return "stopped"
        if not text:
            self._restore()
            return "unsure"
        if self.orb_asks == "question":
            self._log("you", text)
            self._answer(text)
            return "answered"
        if self.orb_asks == "approval":
            # Allowing a risky step always takes a click, because a misheard word must not count as a yes.
            self._restore()
            return "waiting"
        self.runner.add(text)
        self._log("you", text)
        self.orb.working(self._step, heard=text)
        if self.board_open():
            self.board.hold(False)
        return "added"

    orb_asks = ""  # "question" or "approval" while one is open

    def ask_by_typing(self) -> None:
        if not self.worker:
            self.orb.typing()

    def esc(self) -> None:
        """Esc twice within a second stops the job. PC Pilot's own Esc presses don't count."""
        if self.board_open() and self.board.passing:  # just pointing at something, so one Esc is enough
            return self.board.close_board()
        now = time.monotonic()
        if self.runner is not None and getattr(self.runner, "background", False):
            return  # the user is busy in other apps, where Esc is meant for them
        if not self.worker or now - getattr(getattr(self.runner, "desktop", None), "esc_at", 0.0) < 0.4:
            return
        if now - self._esc < 1.0:
            self._esc = 0.0
            self.request_stop()
        else:
            self._esc = now

    # --- questions from the working thread --------------------------------------------------------------------
    def _show_approve(self, reason: str, can_trust: bool, at) -> None:
        if self.stop.is_set():
            return self._answer(None)
        self.orb_asks = "approval"
        self._pending = lambda: self.orb.approval(reason, can_trust)
        self._pending()
        self._log("ask", reason)
        if at:
            self.pointer.wait_here(True)
            self._dodge([at])

    def _show_ask(self, question: str, quiet: bool = False) -> None:
        if self.stop.is_set():
            return self._answer(None)
        self.orb_asks = "question"
        self._pending = lambda: self.orb.question(question, quiet)
        self._pending()

    def _answer(self, value: str | None) -> None:
        if self.orb_asks:
            self.orb_asks, self._pending = "", None
            self.pointer.wait_here(False)
            self.orb.working("Working")
        self.bridge.reply = value or None
        self.bridge.answered.set()

    def _dodge(self, points) -> None:
        self.orb.dodge(points)
        self.bridge.moved.set()

    # --- odds and ends ----------------------------------------------------------------------------------------
    def _log(self, kind: str, text: str) -> None:
        if kind in ("do", "wait") and not self.stop.is_set():
            self._step = text
            self.orb.step(text)
        self.panel.log(kind, text)

    def _save_spot(self, spot: str) -> None:
        self.settings.orb_spot = spot
        self.settings.save()

    def shutdown(self) -> None:
        self.request_stop()
        self.panel.release_keys()
        self._close_browsers()

    def _close_browsers(self) -> None:
        self.browser.close()
        self.free_browser.close()


class Panel(QWidget):
    """What PC Pilot did, what it cost, and its settings. Only opens when asked for."""

    def __init__(self, pilot: Pilot):
        super().__init__()
        self.pilot = pilot
        self._cost = ""
        self.setObjectName("root")
        self.setWindowTitle("PC Pilot")
        self.setStyleSheet(STYLE.replace("%down%", (DATA.parent / "ui" / "down.png").as_posix()))
        self.resize(430, 540)
        self.pages = QStackedWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.addWidget(self.pages)
        self.pages.addWidget(self._activity_page())
        self.pages.addWidget(self._settings_page())
        hwnd = int(self.winId())
        self.hotkeys = [bool(user32.RegisterHotKey(hwnd, 1, CTRL_ALT, 0x51)),
                        bool(user32.RegisterHotKey(hwnd, 2, CTRL_ALT, 0x50))]
        self.log("model", "Hold your PC Pilot keys and say what you want done, or press Ctrl+Alt+P and type it.\n"
                          "While it works, it sends pictures of your main screen to the company whose model you chose, so close anything private first.\n"
                          "To stop it, press Esc twice or Ctrl+Alt+Q, or push the mouse into the top-left corner.")
        self.refresh()

    def _activity_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        col.addWidget(self.view, 1)
        self.glimpse = QLabel()  # what the background browser looks like, while it works
        self.glimpse.setAccessibleName("What PC Pilot's own browser is showing")
        self.glimpse.hide()
        col.addWidget(self.glimpse, 0, Qt.AlignmentFlag.AlignHCenter)
        row = QHBoxLayout()
        self.choice = QComboBox()
        self.choice.setAccessibleName("Model")
        self._fill_choices()
        row.addWidget(QLabel("Model"))
        row.addWidget(self.choice, 1)
        row.addWidget(QPushButton("Settings", clicked=self._to_settings))
        col.addLayout(row)
        self.spend = QLabel(objectName="dim")
        col.addWidget(self.spend)
        return page

    def _settings_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.key_state = QLabel(objectName="dim")
        self.key = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Paste a new key to save or replace it")
        self.month = QDoubleSpinBox(prefix="$", decimals=0, minimum=1, maximum=10000)
        self.task = QDoubleSpinBox(prefix="$", decimals=2, minimum=0.05, maximum=100, singleStep=0.25)
        for box in (self.month, self.task):
            box.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.every = QCheckBox("Ask me before every action")
        self.free = QCheckBox("Use a free model on this PC for simple background look-ups")
        self.free.setToolTip(f"Needs {self.pilot.settings.free_model} in Ollama. Your model for quick jobs takes over when it gets stuck.")
        form.addRow("Claude API key", self.key)
        form.addRow(self.key_state)
        form.addRow("Stop for the month at", self.month)
        form.addRow("Check with me when one task passes", self.task)
        form.addRow(self.every)
        form.addRow(self.free)
        col.addLayout(form)
        col.addWidget(QPushButton("Open the API keys page", clicked=lambda: QDesktopServices.openUrl(
            QUrl("https://platform.claude.com/keys/api-keys"))))
        col.addWidget(QPushButton("Sign in to sites for background jobs", clicked=self._sign_in))
        self.forget = QPushButton("Remove the saved key", clicked=self._forget_key)
        col.addWidget(self.forget)
        col.addStretch(1)
        row = QHBoxLayout()
        row.addWidget(QPushButton("Cancel", clicked=lambda: self.pages.setCurrentIndex(0)))
        row.addWidget(QPushButton("Save", objectName="go", clicked=self._save_settings))
        col.addLayout(row)
        return page

    def _fill_choices(self) -> None:
        """The models this user has chosen, each one once."""
        s, was = self.pilot.settings, self.choice.currentData()
        self.choice.clear()
        self.choice.addItem("Pick for me", "auto")
        self.choice.addItem("Free models only", "local")
        seen = set()
        for role in LADDER:
            m = s.model(role)
            if m.id not in seen:
                seen.add(m.id)
                self.choice.addItem(m.label, role)
        self.choice.setCurrentIndex(max(0, self.choice.findData(was)))

    def open(self, settings: bool = False) -> None:
        self._fill_choices()
        self._to_settings() if settings else self.pages.setCurrentIndex(0)
        self.refresh()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # --- settings ---------------------------------------------------------------------------------------------
    def _to_settings(self) -> None:
        s = self.pilot.settings
        self.key.clear()
        has = bool(keystore.load_key())
        self.key_state.setText("A key is saved in Windows Credential Manager." if has else "No key is saved yet.")
        self.forget.setVisible(has)
        self.month.setValue(s.month_cap)
        self.task.setValue(s.task_cap)
        self.every.setChecked(s.ask_every_action)
        self.free.setChecked(s.use_free_model)
        self.pages.setCurrentIndex(1)

    def _save_settings(self) -> None:
        s, new = self.pilot.settings, self.key.text().strip()
        if new:
            if not new.startswith("sk-ant-"):
                QMessageBox.warning(self, "PC Pilot", "That doesn't look like a Claude API key. They start with sk-ant-.")
                return
            keystore.save_key(new)
            self.key.clear()
        s.month_cap, s.task_cap = self.month.value(), self.task.value()
        s.ask_every_action = self.pilot.gate.ask_every_action = self.every.isChecked()
        s.use_free_model = self.free.isChecked()
        s.save()
        self.pilot.settings_saved.emit()
        self.refresh()
        self.pages.setCurrentIndex(0)

    def _sign_in(self) -> None:
        if self.pilot.worker and self.pilot.background:
            return QMessageBox.information(self, "PC Pilot", "Its browser is busy with a job. Try again when that's done.")
        QMessageBox.information(self, "PC Pilot", "PC Pilot's own browser will open. Sign in to the sites you want background jobs to use, "
                                "then close the window.")
        try:
            self.pilot.browser.sign_in("https://www.google.com")
        except ActionError as e:
            QMessageBox.warning(self, "PC Pilot", str(e))

    def _forget_key(self) -> None:
        keystore.delete_key()
        self._to_settings()

    # --- activity ---------------------------------------------------------------------------------------------
    def begin(self, task: str) -> None:
        self._cost = ""
        self.glimpse.hide()
        self.log("you", task)

    def log(self, kind: str, text: str) -> None:
        if kind == "cost":
            self._cost = f"This task ${float(text):.3f}  ·  "
            return self.refresh()
        look, block = QTextCharFormat(), QTextBlockFormat()
        look.setForeground(QColor(COLOURS[kind]))
        look.setFontWeight(QFont.Weight.DemiBold if kind in ("you", "ask") else QFont.Weight.Normal)
        block.setTopMargin({"you": 16, "done": 8, "error": 8, "ask": 8}.get(kind, 3))
        cur = QTextCursor(self.view.document())
        cur.movePosition(QTextCursor.MoveOperation.End)
        if self.view.document().isEmpty():
            cur.setBlockFormat(QTextBlockFormat())
        else:
            cur.insertBlock(block)
        cur.insertText(text.replace("\n", "\u2028"), look)
        bar = self.view.verticalScrollBar()
        QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))

    def peek(self, picture: str) -> None:
        pm = QPixmap()
        pm.loadFromData(base64.b64decode(picture))
        ratio = self.devicePixelRatioF()
        pm = pm.scaledToWidth(round(384 * ratio), Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(ratio)
        self.glimpse.setPixmap(pm)
        self.glimpse.show()

    def refresh(self) -> None:
        total, cap = self.pilot.ledger.month_total(), self.pilot.settings.month_cap
        self.spend.setText(f"{self._cost}This month ${total:.2f} of ${cap:.0f}")

    # --- shortcuts --------------------------------------------------------------------------------------------
    def nativeEvent(self, kind, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_HOTKEY:
            self.pilot.request_stop() if msg.wParam == 1 else self.pilot.ask_by_typing()
            return True, 0
        return False, 0

    def release_keys(self) -> None:
        for i in (1, 2):
            user32.UnregisterHotKey(int(self.winId()), i)

    def showEvent(self, e):
        super().showEvent(e)
        hide_from_capture(self)  # it holds the job history, which Claude doesn't need to see
