"""The guided setup: microphone, free local AI, Claude key, hotkeys, a first try, and how everything works."""
import threading

from PySide6.QtCore import QObject, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLineEdit, QPlainTextEdit,
                               QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from . import getting, guide
from .audio import Recorder, input_devices
from .config import ICON_PATH, LANGUAGES, WHISPER_MODELS, log
from .hotkeys import KINDS, said
from .keyfield import KeyField
from .look import INK, card, label, mark, picture, quiet_title_bar, stylesheet

KEYS_PAGE = "https://platform.claude.com/keys/api-keys"
SPEECH = [("large-v3-turbo", "Best", "1.6 GB. The most accurate. Made for PCs with an NVIDIA graphics card."),
          ("small.en", "Light", "0.5 GB. English only. Quick on any PC.")]
KEY_NOTES = {"hotkey": "Hold to talk and let go to paste. Double-tap for hands-free.",
             "command_hotkey": "Select text, hold it and say what to change.",
             "agent_hotkey": "Hold and ask for a small job. Runs on this PC.",
             "pilot_hotkey": "Hold and ask for a bigger job, or an explanation.",
             "paste_last_hotkey": "Pastes your last dictation again."}


class Job(QObject):
    """Something slow, done in the background. `work(progress, stopped)` may return a message to show as an error."""
    progress = Signal(float)
    done = Signal(str)  # "" if it worked

    def __init__(self, work, parent=None):
        super().__init__(parent)
        self.work, self.stopped = work, threading.Event()

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            error = self.work(self.progress.emit, self.stopped.is_set) or ""
        except getting.Cancelled:
            error = "Stopped."
        except Exception as e:
            log.exception("setup step failed")
            error = f"That didn't work: {str(e)[:200]}"
        try:
            self.done.emit(error)
        except RuntimeError:
            pass  # the window was closed meanwhile


class Getter(QWidget):
    """A button that downloads something, showing how far along it is."""
    done = Signal()
    moved = Signal()  # started, got further, or stopped

    def __init__(self, text, work, ready_text="Ready", ready=False):
        super().__init__()
        self.text, self.make, self.ready_text, self.job = text, work, ready_text, None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.button = QPushButton(text)
        self.button.clicked.connect(self.press)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedSize(180, 6)
        self.state = label("", "sub", wrap=True)
        row.addWidget(self.button)
        row.addWidget(self.bar)
        row.addWidget(self.state, 1)
        self.show_ready(ready)

    def show_ready(self, ready):
        self.button.setVisible(not ready)
        self.button.setText(self.text)
        self.bar.hide()
        self.state.setText("✓ " + self.ready_text if ready else "")

    def press(self):
        if self.job:
            self.job.stopped.set()
            self.state.setText("Stopping…")
            return
        self.job = Job(self.make, self)
        self.job.progress.connect(self._moved)
        self.job.done.connect(self._finished)
        self.button.setText("Stop")
        self.bar.setValue(0)
        self.bar.show()
        self.state.setText("Starting…")
        self.job.start()
        self.moved.emit()

    def _moved(self, f):
        self.bar.setValue(round(f * 1000))
        if not self.job.stopped.is_set():
            self.state.setText(f"{f:.0%}")
        self.moved.emit()

    def _finished(self, error):
        self.job = None
        self.show_ready(not error)
        if error:
            self.state.setText(error)
        else:
            self.done.emit()
        self.moved.emit()


def voice_getter():
    return Getter("Download the natural voice (354 MB)", getting.get_voice, "The natural voice is on this PC", getting.has_voice())


