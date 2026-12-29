"""The main Murmur window."""
import datetime
import getpass

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QStackedWidget, QToolTip, QVBoxLayout, QWidget,
)

from .audio import input_devices
from . import getting, guide, modelpage
from .config import ICON_PATH, LANGUAGES
from .hotkeys import KINDS, said
from .keyfield import KeyField
from .look import FAINT, INK, Banner, Caps, app_name, card, icon, label, mark, picture, quiet_title_bar, rule, stylesheet, tool

MODELS = 8
SPENDING = 7  # opened from the home page, so it has no button of its own at the side
BILLING = "https://platform.claude.com/spending/billing"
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


def shortcuts(settings):
    """[(name, keys, what it does)] for the shortcuts that are switched on."""
    names = {"Dictate hands-free": "Hands-free", "Change text by voice": "Command mode", "Paste again": "Paste last"}
    return [(names.get(t[0], t[0]), t[1], t[2]) for t in guide.topics(settings) if t[0] not in ("Explain it to me", "Keep your mouse", "Stop")]


def model_name(m):
    if m.startswith("claude-"):
        return m.split("-")[1].title()
    from pilot.others import split
    service, name = split(m)
    if service in ("", "ollama"):
        return "Free model"
    from pilot.config import find_model
    label = find_model(m).label
    return name if label == m else label


def cents(x):
    """Small amounts are easier to read as cents."""
    if x == 0:
        return "Free"
    return dollars(x) if x >= 0.995 else f"{x * 100:.1f}¢" if x >= 0.0005 else "under 0.1¢"


def dollars(x):
    return "under $0.01" if 0 < x < 0.005 else f"${x:,.2f}"


def scroll_page(fill, width=1046):
    """A page that scrolls, with its content in a centred column."""
    page = QWidget()
    page.setObjectName("page")
    outer = QVBoxLayout(page)
    outer.setContentsMargins(1, 1, 1, 1)
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner = QWidget()
    inner.setObjectName("page")
    row = QHBoxLayout(inner)
    row.setContentsMargins(28, 0, 18, 0)
    column = QWidget()
    column.setObjectName("page")
    column.setMaximumWidth(width)
    lay = QVBoxLayout(column)
    lay.setContentsMargins(0, 38, 0, 34)
    lay.setSpacing(14)
    fill(lay)
    lay.addStretch(1)
    row.addStretch(1)
    row.addWidget(column, 1000)
    row.addStretch(1)
    sa.setWidget(inner)
    outer.addWidget(sa)
    return page


def heading(lay, title, about):
    lay.addWidget(label(title, "h1"))
    lay.addWidget(label(about, "sub", wrap=True))
    lay.addSpacing(8)


def day_name(day):
    today = datetime.date.today()
    if day == today:
        return "TODAY"
    if day == today - datetime.timedelta(days=1):
        return "YESTERDAY"
    return f"{day:%B} {day.day}".upper() + (f", {day.year}" if day.year != today.year else "")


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
            h.setContentsMargins(16, 9, 9, 9)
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


def dot(colour):
    """A small status light."""
    pm = QPixmap(36, 36)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawEllipse(QRectF(10, 10, 16, 16))
    p.end()
    return QIcon(pm)


