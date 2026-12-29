"""What you see while PC Pilot works: a floating orb with a status pill, and its own pointer.

Both are left out of screenshots, so Claude never sees or clicks them.
"""
from __future__ import annotations

import ctypes
import math
import time
from ctypes import wintypes

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QVBoxLayout,
                               QWidget)

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SetWindowDisplayAffinity.argtypes = (wintypes.HWND, wintypes.DWORD)
user32.GetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int)
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
HIDE_FROM_CAPTURE, EX_STYLE, NO_ACTIVATE = 0x11, -20, 0x08000000

AMBER, CORAL, CREAM, INK = QColor("#FFC45C"), QColor("#FF6B5A"), QColor("#FFF6E4"), QColor("#17171A")
BARS = 5
STYLE = """
* { font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 13px; color: #f5f3ee; }
QFrame#pill, QFrame#card { background: rgba(23, 23, 26, 238); border: 1px solid rgba(255, 255, 255, 38); }
QFrame#pill { border-radius: 17px; }
QFrame#card { border-radius: 16px; }
QLabel#state { font-weight: 600; }
QLabel#text { font-size: 14px; }
QLineEdit { background: rgba(255, 255, 255, 20); border: 1px solid rgba(255, 255, 255, 46); border-radius: 9px;
  padding: 8px 10px; font-size: 14px; selection-background-color: #8a6420; }
QLineEdit:focus { border-color: #ffc45c; }
QPushButton { background: rgba(255, 255, 255, 26); border: 1px solid rgba(255, 255, 255, 40); border-radius: 9px; padding: 7px 14px; }
QPushButton:hover { background: rgba(255, 255, 255, 46); }
QPushButton#yes { background: #ffc45c; border-color: #ffc45c; color: #2a1c05; font-weight: 600; }
QPushButton#yes:hover { background: #ffd27f; }
QPushButton#link { background: transparent; border: none; color: #c9c4ba; padding: 7px 6px; }
QPushButton#link:hover { color: #ffffff; }
QMenu { background: #1d1d20; border: 1px solid #3a3a3f; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 5px; }
QMenu::item:selected { background: #3a3a3f; }
"""


def hide_from_capture(w: QWidget) -> bool:
    return bool(user32.SetWindowDisplayAffinity(int(w.winId()), HIDE_FROM_CAPTURE))


class StopButton(QPushButton):
    def __init__(self):
        super().__init__()
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Stop (or press Esc twice)")
        self.setAccessibleName("Stop")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(CREAM if self.underMouse() else QColor(245, 243, 238))
        p.drawEllipse(QRectF(1, 1, 22, 22))
        p.setBrush(INK)
        p.drawRoundedRect(QRectF(8, 8, 8, 8), 2, 2)


