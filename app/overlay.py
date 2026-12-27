"""The floating bar at the bottom of the screen."""
import math
import time

import numpy as np
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

BG = QColor(17, 17, 20, 236)
EDGE = QColor(255, 255, 255, 34)
WHITE = QColor(245, 245, 247)
VIOLET = QColor(167, 155, 255)
CORAL = QColor(255, 107, 90)
MINT = QColor(94, 230, 168)
AMBER = QColor(255, 196, 92)
N_BARS = 17


class Overlay(QWidget):
    W, H = 560, 90

    def __init__(self, recorder, settings):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.recorder = recorder
        self.settings = settings
        self.mode = "idle"          # idle | listening | processing | message
        self.hands_free = False
        self.command = False
        self.agent = False
        self.pilot = False
        self.message = ""
        self.message_until = 0.0
        self.cw, self.ch = 40.0, 7.0  # current capsule size (animated)
        self.alpha = 0.0
        self.bars = np.zeros(N_BARS)
        self.t0 = time.time()
        self.resize(self.W, self.H)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)
        self._place()
        self.refresh_idle()

    # ------------------------------------------------------------ state
    def _place(self):
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        self.move(g.center().x() - self.W // 2, g.bottom() - self.H + 6)

    def refresh_idle(self):
        if self.mode == "idle":
            if self.settings["show_idle_bar"]:
                self.show()
            else:
                self.hide() if self.alpha <= 0.01 else None

    def listening(self, kind="dictate"):
        self._place()
        self.mode, self.hands_free = "listening", False
        self.command = kind == "command"
        self.pilot = kind == "pilot"
        self.agent = kind == "agent" or self.pilot
        self.bars[:] = 0
        self.show()
        self.raise_()

    def set_hands_free(self):
        self.hands_free = True

    def set_command(self):
        self.command = True

    def processing(self):
        self.mode = "processing"

    def flash(self, text, seconds=1.8):
        self.mode = "message"
        self.message = text
        self.message_until = time.time() + seconds
        self.show()

    def idle(self):
        self.mode = "idle"
        self.hands_free = self.command = self.agent = self.pilot = False

    # ------------------------------------------------------------ animation
    def _target(self):
        if self.mode == "listening":
            return (178 if self.hands_free or self.command or self.agent else 150), 38, 1.0
        if self.mode == "processing":
            return 92, 38, 1.0
        if self.mode == "message":
            fm_w = 26 + 7.2 * len(self.message)
            return min(self.W - 20, max(120, fm_w)), 38, 1.0
        return 44, 8, (0.85 if self.settings["show_idle_bar"] else 0.0)

    def _tick(self):
        if self.mode == "message" and time.time() > self.message_until:
            self.idle()
        tw, th, ta = self._target()
        k = 0.22
        self.cw += (tw - self.cw) * k
        self.ch += (th - self.ch) * k
        self.alpha += (ta - self.alpha) * 0.2
        if self.mode == "listening":
            lv = list(self.recorder.levels)[-N_BARS:]
            lv = [0.0] * (N_BARS - len(lv)) + lv
            db = 20 * np.log10(np.array(lv) + 1e-9)
            norm = np.clip((db + 58) / 38, 0, 1)
            # fold so the loudest, newest sound sits in the middle and spreads outward
            mid = N_BARS // 2
            shaped = np.zeros(N_BARS)
            for i in range(N_BARS):
                d = abs(i - mid)
                shaped[i] = norm[-1 - d] * (1 - d / (mid + 3))
            self.bars += (shaped - self.bars) * 0.45
        else:
            self.bars *= 0.8
        if self.alpha < 0.01 and self.mode == "idle" and not self.settings["show_idle_bar"]:
            if self.isVisible():
                self.hide()
            return
        self.update()

    def paintEvent(self, _):
        if self.alpha < 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.alpha)
        cx, cy = self.W / 2, self.H - 26
        r = QRectF(cx - self.cw / 2, cy - self.ch / 2, self.cw, self.ch)
        rad = self.ch / 2
        # soft shadow
        for i in range(6, 0, -1):
            s = QPainterPath()
            s.addRoundedRect(r.adjusted(-i * 1.6, -i * 1.2 + 3, i * 1.6, i * 1.6 + 3), rad + i * 1.6, rad + i * 1.6)
            p.fillPath(s, QColor(0, 0, 0, 7))
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        p.fillPath(path, BG)
        p.setPen(QPen(EDGE, 1))
        p.drawPath(path)
        if self.ch < 20:
            return
        t = time.time() - self.t0
        if self.mode == "listening":
            accent = AMBER if self.pilot else MINT if self.agent else VIOLET if self.command else WHITE
            x0 = cx - (N_BARS * 6) / 2 + 3
            if self.hands_free or self.command or self.agent:
                x0 += 10
                dot = CORAL if self.hands_free else AMBER if self.pilot else MINT if self.agent else VIOLET
                pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 5))
                c = QColor(dot)
                c.setAlphaF(pulse)
                p.setBrush(c)
                p.setPen(Qt.NoPen)
                p.drawEllipse(QRectF(r.left() + 13, cy - 4, 8, 8))
            p.setPen(Qt.NoPen)
            for i, v in enumerate(self.bars):
                h = 3 + v * 20
                c = QColor(accent)
                c.setAlphaF(0.55 + 0.45 * v)
                p.setBrush(c)
                p.drawRoundedRect(QRectF(x0 + i * 6 - 1.5, cy - h / 2, 3, h), 1.5, 1.5)
        elif self.mode == "processing":
            p.setPen(Qt.NoPen)
            for i in range(3):
                ph = t * 6 - i * 0.9
                lift = max(0.0, math.sin(ph)) * 5
                c = QColor(WHITE)
                c.setAlphaF(0.45 + 0.55 * max(0.0, math.sin(ph)))
                p.setBrush(c)
                p.drawEllipse(QRectF(cx - 15 + i * 12, cy - 3 - lift, 6, 6))
        elif self.mode == "message":
            p.setPen(WHITE)
            f = QFont("Segoe UI Variable Text", 10)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            from PySide6.QtGui import QFontMetrics
            msg = QFontMetrics(f).elidedText(self.message, Qt.ElideRight, int(r.width() - 28))
            p.drawText(r, Qt.AlignCenter, msg)
