"""Hotkeys: recording any combination, refusing the ones that can't work, and using them."""
import types

import pytest

from app import hotkeys as K
from app.config import DEFAULTS


class Keys:
    """Presses keys on an engine, with a clock we control."""

    def __init__(self, monkeypatch, **settings):
        self.now = 100.0
        monkeypatch.setattr(K.time, "time", lambda: self.now)
        monkeypatch.setattr(K, "_mask_async", lambda: None)
        self.e = K.HotkeyEngine({**DEFAULTS, **settings})
        self.down = set()  # as Windows reports it: a key counts as down only after the hook has seen the press
        self.e._really_down = lambda t: any(K.tok_match(t, n) for n in self.down)
        self.got = []
        for name in ("started", "finished"):
            getattr(self.e, name).connect(lambda m, n=name: self.got.append(f"{n} {m}"))
        self.e.cancelled.connect(lambda quiet: self.got.append("tap" if quiet else "cancelled"))
        self.e.locked.connect(lambda: self.got.append("hands-free"))
        self.e.command_armed.connect(lambda: self.got.append("command"))
        self.e.paste_last.connect(lambda: self.got.append("paste last"))
        self.e.recorded.connect(lambda k: self.got.append(f"recorded {k}"))

    def __call__(self, moves, wait=0.02):
        """'+alt +c -c -alt': + is down, - is up. Returns which presses other apps would see."""
        seen = []
        for m in moves.split():
            self.now += wait
            name = m[1:].replace("_", " ")
            if self.e._on_event(types.SimpleNamespace(name=name, event_type="down" if m[0] == "+" else "up", scan_code=0)):
                seen.append(m)
            self.down.add(name) if m[0] == "+" else self.down.discard(name)
        return " ".join(seen)

    def take(self):
        out, self.got[:] = list(self.got), []
        return out


@pytest.fixture
def keys(monkeypatch):
    return lambda **s: Keys(monkeypatch, **s)


def test_defaults_still_work(keys):
    k = keys()
    assert k("+alt +c") == "+alt"  # apps never see the C
    k.now += 1
    assert k("-c -alt") == "-alt" and k.take() == ["started dictate", "finished dictate"]
    k("+alt +c -c +c -c -alt")
    assert k.take() == ["started dictate", "tap", "started dictate", "hands-free"]
    k("+alt +c -c -alt")
    assert k.take() == ["finished dictate"]
    k.now += 5
    for letter, mode in (("v", "agent"), ("x", "pilot")):
        k(f"+alt +{letter}")
        k.now += 1
        k(f"-{letter} -alt")
        assert k.take() == [f"started {mode}", f"finished {mode}"]
    k("+ctrl +alt +c")
    assert k.take() == ["started command"]
    k("+esc")
    assert k.take() == ["cancelled"]


def test_paste_last(keys):
    k = keys()
    assert k("+alt +shift +z -z -shift -alt") == "+alt +shift -shift -alt" and k.take() == ["paste last"]


@pytest.mark.parametrize("hotkey, press, let_go", [
    ("f8", "+f8", "-f8"), ("ctrl+shift+space", "+shift +ctrl +space", "-space -ctrl -shift"),
    ("windows+alt+j", "+left_windows +alt +j", "-j -alt -left_windows"), ("ctrl+windows", "+ctrl +left_windows", "-left_windows -ctrl"),
    ("right ctrl", "+right_ctrl", "-right_ctrl"), ("right alt", "+alt_gr", "-alt_gr"),
])
@pytest.mark.parametrize("which, mode", [("hotkey", "dictate"), ("pilot_hotkey", "pilot"), ("agent_hotkey", "agent")])
def test_any_combination_works_for_any_talking_key(keys, which, mode, hotkey, press, let_go):
    k = keys(**{which: hotkey})
    assert K.problem(which, hotkey, k.e.settings) is None
    k(press)
    k.now += 1
    k(let_go)
    assert k.take() == [f"started {mode}", f"finished {mode}"]
    k.now += 5
    k(press + " " + let_go + " " + press + " " + let_go)
    assert "hands-free" in k.take()


def test_other_shortcuts_are_left_alone(keys):
    k = keys(hotkey="f8", pilot_hotkey="ctrl+windows")
    assert k("+alt +shift +c -c -shift -alt") == "+alt +shift +c -c -shift -alt" and k.take() == []
    assert k("+shift +f8 -f8 -shift") == "+shift +f8 -f8 -shift" and k.take() == []  # Shift + F8 is a different shortcut
    k("+ctrl +left_windows +d")
    assert k.take() == ["started pilot", "tap"]  # Ctrl + Win + D is Windows' own, so step aside quietly


def test_command_mode_follows_the_dictation_key():
    want = {"alt+c": "ctrl", "ctrl+windows": "alt", "f8": "ctrl", "ctrl+alt+d": "shift", "right alt": "ctrl", "right ctrl": "alt"}
    for hotkey, extra in want.items():
        assert K.command_modifier({**DEFAULTS, "hotkey": hotkey}) == extra


