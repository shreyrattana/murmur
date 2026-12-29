"""The orb, the panel and what happens between them, without showing anything on screen."""
import threading
import time

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from pilot import app as ui
from pilot.agent import Result
from pilot.config import Settings
from pilot.ledger import Ledger

qt = QApplication.instance() or QApplication([])


def spin(until, seconds=3):
    end = time.time() + seconds
    while time.time() < end and not until():
        qt.processEvents()
        time.sleep(0.005)
    assert until()


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(Settings, "save", lambda self, *a: None)
    monkeypatch.setattr("pilot.orb.Orb._focus", lambda self: None)
    made = []

    def build(run):
        class R:
            def __init__(self):
                self.added = []
                self.add = self.added.append

            def run(self, task, choice, lesson=None):
                return run(task, choice, lesson) if lesson else run(task, choice)
        p = ui.Pilot(Settings(), Ledger(tmp_path / "s.jsonl"), R)
        for w in (p.orb, p.pointer, p.panel):
            w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        made.append(p)
        return p
    yield build
    for p in made:
        p.shutdown()
        p.orb.hide()


def test_a_spoken_job_never_opens_the_panel(make):
    p = make(lambda t, c: Result("done", f"did {t} with {c}"))
    p.listening(lambda: [0.1] * 9)
    assert p.orb.isVisible() and p.orb.state.text() == "Listening" and not p.orb.stop.isVisible()
    p.hearing()
    assert p.heard("Open Spotify.") == "started" and p.orb.text.text() == "Open Spotify."
    spin(lambda: p.worker is None)
    assert p.orb.mode == "done" and p.orb.text.text() == "did Open Spotify. with auto"
    assert not p.panel.isVisible() and "Open Spotify." in p.panel.view.toPlainText()
    p.orb.sleep_at = 0.001
    spin(lambda: not p.orb.isVisible())


def test_questions_approvals_and_voice(make):
    got = []
    p = make(lambda t, c: (got.append(p.bridge.ask("Which one?")), got.append(p.bridge.approve("Send it?", True, (900, 700))),
                           p.stop.wait(3), Result("stopped", "Stopped."))[-1])
    p.heard("send the thing")
    spin(lambda: p.orb.mode == "asking")
    assert p.orb.field.isVisibleTo(p.orb) and p.heard("the blue one") == "answered"
    spin(lambda: p.orb.mode == "approving")
    assert p.orb.yes.text() == "Allow" and p.pointer.waiting
    assert p.heard("yes") == "waiting" and p.orb.mode == "approving"  # a spoken yes never approves
    p.listening(lambda: [])
    p.quiet()
    assert p.orb.mode == "approving" and p.orb.text.text() == "Send it?"  # the question survives a stray Alt+X
    p.orb.yes.click()
    spin(lambda: len(got) == 2)
    assert got == ["the blue one", "yes"] and p.orb.mode == "working" and not p.pointer.waiting
    assert p.heard("Please stop it!") == "stopped"
    spin(lambda: p.worker is None)


def test_adding_to_a_running_job(make):
    p = make(lambda *a: (p.stop.wait(3), Result("stopped", "x"))[-1])
    p.heard("play music")
    p._log("do", "Clicking Play")
    assert p.orb.state.text() == "Clicking Play"
    assert p.heard("make it louder") == "added" and p.runner.added == ["make it louder"]
    p.request_stop()
    spin(lambda: p.worker is None)


def test_stop_releases_a_waiting_question(make):
    got = []
    p = make(lambda t, c: (got.append(p.bridge.approve("Send?", False)), Result("stopped", "Stopped."))[-1])
    p.submit("x")
    spin(lambda: p.orb.mode == "approving")
    p.orb.stop.click()
    spin(lambda: p.worker is None)
    assert got == ["no"] and p.stop.is_set()


def test_esc_twice(make):
    p = make(lambda *a: (p.stop.wait(3), Result("stopped", "x"))[-1])
    p.esc(), p.esc()
    assert not p.stop.is_set()
    p.submit("x")
    p.runner.desktop = type("D", (), {"esc_at": time.monotonic()})()
    p.esc(), p.esc()
    assert not p.stop.is_set()  # those were PC Pilot's own key presses
    p.runner.desktop.esc_at = 0.0
    p.esc()
    assert not p.stop.is_set()
    p.esc()
    assert p.stop.is_set()
    spin(lambda: p.worker is None)


def test_typing_a_request(make):
    seen = []
    p = make(lambda t, c: (seen.append(t), Result("done", "ok"))[-1])
    p.ask_by_typing()
    assert p.orb.mode == "typing" and p.orb.more.isVisibleTo(p.orb)
    p.orb.yes.click()
    assert p.worker is None  # nothing typed yet
    p.orb.field.setText("open maps")
    p.orb.yes.click()
    spin(lambda: p.worker is None and seen == ["open maps"])


def test_the_orb_gets_out_of_the_way(make):
    p = make(lambda *a: Result("done", "ok"))
    p.orb.working("Working")
    b = p.orb.box()
    mid = (b.center().x(), b.center().y())
    p.orb.dodge([mid])
    assert not p.orb.box().contains(QPoint(*mid)) and p.orb.box().top() >= 0


def test_crash_and_missing_key(make, monkeypatch):
    def boom(t, c):
        raise RuntimeError("bad day")
    p = make(boom)
    p.submit("x")
    spin(lambda: p.worker is None)
    assert p.orb.mode == "failed" and "bad day" in p.orb.text.text()

    def no_key(t, c):
        raise ui._NoKey
    p = make(no_key)
    opened = []
    p.panel.open = lambda settings=False: opened.append(settings)
    p.submit("x")
    spin(lambda: p.worker is None)
    assert opened == [True] and "API key" in p.orb.text.text()


