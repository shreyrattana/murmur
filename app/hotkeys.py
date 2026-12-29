"""Global hotkeys. Each one can be any combination the user records in Settings.

Defaults:
  hold Alt + C ............ dictate; let go to paste
  Alt + double-tap C ...... hands-free dictation; press Alt + C again to stop and paste
  Ctrl + Alt + C .......... command mode on the selected text (unless it's changed, the dictation keys plus one more)
  hold Alt + V ............ agent: say what to do, let go and Murmur does it
  hold Alt + X ............ PC Pilot: say what to do, let go and Claude does it on screen
  Alt + Shift + Z ......... paste the last dictation again
  Esc ..................... cancel
Double-tapping works for all three talking keys. The last key (C, V, X) is swallowed, so apps never see it.

Keys made only of modifiers (e.g. Ctrl + Win) also work: hold to talk, double-tap or add Space for hands-free.
Modes sent with started/finished: "dictate", "command", "agent", "pilot".
"""
import ctypes
import os
import threading
import time

import keyboard
from PySide6.QtCore import QObject, Signal

from . import system
from .config import log

user32 = ctypes.windll.user32
TAP_S = 0.28
DOUBLE_TAP_S = 0.45
DEBUG = bool(os.environ.get("MURMUR_DEBUG_KEYS"))

PLAIN = ("ctrl", "windows", "alt", "shift")
SIDED = {"right ctrl": "ctrl", "right alt": "alt"}  # these can be a hotkey all by themselves
MODS = {*PLAIN, *SIDED}
KINDS = {"hotkey": "Dictation", "command_hotkey": "Command mode", "agent_hotkey": "Assistant", "pilot_hotkey": "PC Pilot", "paste_last_hotkey": "Paste last"}
AUTO = "auto"  # for command mode: whatever dictation uses, plus one more key
# Keys that are fine on their own, because nobody types with them.
ALONE = {*(f"f{i}" for i in range(1, 25)), "insert", "pause", "scroll lock", "caps lock", "menu", "print screen"}
TAKEN = {"ctrl+c": "Murmur uses Ctrl + C itself, to read selected text.", "ctrl+v": "Murmur uses Ctrl + V itself, to paste.",
         "ctrl+alt+q": "Ctrl + Alt + Q always stops PC Pilot.", "ctrl+alt+p": "Ctrl + Alt + P always opens PC Pilot's typing box.",
         "windows+l": "Windows keeps that one for locking the PC.", "ctrl+alt+delete": "Windows keeps that one for itself."}
VK_FOR = {"ctrl": (0x11,), "shift": (0x10,), "alt": (0x12,), "windows": (0x5B, 0x5C),
          "right ctrl": (0xA3,), "right alt": (0xA5,)}


def tok_match(tok, name):
    if tok == name:
        return True
    if tok in ("ctrl", "shift", "windows"):
        return name in (tok, "left " + tok, "right " + tok)
    if tok == "alt":
        return name in ("alt", "left alt", "right alt", "alt gr")
    if tok == "right alt":
        return name in ("right alt", "alt gr")
    return False


def parse(hotkey):
    toks = [t.strip().lower() for t in (hotkey or "").split("+") if t.strip()]
    if toks and toks[-1] not in MODS:
        return toks[:-1], toks[-1]
    return toks, None


def join(mods, trigger=None):
    """Held keys and a last key -> "ctrl+alt+c", always in the same order."""
    order = PLAIN + tuple(SIDED)
    return "+".join(sorted(mods, key=order.index) + ([trigger] if trigger else []))


def pretty(tok):
    return {"windows": "Win", "page up": "Page Up", "page down": "Page Down"}.get(tok) or \
        (tok.upper() if len(tok) == 1 else tok.title())


def keys_of(hotkey):
    return [pretty(t.strip()) for t in (hotkey or "").split("+") if t.strip()]


def said(hotkey):
    return " + ".join(keys_of(hotkey))


def _plain(mods):
    return {SIDED.get(m, m) for m in mods}


def command_modifier(settings):
    """The extra key that turns dictation into command mode: one the dictation hotkey doesn't use."""
    used, wish = _plain(parse(settings["hotkey"])[0]), settings["command_modifier"]
    if wish in PLAIN and wish not in used:
        return wish
    return next(m for m in ("ctrl", "alt", "shift", "windows") if m not in used or m == "windows")


