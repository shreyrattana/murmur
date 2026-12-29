"""How Murmur looks: colours, icons and small building blocks for the window. Calm and warm, no gradients."""
import ctypes
import math
import os

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QWidget

from .config import DATA, log

INK, MUTED, FAINT, LINE = "#1A1A1A", "#6F6C64", "#A8A49A", "#EAE7DF"
FRAME, PANEL, WARM, ORANGE = "#F5F4F0", "#FCFCFB", "#EEEBE3", "#FFA946"

# Simple line icons on a 24 by 24 grid.
ICONS = {
    "home": "M4.500 4.500h6v6h-6zM13.500 4.500h6v6h-6zM4.500 13.500h6v6h-6zM13.500 13.500h6v6h-6z",
    "sidebar": "M5 4.500h14a1.500 1.500 0 0 1 1.500 1.500v12a1.500 1.500 0 0 1-1.500 1.500H5A1.500 1.500 0 0 1 3.500 18V6A1.500 1.500 0 0 1 5 4.500zM9.500 4.500v15",
    "style": "M4 7V5h11v2M9.500 5v14M7.500 19h4M14 12.500V11h6.500v1.500M17.250 11v8M16 19h2.500",
    "warn": "M12 4 3 19.500h18zM12 10v4.500M12 17v.01",
    "chat": "M12 4.5c-4.7 0-8.5 3.1-8.5 7 0 2.1 1.1 4 2.9 5.3L5.6 20l3.7-1.9c.9.2 1.8.4 2.7.4 4.7 0 8.5-3.1 8.5-7s-3.800-7-8.500-7z",
    "book": "M12 6.500C10.300 5.200 7.700 4.700 3.500 4.900v13.200c4.200-.2 6.800.3 8.500 1.600 1.700-1.300 4.300-1.800 8.500-1.600V4.900c-4.200-.2-6.800.3-8.500 1.600zM12 6.500v13.200",
    "layers": "M12 3.800 3.500 8l8.500 4.200L20.500 8zM3.500 12l8.500 4.200 8.500-4.200M3.500 16l8.500 4.200 8.500-4.200",
    "sliders": "M3.500 7.500h9M18.500 7.500h2M3.500 16.500h2M11.500 16.500h9M15.500 4.700a2.800 2.800 0 1 0 0 5.600 2.800 2.800 0 1 0 0-5.600zM8.500 13.700a2.800 2.800 0 1 0 0 5.600 2.800 2.800 0 1 0 0-5.600z",
    "gear": "M12 8.800a3.200 3.200 0 1 0 0 6.400 3.200 3.200 0 1 0 0-6.400zM10.300 3.500h3.400l.5 2.400 1.700 1 2.300-.8 1.700 2.900-1.800 1.600v2l1.800 1.600-1.700 2.900-2.300-.8-1.700 1-.5 2.400h-3.400l-.5-2.400-1.700-1-2.300.8-1.700-2.900 1.800-1.600v-2L4.100 9l1.700-2.900 2.300.8 1.700-1z",
    "sparkles": "M10 5.500c.6 3.800 2 5.200 5.800 5.800-3.800.6-5.200 2-5.800 5.800-.6-3.800-2-5.200-5.800-5.800 3.800-.6 5.200-2 5.800-5.800zM18 3c.3 1.900 1 2.600 2.900 2.900-1.900.3-2.600 1-2.900 2.900-.3-1.900-1-2.600-2.900-2.900C17 5.600 17.700 4.900 18 3zM18.500 15c.3 1.700.9 2.300 2.600 2.600-1.700.3-2.300.9-2.600 2.600-.3-1.700-.9-2.300-2.600-2.600 1.700-.3 2.300-.9 2.600-2.600z",
    "out": "M6 18 18 6M8.500 6H18v9.500",
    "down": "M6 9.500l6 6 6-6",
    "mic": "M12 3.500a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0v-5a3 3 0 0 0-3-3zM5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v3M8.500 21h7",
    "wave": "M3 10.500v3M6.600 8v8M10.200 4.500v15M13.800 8v8M17.400 5.500v13M21 10.500v3",
    "search": "M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 1 0 0-13zM15.300 15.300 20.500 20.500",
    "copy": "M9 8.500h9.500a1 1 0 0 1 1 1V19a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V9.500a1 1 0 0 1 1-1zM5 15.500a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h9.500a1 1 0 0 1 1 1",
    "help": "M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 1 0 0-17zM9.600 9.600c.1-1.400 1.100-2.200 2.400-2.200 1.400 0 2.400.9 2.400 2.100 0 1.800-2.400 1.900-2.400 3.900M12 16.400v.01",
    "check": "M5 12.500l4.500 4.500L19 7.500",
}
DOTS = '<circle cx="5.500" cy="12" r="1.600"/><circle cx="12" cy="12" r="1.600"/><circle cx="18.500" cy="12" r="1.600"/>'


