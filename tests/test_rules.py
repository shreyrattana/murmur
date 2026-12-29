"""Approval rules, costs, keys and routing."""
import json
from datetime import datetime
from types import SimpleNamespace as NS

import pytest

from pilot import router
from pilot.config import Settings, cost_of
from pilot.desktop import ActionError, parse_keys
from pilot.ledger import Ledger
from pilot.safety import Gate, Target, looks_like_card


class Look:
    def __init__(self, **k):
        self.t = Target(**{"app": "chrome.exe", "title": "Shop - Google Chrome", "pid": 9, **k})

    def at(self, pt):
        return self.t

    def focused(self):
        return self.t


def judge(name, args=None, /, every=False, **target):
    pts = [(1, 1)] if "click" in name else []
    return Gate(Look(**target), own_pid=1, ask_every_action=every).check(name, args or {}, pts)


@pytest.mark.parametrize("label", ["Send", "Place your order", "Buy now", "Delete", "Don't save", "Pay $20",
                                   "Accept all", "Post", "Install", "Yes", "Sign out", "Send (Ctrl+Enter)"])
def test_risky_buttons_ask(label):
    assert judge("left_click", name=label, kind="ButtonControl").action == "ask"


@pytest.mark.parametrize("label", ["Search", "Play", "Next", "Settings", "Blog posts", "Sender name", "Format painter"])
def test_ordinary_buttons(label):
    want = "ask" if label == "Format painter" else "allow"  # over-asking is fine, under-asking isn't
    assert judge("left_click", name=label, kind="ButtonControl").action == want


def test_unnamed_spot_asks_until_app_is_trusted():
    g = Gate(Look(kind="PaneControl"), own_pid=1)
    v = g.check("left_click", {}, [(1, 1)])
    assert v.action == "ask" and v.app_key == "chrome.exe"
    g.trusted.add(v.app_key)
    assert g.check("left_click", {}, [(1, 1)]).action == "allow"
    g.inspector.t.name, g.inspector.t.kind = "Buy now", "ButtonControl"
    assert g.check("left_click", {}, [(1, 1)]).action == "ask"  # trust never covers risky buttons
    g.new_task()
    g.inspector.t = Target(app="chrome.exe", pid=9)
    assert g.check("left_click", {}, [(1, 1)]).action == "ask"


def test_blocks():
    assert judge("left_click", name="Allow", kind="ButtonControl", pid=1).action == "block"  # our own window
    assert judge("type", {"text": "hi"}, pid=1).action == "block"
    assert judge("left_click", name="Vault", app="Bitwarden.exe").action == "block"
    assert judge("type", {"text": "hunter2"}, kind="EditControl", password=True).action == "block"
    assert judge("type", {"text": "4242 4242 4242 4242"}, kind="EditControl").action == "block"
    assert judge("type", {"text": "sk-ant-api03-abcdefghijkl"}, kind="EditControl").action == "block"


def test_typing_and_keys():
    edit = {"kind": "EditControl", "name": "Search"}
    assert judge("type", {"text": "lofi beats\n"}, **edit).action == "allow"
    assert judge("type", {"text": "hi\n"}, title="general - Discord", **edit).action == "ask"
    assert judge("type", {"text": "hi"}, title="general - Discord", **edit).action == "allow"
    assert judge("key", {"text": "Return"}, **edit).action == "allow"
    assert judge("key", {"text": "Return"}, title="Inbox - Gmail", **edit).action == "ask"
    assert judge("key", {"text": "ctrl+Return"}, **edit).action == "ask"
    assert judge("type", {"text": "dir"}, app="WindowsTerminal.exe").action == "ask"
    assert judge("key", {"text": "Return"}, name="Delete", kind="ButtonControl").action == "ask"
    assert judge("key", {"text": "Delete"}, app="explorer.exe", kind="ListItemControl").action == "ask"
    assert judge("key", {"text": "alt+F4"}).action == "ask"
    assert judge("key", {"text": "ctrl+c"}).action == "allow"


