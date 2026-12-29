"""Whole background jobs: a pretend Claude, but the real hidden browser, page reading and safety checks."""
import zipfile

import pytest

from pilot import background
from pilot.browser import find_browser
from pilot.document import save_document
from test_agent import FakeUi, reply, results, rig, text, use  # noqa: F401
from test_browser import Site, ref, said, web  # noqa: F401

pytestmark = pytest.mark.skipif(not find_browser(), reason="no Chrome or Edge")


def step(name, id="t1", /, **inp):
    return {"type": "tool_use", "id": id, "name": name, "input": inp, "toolset_name": "browser"}


def end(words="Done."):
    return reply(text(words), stop="end_turn")


def kinds(result):
    return [c["type"] for c in result["content"]]


@pytest.mark.parametrize("words, yes", [
    ("in the background, check my email", True), ("find laptops while I play Minecraft", True), ("look it up without using my mouse", True),
    ("don't take over my screen, find flights", True), ("find flights while I'm doing homework", True), ("open spotify", False),
    ("explain the background of ww2", False), ("change my desktop background", False), ("while it loads, click ok", False),
])
def test_only_when_asked(words, yes):
    assert bool(background.ASKED.search(words)) == yes


def test_a_whole_job(rig, web, monkeypatch, tmp_path):
    monkeypatch.setattr(background, "save_document", lambda name, words: save_document(name, words, tmp_path))
    r, sent, desk, ui, gate = rig([
        reply(step("navigate", url=web.home + "/"), step("find", "t2", query="count button")),
        reply(step("left_click", target={"type": "coordinate", "x": 258, "y": 110}), step("get_page_text", "t2")),
        reply(use("save_document", computer=False, name="Bread", text="# Bread\n- rye")), end("Saved it.")], browser=web)
    out = r.run("in the background, save the bread list")
    assert (out.status, out.text) == ("done", "Saved it.")
    b = sent[0]["body"]
    assert b["tools"][0] == background.TOOLSET and "computer_toolset_20260801" not in str(b["tools"]) and "in the background" in b["system"][0]["text"]
    assert [t["name"] for t in b["tools"][1:]] == ["ask_to_sign_in", "save_document", "watch", "use_their_screen", "ask_user", "escalate"]
    opened, found = results(sent, 1)
    assert opened["toolset_name"] == "browser" and "Opened Shop" in opened["content"][0]["text"] and 'button "Count"' in found["content"][0]["text"]
    assert kinds(found) == ["text", "image", "browser_state"] and "image" not in kinds(opened)  # one look, after the last step
    clicked, page = results(sent, 2)
    assert clicked["content"][0]["text"] == "Clicked Count." and "Fresh bread daily." in page["content"][0]["text"]
    assert said(web) == "counted 1"
    saved = results(sent, 3)[0]
    assert "Saved as Bread.docx" in saved["content"][0]["text"] and "toolset_name" not in saved and kinds(saved) == ["text"]
    assert b"rye" in zipfile.ZipFile(tmp_path / "Bread.docx").read("word/document.xml")
    assert desk.did == [] and desk.shots == 0 and gate.asked == []  # the user's own screen was never touched, or even looked at
    assert ui.peeks >= 2 and ("do", "Clicking Count") in ui.logs


def test_risky_buttons_still_ask(rig, web):
    web.go(web.home + "/")
    buy = [reply(step("left_click", target=ref(web, "buy button")), step("screenshot", "t2")), end()]
    r, sent, desk, ui, _ = rig(buy, ui=FakeUi(approve="no"), browser=web)
    r.run("in the background, look at bread")
    first, second = results(sent, 1)
    assert '"Buy now" in Shop' in ui.reasons[0] and first["is_error"] and "declined" in first["content"] and "Not executed" in second["content"]
    assert said(web) == ""
    web.go(web.home + "/")
    r, sent, desk, ui, _ = rig([reply(step("left_click", target=ref(web, "buy button"))), end()], browser=web)
    r.run("buy bread in the background")
    assert said(web) == "bought"