class Orb(QWidget):
    """The orb, its pill, and a card for questions, answers and typing."""
    stop_clicked = Signal()
    answered = Signal(object)  # "yes", "no", "trust", typed text, or None
    typed = Signal(str)
    panel_wanted = Signal()

    W, TOP, R = 460, 82, 25

    def __init__(self, spot: str = "center", save_spot=lambda s: None, talk_keys=lambda: ""):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("PC Pilot")
        self.setStyleSheet(STYLE)
        self.spot, self.save_spot, self.talk_keys = spot, save_spot, talk_keys
        self.mode = "hidden"
        self.levels = lambda: []
        self.bars = [0.0] * BARS
        self.fade = self.fade_to = 0.0
        self.t0 = time.monotonic()
        self.sleep_at = 0.0
        self.before = None  # the window to give the keyboard back to after typing
        self._grab: QPoint | None = None
        self._dragged = False
        self._build()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.hidden_from_capture = hide_from_capture(self)
        self._take_keys(False)

    def _build(self) -> None:
        self.setFixedWidth(self.W)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, self.TOP, 0, 8)
        col.setSpacing(8)
        self.pill = QFrame(objectName="pill")
        self.pill.setFixedHeight(34)
        row = QHBoxLayout(self.pill)
        row.setContentsMargins(15, 0, 6, 0)
        row.setSpacing(9)
        self.state = QLabel(objectName="state")
        self.stop = StopButton()
        self.stop.clicked.connect(self.stop_clicked)
        row.addWidget(self.state)
        row.addWidget(self.stop)
        col.addWidget(self.pill, 0, Qt.AlignmentFlag.AlignHCenter)

        self.card = QFrame(objectName="card")
        self.card.setMaximumWidth(self.W - 20)
        c = QVBoxLayout(self.card)
        c.setContentsMargins(16, 13, 16, 13)
        c.setSpacing(10)
        self.text = QLabel(objectName="text")
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        self.text.setWordWrap(True)
        self.field = QLineEdit()
        self.field.setMinimumWidth(360)
        self.field.returnPressed.connect(self._entered)
        self.field.installEventFilter(self)
        row = QHBoxLayout()
        self.more = QPushButton("Activity and settings", objectName="link", clicked=self._open_panel)
        self.trust = QPushButton("Allow in this app", clicked=lambda: self.answered.emit("trust"))
        self.trust.setToolTip("Stops asking about unnamed spots in this app until the job ends")
        self.no = QPushButton("Don't allow", clicked=lambda: self.answered.emit("no"))
        self.yes = QPushButton("Allow", objectName="yes")
        self.yes.clicked.connect(self._confirm)
        row.addWidget(self.more)
        row.addStretch(1)
        for b in (self.trust, self.no, self.yes):
            row.addWidget(b)
        for b in (self.more, self.trust, self.no, self.yes):
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        c.addWidget(self.text)
        c.addWidget(self.field)
        c.addLayout(row)
        col.addWidget(self.card, 0, Qt.AlignmentFlag.AlignHCenter)
        col.addStretch(1)

    # --- what it is doing -------------------------------------------------------------------------------------
    def listening(self, levels, hands_free: bool = False) -> None:
        self.levels = levels
        self._set("listening", f"Listening. {self.talk_keys()} when done" if hands_free and self.talk_keys() else "Listening")

    def thinking(self, label: str = "One moment") -> None:
        self._set("thinking", label)

    def working(self, label: str, heard: str = "") -> None:
        """Working on it. With `heard`, the request is shown for a moment, so a mishearing is easy to spot."""
        self._set("working", label, heard)
        if heard:
            QTimer.singleShot(4500, lambda: self.mode == "working" and self.text.text() == heard and self._card(""))

    def step(self, label: str) -> None:
        if self.mode in ("working", "thinking"):
            self.mode = "working"
            self._label(label)

    def question(self, text: str, quiet: bool = False) -> None:
        self._set("asking", "Needs an answer", text)
        self.field.setPlaceholderText(f"Type it, or hold {self.talk_keys()} and say it" if self.talk_keys() else "Type your answer")
        self._buttons(field=True, yes="Reply")
        if not quiet:  # the user may be typing somewhere else
            self._focus()

    def approval(self, reason: str, can_trust: bool) -> None:
        self._set("approving", "Allow this?", reason)
        self._buttons(yes="Allow", no=True, trust=can_trust)

    def typing(self) -> None:
        self._set("typing", "What should I do?")
        self.stop.hide()
        self.text.hide()
        self.card.show()
        self.field.setPlaceholderText("Open Spotify and play something calm")
        self._buttons(field=True, yes="Start", more=True)
        self._focus()

    def done(self, text: str, ok: bool = True) -> None:
        self._set("done" if ok else "failed", "Done" if ok else "Stopped here", text)
        self.stop.hide()
        self._fit()
        self.sleep_at = time.monotonic() + min(14, 4 + len(text) / 16)

    def note(self, text: str) -> None:
        """A short message on the pill, then back to rest."""
        self._set("thinking", text)
        self.stop.hide()
        self._fit()
        self.sleep_at = time.monotonic() + 2.2

    def rest(self) -> None:
        self._let_go()
        self.mode, self.fade_to = "hidden", 0.0

    # --- putting that on screen -------------------------------------------------------------------------------
    def _set(self, mode: str, label: str, text: str = "") -> None:
        self._let_go()
        self.mode, self.sleep_at = mode, 0.0
        self.stop.setVisible(mode in ("thinking", "working", "asking", "approving"))
        self._buttons()
        self._label(label)
        self._card(text)
        self.fade_to = 1.0
        if not self.isVisible():
            self.fade = 0.0
            self.setWindowOpacity(0.0)
            self.place()
            self.show()
        self.raise_()
        self.clock.start(16)

    def _label(self, label: str) -> None:
        m = QFontMetrics(self.state.font())
        self.state.setText(m.elidedText(label.strip(), Qt.TextElideMode.ElideRight, 330))
        self._fit()

    def _card(self, text: str) -> None:
        self.text.setText(text)
        self.text.setVisible(bool(text))
        m = QFontMetrics(self.text.font())
        self.text.setFixedWidth(min(self.W - 56, max(150, m.horizontalAdvance(text) + 8)) if text else 0)
        self.card.setVisible(bool(text))
        self._fit()

    def _buttons(self, field=False, yes="", no=False, trust=False, more=False) -> None:
        self.field.setVisible(field)
        self.field.clear()
        self.yes.setText(yes)
        for b, on in ((self.yes, bool(yes)), (self.no, no), (self.trust, trust), (self.more, more)):
            b.setVisible(on)
        self._fit()

    def _fit(self) -> None:
        self.pill.setContentsMargins(0, 0, 0 if self.stop.isVisibleTo(self) else 9, 0)
        self.layout().activate()
        self.card.adjustSize()
        self.resize(self.W, self.layout().sizeHint().height())

    def place(self, spot: str | None = None) -> None:
        area = QGuiApplication.primaryScreen().availableGeometry()
        x = {"left": area.left() + 6, "right": area.right() - self.W - 6}.get(spot or self.spot,
                                                                            area.center().x() - self.W // 2)
        self.move(x, area.top() + 6)

    def box(self) -> QRect:
        """The part of the screen the orb really covers, in screen pixels."""
        r = QRect(self.W // 2 - 44, 0, 88, self.TOP)
        for w in (self.pill, self.card):
            if w.isVisible():
                r = r.united(w.geometry())
        k = self.devicePixelRatioF()
        r = r.translated(self.pos())
        return QRect(round(r.x() * k), round(r.y() * k), round(r.width() * k), round(r.height() * k))

    def dodge(self, points) -> None:
        """Move aside if PC Pilot needs to click where the orb is."""
        for spot in dict.fromkeys([self.spot, "center", "left", "right"]):
            self.place(spot)
            if not any(self.box().adjusted(-6, -6, 6, 6).contains(QPoint(*p)) for p in points):
                return

    # --- keyboard: the orb never takes it, except while you type into it --------------------------------------
    def _take_keys(self, on: bool) -> None:
        h = int(self.winId())
        s = user32.GetWindowLongPtrW(h, EX_STYLE)
        user32.SetWindowLongPtrW(h, EX_STYLE, s & ~NO_ACTIVATE if on else s | NO_ACTIVATE)

    def _focus(self) -> None:
        front = user32.GetForegroundWindow()
        if front != int(self.winId()):
            self.before = front
        self._take_keys(True)
        self.activateWindow()
        self.field.setFocus()

    def _let_go(self) -> None:
        self._take_keys(False)
        if self.before and self.isActiveWindow():
            user32.SetForegroundWindow(self.before)
        self.before = None

    def _entered(self) -> None:
        text = self.field.text().strip()
        if not text:
            return
        if self.mode == "typing":
            self.typed.emit(text)
        elif self.mode == "asking":
            self.answered.emit(text)

    def _confirm(self) -> None:
        self.answered.emit("yes") if self.mode == "approving" else self._entered()

    def _open_panel(self) -> None:
        self.rest()
        self.panel_wanted.emit()

    def eventFilter(self, obj, e):
        if obj is self.field and e.type() == e.Type.KeyPress and e.key() == Qt.Key.Key_Escape and self.mode == "typing":
            self.rest()
            return True
        return super().eventFilter(obj, e)

    # --- mouse: click the orb to type, drag it to either corner -----------------------------------------------
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < self.TOP:
            self._grab, self._dragged = e.globalPosition().toPoint() - self.pos(), False

    def mouseMoveEvent(self, e):
        if self._grab is not None:
            to = e.globalPosition().toPoint() - self._grab
            if self._dragged or (to - self.pos()).manhattanLength() > 8:
                self._dragged = True
                self.move(to)

    def mouseReleaseEvent(self, e):
        if self._grab is None:
            return
        self._grab = None
        if self._dragged:
            area = QGuiApplication.primaryScreen().availableGeometry()
            f = (self.geometry().center().x() - area.left()) / area.width()
            self.spot = "left" if f < 0.33 else "right" if f > 0.67 else "center"
            self.save_spot(self.spot)
            self.place()
        elif self.mode in ("done", "failed"):
            self.typing()

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        if self.mode in ("done", "failed", "typing"):
            menu.addAction("Type a request", self.typing)
            menu.addAction("Hide", self.rest)
        menu.addAction("Activity and settings", self.panel_wanted.emit)
        menu.exec(e.globalPos())

    # --- drawing ----------------------------------------------------------------------------------------------
    def _tick(self) -> None:
        if self.sleep_at and time.monotonic() > self.sleep_at and not self.underMouse():
            self.rest()
        self.fade += (self.fade_to - self.fade) * 0.24
        if self.fade_to == 0.0 and self.fade < 0.02:
            self.clock.stop()
            self.hide()
            return
        self.setWindowOpacity(min(1.0, self.fade))
        t = time.monotonic() - self.t0
        if self.mode == "listening":
            lv = list(self.levels())[-BARS:] or [0.0]
            loud = [max(0.0, min(1.0, (20 * math.log10(x + 1e-9) + 56) / 36)) for x in lv]
            goal = [loud[-1 - abs(i - 2) % len(loud)] * (1 - 0.16 * abs(i - 2)) for i in range(BARS)]
        elif self.mode in ("working", "thinking"):
            goal = [0.34 + 0.30 * math.sin(t * 5.2 - i * 0.95) for i in range(BARS)]
        elif self.mode in ("asking", "approving", "typing"):
            goal = [0.16 + 0.07 * math.sin(t * 2.2 - i * 0.6) for i in range(BARS)]
        else:
            goal = [0.10, 0.22, 0.34, 0.22, 0.10]
        self.bars = [b + (g - b) * 0.3 for b, g in zip(self.bars, goal)]
        self.update(0, 0, self.W, self.TOP)

    def _shape(self, cx: float, cy: float, r: float, t: float, swell: float) -> QPainterPath:
        """A soft, slowly turning blob, a little livelier when there is sound."""
        pts = []
        for i in range(48):
            a = 2 * math.pi * i / 48
            k = 1 + (0.020 + 0.05 * swell) * math.sin(3 * a + t * 1.5) + (0.014 + 0.04 * swell) * math.sin(5 * a - t * 2.1)
            pts.append(QPointF(cx + r * k * math.cos(a), cy + r * k * math.sin(a)))
        path = QPainterPath((pts[-1] + pts[0]) / 2)
        for i, q in enumerate(pts):
            path.quadTo(q, (q + pts[(i + 1) % len(pts)]) / 2)
        return path

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t, swell = time.monotonic() - self.t0, max(self.bars)
        cx, cy, r = self.W / 2, self.TOP / 2, self.R * (1 + 0.07 * swell)
        quiet = self.mode == "failed"
        glow = QRadialGradient(cx, cy, r * 1.62)
        halo = QColor(CORAL if not quiet else QColor("#8d8a86"))
        halo.setAlpha(80)
        glow.setColorAt(0.5, halo)
        halo.setAlpha(0)
        glow.setColorAt(1.0, halo)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), r * 1.62, r * 1.62)
        body = self._shape(cx, cy, r, t, swell)
        fill = QLinearGradient(cx - r, cy - r, cx + r * 0.8, cy + r)
        if quiet:
            fill.setColorAt(0, QColor("#b8b4ad"))
            fill.setColorAt(1, QColor("#77736d"))
        else:
            fill.setColorAt(0.0, QColor("#FFE2A3"))
            fill.setColorAt(0.42, AMBER)
            fill.setColorAt(1.0, CORAL)
        p.setBrush(fill)
        p.setPen(QPen(QColor(255, 255, 255, 120), 1.4))
        p.drawPath(body)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(58, 26, 10, 225))
        for i, v in enumerate(self.bars):
            h = 5 + 24 * max(0.0, v)
            p.drawRoundedRect(QRectF(cx + (i - 2) * 7 - 2, cy - h / 2, 4, h), 2, 2)


