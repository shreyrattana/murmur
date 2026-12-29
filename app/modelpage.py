"""The Models page: which model does what, the user's API keys, and free models that suit this PC."""
import threading

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QVBoxLayout, QWidget)

from . import getting
from .config import WHISPER_MODELS, log
from .look import card, label, quiet_title_bar, stylesheet

JOBS = [
    ("quick", "Quick jobs", "Opening an app, one search, a short question."),
    ("bigger", "Bigger jobs", "Several steps: forms, comparing, email into a document."),
    ("expert", "Hardest jobs", "Design, video editing, big spreadsheets, long research."),
    ("explain", "Explanations", "Drawing something step by step and reading it aloud."),
]
CARDS = [
    ("balanced", "Balanced", "Haiku for quick jobs, Sonnet for bigger ones, Opus for the hardest. A good place to start."),
    ("cheapest", "Cheapest", "Haiku does nearly everything, and Sonnet the hardest jobs. More mistakes on long jobs."),
    ("best", "Best quality", "Opus does everything. The most careful, and about 40 times the price of Haiku."),
]
ALSO = {"local_model": ("Sorting requests", "Picks which of the models above gets each request. Without one, simple rules decide."),
        "free_model": ("Background look-ups", "Does simple web look-ups for free. If it gets stuck, the model for quick jobs takes over.")}


def about_cost(m, each=False):
    from pilot.config import CENTS_PER_STEP
    if not m.price_in:
        return "free"
    if each:  # an explanation is one long request, worth about two steps
        cents = m.price_in * CENTS_PER_STEP * 2
        return f"about {cents:.0f}¢ each" if cents >= 1 else "under 1¢ each"
    cents = m.price_in * CENTS_PER_STEP * 10
    return f"about {cents:.0f}¢ for 10 steps" if cents >= 1 else "under 1¢ for 10 steps"


class Listing(QObject):
    """Everything there is to choose from. Fetched in the background, because it asks Ollama and each company the user has a key for."""
    ready = Signal(object, object)  # {model id: facts}, {Ollama model: what it can do}

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        threading.Thread(target=self._get, args=(settings,), daemon=True).start()

    def _get(self, settings):
        from pilot import others
        found, local = {}, others.installed(settings.ollama_url)
        try:
            prices = others.price_list() if any(others.load_key(p) for p in ("openai", "google", "openrouter")) else {}
        except Exception:
            log.warning("model prices couldn't be fetched")
            prices = {}
        for service in others.PROVIDERS:
            try:
                found |= others.available(service, settings, prices)
            except Exception as e:  # one service being down mustn't hide the others
                log.warning("models from %s couldn't be listed: %s", service, type(e).__name__)
        try:
            self.ready.emit(found, local)
        except RuntimeError:
            pass  # the page was closed meanwhile


