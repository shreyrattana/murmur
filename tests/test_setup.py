"""The guided setup, without a microphone, network, Ollama or API key."""
import json
import time
import types

import pytest
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QLabel

from app import config, getting, welcome
from app.config import DEFAULTS
from app.hotkeys import HotkeyEngine

qt = QApplication.instance() or QApplication([])


class Ctl(QObject):
    status = Signal(str)

    def __init__(self, settings):
        super().__init__()
        self.hotkeys, self.polisher = HotkeyEngine(settings), types.SimpleNamespace(available=False)
        self.key, self.cap = None, 10.0
        self.has_key = lambda: bool(self.key)
        self.can_pilot = self.has_key
        self.save_key = lambda k: setattr(self, "key", k)
        self.month_cap = lambda: self.cap
        self.set_month_cap = lambda c: setattr(self, "cap", c)


class Mic:
    def __init__(self):
        self.levels, self.on = [0.1] * 5, False

    def start(self, device=None):
        self.on = True

    def stop(self):
        self.on = False

    def forget(self):
        pass


def wait(until, seconds=3):
    end = time.time() + seconds
    while time.time() < end and not until():
        qt.processEvents()
        time.sleep(0.005)
    return until()


@pytest.fixture
def make(monkeypatch):
    world = types.SimpleNamespace(models=None)
    monkeypatch.setattr(welcome, "Recorder", Mic)
    monkeypatch.setattr(welcome, "input_devices", lambda: [(3, "Desk mic")])
    monkeypatch.setattr(getting, "nvidia_gb", lambda: 0)
    monkeypatch.setattr(getting, "has_voice", lambda: False)
    monkeypatch.setattr(getting, "start_ollama", lambda url: world.models)
    made = []

    def build(**changes):
        s = {**DEFAULTS, **changes}
        w = welcome.Setup(s, Ctl(s))
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.saved = []
        w.changed.connect(w.saved.append)
        w.show()
        made.append(w)
        return w, world
    yield build
    for w in made:
        w.hide()


def words(w):
    return " | ".join(x.text() for x in w.findChildren(QLabel) if x.isVisibleTo(w))


def test_without_ollama_or_a_key(make):
    w, _ = make()
    assert "Talk to your PC" in words(w) and not w.back.isVisibleTo(w)
    w.next.click()
    assert w.recorder.on and w.speech == "small.en"  # no NVIDIA card here
    assert wait(lambda: w.level.value() > 50)
    w.next.click()
    assert not w.recorder.on and w.settings["whisper_model"] == "small.en" and w.saved == ["whisper_model"]
    assert wait(lambda: "Open the download page" in words(w)) and not w.next.isEnabled()
    w.skip.click()
    assert w.settings["ai_cleanup"] is False and not w.next.isEnabled()  # now the Claude page
    w.skip.click()
    assert "Your hotkeys" in words(w) and len(w.fields) == 5
    w.next.click()
    w.ctl.status.emit("Downloading the speech model, 40%\nCleanup: AI cleanup is off")
    assert "40%" in w.waiting.text()
    w.ctl.status.emit("small.en ready on CPU\nCleanup: AI cleanup is off")
    assert w.waiting.text() == "" and w.try_state.text() == "Ready when you are."
    w.box.setPlainText("hello")
    assert w.try_state.text().startswith("✓")
    w.next.click()
    assert "Needs Ollama" in words(w) and "Needs an API key" in words(w)
    done = []
    w.finished.connect(lambda: done.append(1))
    w.next.click()
    assert done and w.settings["setup_done"] is True


def test_getting_a_model_through_ollama(make, monkeypatch):
    go = types.SimpleNamespace(on=False)

    def pull(url, model, progress, stopped):
        progress(0.4)
        while not go.on:
            time.sleep(0.005)
        world.models = [model]
    monkeypatch.setattr(getting, "pull", pull)
    w, world = make()
    w.go(2)
    assert wait(lambda: "Open the download page" in words(w))
    world.models = []  # the user installed Ollama
    w._look_for_ollama()
    assert wait(lambda: "Now pick its model" in words(w)) and w.ai == "qwen2.5:3b-instruct" and not w.next.isEnabled()
    w.ai_get.button.click()
    assert wait(lambda: w.ai_get.state.text() == "40%") and w.next.isEnabled()  # no need to sit and wait
    assert not w.skip.isVisibleTo(w)
    w.next.click()
    assert "Downloading the AI model, 40%" in w.waiting.text()
    w.saved.clear()
    go.on = True
    assert wait(lambda: "ollama_model" in w.saved) and w.settings["ollama_model"] == "qwen2.5:3b-instruct" and w.settings["ai_cleanup"]
    assert wait(lambda: w.waiting.text() == "")


