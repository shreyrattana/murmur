"""The main Murmur window."""
import datetime

import os

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QPlainTextEdit, QPushButton, QScrollArea,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .audio import input_devices
from .config import DATA, HOTKEY_PRESETS, ICON_PATH, LANGUAGES, WHISPER_MODELS

STYLE = """
* { font-family: 'Segoe UI Variable Text', 'Segoe UI'; color: #1B1B1F; }
QMainWindow, #page { background: #F6F5F1; }
#sidebar { background: #EDEBE5; border-right: 1px solid #E1DED6; }
#brand { font-size: 19px; font-weight: 700; padding: 4px 6px 14px 6px; }
#nav { background: transparent; border: none; outline: none; font-size: 14px; }
#nav::item { padding: 9px 12px; border-radius: 8px; margin: 1px 0; color: #45443F; }
#nav::item:selected { background: #FFFFFF; color: #1B1B1F; font-weight: 600; }
#nav::item:hover:!selected { background: #E4E1DA; }
#status { color: #77756E; font-size: 11px; padding: 6px; }
#h1 { font-size: 26px; font-weight: 700; }
#sub { color: #6B6A66; font-size: 13px; }
#card { background: #FFFFFF; border: 1px solid #E6E3DC; border-radius: 12px; }
#statnum { font-size: 26px; font-weight: 700; }
#statlbl { color: #6B6A66; font-size: 12px; }
#hint { background: #17171A; border-radius: 12px; }
#hint QLabel { color: #EDEDF0; font-size: 13px; }
#hintkey { background: #2C2C33; border: 1px solid #3A3A43; border-radius: 6px; padding: 2px 8px;
           font-weight: 600; color: #FFFFFF; }
#rowtext { font-size: 14px; }
#rowmeta { color: #8A8882; font-size: 11px; }
#section { font-size: 15px; font-weight: 650; margin-top: 8px; }
QLineEdit, QPlainTextEdit, QComboBox { background: #FFFFFF; border: 1px solid #DCD9D1; border-radius: 8px;
    padding: 7px 10px; font-size: 13px; selection-background-color: #5B4BDB; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border: 1px solid #5B4BDB; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background: #FFFFFF; border: 1px solid #DCD9D1; selection-background-color: #ECE9FF;
    selection-color: #1B1B1F; padding: 4px; }
QPushButton { background: #FFFFFF; border: 1px solid #DCD9D1; border-radius: 8px; padding: 7px 14px; font-size: 13px; }
QPushButton:hover { background: #F1EFEA; }
QPushButton#primary { background: #5B4BDB; border: 1px solid #5B4BDB; color: #FFFFFF; font-weight: 600; }
QPushButton#primary:hover { background: #4E3FCB; }
QPushButton#ghost { background: transparent; border: none; color: #8A8882; padding: 4px 8px; }
QPushButton#ghost:hover { color: #1B1B1F; background: #EFEDE8; }
QPushButton#choice { border-radius: 10px; padding: 0; }
QPushButton#choice:checked { border: 2px solid #5B4BDB; background: #F4F2FF; }
#choicetitle { font-size: 13px; font-weight: 600; background: transparent; }
#choiceex { font-size: 12px; color: #6B6A66; background: transparent; }
QCheckBox { font-size: 13px; spacing: 10px; }
QCheckBox::indicator { width: 36px; height: 20px; image: url(%SWOFF%); }
QCheckBox::indicator:checked { image: url(%SWON%); }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: #D3D0C8; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
"""

STYLE_CHOICES = [
    ("formal", "Formal", "Hey, are you free for lunch tomorrow? Let's do 12 if that works."),
    ("casual", "Casual", "Hey, are you free for lunch tomorrow? Let's do 12 if that works"),
    ("very_casual", "Very casual", "hey are you free for lunch tomorrow? let's do 12 if that works"),
]
CATEGORIES = [
    ("personal", "Personal messages", "WhatsApp, Discord, Telegram, Messenger, Signal"),
    ("work", "Work messages", "Slack, Teams, Zoom chat"),
    ("email", "Email", "Gmail, Outlook, Thunderbird"),
    ("other", "Everything else", "Docs, notes, code, browsers"),
]


def _pretty(tok):
    return {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "windows": "Win", "right ctrl": "Right Ctrl",
            "right alt": "Right Alt"}.get(tok, tok.upper() if len(tok) == 1 else tok.title())