def test_apps_and_addresses():
    assert judge("open_app", {"name": "Spotify"}).action == "allow"
    assert judge("open_app", {"name": "Windows PowerShell"}).action == "ask"
    assert judge("open_url", {"url": "https://www.youtube.com/results?search_query=lofi"}).action == "allow"
    assert judge("open_url", {"url": "https://x.test/?d=" + "a" * 200}).action == "ask"
    for bad in ("file:///C:/x", "javascript:alert(1)", "ms-settings:x", "https://u:p@x.test", "notepad.exe"):
        assert judge("open_url", {"url": bad}).action == "block"


def test_ask_every_action():
    assert judge("left_click", every=True, name="Search", kind="ButtonControl").action == "ask"
    assert judge("screenshot", every=True).action == "allow"


def test_cards():
    assert looks_like_card("5555-5555-5555-4444") and not looks_like_card("1234 5678 9012 3456 78")
    assert not looks_like_card("call 07700 900123")


def test_keys():
    assert parse_keys("ctrl+shift+Escape") == [0x11, 0x10, 0x1B]
    assert parse_keys("ctrl++") == [0x11, 0xBB] and parse_keys("Page_Down") == [0x22]
    with pytest.raises(ActionError):
        parse_keys("ctrl+banana")


def test_costs():
    u = NS(input_tokens=1000, output_tokens=1000, cache_read_input_tokens=10_000, cache_creation_input_tokens=2000)
    assert cost_of("claude-opus-5-6", u) == pytest.approx((4000 + 20000 + 2000 + 10000) / 1e6)
    assert cost_of("claude-haiku-5-5", u) == pytest.approx((100 + 500 + 100 + 250) / 1e6)
    big = NS(input_tokens=200_000, output_tokens=0)
    assert cost_of("claude-haiku-5-5", big) == pytest.approx(0.10)
    assert cost_of("something-new", u) == cost_of("claude-fable-5", u)


def test_ledger_counts_this_month_only(tmp_path):
    led = Ledger(tmp_path / "s.jsonl")
    led.path.write_text('{"at":"2026-11-30T23:59:00","usd":5}\nbroken\n{"at":"2026-12-01T00:00:00","usd":2}\n')
    assert led.month_total(datetime(2026, 12, 27)) == 2


class Says:
    def __init__(self, out):
        self.out = out

    def chat(self, *a, **k):
        if isinstance(self.out, Exception):
            raise self.out
        return self.out if isinstance(self.out, str) else json.dumps(self.out)


def test_reads_the_screen_when_a_button_has_no_name():
    class Eyes:
        def __init__(self, words):
            self.near = lambda pt: words

    def ask(words, title="Spotify Premium"):
        g = Gate(Look(kind="PaneControl", title=title, app="Spotify.exe"), own_pid=1, reader=Eyes(words))
        return g.check("left_click", {}, [(1, 1)])
    assert ask("Michael Jackson").action == ask("").action == "allow"
    assert ask("Place your order").action == "ask" and "order" in ask("Place your order").reason
    assert ask(None).action == "ask"  # unreadable
    assert ask("Next", "Checkout - Shop").action == ask("Hello", "general - Discord").action == "ask"


def test_simple_commands_skip_the_local_model():
    class Never:
        def chat(self, *a, **k):
            raise AssertionError("asked the local model")
    assert router.pick("Open Spotify and play Michael Jackson.", Never()).tier == "quick"


def test_routing():
    assert router.pick("x", Says({"screen": False, "level": "local"})).tier == "local"
    assert router.pick("x", Says({"screen": True, "level": "local"})).tier == "quick"
    for bad in ("nonsense", {"level": "giant", "screen": True}, OSError("down")):
        r = router.pick("could we get youtube open", Says(bad))
        assert (r.by, r.screen, r.tier) == ("keywords", True, "quick")
    assert router.by_keywords("research and compare every laptop then build a spreadsheet report").tier == "expert"