def pixmap(name, colour=INK, size=20, width=1.7, ratio=2.0):
    body = (f'<g fill="{colour}">{DOTS}</g>' if name == "dots" else
            f'<path d="{ICONS[name]}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'
    pm = QPixmap(round(size * ratio), round(size * ratio))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name, colour=INK, on=None, size=20, width=1.7):
    i = QIcon(pixmap(name, colour, size, width))
    if on:
        i.addPixmap(pixmap(name, on, size, width + 0.2), QIcon.Mode.Normal, QIcon.State.On)
    return i


def make_icon(size=256):
    """The Murmur icon: cream sound bars on near-black."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 256
    p.setBrush(QColor(INK))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 56 * s, 56 * s)
    draw_bars(p, 128 * s, 128 * s, 150 * s, QColor("#FBF8F0"))
    p.end()
    return pm


def draw_bars(p, cx, cy, h, colour):
    """Murmur's mark: five sound bars."""
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    w, gap = h * 0.115, h * 0.105
    x = cx - (5 * w + 4 * gap) / 2
    for k in (0.36, 0.72, 1.0, 0.58, 0.30):
        p.drawRoundedRect(QRectF(x, cy - h * k / 2, w, h * k), w / 2, w / 2)
        x += w + gap


def mark(size=26, ratio=2.0):
    pm = QPixmap(round(size * ratio), round(size * ratio))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    draw_bars(p, pm.width() / 2, pm.height() / 2, pm.height() * 0.86, QColor(INK))
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def _asset(name, pm):
    folder = os.path.join(DATA, "ui")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name + ".png")
    pm.save(path)
    return path.replace("\\", "/")


def stylesheet():
    css = STYLE.replace("%down%", _asset("down", pixmap("down", MUTED, 14, 2.4, 1.0)))
    for state, track in (("on", INK), ("off", "#D3CFC4")):
        pm = QPixmap(72, 40)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(track))
        p.drawRoundedRect(QRectF(0, 0, 72, 40), 20, 20)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(36 if state == "on" else 4, 4, 32, 32))
        p.end()
        css = css.replace(f"%{state}%", _asset(f"switch_{state}", pm))
    return css


