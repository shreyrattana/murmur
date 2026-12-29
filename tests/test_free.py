"""The free model's jobs: a pretend model, but the real signed-out browser and safety check."""
import json

import pytest

from pilot import background, free
from pilot.browser import find_browser
from pilot.config import Settings
from pilot.document import save_document
from pilot.router import Route
from test_agent import FakeUi, reply, results, rig, text, use  # noqa: F401
from test_browser import Site, ref, said, web  # noqa: F401

pytestmark = pytest.mark.skipif(not find_browser(), reason="no Chrome or Edge")


def call(name, /, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


@pytest.fixture
def go(rig, web, monkeypatch):
    """Run a job with the free model giving these answers, and Claude these ones."""
    def run(task, answers, claude=(), choice="auto", ready=True, tier="quick", settings=None, ui=None):
        asked, queue = [], list(answers)

        def chat(self, messages, think):
            asked.append((json.loads(json.dumps(messages)), think))
            a = queue.pop(0)
            return a() if callable(a) else a
        monkeypatch.setattr(free.Free, "_chat", chat)
        monkeypatch.setattr(free.Free, "ready", lambda self: ready)
        r, sent, desk, ui, gate = rig(list(claude) or [reply(text("Claude did it."), stop="end_turn")], browser=web, ui=ui,
                                      route=Route(True, tier, "test"), settings=settings)
        r.free = free.Free(r, web)
        out = r.run(task, choice)
        return out, asked, sent, ui, r
    return run


def test_a_free_look_up(go, web, monkeypatch, tmp_path):
    monkeypatch.setattr(background, "save_document", lambda name, words: save_document(name, words, tmp_path))
    find = lambda: call("click", ref=ref(web, "count button")["ref"])
    out, asked, sent, ui, r = go("in the background, press count", [
        call("navigate", url=web.home + "/"), call("read_page"), find, call("save_document", name="Bread", text="rye"), call("finish", answer="It says 1.")])
    assert (out.status, out.text, out.cost) == ("done", "It says 1.", 0.0) and sent == []  # Claude was never asked
    told = asked[-1][0]
    assert "Opened Shop" in told[3]["content"] and 'button "Count"' in told[5]["content"] and "counted 1" in told[7]["content"]
    assert (tmp_path / "Bread.docx").exists() and ("model", "Free model on this PC") in ui.logs and ui.peeks >= 2
    job = r.ledger.jobs()[0]
    assert job["usd"] == 0 and job["requests"] == 5 and job["models"] == ["qwen3.5:9b"] and job["task"].startswith("in the background")


def test_risky_steps_go_to_claude_not_to_the_user(go, web):
    buy = lambda: call("click", ref=ref(web, "buy button")["ref"])
    out, asked, sent, ui, _ = go("in the background, look at the bread", [call("navigate", url=web.home + "/"), buy])
    assert out.text == "Claude did it." and out.tier == "quick" and ui.reasons == [] and said(web) == ""
    first = sent[0]["body"]["messages"][0]["content"]
    assert "needs your OK" in first and web.home in first and "Buy now" not in first  # nothing a page wrote is passed on


@pytest.mark.parametrize("answers", [
    [call("give_up")], [call("finish", answer="8,849 m")],  # that one never opened a page
    [call("navigate", url="https://127.0.0.1:1/")] * 3, [{"role": "assistant", "content": ""}],
    [call("bogus", x=i) for i in range(free.MOST_STEPS)],
])
def test_when_it_gets_stuck(go, answers):
    out, asked, sent, *_ = go("how tall is everest, in the background", answers)
    assert out.text == "Claude did it." and "A small model tried this first" in sent[0]["body"]["messages"][0]["content"]


@pytest.mark.parametrize("task, extra", [
    ("check my email in the background", {}), ("in the background, use Claude to find the weather", {}), ("find the weather", {}),
    ("find the weather in the background", {"ready": False}), ("find the weather in the background", {"tier": "bigger"}),
    ("find the weather in the background", {"choice": "quick"}), ("find the weather in the background", {"settings": Settings(use_free_model=False)}),
])
def test_what_it_never_gets(go, task, extra):
    out, asked, sent, *_ = go(task, [], **extra)
    assert asked == [] and len(sent) == 1 and out.text == "Claude did it."


def test_only_the_free_model(go):
    out, _, sent, *_ = go("find the weather in the background", [call("give_up")], choice="local")
    assert out.status == "error" and "couldn't finish" in out.text and sent == []


def test_stopping_and_adding(go, web, rig):
    holder = {}

    def second():
        holder["r"].stop.set()
        return call("read_page")
    orig = free.Free.run

    def run(self, task):
        holder["r"] = self.r
        self.r.add("in celsius please")
        return orig(self, task)
    free.Free.run = run
    try:
        out, asked, *_ = go("find the weather in the background", [call("navigate", url=web.home + "/"), second])
    finally:
        free.Free.run = orig
    assert out.status == "stopped" and asked[1][0][-1]["content"] == "The user just added: in celsius please"


def test_thinks_first_when_there_is_something_to_sort():
    assert free.CAREFUL.search("find three laptops under $900") and not free.CAREFUL.search("how tall is everest")


def test_asking_for_it_by_name(go, web):
    out, _, sent, *_ = go("in the background, find three laptops with the free model", [call("navigate", url=web.home + "/"), call("finish", answer="Here.")], tier="bigger")
    assert out.text == "Here." and sent == []
    out, asked, *_ = go("use the free model to check my email in the background", [])
    assert asked == [] and out.text == "Claude did it."  # not even then


def test_weather_numbers(monkeypatch):
    import io
    hour = lambda t, sky, rain: {"time": str(t * 100), "weatherDesc": [{"value": sky}], "chanceofrain": str(rain), "chanceofsnow": "0"}
    data = {"nearest_area": [{"areaName": [{"value": "Denver"}], "region": [{"value": "Colorado"}], "country": [{"value": "USA"}]}],
            "current_condition": [{"temp_F": "40", "temp_C": "4", "weatherDesc": [{"value": "Sunny "}]}],
            "weather": [{"date": "2026-12-30", "mintempF": "29", "maxtempF": "48", "mintempC": "-2", "maxtempC": "9",
                         "hourly": [hour(9, "Clear", 0), hour(15, "Cloudy", 20), hour(21, "Clear", 5)]}]}
    asked = []
    monkeypatch.setattr(free.urllib.request, "urlopen", lambda req, timeout: asked.append(req.full_url) or io.BytesIO(json.dumps(data).encode()))
    monkeypatch.setattr(free, "_fahrenheit", lambda: True)
    assert free.weather("Denver, CO").splitlines()[1:] == ["Now: 40°F, sunny", "Wednesday 30 December: low 29°F, high 48°F, morning clear, "
                                                           "afternoon cloudy, evening clear, chance of rain or snow up to 20%"]
    monkeypatch.setattr(free, "_fahrenheit", lambda: False)
    assert "low -2°C, high 9°C" in free.weather("Denver, CO") and asked[0] == "https://wttr.in/Denver%2C%20CO?format=j1"
    data.clear()
    with pytest.raises(free.ActionError, match="No weather"):
        free.weather("Nowhere")
