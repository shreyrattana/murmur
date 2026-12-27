"""The full-screen explainer board: a see-through web page drawn over the screen, plus the narration voice."""
import functools
import http.server
import json
import os
import ctypes
import threading
import time
from ctypes import wintypes

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .config import ROOT, log

WEB = os.path.join(ROOT, "web")
user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetWindowLongPtrW.argtypes, user32.GetWindowLongPtrW.restype = (wintypes.HWND, ctypes.c_int), ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def start_server():
    handler = functools.partial(_Quiet, directory=WEB)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


class Voice:
    """Windows' built-in voice, spoken without blocking. Calls on_done when a line finishes."""

    def __init__(self, on_done):
        self.on_done = on_done
        self.v = None
        try:
            import win32com.client
            self.v = win32com.client.Dispatch("SAPI.SpVoice")
            for tok in self.v.GetVoices():
                if "Zira" in tok.GetDescription():
                    self.v.Voice = tok
            self.v.Rate = 1
        except Exception:
            log.exception("voice unavailable")
        self.speaking = False
        self.timer = QTimer()
        self.timer.timeout.connect(self._poll)

    def say(self, text):
        if not self.v:
            QTimer.singleShot(int(1000 + 380 * len(text.split())), self.on_done)
            return
        self.v.Speak(text, 1 | 2)  # async, cut off whatever was playing
        self.speaking = True
        self.timer.start(120)

    def stop(self):
        self.speaking = False
        self.timer.stop()
        if self.v:
            try:
                self.v.Speak("", 1 | 2)
            except Exception:
                pass

    def _poll(self):
        try:
            done = self.v.Status.RunningState == 1
        except Exception:
            done = True
        if done and self.speaking:
            self.speaking = False
            self.timer.stop()
            self.on_done()


class _Page(QWebEnginePage):
    message = Signal(str)

    def javaScriptConsoleMessage(self, level, msg, line, source):
        if msg.startswith("MURMUR:"):
            self.message.emit(msg[7:])
        elif level != QWebEnginePage.JavaScriptConsoleMessageLevel.InfoMessageLevel:
            log.warning("board js: %s (%s:%s)", msg, source, line)


class Board(QWidget):
    closed = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.port = start_server()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.view = QWebEngineView(self)
        self.page = _Page(self.view)
        self.page.setBackgroundColor(QColor(0, 0, 0, 0))
        s = self.page.settings()
        s.setAttribute(QWebEngineSettings.WebGLEnabled, True)
        s.setAttribute(QWebEngineSettings.Accelerated2dCanvasEnabled, True)
        self.view.setPage(self.page)
        lay.addWidget(self.view)
        self.page.message.connect(self._on_message)
        self.ready = False
        self.pending = None
        self.passing = self.armed = False
        self.before, self.until = None, 0.0
        self.clicks = QTimer(self)
        self.clicks.timeout.connect(self._watch_clicks)
        self.muted = False
        self.voice = Voice(lambda: self.js("Murmur.spoken()"))
        self.page.loadFinished.connect(self._loaded)
        self.page.load(QUrl(f"http://127.0.0.1:{self.port}/board.html"))

    def _loaded(self, ok):
        self.ready = ok
        if not ok:
            log.error("board page failed to load")
        if self.pending:
            p, self.pending = self.pending, None
            self.present(p)

    def js(self, code):
        self.page.runJavaScript(code)

    def present(self, payload):
        if not self.ready:
            self.pending = payload
            return
        self.pass_clicks(False)
        lesson = payload.get("mode") == "sketch"  # PC Pilot only sees the main screen
        scr = (None if lesson else QGuiApplication.screenAt(QCursor.pos())) or QGuiApplication.primaryScreen()
        self.setGeometry(scr.geometry())
        self.view.setZoomFactor(max(1.0, min(1.6, scr.geometry().width() / 1920)))
        if not self.isVisible():
            self.before = user32.GetForegroundWindow()
        payload = dict(payload, muted=self.muted)
        self.js(f"Murmur.show({json.dumps(payload)})")
        self.show()
        self.raise_()
        self.activateWindow()
        self.view.setFocus()

    # ---- lessons from PC Pilot: steps arrive one at a time
    def lesson_step(self, step, first):
        if first:
            self.present({"mode": "sketch", "title": step.get("title", ""), "steps": [step], "vw": step["vw"], "vh": step["vh"]})
        elif self.pending:
            self.pending["steps"].append(step)
        else:
            self.js(f"Murmur.add({json.dumps(step)})")

    def lesson_done(self):
        self.js("Murmur.finish()")

    def hold(self, on):
        """Go quiet while the user is talking, then carry on."""
        self.js(f"Murmur.hold({'true' if on else 'false'})")

    def follow_up(self):
        self.pass_clicks(False)
        self.js("Murmur.follow()")

    def close_board(self):
        self.js("Murmur.close()")

    def pass_clicks(self, on):
        """While only pointing at something, let clicks reach the app underneath, and go away after one."""
        if on == self.passing:
            return
        self.passing = on
        h, ex = int(self.winId()), -20
        style = user32.GetWindowLongPtrW(h, ex)
        flags = 0x20 | 0x80000 | 0x08000000  # see-through to the mouse, layered, never takes the keyboard
        user32.SetWindowLongPtrW(h, ex, style | flags if on else style & ~0x08000020)
        if on:
            if self.before:
                user32.SetForegroundWindow(self.before)
            self.until = time.monotonic() + 45
            self.armed = False
            self.clicks.start(40)
        else:
            self.clicks.stop()

    def _watch_clicks(self):
        down = user32.GetAsyncKeyState(1) & 0x8000 or user32.GetAsyncKeyState(2) & 0x8000
        if not down:
            self.armed = True
        elif self.armed:
            self.clicks.stop()
            QTimer.singleShot(150, self.close_board)
        if time.monotonic() > self.until:
            self.clicks.stop()
            self.close_board()

    def _on_message(self, msg):
        if msg == "close":
            self.voice.stop()
            self.pass_clicks(False)
            self.hide()
            self.closed.emit()
        elif msg == "pointing":
            self.pass_clicks(True)
        elif msg.startswith("say:"):
            if self.muted:
                return
            self.voice.say(msg[4:])
        elif msg == "hush":
            self.voice.stop()
        elif msg in ("mute", "unmute"):
            self.muted = msg == "mute"
            if self.muted:
                self.voice.stop()
        elif msg.startswith("log:"):
            log.info("board: %s", msg[4:])