def shown(which, settings):
    """The keys a setting really stands for."""
    keys = settings[which]
    if which == "command_hotkey" and keys == AUTO:
        mods, trig = parse(settings["hotkey"])
        return join({*_generic(mods), command_modifier(settings)}, trig)
    return keys or ""


def _generic(mods):
    """Right Ctrl on its own is a hotkey, but with another key it doesn't matter which side."""
    return [SIDED.get(m, m) for m in mods]


def _clash(a, b):
    """Would pressing one of these also set off the other?"""
    (am, at), (bm, bt) = parse(a), parse(b)
    if at and bt:
        return at == bt and _plain(am) == _plain(bm)
    if at or bt:
        am, bm = (bm, am) if at else (am, bm)  # am: the one without a last key, which would go off first
        return set(am) <= set(bm)
    return set(am) <= set(bm) or set(bm) <= set(am)


def problem(which, hotkey, settings):
    """Why this can't be the hotkey for `which`, in plain words, or None if it's fine."""
    mods, trig = parse(hotkey)
    if not mods and not trig:
        return None if which != "hotkey" else "Dictation needs a hotkey."
    if join(_plain(mods), trig) in TAKEN:
        return TAKEN[join(_plain(mods), trig)]
    if trig == "esc":
        return "Esc is for cancelling."
    if trig and trig not in ALONE and not _plain(mods) - {"shift"}:
        return f"You need {pretty(trig)} for typing. Add Ctrl, Alt or Win, or use a key like F8."
    if not trig and which == "paste_last_hotkey":
        return "This one needs a letter, number or F key too."
    if not trig and len(mods) == 1 and mods[0] not in SIDED:
        return f"{pretty(mods[0])} alone is part of too many other shortcuts. Add another key, or use Right Ctrl or Right Alt."
    new = {**{k: settings[k] for k in ("command_modifier", *KINDS)}, which: hotkey}
    own = new["command_hotkey"] == AUTO  # command mode is dictation plus one more key, so those two belong together
    keys = {k: shown(k, new) for k in KINDS}
    for k in KINDS:
        if k != which and keys[k] and _clash(hotkey, keys[k]) and not (own and {k, which} == {"hotkey", "command_hotkey"}):
            return f"That clashes with {KINDS[k]} ({said(keys[k])})."
    if which == "hotkey" and own:
        for k in KINDS:
            if k not in ("hotkey", "command_hotkey") and keys[k] and _clash(keys["command_hotkey"], keys[k]):
                return f"Command mode would become {said(keys['command_hotkey'])}, which {KINDS[k]} already uses."
    return None


def key_name(e):
    """The key itself, whatever Shift would make it type: Shift + 1 is "1", not "!"."""
    name = (e.name or "").lower()
    if len(name) == 1 and not getattr(e, "is_keypad", False):
        base = user32.MapVirtualKeyW(user32.MapVirtualKeyW(e.scan_code, 3), 2) & 0xFFFF
        if base > 32:
            name = chr(base).lower()
    return "plus" if name == "+" else name


def _mask_async():
    threading.Thread(target=system.mask_menu_key, daemon=True).start()