STYLE = """
* { font-family: 'Segoe UI Variable Text', 'Segoe UI'; color: #1A1A1A; font-size: 14px; }
QMainWindow, #frame { background: #F5F4F0; }
#panel { background: #FCFCFB; border: 1px solid #EAE7DF; border-radius: 16px; }
#page, QScrollArea, QStackedWidget { background: transparent; border: none; }
QPushButton#nav { background: transparent; border: none; border-radius: 8px; padding: 0 9px; text-align: left; min-height: 36px; max-height: 36px; }
QPushButton#nav:hover { background: #EFECE5; }
QPushButton#nav:checked { background: #E9E5DB; font-weight: 600; }
QPushButton#nav:focus { border: 1px solid #A8A49A; }
#rule { background: #EAE7DF; max-height: 1px; min-height: 1px; border: none; }
#h1 { font-family: 'Segoe UI Variable Display Semibold', 'Segoe UI Semibold'; font-size: 24px; }
#h2 { font-size: 16px; font-weight: 600; }
#section { font-size: 15px; font-weight: 600; }
#sub { color: #6F6C64; }
#caption { color: #6F6C64; font-size: 12px; font-weight: 600; letter-spacing: 1px; }
#rowmeta { color: #6F6C64; font-size: 12px; }
#time { color: #6F6C64; font-size: 13px; }
#app { color: #8A867C; font-size: 11px; }
#example { color: #4B4943; }
#serifnum { font-family: 'Garamond', 'Georgia'; font-size: 30px; }
#numname { font-size: 15px; }
#banner { background: #141413; border-radius: 14px; }
#bannertitle { font-family: 'Garamond', 'Georgia'; font-size: 32px; color: #FBF8F0; background: transparent; }
#bannersub { color: #E9E5DB; background: transparent; }
QPushButton#pale { background: #F0EDE5; border: 1px solid #F0EDE5; font-weight: 500; }
QPushButton#pale:hover { background: #FFFFFF; }
#card { background: #F5F4F0; border: 1px solid #EAE7DF; border-radius: 14px; }
#list { background: #FCFCFB; border: 1px solid #EAE7DF; border-radius: 14px; }
#notice { background: #FFF3E2; border: 1px solid #F3D3A4; border-radius: 12px; }
#cap { color: #4B4943; background: #FCFCFB; border: 1px solid #DEDACF; border-radius: 5px; padding: 1px 6px; font-size: 12px; }
QLineEdit, QPlainTextEdit, QComboBox { background: #FFFFFF; border: 1px solid #DEDACF; border-radius: 9px; padding: 8px 11px; selection-background-color: #1A1A1A; selection-color: #FFFFFF; }
QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover { border-color: #C4BFB2; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border: 1px solid #1A1A1A; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url(%down%); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: #FFFFFF; border: 1px solid #DEDACF; selection-background-color: #EEEBE3; selection-color: #1A1A1A; padding: 4px; outline: none; }
QPushButton { background: #FFFFFF; border: 1px solid #DEDACF; border-radius: 9px; padding: 8px 15px; }
QPushButton:hover { background: #F5F4F0; border-color: #C4BFB2; }
QPushButton:focus, QToolButton:focus { border: 1px solid #1A1A1A; }
QPushButton#primary { background: #1A1A1A; border: 1px solid #1A1A1A; color: #FFFFFF; font-weight: 600; }
QPushButton#primary:hover { background: #33322F; }
QPushButton#orange { background: #FFA946; border: 1px solid #1A1A1A; border-radius: 7px; font-weight: 500; min-height: 18px; }
QPushButton#orange:hover { background: #FFB763; }
QPushButton#ghost { background: transparent; border: none; color: #6F6C64; padding: 4px 8px; }
QPushButton#ghost:hover { color: #1A1A1A; background: #EFECE5; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 4px; }
QToolButton:hover { background: #EFECE5; }
QToolButton::menu-indicator { image: none; }
QPushButton#choice { border-radius: 12px; padding: 0; background: #FFFFFF; border: 1px solid #EAE7DF; }
QPushButton#choice:hover { border-color: #C4BFB2; }
QPushButton#choice:checked { border: 2px solid #1A1A1A; background: #FFFFFF; }
#choicetitle { font-weight: 600; background: transparent; }
#choiceex { font-size: 13px; color: #6F6C64; background: transparent; }
QPushButton:disabled { color: #A8A49A; background: #F5F4F0; border-color: #EAE7DF; }
QPushButton#primary:disabled { color: #FFFFFF; background: #B9B5AA; border-color: #B9B5AA; }
QPushButton#keys { padding: 0; text-align: left; }
QPushButton#keys[listening="true"] { border: 2px solid #FFA946; background: #FFF9F0; }
#warnnote { color: #A85F00; font-size: 13px; }
#needs { color: #A85F00; background: #FFF3E2; border: 1px solid #F3D3A4; border-radius: 6px; padding: 2px 8px; font-size: 12px; }
QListWidget#models { background: #FFFFFF; border: 1px solid #DEDACF; border-radius: 9px; padding: 5px; outline: none; }
QListWidget#models::item { padding: 7px 10px; border-radius: 6px; }
QListWidget#models::item:hover { background: #F5F4F0; }
QListWidget#models::item:selected { background: #EEEBE3; color: #1A1A1A; }
QProgressBar { background: #EAE7DF; border: none; border-radius: 3px; }
QProgressBar::chunk { background: #1A1A1A; border-radius: 3px; }
QDoubleSpinBox { background: #FFFFFF; border: 1px solid #DEDACF; border-radius: 9px; padding: 8px 11px; }
QDoubleSpinBox:focus { border-color: #1A1A1A; }
QCheckBox { spacing: 11px; background: transparent; }
QCheckBox::indicator { width: 36px; height: 20px; image: url(%off%); }
QCheckBox::indicator:checked { image: url(%on%); }
QMenu { background: #FFFFFF; border: 1px solid #DEDACF; padding: 5px; }
QMenu::item { padding: 7px 22px 7px 14px; border-radius: 6px; }
QMenu::item:selected { background: #EEEBE3; }
QToolTip { background: #1A1A1A; color: #FFFFFF; border: none; padding: 6px 8px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 14px 2px; }
QScrollBar::handle:vertical { background: #DEDACF; border-radius: 3px; min-height: 36px; }
QScrollBar::handle:vertical:hover { background: #C4BFB2; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { height: 0; background: none; }
"""