def hotkey_hints(hotkey, agent_hotkey="alt+v", pilot_hotkey="alt+x"):
    toks = [t.strip() for t in hotkey.split("+") if t.strip()]
    mods = {"ctrl", "shift", "alt", "windows", "right ctrl", "right alt"}
    hk = " + ".join(_pretty(t) for t in toks)
    if toks[-1] not in mods:
        hands = " + ".join(_pretty(t) for t in toks[:-1]) + f" + double-tap {_pretty(toks[-1])}"
    else:
        hands = f"{hk}  twice"
    cmd = "Ctrl" if "alt" in toks else "Alt"
    return [
        (hk, "Hold, speak, let go. Text appears where your cursor is."),
        (hands, f"Hands-free. Talk as long as you like, then press {hk} to stop and paste. Esc cancels."),
        (f"{cmd} + {hk}", "Command mode. Select text and say what to change, or ask for new text."),
        (" + ".join(_pretty(t) for t in agent_hotkey.split("+")),
         "Assistant. Hold and say what to do: open apps, search, play music, write emails…"),
        (" + ".join(_pretty(t) for t in pilot_hotkey.split("+")) if pilot_hotkey else "",
         "PC Pilot. Hold and say a bigger job, or ask it to explain something and it draws it for you." if pilot_hotkey else ""),
        ("Alt + Shift + Z", "Paste your last dictation again."),
    ]


def _switch_images():
    d = os.path.join(DATA, "ui")
    os.makedirs(d, exist_ok=True)
    paths = {}
    for state, track in (("on", "#5B4BDB"), ("off", "#CFCBC2")):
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
        path = os.path.join(d, f"switch_{state}.png")
        pm.save(path)
        paths[state] = path.replace("\\", "/")
    return paths


def label(text, name=None, wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


def card():
    f = QFrame()
    f.setObjectName("card")
    return f


def scroll_page(inner_layout_builder):
    page = QWidget()
    page.setObjectName("page")
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 0, 0)
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    body = QWidget()
    body.setObjectName("page")
    lay = QVBoxLayout(body)
    lay.setContentsMargins(36, 30, 36, 30)
    lay.setSpacing(14)
    inner_layout_builder(lay)
    lay.addStretch(1)
    sa.setWidget(body)
    outer.addWidget(sa)
    return page


class ListEditor(QWidget):
    """Rows of (a) or (a -> b) with add + remove."""
    changed = Signal(list)

    def __init__(self, items, two=False, ph_a="", ph_b="", multiline_b=False):
        super().__init__()
        self.two = two
        self.items = items
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        add = QHBoxLayout()
        self.a = QLineEdit()
        self.a.setPlaceholderText(ph_a)
        add.addWidget(self.a, 1)
        self.b = None
        if two:
            if multiline_b:
                self.b = QPlainTextEdit()
                self.b.setFixedHeight(64)
            else:
                self.b = QLineEdit()
            self.b.setPlaceholderText(ph_b)
            add.addWidget(self.b, 2)
        btn = QPushButton("Add")
        btn.setObjectName("primary")
        btn.clicked.connect(self._add)
        self.a.returnPressed.connect(self._add)
        add.addWidget(btn, 0, Qt.AlignTop)
        v.addLayout(add)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        v.addLayout(self.rows)
        self._render()

    def _btext(self):
        if isinstance(self.b, QPlainTextEdit):
            return self.b.toPlainText()
        return self.b.text()

    def _add(self):
        a = self.a.text().strip()
        if not a:
            return
        if self.two:
            b = self._btext()
            if not b.strip():
                return
            self.items.append([a, b])
            self.b.clear()
        else:
            if a.lower() in (x.lower() for x in self.items):
                return
            self.items.append(a)
        self.a.clear()
        self.changed.emit(self.items)
        self._render()

    def _remove(self, i):
        self.items.pop(i)
        self.changed.emit(self.items)
        self._render()

    def _render(self):
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not self.items:
            self.rows.addWidget(label("Nothing here yet.", "sub"))
        for i, it in enumerate(self.items):
            row = card()
            h = QHBoxLayout(row)
            h.setContentsMargins(14, 8, 8, 8)
            if self.two:
                h.addWidget(label(it[0], "rowtext"), 1)
                h.addWidget(label("→", "rowmeta"))
                h.addWidget(label(it[1].replace("\n", " ⏎ ")[:140], "rowtext", wrap=True), 2)
            else:
                h.addWidget(label(it, "rowtext"), 1)
            x = QPushButton("Remove")
            x.setObjectName("ghost")
            x.clicked.connect(lambda _=False, i=i: self._remove(i))
            h.addWidget(x)
            self.rows.addWidget(row)