def test_stop_words(make):
    for t in ("stop the music", "cancel my 3pm meeting", "nevermind", "Stop.", "Stopped.", ""):
        p = make(lambda *a: Result("done", "ok"))
        assert p.heard(t) == {"nevermind": "idle", "Stop.": "idle", "Stopped.": "idle", "": "unsure"}.get(t, "started")
        spin(lambda: p.worker is None)


def test_key_store_round_trip(monkeypatch):
    monkeypatch.setattr(ui.keystore, "_target", lambda service: "PC Pilot - test entry" + service)
    ui.keystore.save_key("  sk-ant-test-123 ")
    assert ui.keystore.load_key() == "sk-ant-test-123"
    ui.keystore.delete_key()
    assert ui.keystore.load_key() is None


class FakeBoard(ui.QObject):
    closed = ui.Signal()

    def __init__(self):
        super().__init__()
        self.did, self.open, self.passing = [], False, False

    def isVisible(self):
        return self.open

    def lesson_step(self, step, first):
        self.open = True
        self.did.append((step["say"], first))

    def close_board(self):
        self.open = False
        self.did.append("close")
        self.closed.emit()

    def __getattr__(self, name):
        if name == "warm_up":
            return lambda: None
        if name not in ("lesson_done", "follow_up", "hold"):
            raise AttributeError(name)
        return lambda *a: self.did.append((name, *a) if a else name)


def test_a_lesson_and_asking_about_it(make):
    asked = []

    def run(task, choice, lesson=None):
        asked.append((task, lesson))
        p.bridge.lesson({"say": f"about {task}"})
        p.bridge.lesson({"say": "more"})
        return Result("done", "Explained it on screen.", lesson=f"lesson {len(asked)}")
    p = make(run)
    board = FakeBoard()
    p.get_board = lambda: board
    p.heard("explain molarity")
    spin(lambda: p.worker is None)
    assert board.did == [("about explain molarity", True), ("more", False), "lesson_done"] and p.lesson == "lesson 1"
    assert p.orb.mode == "hidden"  # the board does the talking
    board.did.clear()
    p.listening(lambda: [])
    p.quiet()
    assert board.did == [("hold", True), ("hold", False)]
    board.did.clear()
    assert p.heard("why is that") == "started"
    spin(lambda: p.worker is None)
    assert asked[1] == ("why is that", "lesson 1") and board.did == ["follow_up", ("about why is that", False), ("more", False), "lesson_done"]
    board.did.clear()
    assert p.heard("stop") == "stopped" and board.did == ["close"] and p.lesson is None


def test_a_new_command_closes_the_lesson(make):
    seen = []
    p = make(lambda t, c, lesson=None: (seen.append((t, lesson)), Result("done", "ok"))[-1])
    p.board = FakeBoard()
    p.board.closed.connect(p._board_closed)
    p.board.open, p.lesson = True, "old"
    p.heard("open Spotify")
    spin(lambda: p.worker is None)
    assert seen == [("open Spotify", None)] and p.board.did == ["close"] and p.orb.mode == "done"


def test_closing_the_board_stops_the_lesson(make):
    def run(task, choice):
        p.bridge.lesson({"say": "one"})
        p.stop.wait(3)
        return Result("stopped", "Stopped.")
    p = make(run)
    board = FakeBoard()
    p.get_board = lambda: board
    p.heard("explain it")
    spin(lambda: board.open)
    board.close_board()
    assert p.stop.is_set()
    spin(lambda: p.worker is None)


def test_a_background_job_leaves_the_user_alone(make):
    import base64
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (1280, 720), "red").save(buf, "PNG")

    def job(task, choice):
        if "background" in task:
            p.bridge.peek(base64.b64encode(buf.getvalue()).decode())
        got.append(p.bridge.ask("Which one?", quiet=True))
        return Result("done", "Found it.")
    got, focused, moved = [], [], []
    p = make(job)
    p.orb._focus = lambda: focused.append(1)
    p.task_started.connect(lambda: moved.append(1))
    p.heard("find laptops in the background")
    assert p.background and p.orb.state.text() == "Working in the background"
    spin(lambda: p.orb.mode == "asking")
    assert not focused and not moved  # it doesn't take the keyboard to ask, and Murmur's window stays where it is
    p.runner.background = True
    p.esc(), p.esc()
    assert not p.stop.is_set()  # Esc belongs to whatever the user is doing
    assert p.panel.glimpse.isVisibleTo(p.panel) and p.panel.glimpse.pixmap().width() > 300
    p.heard("the blue one")
    spin(lambda: p.worker is None)
    assert got == ["the blue one"] and p.orb.text.text() == "Found it."
    p.heard("open spotify")
    spin(lambda: p.orb.mode == "asking")
    assert moved == [1] and not p.background and not p.panel.glimpse.isVisibleTo(p.panel)
    p.request_stop()
    spin(lambda: p.worker is None)


def test_going_on_with_the_real_screen(make):
    moved = []
    p = make(lambda t, c: (p.bridge.take_over(), Result("done", "ok"))[1])
    p.task_started.connect(lambda: moved.append(1))
    p.heard("edit my photo in the background")
    assert not moved
    spin(lambda: p.worker is None)
    assert moved == [1] and not p.background


def test_saving_settings_tells_the_home_page(make):
    told = []
    p = make(lambda t, c: Result("done", "ok"))
    p.settings_saved.connect(lambda: told.append(p.settings.month_cap))
    p.panel.open(settings=True)
    p.panel.month.setValue(30)
    p.panel._save_settings()
    assert told == [30] and "of $30" in p.panel.spend.text()
