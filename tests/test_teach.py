"""Explaining by drawing: choosing it, cleaning up what Claude sends, and the conversation around it."""
import json
import threading

import anthropic
import httpx2
import pytest

from pilot.agent import Runner
from pilot.config import Settings
from pilot.ledger import Ledger
from pilot.router import Route, pick
from pilot.teach import clean_step, wants_lesson
from test_agent import FakeDesktop, FakeGate, FakeUi


@pytest.mark.parametrize("text", [
    "Can you explain what molarity in chemistry is?", "solve 2x squared plus 3x minus 4", "show me where to click to export",
    "where do I change the font", "I don't get this question", "how does a car engine work", "draw me a free body diagram",
    "why does the normal force point there", "walk me through this graph"])
def test_lessons(text):
    assert wants_lesson(text) and pick(text, None).teach and pick(text, None).tier == "explain"


@pytest.mark.parametrize("text", [
    "open Spotify and play Michael Jackson", "draw a cat in Paint", "reply to Sam and say I'm late", "fill in this form",
    "make a diagram in PowerPoint", "find a cheap flight to Seattle"])
def test_not_lessons(text):
    assert not wants_lesson(text)


def test_clean_step_keeps_only_what_can_be_drawn():
    s = clean_step({"say": " Hi ", "surface": "wall", "title": "T", "last": True, "focus": ["a", 3], "shapes": [
        {"kind": "arrow", "at": [1, 2, 3, 4], "text": "mg", "color": "coral", "id": "w", "onclick": "x"},
        {"kind": "arrow", "at": [1, 2]}, {"kind": "script", "at": [1, 2]}, {"kind": "dot", "at": ["a", 2]},
        {"kind": "dot", "at": [float("nan"), 2]}, {"kind": "text", "at": [1, 2], "text": " "}, "junk", {"kind": "line"},
        {"kind": ["x"], "at": [1, 2]}, {"kind": "dot", "at": [99999, 5], "color": "url(x)"},
        {"kind": "plot", "at": [1, 1, 9, 9], "fn": ["x"], "range": [5, 1, 0, 1]}]}, 1280, 720)
    assert s["surface"] == "board" and s["say"] == "Hi" and s["last"] and s["focus"] == ["a", "3"]
    assert s["shapes"] == [{"kind": "arrow", "at": [1, 2, 3, 4], "text": "mg", "color": "coral", "id": "w"},
                           {"kind": "dot", "at": [1700, 5], "text": ""}]
    for nothing in (None, "x", {}, {"say": "", "shapes": [{"kind": "line"}]}, {"shapes": "no"}):
        assert clean_step(nothing, 1280, 720) is None


def step(id, say, last=False, **k):
    return {"type": "tool_use", "id": id, "name": "draw_step", "input": {
        "surface": "board", "say": say, "shapes": [{"kind": "dot", "at": [100, 100]}], **({"last": True} if last else {}), **k}}


def stream(blocks, stop="tool_use"):
    """The same events the real API streams."""
    ev = [("message_start", {"message": {"id": "m", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6",
                                         "content": [], "stop_reason": None, "stop_sequence": None,
                                         "usage": {"input_tokens": 1000, "output_tokens": 1}}})]
    for i, b in enumerate(blocks):
        if b["type"] == "text":
            ev += [("content_block_start", {"index": i, "content_block": {"type": "text", "text": ""}}),
                   ("content_block_delta", {"index": i, "delta": {"type": "text_delta", "text": b["text"]}})]
        else:
            raw = json.dumps(b["input"])
            ev.append(("content_block_start", {"index": i, "content_block": {**b, "input": {}}}))
            ev += [("content_block_delta", {"index": i, "delta": {"type": "input_json_delta", "partial_json": raw[k:k + 25]}})
                   for k in range(0, len(raw), 25)]
        ev.append(("content_block_stop", {"index": i}))
    ev += [("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 500}}), ("message_stop", {})]
    return "".join(f"event: {n}\ndata: {json.dumps({'type': n, **d})}\n\n" for n, d in ev)


@pytest.fixture
def tutor(tmp_path, monkeypatch):
    def build(replies, ui=None):
        sent, queue = [], list(replies)

        def handler(req):
            sent.append(json.loads(req.content))
            return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=queue.pop(0))
        monkeypatch.setattr("pilot.agent.pick", lambda t, l: Route(True, "explain", "keywords", teach=True))
        client = anthropic.Anthropic(api_key="t", max_retries=0, http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(handler)))
        ui = ui or FakeUi()
        r = Runner(lambda: client, FakeDesktop(), FakeGate(), Ledger(tmp_path / "s"), ui, Settings(), threading.Event(),
                   local=object(), settle=0)
        return r, sent, lambda: [x["say"] for k, x in ui.logs if k == "lesson"]
    return build


