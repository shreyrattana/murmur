"""A small card that asks before the agent does something you can't take back."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

CSS = """
QLabel#q { color: #F2F2F5; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 14px; font-weight: 600; }
QLabel#sub { color: #9C9CA6; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 12px; }
QPushButton { font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 13px; border-radius: 8px;
              padding: 7px 16px; color: #F2F2F5; background: #2A2A31; border: 1px solid #3A3A43; }
QPushButton:hover { background: #34343C; }
QPushButton#go { background: #5EE6A8; color: #0E1A14; border: 1px solid #5EE6A8; font-weight: 700; }
QPushButton#go:hover { background: #79EDB8; }
"""


class ConfirmCard(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(CSS)
        self.setFixedWidth(400)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(6)
        self.q = QLabel()
        self.q.setObjectName("q")
        self.q.setWordWrap(True)
        sub = QLabel("Murmur wants to do this. Enter to go, Esc to stop.")
        sub.setObjectName("sub")
        v.addWidget(self.q)
        v.addWidget(sub)
        row = QHBoxLayout()
        row.addStretch(1)
        no = QPushButton("Stop")
        no.clicked.connect(lambda: self._answer(False))
        yes = QPushButton("Do it")
        yes.setObjectName("go")
        yes.clicked.connect(lambda: self._answer(True))
        row.addWidget(no)
        row.addWidget(yes)
        v.addSpacing(8)
        v.addLayout(row)
        self._cb = None

    def ask(self, text, callback):
        self._cb = callback
        self.q.setText(text + "?")
        self.adjustSize()
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        self.move(g.center().x() - self.width() // 2, g.bottom() - self.height() - 90)
        self.show()
        self.raise_()
        self.activateWindow()

    def _answer(self, ok):
        cb, self._cb = self._cb, None
        self.hide()
        if cb:
            cb(ok)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._answer(True)
        elif e.key() == Qt.Key_Escape:
            self._answer(False)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        p.fillPath(path, QColor(17, 17, 20, 245))
        p.setPen(QColor(255, 255, 255, 40))
        p.drawPath(path)