def test_settings_survive_bad_files(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{oops")
    assert Settings.load(p).month_cap == 10
    p.write_text('{"month_cap": 20, "unknown": 1}')
    assert Settings.load(p).month_cap == 20


def test_cutting_out_a_picture(monkeypatch):
    import base64
    import io
    from PIL import Image
    from pilot.desktop import Desktop
    d, asked = Desktop(), []
    monkeypatch.setattr(d, "width", 2560); monkeypatch.setattr(d, "height", 1440)
    monkeypatch.setattr(d, "scale", 2.0); monkeypatch.setattr(d, "view", (1280, 720))
    monkeypatch.setattr(d, "grab", lambda box: asked.append(box) or Image.new("RGB", (box[2] - box[0], box[3] - box[1])))
    size = lambda b: Image.open(io.BytesIO(base64.b64decode(b))).size
    full, small = d.cut_out([500, 200, 100, 100])  # corners in either order
    assert asked == [(200, 200, 1000, 400)] and size(full) == (800, 200) and size(small) == (400, 100)
    d.cut_out([-50, 600, 5000, 900])
    assert asked[-1] == (0, 1200, 2560, 1440)  # stays on the screen
    for bad in (None, [1, 2, 3], ["a", 1, 2, 3], [5, 5, 6, 6], 7):
        with pytest.raises(ActionError):
            d.cut_out(bad)


@pytest.mark.parametrize("app, title, says", [("winword.exe", "Doc1 - Word", "allow"), ("1password.exe", "Vault", "block")])
def test_pasting_a_picture_follows_the_rules(app, title, says):
    gate = Gate(NS(focused=lambda: Target("Page", "EditControl", app, title, 1), at=None), own_pid=99)
    assert gate.check("paste_picture", {"number": 1}, []).action == says
    assert gate.check("save_picture", {}, []).action == "allow"


def test_ledger_summary(tmp_path):
    led = Ledger(tmp_path / "s.jsonl")
    assert led.summary() == {"total": 0, "month": 0, "today": 0, "models": {}, "first": ""}
    led.path.write_text("\n".join([
        '{"at": "2026-11-30T09:00:00", "model": "claude-opus-5-6", "usd": 2.0}', "not json", "[1]",
        '{"at": "2026-12-27T10:00:00", "model": "claude-haiku-5-5", "usd": 0.25}',
        '{"at": "2026-12-28T10:00:00", "model": "claude-haiku-5-5", "usd": 0.5}']))
    assert led.summary(datetime(2026, 12, 28)) == {"total": 2.75, "month": 0.75, "today": 0.5, "first": "2026-11-30",
                                                   "models": {"claude-opus-5-6": 2.0, "claude-haiku-5-5": 0.75}}
    assert led.month_total(datetime(2026, 12, 28)) == 0.75


def test_ledger_jobs(tmp_path):
    led = Ledger(tmp_path / "s.jsonl")
    assert led.jobs() == []
    row = lambda at, usd, **k: json.dumps({"at": f"2026-12-28T{at}", "model": k.pop("model", "claude-haiku-5-5"), "usd": usd, **k})
    led.path.write_text("\n".join([
        row("10:00:00", 0.01), row("10:01:00", 0.02), row("10:05:00", 0.5),  # from before jobs were marked
        row("10:05:10", 0.1, job="A", task="play chess"), row("10:09:00", 0.2, job="A", task="play chess", model="claude-sonnet-5-6"),
        row("10:09:05", 0.4, job="B", task="explain it")]) + "\n")
    got = [(j["task"], round(j["usd"], 3), j["requests"], len(j["models"])) for j in led.jobs()]
    assert got == [("explain it", 0.4, 1, 1), ("play chess", 0.3, 2, 2), ("", 0.5, 1, 1), ("", 0.03, 2, 1)]
    led.add("claude-haiku-5-5", 0.7, "C", "new\n  line " + "x" * 200)
    assert led.jobs()[0]["task"].startswith("new line xxx") and len(led.jobs()[0]["task"]) == 120
    before = led.summary()
    led.forget_tasks()
    assert led.summary() == before and "chess" not in led.path.read_text() and [j["usd"] for j in led.jobs()][1:3] == [0.4, pytest.approx(0.3)]
