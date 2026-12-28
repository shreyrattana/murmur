"""Global hotkeys.

Default bindings:
  hold Alt + C ............ dictate; let go to paste
  Alt + double-tap C ...... hands-free dictation; press Alt + C again to stop and paste
  Ctrl + Alt + C .......... command mode on the selected text
  hold Alt + V ............ agent: say what to do, let go and Murmur does it
  Alt + double-tap V ...... hands-free agent; Alt + V again to stop
  hold Alt + X ............ PC Pilot: say what to do, let go and Claude does it on screen
  Alt + double-tap X ...... the same, hands-free
  Esc ..................... cancel
Trigger keys (C, V, X) are swallowed while used as hotkeys, so apps never see them.

A modifier-only dictation hotkey (e.g. Ctrl + Win) also works: hold to talk, double-tap or add Space for hands-free.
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

MODS = {"ctrl", "shift", "alt", "windows", "right ctrl", "right alt"}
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

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.pressed = set()
        self.state = "idle"
        self.mode = "dictate"
        self.active = None        # binding in use
        self.t_start = 0.0
        self.last_tap = (0.0, None)
        self.enabled = True
        self.swallow = None       # trigger key being swallowed until it's released
        self.reload()

    def reload(self):
        mods, trig = parse(self.settings["hotkey"])
        self.bindings = [{"kind": "dictate", "mods": mods, "trigger": trig}]
        amods, atrig = parse(self.settings["agent_hotkey"])
        if atrig:
            self.bindings.append({"kind": "agent", "mods": amods, "trigger": atrig})
        pmods, ptrig = parse(self.settings["pilot_hotkey"])
        if ptrig and any(b["trigger"] == ptrig and set(b["mods"]) == set(pmods) for b in self.bindings):
            log.warning("PC Pilot key %s is already used, so it is off", self.settings["pilot_hotkey"])
        elif ptrig and pmods:
            self.bindings.append({"kind": "pilot", "mods": pmods, "trigger": ptrig})
        self.combo = None if trig else self.bindings[0]  # modifier-only dictation key
        cm = self.settings["command_modifier"]
        if cm in ("auto", None, "") or cm in mods:
            cm = "ctrl" if "alt" in mods else "alt"
        self.cmd_mod = cm
        self.state = "idle"
        log.info("hotkeys: %s, command modifier %s", self.bindings, self.cmd_mod)

    def install(self):
        keyboard.hook(self._on_event, suppress=True)
        try:
            keyboard.add_hotkey(self.settings["paste_last_hotkey"], lambda: self.paste_last.emit())
        except Exception:
            log.exception("paste-last hotkey")

    def uninstall(self):
        try:
            keyboard.unhook_all()
        except Exception:
            pass

    def reset(self):
        self.state = "idle"

    def start_hands_free(self):
        """The Start button: the same as double-tapping the dictation key."""
        if self.state == "idle" and self.enabled:
            self._start(self.bindings[0], time.time(), locked=True)

    # ------------------------------------------------------------- helpers
    def _really_down(self, tok):
        vks = VK_FOR.get(tok)
        return True if not vks else any(user32.GetAsyncKeyState(v) & 0x8000 for v in vks)

    def _held(self, tok):
        return any(tok_match(tok, n) for n in self.pressed) and self._really_down(tok)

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
            name = (e.name or "").lower()
            if DEBUG:
                log.info("key %s %s (sc=%s) state=%s", e.event_type, name, e.scan_code, self.state)
            if not name or name == "unknown":
                return True
            down = e.event_type == "down"
            now = time.time()
            r = self._trigger_style(name, down, now)
            if r is not None:
                return r
            if self.combo is not None:
                self._combo_style(name, down, now)
            return True
        except Exception:
            log.exception("hotkey hook")
            return True

    def _trigger_style(self, name, down, now):
        """Returns True/False when it handled the key, None to let other logic see it."""
        if down:
            if name == "esc" and name not in self.pressed and self.state == "idle":
                self.esc_tap.emit()
            self.pressed.add(name)
            if self.swallow == name:          # key auto-repeat while held
                return False
            b = next((b for b in self.bindings if b["trigger"] == name and b["mods"]
                      and all(self._held(m) for m in b["mods"])), None)
            if b and self.enabled:
                self.swallow = name
                _mask_async()  # stops Alt from opening the app's menu bar
                if self.state == "idle":
                    t, kind = self.last_tap
                    double = now - t < DOUBLE_TAP_S and kind == b["kind"] and not self._held(self.cmd_mod)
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

    def _combo_style(self, name, down, now):
        mods = self.combo["mods"]
        is_mod = any(tok_match(m, name) for m in mods)
        if self.active is not None and self.active is not self.combo and self.state != "idle":
            return
        if down:
            is_new = name not in self.pressed
            self.pressed.add(name)
            if not self.enabled:
                return
            combo_down = all(self._held(t) for t in mods)
            if self.state == "idle":
                if is_new and is_mod and combo_down:
                    _mask_async()
                    self._start(self.combo, now)
            elif self.state == "ptt":
                if not is_new or is_mod:
                    return
                if name == "space":
                    self.state = "locked"
                    self.locked.emit()
                elif tok_match(self.cmd_mod, name):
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
        else:
            self.pressed.discard(name)
            if self.state == "ptt" and is_mod:
                dur = now - self.t_start
                t, _ = self.last_tap
                if dur < TAP_S and self.mode != "command" and now - t < DOUBLE_TAP_S + TAP_S:
                    self.state = "locked"
                    self.last_tap = (0.0, None)
                    self.locked.emit()
                else:
                    self._end_ptt(now)