def test_password_boxes_and_bad_addresses_are_refused(rig, web):
    web.go(web.home + "/")
    r, sent, _, ui, _ = rig([reply(step("form_input", target=ref(web, "password"), value="hunter2")),
                             reply(step("navigate", url="file:///C:/Windows/win.ini")), end()], browser=web)
    r.run("in the background, sign in")
    assert "password box" in results(sent, 1)[0]["content"] and "http" in results(sent, 2)[0]["content"] and ui.reasons == []


def test_forms_tabs_and_messages(rig, web):
    web.go(web.home + "/")
    r, sent, *_ = rig([
        reply(step("form_input", target=ref(web, "search textbox"), value="rye"), step("form_input", "t2", target=ref(web, "gift wrap"), value=True),
              step("left_click", "t3", target=ref(web, "ask button"))),
        reply(step("left_click", target=ref(web, "second page"))), reply(step("list_tabs")), end()], browser=web)
    r.run("fill it in, in the background")
    a, b, c = results(sent, 1)
    assert a["content"][0]["text"] == "Filled in." and b["content"][0]["text"] == "It is now checked." and "answered with Cancel" in c["content"][-2]["text"]
    state = results(sent, 2)[0]["content"][-1]
    new = [t for t in state["tabs"] if t.get("active")][0]
    assert new["title"] == "Two" and state["state_changes"] == [{"type": "tab_opened", "tab_id": new["tab_id"]}]
    assert kinds(results(sent, 3)[0]) == ["browser_state"]
    web.close_tab(new["tab_id"])


def test_signing_in_is_left_to_the_user(rig, web, monkeypatch):
    did = []
    monkeypatch.setattr(web, "sign_in", lambda url: did.append(url))
    monkeypatch.setattr(web, "signed_in", lambda: did.append("closed"))
    ui = FakeUi(reply="done")
    r, sent, *_ = rig([reply(use("ask_to_sign_in", computer=False, url=web.home + "/", site="Shop")), end()], ui=ui, browser=web)
    r.run("check my shop in the background")
    got = results(sent, 1)[0]
    assert did == [web.home + "/", "closed"] and ui.quiet and "The user replied: done" in got["content"][0]["text"] and "image" in kinds(got)


@pytest.mark.parametrize("answer", ["yes", "no"])
def test_it_asks_before_using_the_real_screen(rig, web, answer):
    ask = reply(use("use_their_screen", computer=False, reason="this needs Photoshop", progress="found the photo"))
    r, sent, desk, ui, _ = rig([ask, reply(use("screenshot")), end("Edited.")] if answer == "yes" else [ask], ui=FakeUi(approve=answer), browser=web)
    out = r.run("edit my photo in the background")
    assert "this needs Photoshop" in ui.reasons[0]
    if answer == "yes":
        assert out.text == "Edited." and ("take over", "") in ui.logs and desk.shots == 1
        assert sent[1]["body"]["tools"][0] == {"type": "computer_toolset_20260801"} and "found the photo" in sent[1]["body"]["messages"][0]["content"]
    else:
        assert "I stopped there" in out.text and desk.shots == 0 and len(sent) == 1


def test_ordinary_jobs_are_not_affected(rig, web):
    r, sent, desk, *_ = rig([reply(use("screenshot")), end()], browser=web)
    r.run("open spotify")
    assert sent[0]["body"]["tools"][0] == {"type": "computer_toolset_20260801"} and desk.shots == 1


def test_documents_never_replace_a_file(tmp_path):
    a, b = save_document("My: list?.docx", "one", tmp_path), save_document("My list", "two", tmp_path)
    assert (a.name, b.name) == ("My list.docx", "My list (2).docx") and save_document("..\\..\\con", "x", tmp_path).parent == tmp_path