# --- small parts ----------------------------------------------------------------------------------------------
def label(text="", name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def card():
    f = QFrame()
    f.setObjectName("card")
    return f


def rule(name="rule"):
    f = QFrame()
    f.setObjectName(name)
    return f


def picture(name, size, colour=INK, width=1.7):
    w = QLabel()
    w.setPixmap(pixmap(name, colour, size, width))
    w.setFixedSize(size, size)
    return w


def tool(name, tip, act=None, menu=None, size=18, colour=MUTED):
    b = QToolButton()
    b.setIcon(icon(name, colour, size=size))
    b.setIconSize(QSize(size, size))
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setCursor(Qt.PointingHandCursor)
    if act:
        b.clicked.connect(act)
    if menu:
        b.setMenu(menu)
        b.setPopupMode(QToolButton.InstantPopup)
    return b


class Caps(QWidget):
    """A keyboard shortcut drawn as small keys."""

    def __init__(self, keys):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for k in keys:
            c = label(k, "cap")
            c.setAlignment(Qt.AlignCenter)
            row.addWidget(c)
        self.setAccessibleName(" plus ".join(keys))


class Banner(QFrame):
    """A plain dark strip with a quiet row of sound bars fading out behind the words."""
    HEIGHTS = (.18, .3, .5, .34, .62, .84, .56, .38, .7, 1, .78, .46, .3, .54, .8, .6, .36, .22, .42, .66, .5, .28, .16)

    def __init__(self):
        super().__init__()
        self.setObjectName("banner")
        self.setMinimumHeight(104)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.width() < 640:
            return  # no room beside the words
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        n, w, h = len(self.HEIGHTS), self.width(), self.height()
        for i, k in enumerate(self.HEIGHTS):
            c = QColor(ORANGE)
            c.setAlphaF(0.05 + 0.34 * math.sin(math.pi * (i + 0.5) / n) ** 1.5)
            p.setBrush(c)
            bar = h * 0.62 * k
            p.drawRoundedRect(QRectF(w * 0.46 + i * 11, (h - bar) / 2, 4, bar), 2, 2)


# --- names of other apps ---------------------------------------------------------------------------------------
NAMES = {"pythonw": "Murmur", "python": "Murmur", "chatgpt": "ChatGPT", "explorer": "File Explorer", "winword": "Word",
         "powerpnt": "PowerPoint", "chrome": "Chrome", "msedge": "Edge", "code": "VS Code", "windowsterminal": "Terminal",
         "olk": "Outlook"}


def app_name(app):
    return NAMES.get(app.lower(), app) or "Unknown app"


def quiet_title_bar(window):
    """Blend Windows' title bar into the frame: same colour, no icon or words, just the three buttons."""
    try:
        dwm, h = ctypes.windll.dwmapi, ctypes.c_void_p(int(window.winId()))
        for attr, value in ((20, 0), (35, 0x00F0F4F5), (36, 0x001A1A1A)):  # light, caption colour, text colour (BGR)
            dwm.DwmSetWindowAttribute(h, attr, ctypes.byref(ctypes.c_int(value)), 4)
        plain = (ctypes.c_uint32 * 2)(0x3, 0x3)  # draw neither caption text nor icon
        ctypes.windll.uxtheme.SetWindowThemeAttribute(h, 1, plain, ctypes.sizeof(plain))
    except Exception:
        log.debug("title bar", exc_info=True)