@pytest.mark.parametrize("moves, want", [
    ("+ctrl +shift +k", "ctrl+shift+k"), ("+shift +alt +ctrl +f9", "ctrl+alt+shift+f9"), ("+f8", "f8"),
    ("+ctrl +left_windows -ctrl", "ctrl+windows"), ("+right_ctrl -right_ctrl", "right ctrl"), ("+alt_gr -alt_gr", "right alt"),
    ("+right_windows +space", "windows+space"), ("+ctrl +alt +page_up", "ctrl+alt+page up"), ("+esc", ""),
])
def test_recording(keys, moves, want):
    k = keys()
    k.e.record()
    assert k(moves) == ""  # nothing reaches Windows or other apps, so Alt + F4 or Win can't do anything by accident
    assert k.take() == [f"recorded {want}"]


def test_keys_still_held_after_recording_stay_hidden(keys):
    k = keys()
    k.e.record()
    k("+alt +c")
    assert k("+c -c -alt") == "" and k.take() == ["recorded alt+c"]  # and it doesn't start dictating
    k("+alt +c")
    assert k.take() == ["started dictate"]


def test_stopping_a_recording(keys):
    k = keys()
    k.e.record()
    k("+ctrl")
    k.e.record(False)
    assert k("-ctrl") == "" and k("+a -a") == "+a -a" and k.take() == []


@pytest.mark.parametrize("which, hotkey, part", [
    ("hotkey", "", "needs a hotkey"), ("hotkey", "c", "need C for typing"), ("hotkey", "shift+c", "for typing"),
    ("hotkey", "space", "for typing"), ("hotkey", "ctrl", "alone"), ("hotkey", "shift", "alone"), ("hotkey", "esc", "cancelling"),
    ("hotkey", "ctrl+c", "Murmur uses"), ("agent_hotkey", "ctrl+v", "Murmur uses"), ("hotkey", "windows+l", "locking"),
    ("agent_hotkey", "alt+x", "PC Pilot"), ("pilot_hotkey", "alt+c", "Dictation"), ("pilot_hotkey", "ctrl+alt+c", "Command mode"),
    ("hotkey", "alt+windows", None), ("pilot_hotkey", "ctrl+alt+p", "typing box"), ("paste_last_hotkey", "ctrl+windows", "letter"),
    ("agent_hotkey", "", None), ("paste_last_hotkey", "", None), ("hotkey", "ctrl+shift+c", None), ("hotkey", "caps lock", None),
    ("command_hotkey", "f9", None), ("command_hotkey", "", None), ("command_hotkey", "alt+c", "Dictation"), ("command_hotkey", "alt+x", "PC Pilot"),
])
def test_refusing_what_cannot_work(which, hotkey, part):
    why = K.problem(which, hotkey, DEFAULTS)
    assert why is None if part is None else part in why


def test_overlaps():
    s = {**DEFAULTS, "hotkey": "ctrl+windows"}
    assert "Dictation (Ctrl + Win)" in K.problem("pilot_hotkey", "ctrl+windows+x", s)  # Ctrl + Win would go off first
    assert "Dictation" in K.problem("pilot_hotkey", "ctrl+alt+windows", s)
    assert "already uses" in K.problem("hotkey", "alt+x", {**DEFAULTS, "pilot_hotkey": "ctrl+alt+x"})


def test_a_clash_in_saved_settings_turns_the_later_one_off(keys):
    k = keys(pilot_hotkey="alt+c")
    assert [b["kind"] for b in k.e.bindings] == ["dictate", "agent", "paste"]


def test_shift_does_not_change_the_key_name():
    ev = lambda **k: types.SimpleNamespace(**k)
    assert K.key_name(ev(name="!", scan_code=2)) == "1" and K.key_name(ev(name="C", scan_code=46)) == "c"
    assert K.key_name(ev(name="+", scan_code=78, is_keypad=True)) == "plus" and K.key_name(ev(name="Page Up", scan_code=73)) == "page up"


def test_command_mode_with_its_own_keys(keys):
    k = keys(command_hotkey="f9")
    k("+f9")
    k.now += 1
    k("-f9")
    assert k.take() == ["started command", "finished command"]
    k("+ctrl +alt +c")
    assert k.take() == []  # the old way is free for other apps now
    k("-c -alt -ctrl")
    k("+alt +c +ctrl")
    assert k.take() == ["started dictate"]


def test_command_mode_switched_off(keys):
    k = keys(command_hotkey="")
    k("+ctrl +alt +c")
    assert k.take() == [] and [b["kind"] for b in k.e.bindings] == ["dictate", "agent", "pilot", "paste"]


def test_what_command_mode_is_shown_as():
    for hotkey, want in {"alt+c": "ctrl+alt+c", "f8": "ctrl+f8", "ctrl+windows": "ctrl+windows+alt", "right ctrl": "ctrl+alt"}.items():
        assert K.shown("command_hotkey", {**DEFAULTS, "hotkey": hotkey}) == want
    assert K.shown("command_hotkey", {**DEFAULTS, "command_hotkey": "f9"}) == "f9"
    # with its own keys, it has to stay clear of dictation made only of modifiers, which would go off first
    assert "Dictation" in K.problem("command_hotkey", "ctrl+windows+alt+k", {**DEFAULTS, "hotkey": "ctrl+windows"})