class Hub(QMainWindow):
    settings_changed = Signal(str)
    PAGES = [("Home", "home"), ("Assistant", "chat"), ("Dictionary", "book"), ("Snippets", "layers"), ("Style", "style")]

    def __init__(self, settings, store, controller):
        super().__init__()
        self.settings = settings
        self.store = store
        self.ctl = controller
        self.setWindowTitle("Murmur")
        self.setWindowIcon(QIcon(ICON_PATH))
        self.resize(1290, 830)
        self.setMinimumSize(900, 600)
        self.setStyleSheet(stylesheet())
        quiet_title_bar(self)

        root = QWidget()
        root.setObjectName("frame")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 9, 9)
        h.setSpacing(0)
        self.nav = QButtonGroup(self)
        h.addWidget(self._sidebar())
        panel = QFrame()
        panel.setObjectName("panel")
        inside = QVBoxLayout(panel)
        inside.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        inside.addWidget(self.stack)
        h.addWidget(panel, 1)
        self.setCentralWidget(root)
        self.makers = (self._home, self._assistant, self._dictionary, self._snippets, self._style, self._settings, self._guide, self._spending,
                       lambda: modelpage.build(self))
        for make in self.makers:
            self.stack.addWidget(make())
        self.nav.idClicked.connect(self.open_page)
        self.set_status("Starting…")
        self.open_page(0)

    # ------------------------------------------------------------ sidebar: icons only, or with names when opened
    def _sidebar(self):
        self.side = QWidget()
        self.side.setObjectName("frame")
        v = QVBoxLayout(self.side)
        v.setContentsMargins(13, 6, 13, 6)
        v.setSpacing(4)
        self.rail = []  # (button, name)
        v.addWidget(self._rail_button("Show names", "sidebar", self._toggle_sidebar))
        v.addSpacing(8)
        logo = QLabel()
        logo.setPixmap(mark(26))
        logo.setContentsMargins(5, 0, 0, 0)
        logo.setAccessibleName("Murmur")
        v.addWidget(logo)
        v.addSpacing(14)
        for i, (name, pic) in enumerate(self.PAGES):
            v.addWidget(self._rail_button(name, pic, page=i))
        v.addStretch(1)
        v.addWidget(rule())
        v.addSpacing(4)
        v.addWidget(self._rail_button("Ask PC Pilot", "sparkles", self.ctl.ask_pilot))
        v.addWidget(self._rail_button("How to use", "help", page=len(self.PAGES) + 1))
        v.addWidget(self._rail_button("Models", "sliders", page=MODELS))
        v.addWidget(self._rail_button("Settings", "gear", page=len(self.PAGES)))
        self.status = self._rail_button("Getting ready", "dot", self._show_status)
        v.addWidget(self.status)
        self._fit_sidebar()
        return self.side

    def _rail_button(self, name, pic, act=None, page=None):
        b = QPushButton()
        b.setObjectName("nav")
        if pic != "dot":
            b.setIcon(icon(pic, INK, size=18, width=1.6))
        b.setIconSize(QSize(18, 18))
        b.setCursor(Qt.PointingHandCursor)
        if page is None:
            b.clicked.connect(act)
        else:
            b.setCheckable(True)
            self.nav.addButton(b, page)
        self.rail.append([b, name])
        return b

    def _fit_sidebar(self):
        wide = bool(self.settings["sidebar_open"])
        self.side.setFixedWidth(196 if wide else 62)
        self.rail[0][1] = "Hide names" if wide else "Show names"
        for b, name in self.rail:
            b.setText("   " + name if wide else "")
            b.setToolTip("" if wide else name)
            b.setAccessibleName(name)

    def _toggle_sidebar(self):
        self._save("sidebar_open", not self.settings["sidebar_open"])
        self._fit_sidebar()

    def open_page(self, page):
        if page == SPENDING:
            self._remake(page)
        else:
            self.nav.button(page).setChecked(True)
        self.stack.setCurrentIndex(page)
        if page == 0:
            self.refresh()
        elif page == len(self.PAGES) + 1:
            self._remake(page)  # what is set up may have changed since
        elif page == MODELS:
            self._remake(page)

    def _remake(self, page):
        old, now = self.stack.widget(page), self.stack.currentIndex()
        self.stack.insertWidget(page, self.makers[page]())
        self.stack.removeWidget(old)
        old.deleteLater()
        self.stack.setCurrentIndex(now)

    def reload(self):
        """Settings were changed somewhere else, so show them."""
        for page in (1, 2, 5, 6, MODELS):
            self._remake(page)
        self._update_keys()

    def set_status(self, text):
        low = text.lower()
        if any(k in low for k in ("failed", "error", "not installed", "not running", "not downloaded")):
            name, colour = "Needs attention", "#D0342C"
        elif any(k in low for k in ("loading", "starting", "checking")):
            name, colour = "Getting ready", "#E2951F"
        else:
            name, colour = "Ready", "#2E9E5B"
        self.status_text = text
        self.status.setIcon(dot(colour))
        next(r for r in self.rail if r[0] is self.status)[1] = name
        self._fit_sidebar()
        self.status.setToolTip(f"{name}\n{text}")
        self.notice.setVisible(name == "Needs attention")
        self.notice_text.setText(text.replace("\n", ". "))

    def _show_status(self):
        QToolTip.showText(self.status.mapToGlobal(self.status.rect().topRight()), self.status_text, self.status)

    # ------------------------------------------------------------ home
    def _home(self):
        def fill(lay):
            name = getpass.getuser().split(".")[0].title()
            lay.addWidget(label(f"Welcome back, {name}", "h1"))
            lay.addSpacing(6)
            self.notice = QFrame()
            self.notice.setObjectName("notice")
            row = QHBoxLayout(self.notice)
            row.setContentsMargins(16, 11, 16, 11)
            row.setSpacing(12)
            row.addWidget(picture("warn", 19, "#A85F00"))
            self.notice_text = label("", wrap=True)
            row.addWidget(self.notice_text, 1)
            fix = QPushButton("Open setup")
            fix.clicked.connect(lambda: self.ctl.run_setup())
            row.addWidget(fix)
            lay.addWidget(self.notice)
            columns = QHBoxLayout()
            columns.setSpacing(24)
            left = QVBoxLayout()
            left.setSpacing(12)
            left.addWidget(self._banner())
            left.addSpacing(20)
            left.addLayout(self._history())
            left.addStretch(1)
            columns.addLayout(left, 1)
            columns.addWidget(self._facts(), 0, Qt.AlignTop)
            lay.addLayout(columns)
        page = scroll_page(fill)
        self._update_keys()
        return page

    def _banner(self):
        b = Banner()
        h = QHBoxLayout(b)
        h.setContentsMargins(24, 16, 24, 18)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(label("Talk, don\u2019t <i>type</i>", "bannertitle"))
        self.banner_text = label("", "bannersub")
        words.addWidget(self.banner_text)
        h.addLayout(words)
        h.addStretch(1)
        self.start = QPushButton("Start now")
        self.start.setObjectName("pale")
        self.start.setCursor(Qt.PointingHandCursor)
        self.start.clicked.connect(self._start_dictation)
        h.addWidget(self.start, 0, Qt.AlignBottom)
        return b

    def _start_dictation(self):
        """Step aside, so the words land in the app that was in use before, and listen hands-free."""
        self.showMinimized()
        QTimer.singleShot(350, self.ctl.dictate_hands_free)

    def _facts(self):
        """The card on the right: numbers, shortcuts and PC Pilot."""
        c = card()
        c.setFixedWidth(252)
        v = QVBoxLayout(c)
        v.setContentsMargins(0, 18, 0, 20)
        v.setSpacing(0)

        def part():
            box = QVBoxLayout()
            box.setContentsMargins(24, 0, 24, 0)
            box.setSpacing(6)
            v.addLayout(box)
            return box

        def gap():
            v.addSpacing(16)
            v.addWidget(rule())
            v.addSpacing(16)
        numbers = part()
        self.stats = {}
        for key in ("words", "wpm", "saved"):
            row = QHBoxLayout()
            row.setSpacing(8)
            n, what = label("0", "serifnum"), label("", "numname")
            row.addWidget(n)
            row.addWidget(what, 1, Qt.AlignBottom)
            what.setContentsMargins(0, 0, 0, 5)
            self.stats[key] = (n, what)
            numbers.addLayout(row)
        gap()
        keys = part()
        keys.addWidget(label("Shortcuts", "h2"))
        self.keys_box = QVBoxLayout()
        self.keys_box.setSpacing(7)
        keys.addLayout(self.keys_box)
        gap()
        self.money = QWidget()  # what PC Pilot has spent, for people who use it
        self.money.setObjectName("page")
        spent = QVBoxLayout(self.money)
        spent.setContentsMargins(24, 0, 24, 0)
        spent.setSpacing(4)
        spent.addWidget(label("PC Pilot spending", "h2"))
        self.spent = {}
        row = QHBoxLayout()
        row.setSpacing(8)
        self.spent["total"] = label("", "serifnum")
        what = label("in total", "numname")
        what.setContentsMargins(0, 0, 0, 5)
        row.addWidget(self.spent["total"])
        row.addWidget(what, 1, Qt.AlignBottom)
        spent.addLayout(row)
        for key, name in (("last", "Last job"), ("today", "Today"), ("month", "This month")):
            row = QHBoxLayout()
            row.addWidget(label(name))
            self.spent[key] = label("")
            row.addWidget(self.spent[key], 0, Qt.AlignRight)
            spent.addLayout(row)
        self.spent_note = label("", "app", wrap=True)
        spent.addWidget(self.spent_note)
        spent.addSpacing(6)
        each = QPushButton("Jobs and limits")
        each.setCursor(Qt.PointingHandCursor)
        each.clicked.connect(lambda: self.open_page(SPENDING))
        spent.addWidget(each)
        spent.addSpacing(16)
        self.money_line, self.money_gap = rule(), QWidget()
        self.money_gap.setFixedHeight(16)
        for w in (self.money, self.money_line, self.money_gap):
            v.addWidget(w)
        pilot = part()
        pilot.addWidget(label("PC Pilot", "h2"))
        pilot.addWidget(label("Give it a job on your PC, or ask it to explain something.", "rowmeta", wrap=True))
        pilot.addSpacing(8)
        ask = QPushButton("Ask PC Pilot")
        ask.setObjectName("orange")
        ask.setCursor(Qt.PointingHandCursor)
        ask.clicked.connect(self.ctl.ask_pilot)
        pilot.addWidget(ask)
        pilot.addSpacing(8)
        pilot.addWidget(label("Only PC Pilot sends anything to an AI company. Everything else stays on this PC.", "app", wrap=True))
        return c

    def show_spending(self):
        s = self.ctl.spending()
        for w in (self.money, self.money_line, self.money_gap):
            w.setVisible(s is not None)
        if s is None:
            return
        self.spent["total"].setText(dollars(s["total"]))
        jobs = self.ctl.jobs()
        self.spent["last"].setText(cents(jobs[0]["usd"]) if jobs else "–")
        self.spent["today"].setText(dollars(s["today"]))
        self.spent["month"].setText(f"{dollars(s['month'])} of ${s['cap']:,.0f}")
        since = f" since {datetime.date.fromisoformat(s['first']):%B} {int(s['first'][8:])}" if s["first"] else ""
        self.spent_note.setText(f"Counted by PC Pilot{since}.")
        by_model = sorted(s["models"].items(), key=lambda x: -x[1])
        self.money.setToolTip("\n".join(f"{model_name(m)}: {cents(usd) if usd == 0 else dollars(usd)}" for m, usd in by_model))

        if self.stack.currentIndex() == SPENDING and not any(b.hasFocus() for b in self.limits):  # not while a limit is being typed
            self._remake(SPENDING)

    limits = ()

    def _limits(self):
        """The two spending limits, saved as soon as they're changed."""
        c = card()
        g = QGridLayout(c)
        g.setContentsMargins(22, 14, 22, 16)
        g.setHorizontalSpacing(20)
        g.setVerticalSpacing(2)
        g.setColumnStretch(0, 1)
        s, boxes = self.ctl.pilot_settings(), []
        for i, (key, title, about, low, high, places) in enumerate((
                ("month_cap", "Stop for the month at", "PC Pilot won't start anything that costs money after this, until the 1st or until you raise it.", 1, 10000, 0),
                ("task_cap", "Check with me when one job passes", "It pauses and asks if it should go on.", 0.05, 100, 2))):
            g.addWidget(label(title), i * 3, 0)
            g.addWidget(label(about, "rowmeta", wrap=True), i * 3 + 1, 0)
            box = QDoubleSpinBox(prefix="$", decimals=places, minimum=low, maximum=high)
            box.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
            box.setValue(getattr(s, key))
            box.setFixedWidth(110)
            box.setAccessibleName(title)
            box.wheelEvent = lambda e: e.ignore()
            box.valueChanged.connect(lambda v, k=key: self._set_limit(k, v))
            box.editingFinished.connect(box.clearFocus)
            g.addWidget(box, i * 3, 1, 2, 1, Qt.AlignVCenter)
            g.setRowMinimumHeight(i * 3 + 2, 9)
            boxes.append(box)
        self.limits = tuple(boxes)
        return c

    def _set_limit(self, key, value):
        s = self.ctl.pilot_settings()
        setattr(s, key, value)
        s.save()
        self.show_spending()
        self.ctl.limits_changed()

    def _spending(self):
        """Every PC Pilot job and what it cost, newest first."""
        def fill(lay):
            back = QPushButton("← Home")
            back.setObjectName("ghost")
            back.setStyleSheet("padding: 4px 0;")
            back.setCursor(Qt.PointingHandCursor)
            back.clicked.connect(lambda: self.open_page(0))
            lay.addWidget(back, 0, Qt.AlignLeft)
            heading(lay, "PC Pilot spending", "Your limits, and what each PC Pilot job cost. Every step it takes is a request to a model, so long jobs cost more.")
            lay.addWidget(self._limits())
            jobs = self.ctl.jobs()
            if not jobs:
                lay.addWidget(label("Nothing yet. Jobs show up here once PC Pilot has done one.", "sub"))
            by_day = {}
            for j in jobs:
                by_day.setdefault(j["at"].date(), []).append(j)
            left = 200  # plenty to look back on, and still quick to open
            for day, those in by_day.items():
                if left <= 0:
                    break
                top = QHBoxLayout()
                top.addWidget(label(day_name(day), "caption"))
                top.addStretch(1)
                top.addWidget(label(cents(sum(j["usd"] for j in those)), "caption"))
                top.setContentsMargins(0, 8, 18, 0)
                lay.addLayout(top)
                frame = QFrame()
                frame.setObjectName("list")
                box = QVBoxLayout(frame)
                box.setContentsMargins(1, 1, 1, 1)
                box.setSpacing(0)
                for i, j in enumerate(those[:left]):
                    if i:
                        box.addWidget(rule())
                    box.addWidget(self._job(j))
                left -= len(those)
                lay.addWidget(frame)
            exact = QPushButton("See your Claude balance")
            exact.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(BILLING)))
            lay.addSpacing(4)
            lay.addWidget(exact, 0, Qt.AlignLeft)
            lay.addWidget(label("This list is PC Pilot's own count. Each company's billing page has the official number, and includes anything else "
                                "that uses your API credits.", "rowmeta", wrap=True))
        return scroll_page(fill, 860)

    @staticmethod
    def _job(j):
        w = QWidget()
        w.setObjectName("page")
        h = QHBoxLayout(w)
        h.setContentsMargins(17, 11, 17, 12)
        h.setSpacing(14)
        when = label(j["at"].strftime("%I:%M%p").lstrip("0").lower(), "time")
        when.setFixedWidth(64)
        h.addWidget(when, 0, Qt.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(2)
        name = label(j["task"] or "Job with no name saved", None if j["task"] else "sub", wrap=True)
        name.setTextFormat(Qt.PlainText)
        words.addWidget(name)
        models = " + ".join(map(model_name, j["models"]))
        words.addWidget(label(f"{models}, {j['requests']} step{'' if j['requests'] == 1 else 's'}", "app"))
        h.addLayout(words, 1)
        h.addWidget(label(cents(j["usd"]), "section"), 0, Qt.AlignTop)
        return w

    def _update_keys(self):
        talk = said(self.settings["hotkey"])
        self.banner_text.setText(f"Hold {talk} in any app, say it, and let go.")
        self.start.setToolTip(f"Listens hands-free in the app you were using. Press {talk} when you're done, or Esc to cancel.")
        while self.keys_box.count():
            w = self.keys_box.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        for name, keys, about in shortcuts(self.settings):
            w = QWidget()
            w.setToolTip(about)
            row = QHBoxLayout(w)
            row.setContentsMargins(0, 0, 0, 0)
            n = label(name)
            n.setStyleSheet("font-size: 13px;")
            row.addWidget(n, 1)
            row.addWidget(Caps(keys))
            self.keys_box.addWidget(w)

    def _history(self):
        v = QVBoxLayout()
        v.setSpacing(12)
        top = QHBoxLayout()
        self.first_day = label("", "caption")
        top.addWidget(self.first_day)
        top.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search what you've said")
        self.search.setFixedWidth(240)
        self.search.textChanged.connect(lambda _: self.refresh())
        self.search.hide()
        top.addWidget(self.search)
        self.find = tool("search", "Search", self._toggle_search)
        top.addWidget(self.find)
        menu = QMenu(self)
        menu.addAction("Clear all history…", self._clear_history)
        top.addWidget(tool("dots", "More", menu=menu))
        v.addLayout(top)
        self.history = QVBoxLayout()
        self.history.setSpacing(12)
        v.addLayout(self.history)
        return v

    def _toggle_search(self):
        show = not self.search.isVisibleTo(self)
        self.search.setVisible(show)
        self.search.setFocus() if show else self.search.clear()

    def _clear_history(self):
        n = self.store.stats()["count"]
        if QMessageBox.question(self, "Murmur", f"Clear your history? This deletes all {n} items, your word count and time saved, and "
                                "the names of PC Pilot's jobs. What the jobs cost stays. This can't be undone.",
                                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Yes:
            self.store.clear()
            self.ctl.forget_jobs()
            self.refresh()

    def refresh(self):
        self.show_spending()
        s = self.store.stats()
        m = s["saved_min"]
        facts = {"words": (f"{s['words']:,}", "total words"), "wpm": (str(s["wpm"] or "–"), "words per minute"),
                 "saved": (f"{m / 60:.1f}", "hours saved") if m >= 60 else (f"{m:.0f}", "minutes saved")}
        for key, (n, what) in facts.items():
            self.stats[key][0].setText(n)
            self.stats[key][1].setText(what)
        while self.history.count():
            w = self.history.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        query = self.search.text().strip()
        rows = self.store.recent(150, query)
        self.first_day.setText("HISTORY")
        day, box = None, None
        for r in rows:
            d = datetime.date.fromtimestamp(r[1])
            if d != day:
                if day is None:
                    self.first_day.setText(day_name(d))  # sits level with the search button
                else:
                    cap = label(day_name(d), "caption")
                    cap.setContentsMargins(0, 14, 0, 0)
                    self.history.addWidget(cap)
                day, frame = d, QFrame()
                frame.setObjectName("list")
                box = QVBoxLayout(frame)
                box.setContentsMargins(1, 1, 1, 1)
                box.setSpacing(0)
                self.history.addWidget(frame)
            else:
                box.addWidget(rule())
            box.addWidget(self._entry(*r))
        if not rows:
            self.history.addWidget(label("Nothing in your history matches that." if query else
                                         "What you dictate shows up here.", "sub", wrap=True))

    def _entry(self, rid, ts, app, text, raw, kind):
        w = QWidget()
        w.setObjectName("page")
        h = QHBoxLayout(w)
        h.setContentsMargins(17, 11, 10, 14)
        h.setSpacing(12)
        when = QVBoxLayout()
        when.setSpacing(1)
        t = datetime.datetime.fromtimestamp(ts)
        when.addWidget(label(t.strftime("%I:%M%p").lstrip("0").lower(), "time"))
        how = {"command": "Command", "agent": "Assistant"}.get(kind)
        name = app_name(app)
        a = label(how or (name if len(name) <= 14 else name[:13] + "…"), "app")
        a.setToolTip(name)
        when.addWidget(a)
        when.addStretch(1)
        side = QWidget()
        side.setObjectName("page")
        side.setFixedWidth(88)
        side.setLayout(when)
        when.setContentsMargins(0, 3, 0, 0)
        h.addWidget(side)
        body = label(text.strip(), wrap=True)
        body.setTextFormat(Qt.PlainText)
        body.setContentsMargins(0, 3, 0, 0)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        h.addWidget(body, 1, Qt.AlignTop)
        copy = tool("copy", "Copy", size=17, colour=FAINT)

        def copied(what):
            QApplication.clipboard().setText(what.strip())
            copy.setIcon(icon("check", "#2E9E5B", size=17, width=2.2))
            QTimer.singleShot(1400, copy, lambda: copy.setIcon(icon("copy", FAINT, size=17)))
        copy.clicked.connect(lambda: copied(text))
        menu = QMenu(w)
        menu.addAction("Copy what you actually said", lambda: copied(raw or text))
        menu.addAction("Delete", lambda: (self.store.delete(rid), self.refresh()))
        h.addWidget(copy, 0, Qt.AlignTop)
        h.addWidget(tool("dots", "More", menu=menu, size=17, colour=FAINT), 0, Qt.AlignTop)
        return w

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


        def fill(lay):
            hk = said(self.settings["agent_hotkey"])
            heading(lay, "Assistant", (f"Hold {hk}, say" if hk else "Choose a hotkey for it in Settings, hold it, say")
                    + " what you want done, and let go. It runs on this PC with your local AI. "
                    "Before anything you can't undo, such as sending, deleting or buying, it stops and asks first.")
            grid = QGridLayout()
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(14)
            for i, (title, examples) in enumerate(groups):
                c = card()
                v = QVBoxLayout(c)
                v.setContentsMargins(20, 15, 20, 17)
                v.setSpacing(6)
                v.addWidget(label(title, "section"))
                for ex in examples:
                    v.addWidget(label(f"\u201c{ex}\u201d", "example", wrap=True))
                v.addStretch(1)
                grid.addWidget(c, i // 2, i % 2)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            lay.addLayout(grid)
            lay.addWidget(label("The assistant can't see your screen, so it works best with apps, websites and buttons it can find by "
                                "name. For anything bigger, use PC Pilot.", "rowmeta", wrap=True))
        return scroll_page(fill, 860)

    # ------------------------------------------------------------ dictionary and snippets
    def _dictionary(self):
        def fill(lay):
            heading(lay, "Dictionary", "Names, brands and jargon Murmur should spell your way.")
            words = ListEditor(self.settings["dictionary"], ph_a="e.g. Kubernetes, Figma, Priya")
            words.changed.connect(lambda v: self._save("dictionary", v))
            lay.addWidget(words)
            lay.addSpacing(8)
            lay.addWidget(label("Replacements", "h2"))
            lay.addWidget(label("When Murmur hears the left side, it writes the right side.", "sub"))
            rep = ListEditor(self.settings["replacements"], two=True, ph_a="Heard (e.g. clawed code)",
                             ph_b="Write (e.g. Claude Code)")
            rep.changed.connect(lambda v: self._save("replacements", v))
            lay.addWidget(rep)
        return scroll_page(fill, 860)

    def _snippets(self):
        def fill(lay):
            heading(lay, "Snippets", "Say a short cue and Murmur types the full text. Good for links, addresses, sign-offs and "
                    "replies you send a lot.")
            sn = ListEditor(self.settings["snippets"], two=True, ph_a="Cue (e.g. my calendar link)",
                            ph_b="Text to insert", multiline_b=True)
            sn.changed.connect(lambda v: self._save("snippets", v))
            lay.addWidget(sn)
        return scroll_page(fill, 860)

    # ------------------------------------------------------------ style
    def _style(self):
        def fill(lay):
            heading(lay, "Style", "Murmur notices which app you're typing into and matches how you write there.")
            styles = self.settings["styles"]
            for key, title, apps in CATEGORIES:
                top = QHBoxLayout()
                top.setSpacing(12)
                top.addWidget(label(title, "section"))
                top.addWidget(label(apps, "rowmeta"))
                top.addStretch(1)
                lay.addLayout(top)
                row = QHBoxLayout()
                row.setSpacing(12)
                grp = QButtonGroup(self)
                grp.setExclusive(True)
                for sk, sname, example in STYLE_CHOICES:
                    b = QPushButton()
                    b.setObjectName("choice")
                    b.setCheckable(True)
                    b.setChecked(styles.get(key) == sk)
                    b.setMinimumHeight(92)
                    b.setCursor(Qt.PointingHandCursor)
                    b.setAccessibleName(f"{title}: {sname}")
                    bl = QVBoxLayout(b)
                    bl.setContentsMargins(16, 12, 16, 12)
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
                lay.addSpacing(4)
        return scroll_page(fill, 860)

    def _set_style(self, cat, style):
        st = self.settings["styles"]
        st[cat] = style
        self._save("styles", st)

    # ------------------------------------------------------------ settings
    def _combo(self, items, key, after=None):
        """A dropdown that saves itself. items: [(value, text)]"""
        c = QComboBox()
        for val, text in items:
            c.addItem(text, val)
        i = c.findData(self.settings[key])
        if i >= 0:
            c.setCurrentIndex(i)
        c.currentIndexChanged.connect(lambda _: (self._save(key, c.currentData()), after and after()))
        c.wheelEvent = lambda e: e.ignore()  # scrolling the page shouldn't change a setting
        return c

    def _switch(self, key, text):
        cb = QCheckBox(text)
        cb.setChecked(bool(self.settings[key]))
        cb.toggled.connect(lambda v: self._save(key, v))
        return cb

    def _guide(self):
        def fill(lay):
            heading(lay, "How to use", "Everything Murmur can do, with your keys. You can change the keys in Settings.")
            gone = guide.missing(self.ctl)
            grid = QGridLayout()
            grid.setSpacing(14)
            for i, t in enumerate(guide.topics(self.settings)):
                grid.addWidget(guide.topic_card(*t, gone), i // 2, i % 2)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            lay.addLayout(grid)
            row = QHBoxLayout()
            again = QPushButton("Run the guided setup again")
            again.clicked.connect(lambda: self.ctl.run_setup())
            row.addWidget(again)
            row.addStretch(1)
            lay.addLayout(row)
        return scroll_page(fill, 860)

    def _keys_changed(self):
        self._update_keys()
        self._remake(1)
        for f in self.key_fields:  # command mode follows the dictation keys
            f.show_keys()

    def _settings(self):
        def group(lay, title, rows):
            lay.addWidget(label(title, "section"))
            c = card()
            g = QGridLayout(c)
            g.setContentsMargins(22, 16, 22, 18)
            g.setHorizontalSpacing(20)
            g.setVerticalSpacing(5)
            r = 0
            for name, w, note in rows:
                if name:
                    g.addWidget(label(name), r, 0, Qt.AlignLeft | Qt.AlignVCenter)
                g.addWidget(w, r, 1)
                r += 1
                if note:
                    g.addWidget(label(note, "rowmeta", wrap=True), r, 1)
                    r += 1
                g.setRowMinimumHeight(r, 7)
                r += 1
            g.setColumnMinimumWidth(0, 170)
            g.setColumnStretch(1, 1)
            lay.addWidget(c)
            lay.addSpacing(4)

        def fill(lay):
            from .voice import VOICES
            from .welcome import voice_getter
            heading(lay, "Settings", "Changes save as you make them.")
            def keys(which, note):
                f = KeyField(which, self.settings, self.ctl.hotkeys, self._save)
                f.changed.connect(lambda _: self._keys_changed())
                self.key_fields.append(f)
                return KINDS[which], f, note
            self.key_fields = []
            setup = QPushButton("Run the guided setup")
            setup.clicked.connect(lambda: self.ctl.run_setup())
            panel = QPushButton("Open activity and settings")
            panel.clicked.connect(self.ctl.show_pilot_panel)
            group(lay, "Keys", [
                keys("hotkey", "Click it and press any combination. Hold to talk, double-tap for hands-free."),
                keys("command_hotkey", "Select text, hold it, and say what to change. With nothing selected, it writes something new."),
                keys("agent_hotkey", "Hold to tell Murmur what to do."),
                keys("pilot_hotkey", "Hold to give PC Pilot a job."),
                keys("paste_last_hotkey", None),
            ])
            group(lay, "Listening", [
                ("Microphone", self._combo([(None, "Windows default microphone")] + input_devices(), "mic_device"), None),
                ("Language", self._combo(LANGUAGES, "language"), None),
                ("", self._switch("sounds", "Play a soft sound when listening starts and stops"), None),
                ("", self._switch("show_idle_bar", "Show a small bar at the bottom of the screen when idle"), None),
            ])
            group(lay, "Writing", [
                ("Smart cleanup", self._switch("ai_cleanup", "Clean up and format with local AI (Ollama)"),
                 "Removes fillers and take-backs, adds lists and paragraphs. Turn off for plain transcription."),
                ("Free AI memory after", self._combo([("2m", "2 minutes"), ("15m", "15 minutes"), ("1h", "1 hour"), ("-1", "Never")],
                                                     "ollama_keep_alive"),
                 "How long the cleanup model stays in graphics memory after you last spoke. The next dictation after that takes a few "
                 "seconds longer."),
                ("", self._switch("voice_commands", "Understand \"new line\", \"new paragraph\" and \"scratch that\""), None),
                ("", self._switch("trailing_space", "Add a space after each dictation"), None),
            ])
            group(lay, "Assistant and PC Pilot", [
                ("Voice for explanations", self._combo(VOICES, "voice", self.ctl.try_voice), "Runs on this PC. Pick one to hear it."),
                *([] if getting.has_voice() else [("", voice_getter(), "Until then, explanations use Windows' basic voice.")]),
                ("Emails open in", self._combo([("gmail", "Gmail (in your browser)"), ("outlook", "Outlook.com (in your browser)"),
                                                ("default", "My default email app")], "email_app"),
                 "The assistant writes a draft there. It never sends by itself."),
                ("PC Pilot", panel, "Spending limits, sign-ins for background jobs, and past jobs."),
            ])
            choose = QPushButton("Choose models")
            choose.clicked.connect(lambda: self.open_page(MODELS))
            group(lay, "Models", [("Speech, writing, PC Pilot", choose, "Which model does what, and your API keys.")])
            group(lay, "Startup and setup", [
                ("", self._switch("launch_at_startup", "Start Murmur when Windows starts"), None),
                ("Guided setup", setup, "Add Ollama or an API key later, or check your microphone."),
            ])
        return scroll_page(fill, 860)

    def _save(self, key, value):
        self.settings[key] = value
        self.settings_changed.emit(key)

    def closeEvent(self, e):
        e.ignore()
        self.hide()
