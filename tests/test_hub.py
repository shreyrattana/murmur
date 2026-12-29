"""Murmur's main window, without showing it on screen."""
import datetime
import time
import types

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLabel, QMessageBox, QToolButton

from app import hub as H
from app.config import DEFAULTS
from app.hotkeys import HotkeyEngine
from app.keyfield import KeyField
from app import modelpage as M
from pilot.config import Settings as PilotSettings

qt = QApplication.instance() or QApplication([])


class Store:
    def __init__(self, rows):
        self.rows = rows

    def stats(self):
        return {"words": 1695, "wpm": 100, "saved_min": 90, "count": len(self.rows)}

    def recent(self, limit, query=""):
        return [r for r in self.rows if query.lower() in r[3].lower()][:limit]

    def delete(self, rid):
        self.rows = [r for r in self.rows if r[0] != rid]

    def clear(self):
        self.rows = []


@pytest.fixture
def hub(monkeypatch):
    monkeypatch.setattr(H, "input_devices", lambda: [(3, "Desk mic")])
    did, keys, pilot = [], set(), PilotSettings()
    monkeypatch.setattr(PilotSettings, "save", lambda self, *a: did.append("saved models"))
    monkeypatch.setattr(M.Listing, "_get", lambda self, settings: None)
    settings = dict(DEFAULTS, styles=dict(DEFAULTS["styles"]), dictionary=[], replacements=[], snippets=[])
    ctl = types.SimpleNamespace(did=did, polisher=types.SimpleNamespace(models=lambda: ["qwen2.5:7b-instruct", "qwen3:8b"], available=True),
                                hotkeys=HotkeyEngine(settings), has_key=lambda service="": service in keys, can_pilot=lambda: "" in keys, keys=keys, pilot=pilot,
                                pilot_settings=lambda: pilot, save_key=lambda k, s="": keys.add(s), delete_key=lambda s="": keys.discard(s), spending=lambda: None, jobs=lambda: [],
                                **{n: (lambda n=n: did.append(n)) for n in ("ask_pilot", "show_pilot_panel", "try_voice",
                                                                            "dictate_hands_free", "run_setup", "forget_jobs", "limits_changed")})
    rows = [(i, 1.79e9 - i * 5000, a, t, "um " + t, "dictation") for i, (a, t) in
            enumerate([("Claude", "first <b>thing</b>"), ("Spotify", "second"), ("Some Page - Google", "third")])]
    h = H.Hub(settings, Store(rows), ctl)
    h.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    h.show()
    yield h
    h.hide()