def test_a_lesson_streams_in_one_request(tutor):
    r, sent, said = tutor([stream([step("a", "one"), step("b", "two"), step("c", "three", last=True)])])
    out = r.run("explain molarity")
    assert out.status == "done" and said() == ["one", "two", "three"] and len(sent) == 1
    b = sent[0]
    assert [t["name"] for t in b["tools"]] == ["draw_step", "look_at_screen"] and b["stream"] and b["model"] == "claude-sonnet-5-6"
    assert len(b["messages"][0]["content"]) == 1  # no picture of the screen for a general question
    assert [u["tool_use_id"] for u in out.lesson.unsent] == ["a", "b", "c"]


def test_a_follow_up_continues_the_same_conversation(tutor):
    r, sent, said = tutor([stream([step("a", "one", last=True)]), stream([step("b", "because", last=True)])])
    first = r.run("explain this question")
    assert sent[0]["messages"][0]["content"][1]["type"] == "image"  # "this" means something on screen
    again = r.run("why though", lesson=first.lesson)
    assert said() == ["one", "because"] and again.tier == "explain"
    m = sent[1]["messages"]
    assert m[0] == sent[0]["messages"][0] and m[1]["role"] == "assistant"
    assert [c["type"] for c in m[2]["content"]] == ["tool_result", "text"] and m[2]["content"][1]["text"] == "why though"
    assert sent[1]["system"] == sent[0]["system"] and sent[1]["tools"] == sent[0]["tools"]
    assert len(first.lesson.messages) == 2  # asking again from the same point still works


def test_looking_first_and_steps_over_several_turns(tutor):
    r, sent, said = tutor([stream([{"type": "tool_use", "id": "l", "name": "look_at_screen", "input": {}}]),
                           stream([step("a", "one")]), stream([{"type": "text", "text": "Done."}], stop="end_turn")])
    out = r.run("explain it")
    assert out.status == "done" and said() == ["one"] and out.lesson
    assert sent[1]["messages"][-1]["content"][0]["content"][0]["type"] == "image"


def test_bad_steps_and_cut_off_lessons(tutor):
    r, sent, said = tutor([stream([step("a", "", shapes=[])]), stream([step("b", "ok", last=True)])])
    assert r.run("explain").status == "done" and said() == ["ok"]
    assert sent[1]["messages"][-1]["content"][0]["is_error"]
    r, sent, said = tutor([stream([step("a", "one")], stop="max_tokens")])
    out = r.run("explain")
    assert out.status == "done" and said() == ["one"] and out.lesson is None
    for stop, words in (("refusal", "declined"), ("max_tokens", "cut off")):
        r, *_ = tutor([stream([], stop=stop)])
        out = r.run("explain")
        assert out.status == "error" and words in out.text


def test_stop_and_adding_mid_lesson(tutor):
    ui = FakeUi()
    r, sent, said = tutor([stream([step("a", "one"), step("b", "two", last=True)])], ui=ui)
    ui.lesson = lambda s: (ui.logs.append(("lesson", s)), r.stop.set())
    assert r.run("explain").status == "stopped" and said() == ["one"]
    ui = FakeUi()
    r, sent, said = tutor([stream([step("a", "one", last=True)]), stream([step("b", "simpler", last=True)])], ui=ui)
    ui.lesson = lambda s: (ui.logs.append(("lesson", s)), len(sent) == 1 and r.add("simpler please"))
    assert r.run("explain").status == "done" and said() == ["one", "simpler"]
    assert "simpler please" in sent[1]["messages"][-1]["content"][-1]["text"]


@pytest.mark.parametrize("text", [
    "screenshot the diagram on page 12 and put it in a word doc",
    "copy the diagram from my textbook into the doc",
    "find the torque questions in my textbook, screenshot them and paste them into word",
])
def test_copying_a_picture_is_a_job_not_a_lesson(text):
    assert not wants_lesson(text)


def test_asking_about_a_screenshot_is_still_a_lesson():
    assert wants_lesson("explain this screenshot") and wants_lesson("draw a diagram of a pulley")
