"""The Models page, without the internet, Ollama or any keys."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton

from app import getting, hub as H, modelpage as M
from pilot import others
from pilot.config import CATALOGUE, PRESETS, find_model
from test_hub import hub, qt, spin, texts  # noqa: F401

GEMINI = {"google:gemini-9": {"label": "Gemini 9", "price_in": 3.0, "price_out": 15.0, "price_cache_read": 0.3}}
LOCAL = {"qwen2.5:7b-instruct": {"completion", "tools"}, "qwen3.5:4b": {"completion", "tools", "vision"}, "plain": {"completion"}}


@pytest.fixture
def page(hub, monkeypatch):  # noqa: F811
    monkeypatch.setattr(getting, "nvidia_gb", lambda: 12)
    hub.ctl.keys.add("")
    hub.open_page(H.MODELS)
    p = hub.stack.currentWidget().models
    p.widget = hub.stack.currentWidget()
    return p


def test_ready_made_setups(page):
    assert page.cards["balanced"].isChecked() and page.buttons["quick"].text() == "Haiku 5.5  ·  under 1¢ for 10 steps"
    page.cards["best"].click()
    assert page.s.models == PRESETS["best"] and page.cards["best"].isChecked() and page.buttons["all"].text() == "Opus 5.6"
    assert "keeps what is sent to Opus 5.6 for 30 days" in page.note.text() and "saved models" in page.ctl.did
    page.choose("all", "claude-opus-5-5")  # one model for everything
    assert set(page.s.models.values()) == {"claude-opus-5-5"} and not any(b.isChecked() for b in page.cards.values()) and "30 days" not in page.note.text()
    page.choose("quick", "claude-haiku-5-5")
    assert page.buttons["all"].text() == "Choose…" and page.s.stronger("quick") == "bigger" and page.s.stronger("bigger") is None


def test_other_companies(page):
    page._listed(GEMINI, LOCAL)
    names = {o[0]: o for o in page.options()}
    assert set(CATALOGUE) <= set(names) and names["google:gemini-9"][2:] == ("Google Gemini", "about 21¢ for 10 steps")
    page.choose("explain", "google:gemini-9")
    assert "Add a key for Google Gemini" in page.note.text() and page.note.objectName() == "warnnote" and "tested mostly with Claude" in page.note.text()
    assert find_model("google:gemini-9").price_out == 15 and page.s.others["google:gemini-9"]["label"] == "Gemini 9"
    page.ctl.keys.add("google")
    page.show()
    assert "Add a key" not in page.note.text() and "✓ Google Gemini" in texts(page.widget)
    page.preset("balanced")
    assert page.s.others == {}


def test_adding_and_removing_keys(page, monkeypatch):
    monkeypatch.setattr(others, "check_key", lambda service, key, url="": None if key == "good" or url else "The service didn't accept that key.")
    page.company.setCurrentIndex(page.company.findData("openai"))
    page.key.setText("bad")
    page.add.click()
    assert spin(3, lambda: "didn't accept" in page.key_note.text()) and "openai" not in page.ctl.keys
    page.key.setText(" good ")
    page.add.click()
    assert spin(3, lambda: "openai" in page.ctl.keys) and page.key.text() == "" and "✓ OpenAI" in texts(page.widget)
    page.company.setCurrentIndex(page.company.findData("custom"))
    assert page.url.isVisibleTo(page.widget)
    page.url.setText("http://localhost:1234/v1")
    page.add.click()
    assert spin(3, lambda: page.s.custom_url == "http://localhost:1234/v1")
    answers = [M.QMessageBox.Cancel, M.QMessageBox.Yes]
    monkeypatch.setattr(M.QMessageBox, "question", lambda *a: answers.pop(0))
    page.remove_key("openai", "OpenAI")
    assert "openai" in page.ctl.keys
    page.remove_key("openai", "OpenAI")
    assert "openai" not in page.ctl.keys


def test_models_on_this_pc(page):
    page._listed({}, LOCAL)
    looks = page.combos["free_model"]
    assert [looks.itemData(i) for i in range(looks.count())] == ["qwen2.5:7b-instruct", "qwen3.5:4b", "qwen3.5:9b", "qwen3.5:27b", ""]
    assert page.getters["free_model"].isVisibleTo(page.widget) and page.getters["free_model"].button.text() == "Download qwen3.5:9b (6.6 GB)"
    looks.setCurrentIndex(looks.findData("qwen3.5:4b"))
    page.pick_local("free_model")
    assert page.s.free_model == "qwen3.5:4b" and not page.getters["free_model"].isVisibleTo(page.widget)
    looks.setCurrentIndex(looks.findData(""))
    page.pick_local("free_model")
    assert page.s.use_free_model is False and page.s.free_model == "qwen3.5:4b"
    sorting = page.combos["local_model"]
    sorting.setCurrentIndex(sorting.findData(""))
    page.pick_local("local_model")
    assert page.s.local_model == ""


@pytest.mark.parametrize("memory, clean, look", [(0, "qwen2.5:3b-instruct", None), (6, "qwen2.5:3b-instruct", "qwen3.5:4b"), (8, "qwen2.5:7b-instruct", "qwen3.5:4b"),
                                                 (12, "qwen2.5:7b-instruct", "qwen3.5:9b"), (24, "qwen2.5:14b-instruct", "qwen3.5:27b")])
def test_suggestions_by_graphics_card(page, memory, clean, look):
    page._listed({}, LOCAL)
    page.memory = memory
    page.suggest.click()
    assert page.hub.settings["ollama_model"] == clean and page.s.use_free_model == bool(look) and (not look or page.s.free_model == look)


def test_searching_the_list(page):
    page._listed(GEMINI, LOCAL)
    d = M.Picker(page.hub, "Quick jobs", page.options(), "claude-haiku-5-5")
    assert d.chosen() == "claude-haiku-5-5"
    d.search.setText("google gem")
    assert d.chosen() == "google:gemini-9" and sum(not d.list.item(i).isHidden() for i in range(d.list.count())) == 1
    d.search.setText("zzz")
    assert d.chosen() is None


def test_settings_page_leads_here(hub):  # noqa: F811
    hub.open_page(5)
    next(b for b in hub.stack.currentWidget().findChildren(QPushButton) if b.text() == "Choose models").click()
    assert hub.stack.currentIndex() == H.MODELS and hub.nav.checkedId() == H.MODELS