def spin(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        qt.processEvents()
        time.sleep(0.005)
    return until()


def texts(w):
    qt.processEvents()
    qt.processEvents()
    return [x.text() for x in w.findChildren(QLabel) if x.isVisibleTo(w)]


def test_home_shows_stats_history_and_keys(hub):
    page = hub.stack.widget(0)
    t = texts(page)
    assert "1,695" in t and "1.5" in t and "hours saved" in t and any(x.startswith("Welcome back, ") for x in t)
    assert "first <b>thing</b>" in t and "Claude" in t and "PC Pilot" in t  # what was said is never treated as formatting
    hub.search.setText("second")
    t = texts(page)
    assert "second" in t and "third" not in t
    hub.search.setText("zzz")
    assert any("Nothing in your history matches" in x for x in texts(page))


def test_copy_delete_and_clear(hub, monkeypatch):
    entry = hub._entry(*hub.store.rows[0])
    copy, more = entry.findChildren(QToolButton)
    copy.click()
    assert QApplication.clipboard().text() == "first <b>thing</b>"
    more.menu().actions()[0].trigger()
    assert QApplication.clipboard().text() == "um first <b>thing</b>"
    more.menu().actions()[1].trigger()
    assert [r[0] for r in hub.store.rows] == [1, 2]
    answers = [QMessageBox.Cancel, QMessageBox.Yes]
    monkeypatch.setattr(H.QMessageBox, "question", lambda *a: answers.pop(0))
    hub._clear_history()
    assert len(hub.store.rows) == 2  # asking first, and Cancel means cancel
    hub._clear_history()
    assert hub.store.rows == [] and hub.ctl.did == ["forget_jobs"]


def test_shortcut_list():
    s = dict(DEFAULTS)
    assert [(n, k) for n, k, _ in H.shortcuts(s)][:5] == [
        ("Dictate", ["Alt", "C"]), ("Hands-free", ["Alt", "C", "C"]), ("Command mode", ["Ctrl", "Alt", "C"]),
        ("Assistant", ["Alt", "V"]), ("PC Pilot", ["Alt", "X"])]
    s.update(hotkey="ctrl+windows", pilot_hotkey="")
    rows = {n: k for n, k, _ in H.shortcuts(s)}
    assert rows["Hands-free"] == ["Ctrl", "Win", "twice"] and rows["Command mode"] == ["Ctrl", "Win", "Alt"] and "PC Pilot" not in rows


def test_settings_save_and_update_the_home_page(hub):
    saved = []
    hub.settings_changed.connect(saved.append)
    page = hub.stack.widget(5)
    box = {c.itemData(0) if c.itemData(0) is not None else "mic": c for c in page.findChildren(QComboBox)}
    field = next(f for f in page.findChildren(KeyField) if f.which == "hotkey")
    field.use("right ctrl")
    assert hub.settings["hotkey"] == "right ctrl" and "Right Ctrl" in texts(hub.stack.widget(0))
    box["af_heart"].setCurrentIndex(2)
    box["mic"].setCurrentIndex(1)
    assert hub.settings["voice"] == "am_michael" and hub.ctl.did == ["try_voice"] and hub.settings["mic_device"] == 3
    switch = next(c for c in page.findChildren(QCheckBox) if "Windows starts" in c.text())
    switch.click()
    assert hub.settings["launch_at_startup"] is True and saved == ["hotkey", "voice", "mic_device", "launch_at_startup"]
    every = {"mic_device", "language",
             "ollama_keep_alive", "voice", "email_app"}
    assert len(page.findChildren(QComboBox)) == len(every) and len(page.findChildren(QCheckBox)) == 6


def test_status(hub):
    for text, want, warned in (("Loading large-v3-turbo…\nChecking Ollama…", "Getting ready", False),
                               ("large-v3-turbo ready on GPU\nCleanup: qwen2.5:7b-instruct ready", "Ready", False),
                               ("large-v3-turbo ready on GPU\nCleanup: Ollama is not running", "Needs attention", True),
                               ("Downloading the speech model, 40%\nCleanup: AI cleanup is off", "Getting ready", False),
                               ("large-v3-turbo ready on GPU\nCleanup: qwen2.5:7b-instruct ready", "Ready", False)):
        hub.set_status(text)
        assert hub.status.accessibleName() == want and hub.notice.isVisibleTo(hub) == warned
        assert text in hub.status.toolTip()
        if warned:
            assert "Ollama is not running" in hub.notice_text.text()


def test_sidebar_opens_and_remembers(hub):
    home = hub.nav.button(0)
    assert home.text() == "" and home.toolTip() == "Home" and hub.side.width() == 62
    hub.rail[0][0].click()
    assert home.text().strip() == "Home" and hub.side.width() == 196 and hub.settings["sidebar_open"] is True
    hub.rail[0][0].click()
    assert home.text() == "" and hub.settings["sidebar_open"] is False


def test_days_and_search(hub):
    now = time.time()
    hub.store.rows = [(1, now, "Claude", "one", "", "dictation"), (2, now - 86400, "Claude", "two", "", "agent"),
                      (3, 1.6e9, "Pythonw", "three", "", "command")]
    hub.refresh()
    t = texts(hub.stack.widget(0))
    assert hub.first_day.text() == "TODAY" and "YESTERDAY" in t and "SEPTEMBER 13, 2020" in t
    assert "Assistant" in t and "Command" in t
    hub.find.click()
    assert hub.search.isVisibleTo(hub)
    hub.search.setText("two")
    assert hub.first_day.text() == "YESTERDAY" and "one" not in texts(hub.stack.widget(0))
    hub.find.click()
    assert not hub.search.isVisibleTo(hub) and hub.first_day.text() == "TODAY"  # closing it shows everything again


def test_navigation_and_start(hub):
    for i in range(7):
        hub.nav.button(i).click()
        assert hub.stack.currentIndex() == i and hub.nav.checkedId() == i
    hub.start.click()
    assert spin(2, lambda: hub.ctl.did == ["dictate_hands_free"]) and hub.isMinimized()


def test_start_button_is_the_same_as_double_tapping():
    e = HotkeyEngine(dict(DEFAULTS))
    got = []
    e.started.connect(lambda m: got.append(m))
    e.locked.connect(lambda: got.append("locked"))
    e.finished.connect(lambda m: got.append("done " + m))
    e.start_hands_free()
    e.start_hands_free()  # a second click does nothing
    e._really_down = lambda t: True
    ev = lambda n, d: e._on_event(types.SimpleNamespace(name=n, event_type=d, scan_code=1))
    ev("alt", "down"), ev("c", "down")
    assert got == ["dictate", "locked", "done dictate"]


def test_long_history_opens_quickly(hub):
    hub.store.rows = [(i, 1.79e9 - i, "Claude", f"line {i} " * 12, "x", "dictation") for i in range(150)]
    t = time.time()
    hub.refresh()
    assert time.time() - t < 1.0


def test_recording_a_hotkey_in_settings(hub):
    hub.open_page(5)
    fields = {f.which: f for f in hub.stack.widget(5).findChildren(KeyField)}
    f, e = fields["pilot_hotkey"], hub.ctl.hotkeys
    press = lambda *moves: [e._on_event(types.SimpleNamespace(name=m[1:], event_type="down" if m[0] == "+" else "up", scan_code=0)) for m in moves]
    f.button.click()
    assert f.listening and "Press the keys you want" in texts(f)
    press("+ctrl", "+shift")
    assert "Shift" in texts(f)
    press("+j", "-j", "-shift", "-ctrl")
    assert hub.settings["pilot_hotkey"] == "ctrl+shift+j" and not f.listening and "J" in texts(f)
    assert {"Ctrl", "Shift", "J"} <= set(texts(hub.stack.widget(0)))  # the list of shortcuts on the home page follows
    f.button.click()
    press("+alt", "+c", "-c", "-alt")
    assert hub.settings["pilot_hotkey"] == "ctrl+shift+j" and "clashes with Dictation" in f.note.text()
    f.button.click()
    press("+esc", "-esc")
    assert hub.settings["pilot_hotkey"] == "ctrl+shift+j" and not f.listening
    f.button.click()
    hub.open_page(0)  # leaving the page stops listening, so the keyboard isn't left blocked
    assert not f.listening and e._rec is None
    f.off.click()
    assert hub.settings["pilot_hotkey"] == "" and "PC Pilot" not in [n for n, *_ in H.shortcuts(hub.settings)]
    f.reset.click()
    assert hub.settings["pilot_hotkey"] == "alt+x"


def test_how_to_use_shows_what_is_missing(hub):
    hub.open_page(6)
    t = texts(hub.stack.widget(6))
    assert "Needs an API key" in t and "Needs Ollama" not in t and "Dictate" in t
    hub.ctl.can_pilot = lambda: True
    hub.open_page(0), hub.open_page(6)
    assert "Needs an API key" not in texts(hub.stack.widget(6))


def test_spending_tracker(hub):
    page = hub.stack.widget(0)
    assert "PC Pilot spending" not in texts(page)  # nobody without a key needs to see it
    s = {"total": 12.3456, "month": 2.5, "today": 0.0012, "models": {"claude-haiku-5-5": 0.3456, "claude-sonnet-5-6": 12.0},
         "first": "2026-12-27", "cap": 100.0}
    hub.ctl.spending = lambda: s
    hub.show_spending()
    t = texts(page)
    assert {"PC Pilot spending", "$12.35", "under $0.01", "$2.50 of $100", "Counted by PC Pilot since December 27."} <= set(t)
    assert hub.money.toolTip() == "Sonnet: $12.00\nHaiku: $0.35"
    s.update(total=0.0, month=0.0, today=0.0, models={}, first="")
    hub.refresh()
    assert "$0.00 of $100" in texts(page) and "Counted by PC Pilot." in texts(page)


def test_each_job_and_what_it_cost(hub):
    now = datetime.datetime.now()
    job = lambda **k: {"at": now, "task": "", "usd": 0.0261, "requests": 28, "models": ["claude-haiku-5-5"], **k}
    jobs = [job(task="play a <b>chess</b> game"), job(at=now - datetime.timedelta(days=1), usd=1.5, requests=1,
                                                      models=["claude-haiku-5-5", "claude-sonnet-5-6"])]
    hub.ctl.jobs = lambda: jobs
    hub.ctl.spending = lambda: {"total": 1.53, "month": 1.53, "today": 0.03, "models": {}, "first": "2026-12-27", "cap": 100.0}
    hub.refresh()
    assert "2.6¢" in texts(hub.stack.widget(0))  # the last job, on the home page
    next(b for b in hub.stack.widget(0).findChildren(H.QPushButton) if b.text() == "Jobs and limits").click()
    t = texts(hub.stack.currentWidget())
    assert {"TODAY", "YESTERDAY", "play a <b>chess</b> game", "Haiku, 28 steps", "Job with no name saved", "Haiku + Sonnet, 1 step",
            "$1.50"} <= set(t)
    jobs.insert(0, job(task="next one", usd=0.0002))
    hub.show_spending()  # it keeps up while PC Pilot works
    assert {"next one", "under 0.1¢"} <= set(texts(hub.stack.currentWidget()))
    hub.nav.button(0).click()
    assert hub.stack.currentIndex() == 0


def test_many_jobs_open_quickly(hub):
    at = datetime.datetime(2026, 12, 1)
    hub.ctl.jobs = lambda: [{"at": at, "task": f"job {i}", "usd": 0.01, "requests": 1, "models": ["claude-haiku-5-5"]} for i in range(900)]
    t = time.time()
    hub.open_page(H.SPENDING)
    assert time.time() - t < 1.0


def test_free_jobs_are_listed_as_free(hub):
    now = datetime.datetime.now()
    hub.ctl.jobs = lambda: [{"at": now, "task": "weather", "usd": 0.0, "requests": 3, "models": ["qwen3.5:9b"]},
                            {"at": now, "task": "museum", "usd": 0.004, "requests": 9, "models": ["qwen3.5:9b", "claude-haiku-5-5"]}]
    hub.ctl.spending = lambda: {"total": 0.004, "month": 0.004, "today": 0.004, "models": {"claude-haiku-5-5": 0.004, "qwen3.5:9b": 0.0}, "first": "2026-12-27", "cap": 100.0}
    hub.refresh()
    assert "Free" in texts(hub.stack.widget(0)) and hub.money.toolTip() == "Haiku: under $0.01\nFree model: Free"
    hub.open_page(H.SPENDING)
    assert {"Free", "Free model, 3 steps", "Free model + Haiku, 9 steps", "0.4¢"} <= set(texts(hub.stack.currentWidget()))


def test_command_mode_has_its_own_row(hub):
    hub.open_page(5)
    f = {x.which: x for x in hub.key_fields}
    c = f["command_hotkey"]
    assert {"Ctrl", "Alt", "C"} <= set(texts(c)) and not c.reset.isVisibleTo(c)
    f["hotkey"].use("alt+d")
    assert "D" in texts(c) and hub.settings["command_hotkey"] == "auto"  # it follows the dictation keys
    c.use("f9")
    assert hub.settings["command_hotkey"] == "f9" and "F9" in texts(hub.stack.widget(0)) and c.reset.isVisibleTo(c)
    c.use("ctrl+alt+d")
    assert hub.settings["command_hotkey"] == "auto"  # the same as following them
    c.off.click()
    assert hub.settings["command_hotkey"] == "" and "Command mode" not in [n for n, *_ in H.shortcuts(hub.settings)]
    c.reset.click()
    assert hub.settings["command_hotkey"] == "auto" and "D" in texts(c)


def test_limits_can_be_changed_and_show_at_once(hub):
    pilot = hub.ctl.pilot_settings()
    hub.ctl.spending = lambda: {"total": 0.52, "month": 0.52, "today": 0.03, "models": {}, "first": "2026-12-27", "cap": pilot.month_cap}
    hub.refresh()
    assert "$0.52 of $10" in texts(hub.stack.widget(0))  # what someone new starts with
    hub.open_page(H.SPENDING)
    month, job = hub.limits
    assert (month.value(), job.value()) == (10, 1)
    month.setValue(25)
    assert pilot.month_cap == 25 and "$0.52 of $25" in texts(hub.stack.widget(0)) and {"saved models", "limits_changed"} <= set(hub.ctl.did)
    hub.limits[1].setValue(0.5)
    assert pilot.task_cap == 0.5
    pilot.month_cap = 40  # changed in PC Pilot's own window
    hub.show_spending()
    assert hub.limits[0].value() == 40 and "$0.52 of $40" in texts(hub.stack.widget(0))