class Pointer(QWidget):
    """PC Pilot's own pointer. Clicks pass straight through it."""
    arrived = Signal()
    SIZE = 132

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.resize(self.SIZE, self.SIZE)
        self.at: QPointF | None = None
        self.a = self.b = QPointF()
        self.start = self.span = 0.0
        self.moving = self.waiting = False
        self.tap = 0.0  # when the last click ripple began
        self.fade = self.fade_to = 0.0
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.TimerType.PreciseTimer)
        self.clock.timeout.connect(self._tick)
        self.hidden_from_capture = hide_from_capture(self)

    def go(self, x: float, y: float) -> None:
        """Glide to a spot given in screen pixels, then say it has arrived."""
        k = self.devicePixelRatioF()
        self.b = QPointF(x / k, y / k)
        if self.at is None:
            c = QGuiApplication.primaryScreen().geometry().center()
            self.at = QPointF(c.x(), 60)
        self.a = QPointF(self.at)
        far = math.hypot(self.b.x() - self.a.x(), self.b.y() - self.a.y())
        self.start, self.span = time.monotonic(), 0.12 + min(0.24, far / 5000)
        self.moving, self.waiting, self.fade_to = True, False, 1.0
        self._follow()
        self.show()
        self.raise_()
        self.clock.start(10)

    def wait_here(self, on: bool) -> None:
        """Pulse a ring around the spot while the user decides."""
        self.waiting = on

    def rest(self) -> None:
        self.waiting, self.fade_to = False, 0.0

    def _follow(self) -> None:
        self.move(round(self.at.x() - self.SIZE / 2), round(self.at.y() - self.SIZE / 2))

    def _tick(self) -> None:
        now = time.monotonic()
        self.fade += (self.fade_to - self.fade) * 0.25
        if self.moving:
            f = min(1.0, (now - self.start) / self.span)
            e = f * f * (3 - 2 * f)
            bend = math.sin(math.pi * e) * min(26.0, 0.06 * math.hypot(self.b.x() - self.a.x(), self.b.y() - self.a.y()))
            self.at = QPointF(self.a.x() + (self.b.x() - self.a.x()) * e,
                              self.a.y() + (self.b.y() - self.a.y()) * e - bend)
            self._follow()
            if f >= 1.0:
                self.moving, self.tap = False, now
                self.arrived.emit()
        elif self.fade_to == 0.0 and self.fade < 0.03:
            self.clock.stop()
            self.at = None
            self.hide()
            return
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(min(1.0, self.fade))
        c, now = self.SIZE / 2, time.monotonic()
        ring = (now * 0.9) % 1.0 if self.waiting else (now - self.tap) / 0.45
        if self.waiting or (not self.moving and 0 <= ring < 1):
            q = QColor(CORAL)
            q.setAlphaF(max(0.0, 0.85 * (1 - ring)))
            p.setPen(QPen(q, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(c, c), 8 + 34 * ring, 8 + 34 * ring)
        glow = QRadialGradient(c + 8, c + 9, 26)
        g = QColor(AMBER)
        g.setAlpha(95)
        glow.setColorAt(0, g)
        g.setAlpha(0)
        glow.setColorAt(1, g)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(c + 8, c + 9), 26, 26)
        arrow = QPainterPath(QPointF(c, c))  # the tip is exactly where it clicks
        arrow.lineTo(c + 7.5, c + 23)
        arrow.quadTo(c + 9.0, c + 25.5, c + 10.8, c + 22.6)
        arrow.quadTo(c + 13.6, c + 15.4, c + 21.4, c + 12.4)
        arrow.quadTo(c + 24.6, c + 10.6, c + 21.6, c + 9.0)
        arrow.closeSubpath()
        body = QLinearGradient(c, c, c + 18, c + 22)
        body.setColorAt(0, AMBER)
        body.setColorAt(1, CORAL)
        p.setBrush(body)
        p.setPen(QPen(QColor(255, 255, 255, 235), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawPath(arrow)