class Hub(QMainWindow):
    settings_changed = Signal(str)

    def __init__(self, settings, store, controller):
        super().__init__()
        self.settings = settings
        self.store = store
        self.ctl = controller
        self.setWindowTitle("Murmur")
        self.setWindowIcon(QIcon(ICON_PATH))
        self.resize(980, 680)
        sw = _switch_images()
        self.setStyleSheet(STYLE.replace("%SWON%", sw["on"]).replace("%SWOFF%", sw["off"]))

        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(210)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(14, 20, 14, 14)
        sv.addWidget(label("Murmur", "brand"))
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        for name in ("Home", "Assistant", "Dictionary", "Snippets", "Style", "Settings"):
            QListWidgetItem(name, self.nav)
        sv.addWidget(self.nav, 1)
        for name, act in (("Ask PC Pilot", self.ctl.ask_pilot), ("PC Pilot settings", self.ctl.show_pilot_panel)):
            go = QPushButton(name)
            go.clicked.connect(act)
            sv.addWidget(go)
        self.status = label("Starting…", "status", wrap=True)
        sv.addWidget(self.status)
        h.addWidget(side)

        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.stack.addWidget(self._home())
        self.stack.addWidget(self._assistant())
        self.stack.addWidget(self._dictionary())
        self.stack.addWidget(self._snippets())
        self.stack.addWidget(self._style())
        self.stack.addWidget(self._settings())
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.currentRowChanged.connect(lambda i: self.refresh() if i == 0 else None)
        self.nav.setCurrentRow(0)

    # ------------------------------------------------------------ home
    def _home(self):
        def build(lay):
            lay.addWidget(label("Talk, don't type", "h1"))
            lay.addWidget(label("Dictation and the assistant run on this PC. Only PC Pilot requests go to Claude.", "sub"))

            hint = QFrame()
            hint.setObjectName("hint")
            g = QGridLayout(hint)
            g.setContentsMargins(20, 16, 20, 16)
            g.setHorizontalSpacing(14)
            g.setVerticalSpacing(10)
            self.hint_key_labels = []
            rows = [("", "")] * 6
            for r, (k, d) in enumerate(rows):
                kl = label(k, "hintkey")
                dl = label(d)
                self.hint_key_labels.append((kl, dl))
                g.addWidget(kl, r, 0, Qt.AlignLeft)
                g.addWidget(dl, r, 1)
            g.setColumnStretch(1, 1)
            lay.addWidget(hint)

            stats = QHBoxLayout()
            stats.setSpacing(12)
            self.stat_labels = {}
            for key, name in (("words", "Words dictated"), ("wpm", "Average speed (wpm)"),
                              ("saved", "Time saved vs typing")):
                c = card()
                v = QVBoxLayout(c)
                v.setContentsMargins(18, 14, 18, 14)
                n = label("0", "statnum")
                v.addWidget(n)
                v.addWidget(label(name, "statlbl"))
                self.stat_labels[key] = n
                stats.addWidget(c)
            lay.addLayout(stats)

            top = QHBoxLayout()
            top.addWidget(label("History", "section"))
            top.addStretch(1)
            self.search = QLineEdit()
            self.search.setPlaceholderText("Search")
            self.search.setFixedWidth(220)
            self.search.textChanged.connect(lambda _: self.refresh())
            top.addWidget(self.search)
            clr = QPushButton("Clear all")
            clr.setObjectName("ghost")
            clr.clicked.connect(self._clear_history)
            top.addWidget(clr)
            lay.addLayout(top)
            self.history = QVBoxLayout()
            self.history.setSpacing(8)
            lay.addLayout(self.history)
        page = scroll_page(build)
        self._update_hint_keys()
        return page

    def _update_hint_keys(self):
        hint = hotkey_hints(self.settings["hotkey"], self.settings["agent_hotkey"], self.settings["pilot_hotkey"])
        for (kl, dl), (k, d) in zip(self.hint_key_labels, hint):
            kl.setText(k)
            dl.setText(d)
            kl.setVisible(bool(k))
            dl.setVisible(bool(k))

    def _clear_history(self):
        self.store.clear()
        self.refresh()

    def refresh(self):
        s = self.store.stats()
        self.stat_labels["words"].setText(f"{s['words']:,}")
        self.stat_labels["wpm"].setText(str(s["wpm"]) if s["wpm"] else "–")
        m = s["saved_min"]
        self.stat_labels["saved"].setText(f"{m / 60:.1f} h" if m >= 60 else f"{m:.0f} min")
        while self.history.count():
            w = self.history.takeAt(0).widget()
            if w:
                w.deleteLater()
        rows = self.store.recent(150, self.search.text().strip())
        if not rows:
            self.history.addWidget(label("Your dictations will show up here. Hold the hotkey and say something.", "sub"))
        for rid, ts, app, text, raw, kind in rows:
            c = card()
            v = QHBoxLayout(c)
            v.setContentsMargins(16, 12, 10, 12)
            col = QVBoxLayout()
            col.setSpacing(4)
            when = datetime.datetime.fromtimestamp(ts).strftime("%b %d, %I:%M %p").replace(" 0", " ")
            meta = when + (f"  ·  {app}" if app else "") + ("  ·  command" if kind == "command" else "  ·  assistant" if kind == "agent" else "")
            col.addWidget(label(meta, "rowmeta"))
            t = label(text.strip(), "rowtext", wrap=True)
            t.setTextInteractionFlags(Qt.TextSelectableByMouse)
            t.setToolTip("What you actually said:\n" + raw)
            col.addWidget(t)
            v.addLayout(col, 1)
            cp = QPushButton("Copy")
            cp.setObjectName("ghost")
            cp.clicked.connect(lambda _=False, tx=text, b=cp: (QApplication.clipboard().setText(tx.strip()),
                                                              b.setText("Copied")))
            v.addWidget(cp, 0, Qt.AlignTop)
            dl = QPushButton("Delete")
            dl.setObjectName("ghost")
            dl.clicked.connect(lambda _=False, r=rid: (self.store.delete(r), self.refresh()))
            v.addWidget(dl, 0, Qt.AlignTop)
            self.history.addWidget(c)

    # ------------------------------------------------------------ assistant
    def _assistant(self):
        groups = [
            ("Apps and windows", ["open Discord", "switch to Spotify", "put Chrome on the left and VS Code on the right",
                                  "minimize this", "close this window", "show my desktop"]),
            ("Web", ["search YouTube for Minecraft farm tutorials", "go to Gmail", "what's the price of bitcoin",
                     "find mechanical keyboards on Amazon", "open ChatGPT"]),
            ("Music and sound", ["play my liked songs on Spotify", "play Blinding Lights on Spotify",
                                 "pause the music", "next song", "volume to 30", "turn it down a bit"]),
            ("Writing", ["write an email to sam@gmail.com saying I'll be late",
                         "open Notepad and write a shopping list with eggs, milk and bread",
                         "reply saying sounds good, see you at 5"]),
            ("In the app you're using", ["click Export", "save this", "open a new tab", "refresh the page"]),
            ("Files and PC", ["open my downloads", "find my Blender files", "make a folder called thumbnails on the desktop",
                              "open Bluetooth settings", "take a screenshot", "lock my PC", "set a timer for 10 minutes"]),
            ("Explain on screen", ["explain how a car engine works  (3D, comes apart)", "explain the layers of the earth",
                                   "show me how a pendulum swings  (simulation)", "explain why things move in circles",
                                   "solve 2x squared plus 3x minus 4 equals 0  (worked maths)",
                                   "select a quiz question, then: explain this", "explain how vaccines work  (diagram)",
                                   "find the angular speed in terms of g, R and r  (derivation with forces)"]),
            ("Questions", ["what's 18 percent of 240", "how many days until Christmas"]),
        ]

        def build(lay):
            hk = " + ".join(_pretty(t) for t in self.settings["agent_hotkey"].split("+"))
            lay.addWidget(label("Assistant", "h1"))
            lay.addWidget(label(f"Hold {hk}, say what you want done, and let go. It runs on this PC with your "
                                "local AI. Before anything you can't undo — sending, deleting, buying, shutting "
                                "down — it stops and asks first.", "sub", wrap=True))
            grid = QGridLayout()
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(12)
            for i, (title, examples) in enumerate(groups):
                c = card()
                v = QVBoxLayout(c)
                v.setContentsMargins(18, 14, 18, 14)
                v.setSpacing(6)
                v.addWidget(label(title, "section"))
                for ex in examples:
                    v.addWidget(label(f"“{ex}”", "rowtext", wrap=True))
                v.addStretch(1)
                grid.addWidget(c, i // 2, i % 2)
            lay.addLayout(grid)
            lay.addWidget(label("It can't yet see your screen like a person, so it works best with apps, websites, "
                                "shortcuts and buttons it can find by name.", "rowmeta", wrap=True))
        return scroll_page(build)

    # ------------------------------------------------------------ dictionary
    def _dictionary(self):
        def build(lay):
            lay.addWidget(label("Dictionary", "h1"))
            lay.addWidget(label("Names, brands and jargon Murmur should spell your way. They're fed to the "
                                "speech model and the cleanup step.", "sub", wrap=True))
            words = ListEditor(self.settings["dictionary"], ph_a="e.g. Kubernetes, Figma, Priya")
            words.changed.connect(lambda v: self._save("dictionary", v))
            lay.addWidget(words)
            lay.addWidget(label("Replacements", "section"))
            lay.addWidget(label("When Murmur hears the left side, it writes the right side.", "sub"))
            rep = ListEditor(self.settings["replacements"], two=True, ph_a="Heard (e.g. clawed code)",
                             ph_b="Write (e.g. Claude Code)")
            rep.changed.connect(lambda v: self._save("replacements", v))
            lay.addWidget(rep)
        return scroll_page(build)

    def _snippets(self):
        def build(lay):
            lay.addWidget(label("Snippets", "h1"))
            lay.addWidget(label("Say a short cue and Murmur types the full text. Good for links, addresses, "
                                "sign-offs and replies you send a lot.", "sub", wrap=True))
            sn = ListEditor(self.settings["snippets"], two=True, ph_a="Cue (e.g. my calendar link)",
                            ph_b="Text to insert", multiline_b=True)
            sn.changed.connect(lambda v: self._save("snippets", v))
            lay.addWidget(sn)
        return scroll_page(build)

    # ------------------------------------------------------------ style
    def _style(self):
        def build(lay):
            lay.addWidget(label("Style", "h1"))
            lay.addWidget(label("Murmur notices which app you're typing into and matches how you write there.",
                                "sub", wrap=True))
            styles = self.settings["styles"]
            for key, title, apps in CATEGORIES:
                lay.addWidget(label(title, "section"))
                lay.addWidget(label(apps, "rowmeta"))
                row = QHBoxLayout()
                row.setSpacing(10)
                grp = QButtonGroup(self)
                grp.setExclusive(True)
                for sk, sname, example in STYLE_CHOICES:
                    b = QPushButton()
                    b.setObjectName("choice")
                    b.setCheckable(True)
                    b.setChecked(styles.get(key) == sk)
                    b.setMinimumHeight(84)
                    bl = QVBoxLayout(b)
                    bl.setContentsMargins(14, 10, 14, 10)
                    bl.setSpacing(3)
                    for txt, nm in ((sname, "choicetitle"), (example, "choiceex")):
                        lb = label(txt, nm, wrap=True)
                        lb.setAttribute(Qt.WA_TransparentForMouseEvents)
                        bl.addWidget(lb)
                    bl.addStretch(1)
                    grp.addButton(b)
                    b.clicked.connect(lambda _=False, k=key, s=sk: self._set_style(k, s))
                    row.addWidget(b, 1)
                lay.addLayout(row)
        return scroll_page(build)

    def _set_style(self, cat, style):
        st = self.settings["styles"]
        st[cat] = style
        self._save("styles", st)

    # ------------------------------------------------------------ settings
    def _combo(self, items, current):
        c = QComboBox()
        for val, text in items:
            c.addItem(text, val)
        i = c.findData(current)
        if i >= 0:
            c.setCurrentIndex(i)
        return c

    def _settings(self):
        def build(lay):
            lay.addWidget(label("Settings", "h1"))
            g = QGridLayout()
            g.setHorizontalSpacing(18)
            g.setVerticalSpacing(14)
            r = 0

            def row(name, w, note=None):
                nonlocal r
                g.addWidget(label(name), r, 0, Qt.AlignLeft | Qt.AlignVCenter)
                g.addWidget(w, r, 1)
                r += 1
                if note:
                    g.addWidget(label(note, "rowmeta", wrap=True), r, 1)
                    r += 1

            hk = self._combo(HOTKEY_PRESETS, self.settings["hotkey"])
            hk.currentIndexChanged.connect(lambda _: (self._save("hotkey", hk.currentData()), self._update_hint_keys()))
            row("Dictation key", hk, "Hold to talk. Double-tap for hands-free.")

            ak = self._combo([("alt+v", "Alt + V"), ("alt+x", "Alt + X"), ("alt+a", "Alt + A"),
                              ("alt+q", "Alt + Q")], self.settings["agent_hotkey"])
            ak.currentIndexChanged.connect(lambda _: (self._save("agent_hotkey", ak.currentData()),
                                                      self._update_hint_keys()))
            row("Assistant key", ak, "Hold to tell Murmur what to do.")

            pk = self._combo([("alt+x", "Alt + X"), ("alt+a", "Alt + A"), ("alt+q", "Alt + Q"), ("", "Off")],
                             self.settings["pilot_hotkey"])
            pk.currentIndexChanged.connect(lambda _: (self._save("pilot_hotkey", pk.currentData()),
                                                      self._update_hint_keys()))
            row("PC Pilot key", pk, "Hold to give PC Pilot a job. It needs a different key from the assistant.")

            em = self._combo([("gmail", "Gmail (in your browser)"), ("outlook", "Outlook.com (in your browser)"),
                              ("default", "My default email app")], self.settings["email_app"])
            em.currentIndexChanged.connect(lambda _: self._save("email_app", em.currentData()))
            row("Emails open in", em, "The assistant writes a draft there. It never sends by itself.")

            mics = [(None, "Windows default microphone")] + input_devices()
            mic = self._combo(mics, self.settings["mic_device"])
            mic.currentIndexChanged.connect(lambda _: self._save("mic_device", mic.currentData()))
            row("Microphone", mic)

            lang = self._combo(LANGUAGES, self.settings["language"])
            lang.currentIndexChanged.connect(lambda _: self._save("language", lang.currentData()))
            row("Language", lang)

            wm = self._combo(WHISPER_MODELS, self.settings["whisper_model"])
            wm.currentIndexChanged.connect(lambda _: self._save("whisper_model", wm.currentData()))
            row("Speech model", wm, "Changing this downloads the new model the first time.")

            ai = QCheckBox("Clean up and format with local AI (Ollama)")
            ai.setChecked(self.settings["ai_cleanup"])
            ai.toggled.connect(lambda v: self._save("ai_cleanup", v))
            row("Smart cleanup", ai, "Removes fillers and take-backs, adds lists and paragraphs. "
                                     "Turn off for plain transcription.")

            models = self.ctl.polisher.models() or [self.settings["ollama_model"]]
            om = self._combo([(m, m) for m in models], self.settings["ollama_model"])
            om.currentIndexChanged.connect(lambda _: self._save("ollama_model", om.currentData()))
            row("Cleanup model", om, "Smaller models use less graphics memory; 7–8B models clean up best.")

            ka = self._combo([("2m", "2 minutes"), ("15m", "15 minutes"), ("1h", "1 hour"), ("-1", "Never")],
                             self.settings["ollama_keep_alive"])
            ka.currentIndexChanged.connect(lambda _: self._save("ollama_keep_alive", ka.currentData()))
            row("Free AI memory after", ka, "How long the cleanup model stays in graphics memory after you "
                                            "last spoke. The next dictation after that takes a few seconds longer.")

            for key, text in (("sounds", "Play a soft sound when listening starts and stops"),
                              ("show_idle_bar", "Show a small bar at the bottom of the screen when idle"),
                              ("voice_commands", "Understand \"new line\", \"new paragraph\" and \"scratch that\""),
                              ("trailing_space", "Add a space after each dictation"),
                              ("launch_at_startup", "Start Murmur when Windows starts")):
                cb = QCheckBox(text)
                cb.setChecked(bool(self.settings[key]))
                cb.toggled.connect(lambda v, k=key: self._save(k, v))
                g.addWidget(cb, r, 1)
                r += 1
            g.setColumnStretch(1, 1)
            lay.addLayout(g)
        return scroll_page(build)

    def _save(self, key, value):
        self.settings[key] = value
        self.settings_changed.emit(key)

    def set_status(self, text):
        self.status.setText(text)

    def closeEvent(self, e):
        e.ignore()
        self.hide()