def test_a_failed_download_says_so(make, monkeypatch):
    def pull(*a):
        raise RuntimeError("no space left")
    monkeypatch.setattr(getting, "pull", pull)
    w, world = make()
    world.models = []
    w.go(2)
    assert wait(lambda: "Now pick its model" in words(w))
    w.ai_get.button.click()
    assert wait(lambda: "no space left" in w.ai_get.state.text()) and w.ai_get.button.text() == "Download it"
    w._look_for_ollama()
    wait(lambda: not w._looking)
    assert "no space left" in w.ai_get.state.text()  # it stays readable while the page keeps checking


def test_the_key_is_checked_before_it_is_saved(make, monkeypatch):
    monkeypatch.setattr(getting, "check_key", lambda k: None if k == "sk-ant-good" else "Claude didn't accept that key.")
    w, _ = make()
    w.go(3)
    w.key.setText("sk-ant-bad")
    w.check.click()
    assert wait(lambda: "didn't accept" in w.key_state.text()) and w.ctl.key is None and not w.next.isEnabled()
    w.key.setText("  sk-ant-good ")
    w.check.click()
    assert wait(lambda: w.ctl.key == "sk-ant-good") and w.key.text() == "" and w.next.isEnabled()
    w.cap.setValue(5)
    w.next.click()
    assert w.ctl.cap == 5


def test_running_it_again_keeps_choices(make):
    w, world = make(setup_done=True, whisper_model="distil-large-v3", ollama_model="llama3.1:8b")
    world.models = ["llama3.1:8b"]
    assert w.speech == "distil-large-v3" and "distil-large-v3" in w.speech_cards.buttons
    w.go(2)
    assert wait(lambda: w.ai_ready) and w.next.isEnabled()
    w.close()
    assert w.settings["whisper_model"] == "distil-large-v3" and w.settings["ai_cleanup"] and w.saved == []


def test_closing_early_still_picks_a_speech_model(make):
    w, _ = make()
    w.close()
    assert w.saved == ["whisper_model"] and w.settings["whisper_model"] == "small.en" and w.settings["setup_done"]


def test_light_model_warns_about_other_languages(make):
    w, _ = make()
    w.go(1)
    assert w.language_note.text() == ""
    w.language.setCurrentIndex(w.language.findData("es"))
    assert "only understands English" in w.language_note.text() and w.settings["language"] == "es"
    w.speech_cards.buttons["large-v3-turbo"].click()
    assert w.language_note.text() == ""


def test_old_settings_skip_the_setup(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(config, "SETTINGS_PATH", str(path))
    assert config.Settings()["setup_done"] is False  # a new user
    assert config.Settings()["setup_done"] is False  # who quit halfway
    path.write_text(json.dumps({"hotkey": "alt+c"}))
    assert config.Settings()["setup_done"] is True  # someone who already had Murmur


class Reply:
    def __init__(self, lines=(), chunks=()):
        self.lines, self.chunks = lines, chunks

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        pass

    def iter_lines(self):
        return [json.dumps(x).encode() for x in self.lines]

    def iter_content(self, _):
        return self.chunks


def test_pull_adds_up_the_parts(monkeypatch):
    lines = [{"status": "pulling manifest"}, {"digest": "a", "total": 100, "completed": 50}, {"digest": "b", "total": 100},
             {"digest": "a", "total": 100, "completed": 100}, {"status": "success"}]
    monkeypatch.setattr(getting.requests, "post", lambda *a, **k: Reply(lines))
    seen = []
    getting.pull("http://x", "m", seen.append)
    assert seen == [0.5, 0.25, 0.5]
    monkeypatch.setattr(getting.requests, "post", lambda *a, **k: Reply([{"error": "no such model"}]))
    with pytest.raises(RuntimeError, match="no such model"):
        getting.pull("http://x", "m", seen.append)
    monkeypatch.setattr(getting.requests, "post", lambda *a, **k: Reply(lines[:2]))
    with pytest.raises(RuntimeError, match="stopped early"):
        getting.pull("http://x", "m", seen.append)


def test_voice_files_are_checked(monkeypatch, tmp_path):
    import hashlib
    monkeypatch.setattr(getting, "voice_folder", lambda: str(tmp_path))
    good = b"voice" * 10
    monkeypatch.setattr(getting, "VOICE_FILES", {"v.bin": (50, hashlib.sha256(good).hexdigest())})
    monkeypatch.setattr(getting.requests, "get", lambda *a, **k: Reply(chunks=[b"something else"]))
    with pytest.raises(RuntimeError, match="intact"):
        getting.get_voice(lambda f: None)
    assert list(tmp_path.iterdir()) == [] and not getting.has_voice()
    monkeypatch.setattr(getting.requests, "get", lambda *a, **k: Reply(chunks=[good]))
    seen = []
    getting.get_voice(seen.append)
    assert getting.has_voice() and seen[-1] == 1.0
    with pytest.raises(getting.Cancelled):
        (tmp_path / "v.bin").unlink()
        getting.get_voice(seen.append, lambda: True)
    assert list(tmp_path.iterdir()) == []


def test_keys_that_are_obviously_wrong_never_leave_the_pc():
    assert "sk-ant-" in getting.check_key("hello")