class Picker(QDialog):
    """A searchable list of models."""

    def __init__(self, parent, title, models, current):
        """models: [(id, name, who runs it, cost)]"""
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setObjectName("frame")
        self.setStyleSheet(stylesheet())
        quiet_title_bar(self)
        self.resize(560, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(10)
        v.addWidget(label(title, "h2"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by name or company")
        self.search.textChanged.connect(self._filter)
        v.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("models")
        for mid, name, who, cost in models:
            it = QListWidgetItem(f"{name}\n{who}, {cost}")
            it.setData(Qt.UserRole, mid)
            self.list.addItem(it)
            if mid == current:
                self.list.setCurrentItem(it)
        self.list.itemActivated.connect(lambda _: self.accept())
        self.list.itemDoubleClicked.connect(lambda _: self.accept())
        v.addWidget(self.list, 1)
        v.addWidget(label("To see more companies' models here, add a key for them on the Models page.", "rowmeta", wrap=True))
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(QPushButton("Cancel", clicked=self.reject))
        self.use = QPushButton("Use this one", objectName="primary", clicked=self.accept)
        self.use.setDefault(True)
        row.addWidget(self.use)
        v.addLayout(row)
        self.search.setFocus()

    def _filter(self, words):
        words = words.lower().split()
        first = None
        for i in range(self.list.count()):
            it = self.list.item(i)
            show = all(w in it.text().lower() for w in words)
            it.setHidden(not show)
            first = first or (it if show else None)
        if first and (self.list.currentItem() is None or self.list.currentItem().isHidden()):
            self.list.setCurrentItem(first)

    def chosen(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it and not it.isHidden() else None


class Models:
    """Builds the page's parts and keeps them in step with the settings."""

    def __init__(self, hub):
        self.hub, self.ctl = hub, hub.ctl
        self.s = hub.ctl.pilot_settings()
        self.found, self.local = {}, None

    # --- the page ---
    def fill(self, lay):
        from .hub import heading
        heading(lay, "Models", "Choose what does each kind of job. Models that run on this PC are free. The others cost money each time, paid to the "
                "company that makes them.")
        self._pilot(lay)
        self._keys(lay)
        self._here(lay)
        self.listing = Listing(self.s, self.keys_card)
        self.listing.ready.connect(self._listed)
        self.show()

    def _section(self, lay, title, about):
        lay.addSpacing(6)
        lay.addWidget(label(title, "h2"))
        lay.addWidget(label(about, "sub", wrap=True))

    def _pilot(self, lay):
        self._section(lay, "PC Pilot", "Start with a ready-made setup, or choose a model for each kind of job. A job moves up to the next "
                      "model if its own gets stuck.")
        row, group = QHBoxLayout(), QButtonGroup(self.hub)
        row.setSpacing(12)
        self.cards = {}
        for key, title, about in CARDS:
            b = QPushButton()
            b.setObjectName("choice")
            b.setCheckable(True)
            b.setMinimumHeight(112)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName(f"{title}. {about}")
            v = QVBoxLayout(b)
            v.setContentsMargins(16, 12, 16, 12)
            v.setSpacing(3)
            for text, name in ((title, "choicetitle"), (about, "choiceex")):
                t = label(text, name, wrap=True)
                t.setAttribute(Qt.WA_TransparentForMouseEvents)
                v.addWidget(t)
            v.addStretch(1)
            b.clicked.connect(lambda _=False, k=key: self.preset(k))
            group.addButton(b)
            row.addWidget(b, 1)
            self.cards[key] = b
        self.group = group
        lay.addLayout(row)
        c = card()
        g = QGridLayout(c)
        g.setContentsMargins(22, 14, 22, 16)
        g.setHorizontalSpacing(20)
        g.setVerticalSpacing(2)
        g.setColumnStretch(0, 1)
        self.buttons = {}
        for i, (role, title, about) in enumerate(JOBS + [("all", "Or one model for everything", "Sets all four at once.")]):
            g.addWidget(label(title), i * 3, 0)
            g.addWidget(label(about, "rowmeta", wrap=True), i * 3 + 1, 0)
            b = QPushButton()
            b.setMinimumWidth(340)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, r=role: self.pick(r))
            g.addWidget(b, i * 3, 1, 2, 1, Qt.AlignVCenter)
            g.setRowMinimumHeight(i * 3 + 2, 9)
            self.buttons[role] = b
        lay.addWidget(c)
        self.note = label("", "rowmeta", wrap=True)
        lay.addWidget(self.note)

    def _keys(self, lay):
        self._section(lay, "Your API keys", "Each one is kept in Windows Credential Manager on this PC, and only sent to that company. Checking a key is free.")
        self.keys_card = card()
        self.keys_box = QVBoxLayout(self.keys_card)
        self.keys_box.setContentsMargins(22, 14, 22, 16)
        self.keys_box.setSpacing(8)
        self.saved = QVBoxLayout()
        self.saved.setSpacing(4)
        self.keys_box.addLayout(self.saved)
        from pilot.others import PROVIDERS
        row = QHBoxLayout()
        self.company = QComboBox()
        self.company.addItem("Claude (Anthropic)", "")
        for p in PROVIDERS.values():
            if p.id != "ollama":
                self.company.addItem(p.name, p.id)
        self.company.wheelEvent = lambda e: e.ignore()
        self.company.setAccessibleName("Company")
        self.company.currentIndexChanged.connect(self._company_changed)
        self.key = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Paste a key")
        self.key.setAccessibleName("API key")
        self.key.returnPressed.connect(self.add_key)
        self.add = QPushButton("Check and save", objectName="primary", clicked=self.add_key)
        row.addWidget(self.company)
        row.addWidget(self.key, 1)
        row.addWidget(self.add)
        self.keys_box.addLayout(row)
        self.url = QLineEdit()
        self.url.setPlaceholderText("Its address, such as http://localhost:1234/v1")
        self.url.setText(self.s.custom_url)
        self.keys_box.addWidget(self.url)
        low = QHBoxLayout()
        self.key_note = label("", "sub", wrap=True)
        self.get = QPushButton("Where do I get one?", objectName="ghost", clicked=self._get_key)
        low.addWidget(self.key_note, 1)
        low.addWidget(self.get)
        self.keys_box.addLayout(low)
        lay.addWidget(self.keys_card)
        self._company_changed()

    def _here(self, lay):
        from .welcome import Getter
        self.memory = getting.nvidia_gb()
        import psutil
        ram = psutil.virtual_memory().total / 2 ** 30
        has = f"This PC has {ram:.0f} GB of memory and " + (f"an NVIDIA graphics card with {self.memory:.0f} GB." if self.memory else "no NVIDIA graphics card that I can see.")
        self._section(lay, "On this PC", f"Free, and nothing leaves your PC. {has} Bigger models are smarter, but slow if they don't fit in the "
                      "graphics card's memory.")
        c = card()
        g = QGridLayout(c)
        g.setContentsMargins(22, 14, 22, 16)
        g.setHorizontalSpacing(20)
        g.setVerticalSpacing(2)
        g.setColumnStretch(0, 1)
        self.combos, self.getters = {}, {}
        rows = [("whisper_model", "Speech", "Turns what you say into text. A new one downloads the first time."),
                ("ollama_model", "Clean-up and assistant", "Tidies dictation and runs the assistant. Needs Ollama.")] + [(k, *v) for k, v in ALSO.items()]
        for i, (key, title, about) in enumerate(rows):
            g.addWidget(label(title), i * 4, 0)
            g.addWidget(label(about, "rowmeta", wrap=True), i * 4 + 1, 0)
            box = QComboBox()
            box.setMinimumWidth(340)
            box.setAccessibleName(title)
            box.wheelEvent = lambda e: e.ignore()
            box.activated.connect(lambda _, k=key: self.pick_local(k))
            g.addWidget(box, i * 4, 1, 2, 1, Qt.AlignVCenter)
            self.combos[key] = box
            if key != "whisper_model":
                get = Getter("Download", lambda p, stop, k=key: getting.pull(self.s.ollama_url, self.value(k), p, stop), "On this PC")
                get.done.connect(self.refresh)
                get.hide()
                g.addWidget(get, i * 4 + 2, 0, 1, 2)
                self.getters[key] = get
            g.setRowMinimumHeight(i * 4 + 3, 9)
        lay.addWidget(c)
        row = QHBoxLayout()
        self.suggest = QPushButton("Choose what suits this PC", clicked=self.suggest_for_pc)
        row.addWidget(self.suggest)
        self.here_note = label("", "rowmeta", wrap=True)
        row.addWidget(self.here_note, 1)
        lay.addLayout(row)

    # --- keeping it all up to date ---
    def value(self, key):
        if key in ALSO:
            return "" if key == "free_model" and not self.s.use_free_model else getattr(self.s, key)
        return self.hub.settings[key]

    def show(self):
        from pilot.config import PRESETS, find_model
        now = self.s.models
        match = next((k for k, v in PRESETS.items() if v == now), None)
        self.group.setExclusive(False)
        for k, b in self.cards.items():
            b.setChecked(k == match)
        self.group.setExclusive(True)
        chosen = {r: find_model(now[r]) for r, *_ in JOBS}
        for r, m in chosen.items():
            self.buttons[r].setText(f"{m.label}  ·  {about_cost(m, r == 'explain')}")
            self.buttons[r].setAccessibleName(f"{r} jobs use {m.label}. Click to change it.")
        same = len(set(now.values())) == 1
        self.buttons["all"].setText(chosen["quick"].label if same else "Choose…")
        notes = ["Costs are rough guides, worked out from real jobs."]
        kept = sorted({m.label for m in chosen.values() if m.keeps})
        if kept:
            notes.append(f"Anthropic keeps what is sent to {' and '.join(kept)} for 30 days.")
        if any(not m.id.startswith("claude-") for m in chosen.values()):
            notes.append("PC Pilot was made and tested mostly with Claude. Other models may make more mistakes, so watch the first few jobs.")
        missing = sorted({self._who(m.id) for m in chosen.values() if not self._usable(m.id)})
        if missing:
            notes.insert(0, f"Add a key for {' and '.join(missing)} below before using this.")
        self.note.setText(" ".join(notes))
        self.note.setObjectName("warnnote" if missing else "rowmeta")
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)
        self._show_keys()
        self._show_local()

    def _who(self, model_id):
        from pilot.others import PROVIDERS, split
        service = split(model_id)[0]
        return PROVIDERS[service].name if service else "Claude"

    def _usable(self, model_id):
        from pilot.others import split
        service = split(model_id)[0]
        return service in ("ollama", "custom") or self.ctl.has_key(service)

    def _listed(self, found, local):
        self.found, self.local = found, local
        self.show()

    def refresh(self):
        self.listing = Listing(self.s, self.keys_card)
        self.listing.ready.connect(self._listed)

    # --- PC Pilot ---
    def preset(self, key):
        from pilot.config import PRESETS
        for role, mid in PRESETS[key].items():
            self.s.choose(role, mid)
        self._save()

    def options(self, each=False):
        from pilot.config import CATALOGUE, Model, find_model
        out = [(m.id, m.label, "Claude", about_cost(m, each)) for m in CATALOGUE.values()]
        dear = find_model("?")
        for mid, f in self.found.items():
            known = "price_in" in f
            m = Model(mid, f["label"], f.get("price_in", dear.price_in), 0, 0)
            out.append((mid, f["label"], self._who(mid), about_cost(m, each) if known else "price not known, so counted as expensive"))
        return out

    def pick(self, role):
        current = self.s.models["quick" if role == "all" else role]
        title = next((t for r, t, _ in JOBS if r == role), "One model for everything")
        d = Picker(self.hub, title, self.options(role == "explain"), current)
        if d.exec() == QDialog.DialogCode.Accepted and d.chosen():
            self.choose(role, d.chosen())

    def choose(self, role, mid):
        for r in [j[0] for j in JOBS] if role == "all" else [role]:
            self.s.choose(r, mid, self.found.get(mid))
        self._save()

    def _save(self):
        self.s.save()
        self.show()

    # --- keys ---
    def _company_changed(self):
        self.url.setVisible(self.company.currentData() == "custom")
        self.get.setVisible(self.company.currentData() != "custom")
        self.key_note.setText("Works with any service that copies OpenAI's API, including LM Studio. It may not need a key."
                              if self.company.currentData() == "custom" else "")

    def _get_key(self):
        from pilot.others import PROVIDERS
        from .welcome import KEYS_PAGE
        service = self.company.currentData()
        QDesktopServices.openUrl(QUrl(PROVIDERS[service].keys_page if service else KEYS_PAGE))

    def add_key(self):
        from pilot import others
        from .welcome import Job
        service, key, url = self.company.currentData(), self.key.text().strip(), self.url.text().strip()
        if not self.add.isEnabled() or not (key or service == "custom") or (service == "custom" and not url):
            return
        self.add.setEnabled(False)
        self.key_note.setText("Checking…")
        job = self.job = Job(lambda *_: others.check_key(service, key, url) if service else getting.check_key(key), self.keys_card)

        def done(error):
            self.add.setEnabled(True)
            if not error:
                if key:
                    self.ctl.save_key(key, service)
                if service == "custom":
                    self.s.custom_url = url
                    self.s.save()
                self.key.clear()
                self.refresh()
            self.show()
            self.key_note.setText(error or "✓ It works, and it's saved.")
        job.done.connect(done)
        job.start()

    def _show_keys(self):
        from pilot.others import PROVIDERS
        while self.saved.count():
            w = self.saved.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        for service, name in [("", "Claude (Anthropic)")] + [(p.id, p.name) for p in PROVIDERS.values() if p.id != "ollama"]:
            if self.ctl.has_key(service) or (service == "custom" and self.s.custom_url):
                w = QWidget()
                row = QHBoxLayout(w)
                row.setContentsMargins(0, 0, 0, 0)
                row.addWidget(label(f"✓ {name}" + (f" at {self.s.custom_url}" if service == "custom" else "")), 1)
                row.addWidget(QPushButton("Remove", objectName="ghost", clicked=lambda _=False, s=service, n=name: self.remove_key(s, n)))
                self.saved.addWidget(w)

    def remove_key(self, service, name):
        if QMessageBox.question(self.hub, "Murmur", f"Remove your key for {name} from this PC? It keeps working anywhere else you use it.",
                                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
            return
        self.ctl.delete_key(service)
        if service == "custom":
            self.s.custom_url = ""
            self.s.save()
        self.refresh()
        self.show()

    # --- on this PC ---
    def _show_local(self):
        local = self.local or {}
        lists = {"whisper_model": [(n, t) for n, t in WHISPER_MODELS]}
        for key, known, needs in (("ollama_model", getting.CLEANUP_MODELS, set()), ("free_model", getting.LOOKUP_MODELS, {"tools"}), ("local_model", [], set())):
            have = [n for n, can in local.items() if needs <= can]
            extra = [(n, f"{n}  ·  {gb:g} GB download") for n, gb, _ in known if n not in local]
            lists[key] = [(n, n) for n in have] + extra
        lists["free_model"].append(("", "Off"))
        lists["local_model"].append(("", "Off, use simple rules"))
        for key, box in self.combos.items():
            now, items = self.value(key), lists[key]
            if now and now not in [n for n, _ in items]:
                items = [(now, now if self.local is None else f"{now}  ·  not on this PC")] + items
            box.blockSignals(True)
            box.clear()
            for n, text in items:
                box.addItem(text, n)
            box.setCurrentIndex(max(0, box.findData(now)))
            box.blockSignals(False)
        for key, get in self.getters.items():
            now = self.value(key)
            missing = self.local is not None and bool(now) and now not in local
            get.setVisible(missing or get.job is not None)
            if missing and get.job is None:
                gb = getting.size_of(now)
                get.text = f"Download {now}" + (f" ({gb:g} GB)" if gb else "")
                get.show_ready(False)
        off = self.local == {} and getting.ollama_exe() is None
        self.here_note.setText("Ollama isn't on this PC, so only speech works here. The guided setup in Settings helps you add it." if off else "")

    def pick_local(self, key):
        value = self.combos[key].currentData()
        if key in ALSO:
            if key == "free_model":
                self.s.use_free_model = bool(value)
            if value or key == "local_model":
                setattr(self.s, key, value)
            self.s.save()
        else:
            self.hub._save(key, value)
        self._show_local()

    def suggest_for_pc(self):
        """Pick what fits this PC. Nothing is downloaded until the user presses Download."""
        speech = getting.suggested_speech()
        clean, look = getting.suggested(getting.CLEANUP_MODELS, self.memory), getting.suggested(getting.LOOKUP_MODELS, self.memory)
        if self.hub.settings["whisper_model"] != speech:
            self.hub._save("whisper_model", speech)
        if self.hub.settings["ollama_model"] != clean:
            self.hub._save("ollama_model", clean)
        self.s.use_free_model = bool(look)
        self.s.free_model = look or self.s.free_model
        if self.s.local_model and self.s.local_model not in (self.local or {}):
            self.s.local_model = (look if look in (self.local or {}) else "")
        self.s.save()
        self._show_local()
        self.here_note.setText("Done. Anything that isn't on this PC yet has a Download button." if look else
                               "Done. This PC is a bit small for free look-ups, so your model for quick jobs does those.")


def build(hub):
    from .hub import scroll_page
    page = Models(hub)
    w = scroll_page(page.fill, 860)
    w.models = page
    return w
