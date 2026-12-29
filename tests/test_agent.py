"""The loop, run through the real Anthropic SDK against a fake server."""
import json
import threading

import anthropic
import httpx2
import pytest

from pilot.agent import HALT, Runner
from pilot.config import Settings
from pilot.desktop import ActionError
from pilot.ledger import Ledger
from pilot.router import Route
from pilot.safety import ALLOW, Verdict


class FakeClip:
    returned = False

    def give_back(self):
        self.returned = True


class FakeDesktop:
    scale, view, at, left = 2.0, (1280, 720), None, (5, 5)

    def __init__(self):
        self.did, self.shots, self.returned, self.spots = [], 0, False, [(5, 5)]
        self.cuts, self.clip = 0, FakeClip()

    def to_screen(self, xy):
        if isinstance(xy, str):
            raise ActionError(f"Bad coordinate: {xy!r}")
        if xy[0] >= 1280:
            raise ActionError("outside")
        return xy[0] * 2, xy[1] * 2

    def cursor(self):
        return self.spots.pop(0) if len(self.spots) > 1 else self.spots[0]

    def apps(self):
        return [("Spotify", "spotify!app"), ("Discord", "d"), ("Odd Tool", "o")]

    def give_back(self):
        self.returned = True

    def screenshot(self):
        self.shots += 1
        return "aW1n"

    def zoom(self, region):
        return "em9vbQ=="

    def cut_out(self, region):
        self.cuts += 1
        return f"full{self.cuts}", "c21hbGw="

    def find_app(self, name):
        return ("Spotify", "spotify!app") if name.lower() == "spotify" else None

    def __getattr__(self, name):
        return lambda *a, **k: self.did.append((name, a))


class FakeGate:
    ask_every_action = False

    def __init__(self, rule=lambda n, a: ALLOW, same=True):
        self.rule, self.same, self.trusted, self.asked = rule, same, set(), []

    def new_task(self):
        self.trusted.clear()

    def check(self, name, args, points):
        self.asked.append(name)
        return self.rule(name, args)

    def unchanged(self, name, points):
        return self.same

    def label(self):
        return "Play"


class FakeUi:
    def __init__(self, approve="yes", reply="blue"):
        self.logs, self.answer, self.reply, self.reasons = [], approve, reply, []

    def log(self, kind, text):
        self.logs.append((kind, text))

    def glide(self, pt, kind):
        self.logs.append(("glide", pt))

    def lesson(self, step):
        self.logs.append(("lesson", step))

    def approve(self, reason, can_trust, at=None):
        self.reasons.append(reason)
        return self.answer

    def ask(self, question, quiet=False):
        self.quiet = quiet
        return self.reply

    def peek(self, picture):
        self.peeks = getattr(self, "peeks", 0) + 1

    def take_over(self):
        self.logs.append(("take over", ""))

    def clear_way(self, points):
        pass


def use(name, id="t1", /, computer=True, **inp):
    b = {"type": "tool_use", "id": id, "name": name, "input": inp}
    return {**b, "toolset_name": "computer"} if computer else b


def reply(*content, stop="tool_use", model="claude-haiku-5-5", **usage):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": model, "content": list(content),
            "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 1000, "output_tokens": 100, **usage}}


def text(t):
    return {"type": "text", "text": t}


@pytest.fixture
def rig(tmp_path, monkeypatch):
    def build(replies, route=Route(True, "quick", "test"), gate=None, ui=None, settings=None, stop=None, browser=None):
        sent, queue = [], list(replies)

        def handler(req):
            sent.append({"body": json.loads(req.content), "headers": dict(req.headers), "path": req.url.path})
            r = queue.pop(0) if len(queue) > 1 else queue[0]
            return httpx2.Response(r[0], json=r[1]) if isinstance(r, tuple) else httpx2.Response(200, json=r)

        monkeypatch.setattr("pilot.agent.pick", lambda task, local: route)
        client = anthropic.Anthropic(api_key="test", max_retries=0, http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(handler)))
        ui, gate, desk = ui or FakeUi(), gate or FakeGate(), FakeDesktop()
        runner = Runner(lambda: client, desk, gate, Ledger(tmp_path / "s.jsonl"), ui, settings or Settings(),
                        stop or threading.Event(), local=object(), settle=0, browser=browser)
        return runner, sent, desk, ui, gate
    return build


def results(sent, i):
    return sent[i]["body"]["messages"][-1]["content"]


