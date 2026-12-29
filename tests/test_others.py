"""Other companies' models and Ollama's: the real requests, sent to a small pretend server on this PC."""
import http.server
import json
import threading

import pytest

from pilot import others
from pilot.agent import Runner
from pilot.config import PRESETS, ROLES, Settings, cost_of, find_model
from pilot.ledger import Ledger
from pilot.router import Route
from test_agent import FakeGate, FakeUi, reply, results, rig, text, use  # noqa: F401
from test_agent import FakeDesktop as Desk

PRICE = {"label": "Test 1", "price_in": 1.0, "price_out": 5.0, "price_cache_read": 0.1}


@pytest.fixture
def world(monkeypatch, tmp_path):
    """A service that gives these answers. Returns (run a job, what was sent)."""
    sent, queue = [], []

    class Service(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            sent.append({"path": self.path, "key": self.headers.get("Authorization"), "body": body})
            code, answer = queue.pop(0)
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    monkeypatch.setattr(others, "load_key", lambda service="": "secret" if service != "google" else None)
    monkeypatch.setattr(others, "address", lambda service, s: url)
    monkeypatch.setattr("pilot.agent.pick", lambda t, l: Route(True, "explain", "x", teach=True) if t.startswith("explain") else Route(True, "quick", "x"))

    def run(service, answers, task="click it", name="m"):
        queue[:] = [a if isinstance(a, tuple) else (200, a) for a in answers]
        s = Settings()
        for r in ROLES:
            s.choose(r, f"{service}:{name}", PRICE)
        run.ui, run.desk = FakeUi(), Desk()
        run.runner = Runner(lambda: pytest.fail("Claude was asked"), run.desk, FakeGate(), Ledger(tmp_path / "s.jsonl"), run.ui, s,
                            threading.Event(), local=object(), settle=0)
        return run.runner.run(task)
    yield run, sent
    srv.shutdown()


def chat(words="", *calls, **more):
    return {"choices": [{"message": {"role": "assistant", "content": words, **({"tool_calls": [
        {"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}} for i, (n, a) in enumerate(calls)]} if calls else {})},
        "finish_reason": "stop"}], "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "prompt_tokens_details": {"cached_tokens": 400}}, **more}


def responses(words="", *calls):
    out = [{"type": "reasoning", "id": "r1", "encrypted_content": "abc"}]
    out += [{"type": "function_call", "call_id": f"c{i}", "name": n, "arguments": json.dumps(a)} for i, (n, a) in enumerate(calls)]
    out += [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": words}]}] if words else []
    return {"status": "completed", "output": out, "usage": {"input_tokens": 1000, "output_tokens": 100, "input_tokens_details": {"cached_tokens": 400}}}


def local(words="", *calls):
    return {"message": {"role": "assistant", "content": words, "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in calls]},
            "done_reason": "stop", "prompt_eval_count": 1000, "eval_count": 100}


@pytest.mark.parametrize("service, say, path", [("openrouter", chat, "/chat/completions"), ("openai", responses, "/responses"), ("ollama", local, "/api/chat")])
def test_a_whole_job(world, service, say, path):
    run, sent = world
    out = run(service, [say("", ("left_click", {"x": 100, "y": 50}), ("type", {"text": "hi"})), say("All done.")])
    assert (out.status, out.text) == ("done", "All done.") and [s["path"] for s in sent] == [path] * 2
    assert ("click", ((200, 100), "left", 1, None)) in run.desk.did and ("type", ("hi", run.runner.stop.is_set)) in run.desk.did
    first, second = (s["body"] for s in sent)
    assert first["model"] == "m" and "aW1n" in json.dumps(first)  # it is shown the screen straight away
    names = [t.get("name") or t["function"]["name"] for t in first["tools"]]
    assert {"screenshot", "left_click", "open_app", "ask_user", "watch"} <= set(names) and len(names) == len(set(names))
    assert "in pixels" in json.dumps(first) and json.dumps(second).count("aW1n") == 2  # and what happened after it acted
    assert sent[0]["key"] == (None if service == "ollama" else "Bearer secret")
    assert run.runner.ledger.summary()["total"] == pytest.approx(0 if service == "ollama" else 2 * (600 * 1.0 + 400 * 0.1 + 100 * 5.0) / 1e6)
    if service == "openai":
        assert first["store"] is False and {"type": "reasoning", "id": "r1", "encrypted_content": "abc"} in second["input"]  # its thinking goes back to it
        assert [i["type"] for i in second["input"] if i.get("type", "").startswith("function")] == ["function_call", "function_call", "function_call_output", "function_call_output"]


def test_positions_on_a_scale_of_a_thousand(world):
    run, sent = world
    run("openrouter", [chat("", ("left_click", {"x": "[500, 500]"})), chat("ok")], name="qwen/qwen-9")
    assert ("click", ((1280, 720), "left", 1, None)) in run.desk.did and "0 to 1000" in json.dumps(sent[0]["body"])


def test_a_click_without_a_position_is_refused(world):
    run, sent = world
    run("openrouter", [chat("", ("left_click", {})), chat("ok")])
    assert not [d for d in run.desk.did if d[0] == "click"] and "Error: Bad coordinate" in json.dumps(sent[1]["body"])


@pytest.mark.parametrize("answer, part", [
    ((401, {"error": {"message": "bad"}}), "didn't accept your key"), ((402, {"error": {"message": "x"}}), "credits have run out"),
    ((429, [{"error": {"message": "slow down"}}]), "limiting requests"), ((400, {"error": {"message": "no such model"}}), "no such model"),
])
def test_errors_in_plain_words(world, answer, part):
    run, _ = world
    out = run("openrouter", [answer])
    assert out.status == "error" and part in out.text


def test_a_one_off_failure_is_tried_again(world):
    run, sent = world
    assert run("openrouter", [(500, {"error": "oops"}), chat("Done.")]).text == "Done." and len(sent) == 2


def test_no_key_yet(world):
    assert run_text(world, "google").startswith("Add your Google Gemini key")


def run_text(world, service):
    return world[0](service, []).text


def test_explaining_with_another_model(world):
    run, sent = world
    step = lambda words, last: ("draw_step", {"title": "Pulley", "surface": "board", "say": words, "shapes": [{"kind": "circle", "at": [100, 100, 50]}], "last": last})
    out = run("openai", [responses("", step("One wheel.", False), step("Half the force.", True))], task="explain a pulley")
    assert out.status == "done" and [x["say"] for k, x in run.ui.logs if k == "lesson"] == ["One wheel.", "Half the force."]
    assert out.lesson.model.id == "openai:m"


def test_small_models_get_less_to_read():
    pic = lambda n: {"type": "image", "source": {"data": n}}
    msgs = [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": str(i), "content": [{"type": "text", "text": "x" * 5000}, pic(str(i))]}]} for i in range(9)]
    out = others.flatten(msgs, pictures_kept=2, words_kept=100)
    assert [p for m in out for p in m.get("pictures", [])] == ["7", "8"] and len(out[0]["text"]) < 130 and len(out[-2]["text"]) == 5000


def test_moving_up_to_another_company(rig, monkeypatch):  # noqa: F811
    s = Settings()
    s.choose("bigger", "openai:x", PRICE)
    r, sent, _, ui, _ = rig([reply(use("escalate", computer=False, progress="stuck"))], settings=s)
    asked = []
    monkeypatch.setattr(others, "connect", lambda service, settings: asked.append(service) or (_ for _ in ()).throw(others.Problem("Add your OpenAI key on the Models page first.")))
    out = r.run("hard one")
    assert asked == ["openai"] and out.text.startswith("Add your OpenAI key") and len(sent) == 1


def test_prices():
    s = Settings()
    s.choose("quick", "openai:x", PRICE)
    u = type("U", (), dict(input_tokens=1000, output_tokens=1000, cache_read_input_tokens=0, cache_creation_input_tokens=0))
    assert cost_of("openai:x", u) == pytest.approx(0.006) and cost_of("ollama:anything", u) == 0
    assert cost_of("openai:never-seen", u) == cost_of("claude-fable-5", u)  # not knowing the price must never look cheap
    assert cost_of("claude-opus-5-20270101", u) == cost_of("claude-opus-5", u) != cost_of("claude-opus-5-6", u)
    assert find_model("claude-sonnet-6-1").label == "Sonnet 6.1"


def test_settings_survive_a_restart(tmp_path):
    p = tmp_path / "settings.json"
    s = Settings()
    s.choose("explain", "google:g", PRICE)
    s.save(p)
    from pilot import config
    config._others.clear()
    s = Settings.load(p)
    assert s.model("explain").label == "Test 1" and s.model("quick").id == "claude-haiku-5-5" and s.model("explain").role == "explain"
    p.write_text('{"models": {"quick": 5, "expert": ""}, "others": 3}')
    assert Settings.load(p).models == PRESETS["balanced"]


def test_lists(monkeypatch):
    pages = {"https://openrouter.ai/api/v1/models": {"data": [
        {"id": "openai/a", "name": "OpenAI: A", "supported_parameters": ["tools"], "architecture": {"input_modalities": ["image", "text"]}, "pricing": {"prompt": "0.000001", "completion": "0.000005"}},
        {"id": "openai/blind", "name": "B", "supported_parameters": ["tools"], "architecture": {"input_modalities": ["text"]}, "pricing": {}}]},
        "https://api.openai.com/v1/models": {"data": [{"id": "a"}, {"id": "embedding"}]}}
    monkeypatch.setattr(others, "_fetch", lambda url, key=None: pages[url])
    monkeypatch.setattr(others, "load_key", lambda service="": "k" if service == "openai" else None)
    prices = others.price_list()
    assert others.available("openai", Settings(), prices) == {"openai:a": {"label": "A", "price_in": 1.0, "price_out": 5.0, "price_cache_read": 1.0}}
    assert others.available("google", Settings(), prices) == {} == others.available("custom", Settings(), prices)


def test_free_models_go_on_at_the_limit(world, tmp_path):
    run, sent = world
    Ledger(tmp_path / "s.jsonl").add("claude-opus-5-6", 50.0)
    assert "limit is used up" in run("openrouter", [chat("Done.")]).text and sent == []
    assert run("ollama", [local("Done.")]).text == "Done."