class HotkeyEngine(QObject):
    started = Signal(str)
    finished = Signal(str)
    cancelled = Signal(bool)   # True = silent (a quick tap)
    locked = Signal()
    command_armed = Signal()
    paste_last = Signal()
    esc_tap = Signal()
    recording = Signal(str)  # what is held so far, while a new hotkey is being recorded
    recorded = Signal(str)   # the finished combination, or "" if it was cancelled

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.pressed = set()
        self.fresh = ""           # the key going down right now
        self.state = "idle"
        self.mode = "dictate"
        self.active = None        # binding in use
        self.t_start = 0.0
        self.last_tap = (0.0, None)
        self.enabled = True
        self.swallow = None       # trigger key being swallowed until it's released
        self._rec = None          # set while recording a new hotkey
        self._drain = set()       # keys of a recorded hotkey that are still down, and that apps shouldn't see
        self.reload()

    def reload(self):
        self.bindings = []
        own = self.settings["command_hotkey"]  # if it's automatic, it is part of dictation instead of a hotkey of its own
        for key, kind in (("hotkey", "dictate"), ("command_hotkey", "command"), ("agent_hotkey", "agent"), ("pilot_hotkey", "pilot"),
                          ("paste_last_hotkey", "paste")):
            if key == "command_hotkey" and own == AUTO:
                continue
            mods, trig = parse(self.settings[key])
            if not mods and not trig:
                continue
            if any(_clash(self.settings[key], b["keys"]) for b in self.bindings):
                log.warning("%s (%s) is already used, so it is off", KINDS[key], self.settings[key])
                continue
            self.bindings.append({"kind": kind, "mods": mods, "trigger": trig, "keys": self.settings[key]})
        self.cmd_mod = command_modifier(self.settings) if own == AUTO else None
        self.state = "idle"
        log.info("hotkeys: %s, command modifier %s", {b["kind"]: b["keys"] for b in self.bindings}, self.cmd_mod)

    def install(self):
        keyboard.hook(self._on_event, suppress=True)

    def uninstall(self):
        try:
            keyboard.unhook_all()
        except Exception:
            pass

    def reset(self):
        self.state = "idle"

    def record(self, on=True):
        """Listen for a new hotkey. Nothing pressed meanwhile reaches other apps. Ends with the `recorded` signal."""
        if on:
            self.reset()
            self._rec = {"held": {}, "most": {}, "down": set()}
        elif self._rec is not None:
            self._drain, self._rec = self._rec["down"], None

    def start_hands_free(self):
        """The Start button: the same as double-tapping the dictation key."""
        if self.state == "idle" and self.enabled:
            self._start(self.bindings[0], time.time(), locked=True)

    # ------------------------------------------------------------- helpers
    def _really_down(self, tok):
        vks = VK_FOR.get(tok)
        return True if not vks else any(user32.GetAsyncKeyState(v) & 0x8000 for v in vks)

    def _held(self, tok):
        if tok is None:
            return False
        # Windows counts the key being pressed right now as down only after this hook returns.
        return any(tok_match(tok, n) for n in self.pressed) and (tok_match(tok, self.fresh) or self._really_down(tok))

    def _fits(self, b):
        """All of its modifiers are down, and no others. Dictation may have one more, for command mode."""
        if not all(self._held(m) for m in b["mods"]):
            return False
        spare = set(PLAIN) - _plain(b["mods"]) - ({self.cmd_mod} if b["kind"] == "dictate" else set())
        return not any(self._held(m) for m in spare)

    def _end_ptt(self, now):
        dur = now - self.t_start
        self.state = "idle"
        if dur < TAP_S and self.mode != "command":
            self.last_tap = (now, self.active["kind"])
            self.cancelled.emit(True)
        else:
            self.finished.emit(self.mode)

    def _start(self, binding, now, locked=False):
        self.active = binding
        self.mode = binding["kind"]
        if self.mode == "dictate" and self._held(self.cmd_mod) and self.cmd_mod not in binding["mods"]:
            self.mode = "command"
        self.t_start = now
        self.state = "locked" if locked else "ptt"
        self.started.emit(self.mode)
        if locked:
            self.locked.emit()

    # ------------------------------------------------------------- hook (runs on the hook thread: keep it fast)
    def _on_event(self, e):
        try:
            name = key_name(e)
            if DEBUG:
                log.info("key %s %s (sc=%s) state=%s", e.event_type, name, e.scan_code, self.state)
            if not name or name == "unknown":
                return True
            down = e.event_type == "down"
            now = time.time()
            if name in self._drain:
                if not down:
                    self._drain.discard(name)
                return False
            if self._rec is not None:
                return self._record(name, down)
            is_new = name not in self.pressed
            self.fresh = name if down else ""
            r = self._trigger_style(name, down, now)
            if r is not None:
                return r
            for b in self.bindings:
                if not b["trigger"]:
                    self._combo_style(b, name, down, is_new, now)
            return True
        except Exception:
            log.exception("hotkey hook")
            return True

    def _record(self, name, down):
        r = self._rec
        mod = next((m for m in PLAIN if tok_match(m, name)), None)
        if down:
            if name in r["down"]:  # auto-repeat
                return False
            r["down"].add(name)
            if mod:
                r["held"][name] = mod
                r["most"] = dict(r["held"])
                self.recording.emit(join(set(r["held"].values())))
            else:
                self._recorded("" if name == "esc" and not r["held"] else join(set(r["held"].values()), name))
            return False
        if name not in r["down"]:
            return True  # it was already down before we started
        r["down"].discard(name)
        if mod:  # let go without a last key, so the hotkey is the modifiers themselves
            most = r["most"]
            right = {"alt gr": "right alt"}.get(name, name)
            self._recorded(right if len(most) == 1 and right in SIDED else join(set(most.values())))
        return False

    def _recorded(self, hotkey):
        self.record(False)
        self.recorded.emit(hotkey)

    def _trigger_style(self, name, down, now):
        """Returns True/False when it handled the key, None to let other logic see it."""
        if down:
            if name == "esc" and name not in self.pressed and self.state == "idle":
                self.esc_tap.emit()
            self.pressed.add(name)
            if self.swallow == name:          # key auto-repeat while held
                return False
            b = next((b for b in self.bindings if b["trigger"] == name and self._fits(b)), None)
            if b and self.enabled:
                self.swallow = name
                if b["kind"] == "paste":
                    if self.state == "idle":
                        self.paste_last.emit()
                    return False
                _mask_async()  # stops Alt from opening the app's menu bar
                if self.state == "idle":
                    t, kind = self.last_tap
                    double = now - t < DOUBLE_TAP_S and kind == b["kind"] and not (kind == "dictate" and self._held(self.cmd_mod))
                    self.last_tap = (0.0, None)
                    self._start(b, now, locked=double)
                elif self.state == "locked" and self.active and self.active["kind"] == b["kind"]:
                    self.state = "idle"
                    self.finished.emit(self.mode)
                return False
            if self.state in ("ptt", "locked") and name == "esc" and self.active and self.active["trigger"]:
                self.state = "idle"
                self.cancelled.emit(False)
                return False
            if (self.state == "ptt" and self.mode == "dictate" and self.active and self.active["trigger"]
                    and tok_match(self.cmd_mod, name)):
                self.mode = "command"
                self.command_armed.emit()
            return None
        # key up
        self.pressed.discard(name)
        if self.swallow == name:
            self.swallow = None
            if self.state == "ptt" and self.active and self.active["trigger"] == name:
                self._end_ptt(now)
            return False
        if (self.state == "ptt" and self.active and self.active["trigger"]
                and any(tok_match(m, name) for m in self.active["mods"])):
            self._end_ptt(now)  # let go of Alt before the letter
            return True
        return None

    def _combo_style(self, combo, name, down, is_new, now):
        mods = combo["mods"]
        is_mod = any(tok_match(m, name) for m in mods)
        if self.active is not combo and self.state != "idle":
            return
        if down:
            if not self.enabled:
                return
            combo_down = self._fits(combo)
            if self.state == "idle":
                if is_new and is_mod and combo_down:
                    _mask_async()
                    self._start(combo, now)
            elif self.state == "ptt":
                if not is_new or is_mod:
                    return
                if name == "space":
                    self.state = "locked"
                    self.locked.emit()
                elif combo["kind"] == "dictate" and tok_match(self.cmd_mod, name):
                    if self.mode != "command":
                        self.mode = "command"
                        _mask_async()
                        self.command_armed.emit()
                elif name == "esc":
                    self.state = "idle"
                    self.cancelled.emit(False)
                else:  # another shortcut, e.g. Ctrl+Win+D
                    self.state = "idle"
                    self.cancelled.emit(True)
            elif self.state == "locked":
                if name == "esc":
                    self.state = "idle"
                    self.cancelled.emit(False)
                elif is_new and is_mod and combo_down:
                    self.state = "idle"
                    _mask_async()
                    self.finished.emit(self.mode)
        elif self.state == "ptt" and is_mod:
            t, kind = self.last_tap
            if now - self.t_start < TAP_S and self.mode != "command" and kind == combo["kind"] and now - t < DOUBLE_TAP_S + TAP_S:
                self.state = "locked"
                self.last_tap = (0.0, None)
                self.locked.emit()
            else:
                self._end_ptt(now)