def test_request_shape_haiku_then_done(rig):
    r, sent, desk, *_ = rig([reply(use("screenshot")), reply(text("All set."), stop="end_turn")])
    out = r.run("open spotify")
    assert (out.status, out.text, out.tier) == ("done", "All set.", "quick")
    b = sent[0]["body"]
    assert b["tools"][0] == {"type": "computer_toolset_20260801"}
    assert [t.get("name") for t in b["tools"][1:]] == ["open_app", "open_url", "ask_user", "save_picture", "paste_picture", "watch", "escalate"]
    assert "thinking" not in b and "fallbacks" not in b and "anthropic-beta" not in sent[0]["headers"]
    assert "temperature" not in b and "tool_choice" not in b
    first = results(sent, 1)[0]
    assert first["toolset_name"] == "computer" and first["content"][0]["type"] == "image"


def test_opus_gets_betas_and_no_escalate(rig):
    r, sent, *_ = rig([reply(text("ok"), stop="end_turn", model="claude-opus-5-6")])
    r.run("hard thing", "expert")
    b = sent[0]["body"]
    assert b["model"] == "claude-opus-5-6" and b["fallbacks"] == "default"
    assert b["thinking"] == {"type": "adaptive", "display": "updates"}
    assert "escalate" not in [t.get("name") for t in b["tools"]]
    assert "server-side-fallback-2026-07-01" in sent[0]["headers"]["anthropic-beta"]


def test_history_only_grows(rig):
    r, sent, *_ = rig([reply(use("screenshot")), reply(use("left_click", coordinate=[10, 20])),
                       reply(use("key", text="Return")), reply(text("done"), stop="end_turn")])
    r.run("x")
    for a, b in zip(sent, sent[1:]):
        n = len(a["body"]["messages"])
        assert b["body"]["messages"][:n] == a["body"]["messages"]
        assert b["body"]["system"] == a["body"]["system"] and b["body"]["tools"] == a["body"]["tools"]


def test_click_is_scaled_and_followed_by_a_picture(rig):
    r, sent, desk, *_ = rig([reply(use("left_click", coordinate=[10, 20])), reply(text("k"), stop="end_turn")])
    r.run("x")
    assert desk.did[0] == ("click", ((20, 40), "left", 1, None))
    assert [c["type"] for c in results(sent, 1)[0]["content"]] == ["text", "image"]


def test_batch_stops_at_first_failure(rig):
    r, sent, desk, *_ = rig([reply(use("left_click", "a", coordinate=[5000, 1]), use("type", "b", text="hi"),
                                   use("screenshot", "c")), reply(text("k"), stop="end_turn")])
    r.run("x")
    res = results(sent, 1)
    assert [x["tool_use_id"] for x in res] == ["a", "b", "c"]
    assert all(x["is_error"] and x["toolset_name"] == "computer" for x in res)
    assert res[1]["content"] == res[2]["content"] == HALT and desk.did == []


def test_declined_action_never_runs(rig):
    ui = FakeUi(approve="no")
    r, sent, desk, *_ = rig([reply(use("left_click", coordinate=[1, 1])), reply(text("ok, stopped"), stop="end_turn")],
                            gate=FakeGate(lambda n, a: Verdict("ask", "Send?")), ui=ui)
    r.run("x")
    assert ui.reasons == ["Send?"] and desk.did == [] and "declined" in results(sent, 1)[0]["content"]


def test_approved_but_screen_changed_never_runs(rig):
    r, sent, desk, *_ = rig([reply(use("left_click", coordinate=[1, 1])), reply(text("k"), stop="end_turn")],
                            gate=FakeGate(lambda n, a: Verdict("ask", "Send?"), same=False))
    r.run("x")
    assert desk.did == [] and "screen changed" in results(sent, 1)[0]["content"]


def test_blocked_action_never_runs_or_asks(rig):
    r, sent, desk, ui, _ = rig([reply(use("type", text="x")), reply(text("k"), stop="end_turn")],
                               gate=FakeGate(lambda n, a: Verdict("block", "password box")))
    r.run("x")
    assert desk.did == [] and ui.reasons == [] and results(sent, 1)[0]["is_error"]


def test_escalates_with_notes_in_a_new_conversation(rig):
    r, sent, desk, ui, _ = rig([reply(use("escalate", computer=False, progress="found the page")),
                                reply(text("finished"), stop="end_turn", model="claude-sonnet-5-6")])
    out = r.run("x")
    assert out.tier == "bigger" and [s["body"]["model"] for s in sent] == ["claude-haiku-5-5", "claude-sonnet-5-6"]
    assert "found the page" in sent[1]["body"]["messages"][0]["content"] and len(sent[1]["body"]["messages"]) == 1