def choices(options, chosen, on_pick):
    """Side-by-side cards to pick one from. options: [(value, title, about)]"""
    w = QWidget()
    row = QHBoxLayout(w)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(12)
    group = QButtonGroup(w)
    w.buttons = {}
    for value, title, about in options:
        b = QPushButton()
        b.setObjectName("choice")
        b.setCheckable(True)
        b.setChecked(value == chosen)
        b.setMinimumHeight(84)
        b.setCursor(Qt.PointingHandCursor)
        b.setAccessibleName(f"{title}. {about}")
        v = QVBoxLayout(b)
        v.setContentsMargins(16, 11, 16, 11)
        v.setSpacing(3)
        for text, name in ((title, "choicetitle"), (about, "choiceex")):
            t = label(text, name, wrap=True)
            t.setAttribute(Qt.WA_TransparentForMouseEvents)
            v.addWidget(t)
        v.addStretch(1)
        b.clicked.connect(lambda _=False, x=value: on_pick(x))
        group.addButton(b)
        row.addWidget(b, 1)
        w.buttons[value] = b
    return w


class Setup(QWidget):
    finished = Signal()
    changed = Signal(str)  # a setting was saved
    _ollama = Signal(object)

    def __init__(self, settings, ctl):
        super().__init__()
        self.settings, self.ctl = settings, ctl
        self.setObjectName("frame")
        self.setWindowTitle("Set up Murmur")
        self.setWindowIcon(QIcon(ICON_PATH))
        self.setStyleSheet(stylesheet())
        self.resize(800, 690)
        self.setMinimumSize(720, 600)
        quiet_title_bar(self)
        self.recorder = Recorder()
        self.speech = settings["whisper_model"] if settings["setup_done"] else getting.suggested_speech()
        self.ai = settings["ollama_model"] if settings["setup_done"] else getting.suggested_ai()
        self.steps = [self._hello, self._listening, self._free_ai, self._claude, self._keys, self._try, self._how]
        outer = QVBoxLayout(self)
        outer.setContentsMargins(9, 0, 9, 9)
        panel = QWidget()
        panel.setObjectName("panel")
        panel.setAttribute(Qt.WA_StyledBackground)
        outer.addWidget(panel)
        v = QVBoxLayout(panel)
        v.setContentsMargins(40, 30, 40, 22)
        v.setSpacing(12)
        self.where = label("", "caption")
        v.addWidget(self.where)
        self.pages = QStackedWidget()
        v.addWidget(self.pages, 1)
        self.waiting = label("", "rowmeta")
        v.addWidget(self.waiting)
        row = QHBoxLayout()
        self.back = QPushButton("Back", clicked=lambda: self.go(self.at - 1))
        self.skip = QPushButton("Skip this", objectName="ghost", clicked=self._skip)
        self.next = QPushButton("Next", objectName="primary", clicked=self._next)
        row.addWidget(self.back)
        row.addStretch(1)
        row.addWidget(self.skip)
        row.addWidget(self.next)
        v.addLayout(row)
        for make in self.steps[:-1]:
            self.pages.addWidget(make())
        self.pages.addWidget(QWidget())  # the last page is made when it's reached, with the keys that were chosen
        self.meter_clock = QTimer(self)
        self.meter_clock.timeout.connect(self._meter)
        self.look = QTimer(self)
        self.look.timeout.connect(self._look_for_ollama)
        self._looking = False
        self._ollama.connect(self._show_ollama)
        ctl.status.connect(self._status)
        self.at = 0
        self.go(0)

    # --- moving between steps ---------------------------------------------------------------------------------
    def go(self, i):
        self.at = max(0, min(i, len(self.steps) - 1))
        last = self.at == len(self.steps) - 1
        if last:
            old = self.pages.widget(self.at)
            self.pages.removeWidget(old)
            old.deleteLater()
            self.pages.addWidget(self._how())
        self.pages.setCurrentIndex(self.at)
        self.where.setText(f"STEP {self.at} OF {len(self.steps) - 1}" if self.at else "WELCOME")
        self.back.setVisible(self.at > 0)
        self.next.setText("Get started" if self.at == 0 else "Open Murmur" if last else "Next")
        self.recorder.stop()
        self.meter_clock.stop()
        self.look.stop()
        if self.at == 1:
            self._listen()
        elif self.at == 2:
            self._look_for_ollama()
            self.look.start(2500)
        elif self.at == 5:
            self.try_text.setText(f"Click in the box, hold {said(self.settings['hotkey'])}, say something, and let go.")
            self.box.setFocus()
        self._ready_to_go_on()

    def _ready_to_go_on(self):
        """Steps 2 and 3 are optional: Next needs them done (or downloading), and Skip is there otherwise."""
        getting_ai = self.ai_get.job is not None
        self.next.setEnabled(not (self.at == 2 and not self.ai_ready and not getting_ai) and not (self.at == 3 and not self.ctl.has_key()))
        self.skip.setVisible((self.at == 2 and not self.ai_ready and not getting_ai) or (self.at == 3 and not self.ctl.has_key()))
        self._strip()

    def _next(self):
        if self.at == 1:
            self._save("whisper_model", self.speech)  # starts the download, which carries on during the other steps
        elif self.at == 2:
            self._save("ai_cleanup", True)
            self._save("ollama_model", self.ai)
        elif self.at == 3:
            self.ctl.set_month_cap(self.cap.value())
        if self.at == len(self.steps) - 1:
            return self.close()
        self.go(self.at + 1)

    def _skip(self):
        if self.at == 2 and not self.settings["setup_done"]:
            self._save("ai_cleanup", False)
        self.go(self.at + 1)

    def _save(self, key, value):
        self.settings[key] = value
        self.changed.emit(key)

    def closeEvent(self, e):
        self.recorder.stop()
        for t in (self.meter_clock, self.look):
            t.stop()
        first = not self.settings["setup_done"]
        self.settings["setup_done"] = True
        if first and self.at < 2:  # closed before choosing a speech model
            self._save("whisper_model", self.speech)
        self.finished.emit()
        super().closeEvent(e)

    speech_line = ""

    def _status(self, text):
        self.speech_line = text.split("\n")[0]
        self._strip()

    def _strip(self):
        """The quiet line above the buttons: what is still downloading."""
        speech, parts = self.speech_line, []
        if self.at >= 2 and speech and " ready on " not in speech:
            parts.append(speech)
        if self.at > 2 and self.ai_get.job:
            parts.append(f"Downloading the AI model, {self.ai_get.bar.value() / 10:.0f}%")
        self.waiting.setText("   ·   ".join(parts))
        if self.at == 5 and not self.box.toPlainText().strip():
            self.try_state.setText("Ready when you are." if " ready on " in speech else "")

    # --- the steps --------------------------------------------------------------------------------------------
    @staticmethod
    def _page(title, about):
        """A scrolling page, so nothing is cut off on small screens."""
        page, inner = QScrollArea(), QWidget()
        page.setWidgetResizable(True)
        page.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner.setObjectName("page")
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 0, 12, 0)
        v.setSpacing(10)
        v.addWidget(label(title, "h1"))
        v.addWidget(label(about, "sub", wrap=True))
        v.addSpacing(6)
        page.setWidget(inner)
        return page, v

    def _hello(self):
        page, v = self._page("Talk to your PC", "Murmur turns what you say into text in any app, and can do jobs on your PC for you. "
                                                "Setting it up takes a few minutes, and most of that is downloads.")
        logo = label()
        logo.setPixmap(mark(44))
        v.insertWidget(0, logo)
        for pic, title, about in (
                ("mic", "Dictation", "Free, and it runs on this PC. Nothing you dictate is sent anywhere."),
                ("chat", "Assistant and smart clean-up", "Free, using Ollama, an AI that also runs on this PC. Optional."),
                ("sparkles", "PC Pilot", "Claude does bigger jobs on your screen and explains things by drawing. Optional. It needs your "
                                         "own Claude API key, and Anthropic charges you for what you use.")):
            c = card()
            h = QHBoxLayout(c)
            h.setContentsMargins(18, 14, 18, 14)
            h.setSpacing(16)
            h.addWidget(picture(pic, 24, INK), 0, Qt.AlignTop)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(label(title, "section"))
            words.addWidget(label(about, "sub", wrap=True))
            h.addLayout(words, 1)
            v.addWidget(c)
        v.addStretch(1)
        return page

    def _listening(self):
        page, v = self._page("Listening", "Say something. The bar should move. If it doesn't, pick another microphone.")
        self.mic = QComboBox()
        for value, name in [(None, "Windows default microphone")] + input_devices():
            self.mic.addItem(name, value)
        self.mic.setCurrentIndex(max(0, self.mic.findData(self.settings["mic_device"])))
        self.mic.currentIndexChanged.connect(lambda _: (self._save("mic_device", self.mic.currentData()), self._listen()))
        self.mic.setAccessibleName("Microphone")
        v.addWidget(self.mic)
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setFixedHeight(8)
        self.level.setAccessibleName("How loud you are")
        v.addWidget(self.level)
        self.mic_note = label("", "warnnote", wrap=True)
        self.mic_note.hide()
        v.addWidget(self.mic_note)
        v.addSpacing(8)
        v.addWidget(label("Speech model", "section"))
        options = SPEECH + [(n, "Yours", text) for n, text in WHISPER_MODELS if n == self.speech and n not in [s[0] for s in SPEECH]]
        self.language = QComboBox()
        for value, name in LANGUAGES:
            self.language.addItem(name, value)
        self.language.setCurrentIndex(max(0, self.language.findData(self.settings["language"])))
        self.language.currentIndexChanged.connect(self._language)
        self.language.setAccessibleName("Language")

        def pick(name):
            self.speech = name
            self._language_note()
        self.speech_cards = choices(options, self.speech, pick)
        v.addWidget(self.speech_cards)
        row = QHBoxLayout()
        row.addWidget(label("I speak"))
        row.addWidget(self.language)
        row.addStretch(1)
        v.addLayout(row)
        self.language_note = label("", "warnnote", wrap=True)
        v.addWidget(self.language_note)
        self._language_note()
        v.addSpacing(8)
        v.addWidget(label("A voice for explanations", "section"))
        v.addWidget(label("When Murmur explains something, it reads it aloud. Without this it uses Windows' basic voice.", "sub", wrap=True))
        v.addWidget(voice_getter())
        v.addStretch(1)
        return page

    def _language(self):
        self._save("language", self.language.currentData())
        self._language_note()

    def _language_note(self):
        bad = self.speech.endswith(".en") and self.language.currentData() != "en"
        self.language_note.setText("The Light model only understands English. Pick Best for other languages." if bad else "")
        self.language_note.setVisible(bad)

    def _listen(self):
        try:
            self.recorder.start(self.settings["mic_device"])
            self.meter_clock.start(50)
            self.mic_note.hide()
        except Exception:
            self.level.setValue(0)
            self.mic_note.setText("This microphone isn't available. Check that it's plugged in, and that Windows Settings, Privacy and "
                                  "security, Microphone lets desktop apps use it.")
            self.mic_note.show()

    def _meter(self):
        import math
        loud = max(list(self.recorder.levels)[-4:], default=0.0)
        self.level.setValue(round(min(1.0, max(0.0, (20 * math.log10(loud + 1e-9) + 55) / 40)) * 100))
        self.recorder.forget()  # only the loudness matters here

    ai_ready = False

    def _free_ai(self):
        page, v = self._page("Free AI on this PC", "Ollama is a free app that runs AI on your own computer. Murmur uses it to tidy up your "
                                                   "dictation and to run the assistant. No account, no key and no cost.")
        self.get_ollama = card()
        g = QVBoxLayout(self.get_ollama)
        g.setContentsMargins(20, 16, 20, 18)
        g.setSpacing(8)
        for i, text in enumerate(("Open the download page and get Ollama for Windows.", "Run the installer it downloads.",
                                  "Come back here. This page notices by itself."), 1):
            g.addWidget(label(f"{i}.  {text}", wrap=True))
        g.addWidget(QPushButton("Open the Ollama download page", clicked=lambda: QDesktopServices.openUrl(QUrl(getting.OLLAMA_PAGE))),
                    0, Qt.AlignLeft)
        v.addWidget(self.get_ollama)
        self.get_model = QWidget()
        m = QVBoxLayout(self.get_model)
        m.setContentsMargins(0, 0, 0, 0)
        m.setSpacing(12)
        m.addWidget(label("✓ Ollama is on this PC. Now pick its model.", "section"))
        options = list(getting.AI_MODELS)
        if self.ai not in [o[0] for o in options]:
            options.append((self.ai, "Yours", self.ai))

        def pick(name):
            self.ai = name
            self._show_ollama(self.models)
        self.models = None
        self.ai_cards = choices(options, self.ai, pick)
        m.addWidget(self.ai_cards)
        self.ai_get = Getter("Download it", lambda p, s: getting.pull(self.settings["ollama_url"], self.ai, p, s), "Ready to use")
        self.ai_get.done.connect(self._got_model)
        self.ai_get.moved.connect(self._ready_to_go_on)
        m.addWidget(self.ai_get)
        v.addWidget(self.get_model)
        self.ai_state = label("Looking for Ollama…", "sub")
        v.addWidget(self.ai_state)
        v.addSpacing(6)
        v.addWidget(label("If you skip this, dictation still works, with simpler tidying. The assistant and changing text by voice stay off "
                          "until you add it. You can come back from Settings.", "rowmeta", wrap=True))
        v.addStretch(1)
        self.get_ollama.hide()
        self.get_model.hide()
        return page

    def _got_model(self):
        self._save("ollama_model", self.ai)
        self._save("ai_cleanup", True)
        self._look_for_ollama()

    def _look_for_ollama(self):
        if self._looking:
            return
        self._looking = True

        def look():
            names = getting.start_ollama(self.settings["ollama_url"])
            try:
                self._ollama.emit(names)
            except RuntimeError:
                pass  # the window was closed meanwhile
        threading.Thread(target=look, daemon=True).start()

    def _show_ollama(self, names):
        self._looking = False
        self.models = names
        self.ai_state.hide()
        self.get_ollama.setVisible(names is None)
        self.get_model.setVisible(names is not None)
        self.ai_ready = bool(names) and self.ai in names
        busy = self.ai_get.job is not None
        for b in self.ai_cards.buttons.values():
            b.setEnabled(not busy)
        if not busy and (self.ai_ready or not self.ai_get.state.text() or self.ai_get.state.text().startswith("✓")):
            self.ai_get.show_ready(self.ai_ready)
        self._ready_to_go_on()

    def _claude(self):
        page, v = self._page("PC Pilot, with your own Claude key", "PC Pilot is Claude working on your screen. You connect it with your own "
                                                                   "API key, and Anthropic charges your account for what you use.")
        c = card()
        g = QVBoxLayout(c)
        g.setContentsMargins(20, 16, 20, 18)
        g.setSpacing(8)
        for i, text in enumerate(("Sign in to the Claude Console, or make an account. It's separate from claude.ai.",
                                  "Add some credit under Billing. A few dollars lasts a long time.",
                                  "Create a key, copy it, and paste it here."), 1):
            g.addWidget(label(f"{i}.  {text}", wrap=True))
        g.addWidget(QPushButton("Open the API keys page", clicked=lambda: QDesktopServices.openUrl(QUrl(KEYS_PAGE))), 0, Qt.AlignLeft)
        row = QHBoxLayout()
        self.key = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("sk-ant-…")
        self.key.setAccessibleName("Claude API key")
        self.check = QPushButton("Check and save", objectName="primary", clicked=self._check_key)
        self.key.returnPressed.connect(self._check_key)
        row.addWidget(self.key, 1)
        row.addWidget(self.check)
        g.addLayout(row)
        self.key_state = label("✓ A key is saved." if self.ctl.has_key() else "", "sub", wrap=True)
        g.addWidget(self.key_state)
        v.addWidget(c)
        row = QHBoxLayout()
        row.addWidget(label("Stop for the month at"))
        self.cap = QDoubleSpinBox(prefix="$", decimals=0, minimum=1, maximum=10000)
        self.cap.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.cap.setValue(self.ctl.month_cap())
        self.cap.setFixedWidth(90)
        row.addWidget(self.cap)
        row.addStretch(1)
        v.addLayout(row)
        for text in ("Have a key from OpenAI, Google or OpenRouter instead? Skip this step and add it later under Models.",
                     "Opening an app or playing a song costs well under a cent. An explanation costs about 3 cents, and a job with many steps "
                     "10 cents or more.",
                     "While it works, PC Pilot sends pictures of your main screen to Claude, so close anything private first. Your key is kept "
                     "in Windows Credential Manager on this PC."):
            v.addWidget(label(text, "rowmeta", wrap=True))
        v.addStretch(1)
        return page

    def _check_key(self):
        key = self.key.text().strip()
        if not key or not self.check.isEnabled():
            return
        self.check.setEnabled(False)
        self.key_state.setText("Checking…")
        self.key_job = Job(lambda *_: getting.check_key(key), self)

        def done(error):
            self.check.setEnabled(True)
            if not error:
                self.ctl.save_key(key)
                self.key.clear()
            self.key_state.setText(error or "✓ It works, and it's saved.")
            self._ready_to_go_on()
        self.key_job.done.connect(done)
        self.key_job.start()

    def _keys(self):
        page, v = self._page("Your hotkeys", "Click one, then press any combination you like. Letters need Ctrl, Alt or Win with them. "
                                             "F keys work alone.")
        self.fields = {}
        for which in KINDS:
            c = card()
            h = QGridLayout(c)
            h.setContentsMargins(20, 13, 20, 13)
            h.setHorizontalSpacing(16)
            h.addWidget(label(KINDS[which], "section"), 0, 0)
            h.addWidget(label(KEY_NOTES[which], "rowmeta", wrap=True), 1, 0)
            f = self.fields[which] = KeyField(which, self.settings, self.ctl.hotkeys, self._save)
            f.changed.connect(lambda _: [x.show_keys() for x in self.fields.values()])
            h.addWidget(f, 0, 1, 2, 1)
            h.setColumnStretch(0, 1)
            h.setColumnMinimumWidth(1, 380)
            v.addWidget(c)
        v.addStretch(1)
        return page

    def _try(self):
        page, v = self._page("Try it", "")
        self.try_text = v.itemAt(1).widget()
        self.box = QPlainTextEdit()
        self.box.setPlaceholderText("Hello, this is my first try with Murmur.")
        self.box.setMinimumHeight(150)
        self.box.textChanged.connect(lambda: self.box.toPlainText().strip() and self.try_state.setText("✓ That's all there is to it. It works "
                                                                                                       "the same way in every app."))
        v.addWidget(self.box)
        self.try_state = label("", "sub", wrap=True)
        v.addWidget(self.try_state)
        v.addWidget(label("The first time, the speech model may still be downloading. You can go on and try later.", "rowmeta", wrap=True))
        v.addStretch(1)
        return page

    def _how(self):
        page, v = self._page("You're set", "This is what Murmur can do. It's all under How to use as well, so you don't have to remember it.")
        grid = QGridLayout()
        grid.setSpacing(12)
        gone = guide.missing(self.ctl)
        for i, t in enumerate(guide.topics(self.settings)):
            grid.addWidget(guide.topic_card(*t, gone), i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        v.addLayout(grid)
        v.addWidget(label("Murmur stays in the tray, by the clock, after you close its window.", "rowmeta", wrap=True))
        v.addStretch(1)
        return page