def test_going_in_circles_moves_up_the_ladder(rig):
    r, sent, *_ = rig([reply(use("left_click", coordinate=[1, 1]))])
    out = r.run("x")
    models = [s["body"]["model"] for s in sent]
    assert models[:6] == ["claude-haiku-5-5"] * 3 + ["claude-sonnet-5-6"] * 3 and models[-1] == "claude-opus-5-6"
    assert out.status == "error"


def test_stop_between_steps(rig):
    stop = threading.Event()
    r, sent, desk, ui, gate = rig([reply(use("left_click", coordinate=[1, 1]))], stop=stop)
    gate.rule = lambda n, a: (stop.set(), ALLOW)[1]
    assert r.run("x").status == "stopped" and desk.did == [] and len(sent) == 1


def test_month_limit_blocks_before_spending(rig):
    r, sent, *_ = rig([reply(text("k"), stop="end_turn")], settings=Settings(month_cap=1))
    r.ledger.add("claude-opus-5-6", 1.0)
    out = r.run("x")
    assert out.status == "error" and "limit" in out.text and sent == []


def test_task_limit_asks_and_no_means_stop(rig):
    ui = FakeUi(approve="no")
    r, sent, *_ = rig([reply(use("screenshot"), input_tokens=90_000, output_tokens=5000)], ui=ui,
                      settings=Settings(task_cap=0.01))
    assert r.run("x").status == "stopped" and len(sent) == 1 and "Keep going" in ui.reasons[0]


def test_ask_user_and_open_app(rig):
    r, sent, desk, *_ = rig([reply(use("ask_user", "a", computer=False, question="Which colour?"),
                                   use("open_app", "b", computer=False, name="Spotify")),
                             reply(text("k"), stop="end_turn")])
    r.run("x")
    a, b = results(sent, 1)
    assert "blue" in a["content"] and "toolset_name" not in a and "toolset_name" not in b
    assert ("launch", ("spotify!app",)) in desk.did


def test_plain_question_sends_no_tools(rig):
    r, sent, desk, *_ = rig([reply(text("Paris"), stop="end_turn")], route=Route(False, "quick", "test"))
    assert r.run("capital of france").text == "Paris"
    assert "tools" not in sent[0]["body"] and desk.shots == 0


@pytest.mark.parametrize("code,msg,want", [(401, "bad key", "API key"), (429, "slow", "limiting"),
                                           (400, "Your credit balance is too low to access", "run out"),
                                           (500, "boom", "500")])
def test_errors_are_plain(rig, code, msg, want):
    r, *_ = rig([(code, {"type": "error", "error": {"type": "x", "message": msg}})])
    out = r.run("x")
    assert out.status == "error" and want in out.text


def test_refusal_and_cutoff(rig):
    for stop in ("refusal", "max_tokens"):
        r, *_ = rig([reply(text("partial"), stop=stop)])
        assert r.run("x").status == "error"


def test_hints_for_misheard_names(rig):
    r, sent, desk, *_ = rig([reply(use("open_app", "a", computer=False, name="Waterfly")), reply(text("k"), stop="end_turn")])
    r.run("open waterfly and play michael jackson")
    first = sent[0]["body"]["messages"][0]["content"]
    assert "Spotify, Discord" in first and "Odd Tool" not in first and "open waterfly" in first
    err = results(sent, 1)[0]
    assert err["is_error"] and "misheard" in err["content"] and "Spotify" in err["content"]


def test_said_while_working(rig):
    r, sent, *_ = rig([reply(use("screenshot")), reply(text("done"), stop="end_turn"), reply(text("louder now"), stop="end_turn")])
    real = r._execute
    r._execute = lambda calls: (r.add("make it louder"), real(calls))[1]
    say = r._send
    def send(client, m, **kw):
        out = say(client, m, **kw)
        if len(sent) == 2:
            r.add("and shuffle")  # arrives just as Claude finishes
        return out
    r._send = send
    assert r.run("play music").text == "louder now"
    assert results(sent, 1)[-1] == {"type": "text", "text": "The user just added: make it louder"}
    assert results(sent, 2) == [{"type": "text", "text": "The user just added: and shuffle"}]
    assert sent[2]["body"]["messages"][:3] == sent[1]["body"]["messages"]  # history still only grows


def test_waits_for_the_users_mouse_and_corner_stops(rig):
    r, sent, desk, ui, _ = rig([reply(use("left_click", coordinate=[1, 1])), reply(text("k"), stop="end_turn")])
    desk.spots = [(9, 9), (30, 30), (30, 30)]
    r.stop.wait = lambda s=None: False
    assert r.run("x").status == "done" and ("wait", "Waiting for you to finish with the mouse") in ui.logs and desk.did and desk.returned
    r, sent, desk, *_ = rig([reply(use("left_click", coordinate=[1, 1]))])
    desk.spots = [(0, 0)]
    assert r.run("x").status == "stopped" and desk.did == [] and desk.returned


def test_pointer_goes_first_and_steps_name_the_button(rig):
    r, sent, desk, ui, _ = rig([reply(use("left_click", coordinate=[10, 20])), reply(text("k"), stop="end_turn")])
    r.run("x")
    kinds = [k for k in ui.logs if k[0] in ("glide", "do")]
    assert kinds == [("glide", (20, 40)), ("do", "Clicking Play")]


def test_pictures_are_saved_then_pasted(rig):
    area = [100, 100, 500, 200]
    r, sent, desk, ui, gate = rig([
        reply(use("save_picture", "a", computer=False, region=area, about="question 3"),
              use("save_picture", "b", computer=False, region=area, about="question 7")),
        reply(use("paste_picture", "c", computer=False, number=1), use("key", "d", text="Return"),
              use("paste_picture", "e", computer=False, number=2)),
        reply(text("Both are in the document."), stop="end_turn")])
    assert r.run("screenshot the questions into word").status == "done"
    saved = results(sent, 1)
    assert [x["content"][0]["text"] for x in saved] == ["Saved as picture 1.", "Saved as picture 2."]
    assert saved[0]["content"][1]["source"]["data"] == "c21hbGw=" and desk.shots == 1  # only the look after pasting: saving changes nothing on screen
    assert desk.did == [("paste_picture", ("full1",)), ("key", ("Return", 1)), ("paste_picture", ("full2",))]
    pasted = results(sent, 2)
    assert pasted[0]["content"] == "Pasted." and pasted[2]["content"][1]["type"] == "image"  # one look at the end
    assert ("do", "Cutting out question 3") in ui.logs and ("do", "Pasting picture 2") in ui.logs
    assert gate.asked.count("paste_picture") == 2 and desk.clip.returned


@pytest.mark.parametrize("number", [0, 2, -1, "1", True, None])
def test_only_a_saved_picture_can_be_pasted(rig, number):
    r, sent, desk, *_ = rig([reply(use("save_picture", computer=False, region=[1, 1, 9, 9], about="x")),
                             reply(use("paste_picture", computer=False, number=number)), reply(text("ok"), stop="end_turn")])
    r.run("x")
    bad = results(sent, 2)[0]
    assert bad["is_error"] and "1 saved so far" in bad["content"] and not desk.did


def test_saved_pictures_survive_a_handover_but_not_a_new_task(rig):
    r, sent, *_ = rig([reply(use("save_picture", computer=False, region=[1, 1, 9, 9], about="question 3")),
                       reply(use("escalate", computer=False, progress="stuck")), reply(text("done"), stop="end_turn")])
    r.run("x")
    assert "ready to paste: 1 (question 3)" in sent[2]["body"]["messages"][0]["content"]
    r.run("y")
    assert r.pictures == []


def test_costs_are_filed_under_the_job(rig):
    r, *_ = rig([reply(use("screenshot")), reply(text("ok"), stop="end_turn")])
    r.run("play chess")
    r.run("open spotify")
    assert [(j["task"], j["requests"]) for j in r.ledger.jobs()] == [("open spotify", 1), ("play chess", 2)]


def test_watching_something_move(rig):
    from PIL import Image
    r, sent, desk, *_ = rig([reply(use("watch", computer=False, seconds=2)), reply(text("ok"), stop="end_turn")])
    n = iter(range(10 ** 6))
    desk.grab = lambda: Image.new("RGB", (1280, 720), (min(next(n), 7) * 30,) * 3)  # changes, then stays still
    r.run("x")
    got = results(sent, 1)[0]["content"]
    assert "8 changes in 2 seconds" in got[0]["text"]
    assert [c["type"] for c in got[1:]] == ["text", "image"] * 6 and got[1]["text"] == "At 0.0 s:"
    r, sent, desk, *_ = rig([reply(use("watch", computer=False, seconds=1)), reply(text("ok"), stop="end_turn")])
    desk.grab = lambda: Image.new("RGB", (2560, 1440))
    r.run("x")
    got = results(sent, 1)[0]["content"]
    assert got[0]["text"] == "Nothing moved in 1 seconds." and len(got) == 2
