"""Decides, in code, which actions need the user's OK. The model has no say in this.

It looks up the real button under the cursor through Windows' accessibility information, so "Send" or "Buy" is
caught even if the model never mentions it.
"""
from __future__ import annotations

import ctypes
import os
import re
import asyncio
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from ctypes import wintypes
from dataclasses import dataclass
from urllib.parse import urlsplit

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

RISKY = re.compile(
    r"\b(send|submit|post|publish|tweet|reply|buy|purchase|order|pay|payment|checkout|check out|subscribe|donate|"
    r"transfer|withdraw|deposit|trade|sell|bid|book|reserve|delete|remove|erase|discard|don'?t save|uninstall|format|"
    r"reset|wipe|empty|clear|confirm|accept|agree|allow|approve|authori[sz]e|grant|install|run anyway|sign up|register|"
    r"create account|join|invite|share|call|cancel subscription|cancel plan|deactivate|close account|merge|deploy|yes|"
    r"continue with|log ?out|sign ?out|overwrite|replace|turn off|disable)\b", re.I)
CHAT = re.compile(r"slack|discord|teams|whatsapp|telegram|messenger|signal|instagram|gmail|outlook|mail|reddit|"
                  r"twitter|linkedin|imessage|messages|snapchat|\bx\b|tiktok|facebook|chatgpt|claude|comment", re.I)
TERMINALS = {"windowsterminal.exe", "wt.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe",
             "openconsole.exe", "wsl.exe", "bash.exe", "mintty.exe", "python.exe", "powershell_ise.exe"}
OFF_LIMITS = {"1password.exe", "bitwarden.exe", "keepass.exe", "keepassxc.exe", "lastpass.exe", "dashlane.exe",
              "protonpass.exe", "sechealthui.exe", "regedit.exe", "consent.exe", "credentialuibroker.exe"}
RISKY_APPS = re.compile(r"terminal|powershell|command prompt|registry|cmd|wsl|kali|bash|run\b|disk management|"
                        r"computer management|services|group policy|task scheduler", re.I)
SECRET = re.compile(r"sk-[\w-]{12,}|gh[pousr]_\w{16,}|github_pat_\w{16,}|AKIA[0-9A-Z]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY")
VAGUE_TYPES = {"DocumentControl", "PaneControl", "WindowControl", "GroupControl", "CustomControl", "Unknown"}


# Windows where a wrong click could cost something, so an unnamed spot there is worth a question.
DELICATE = re.compile(r"\b(bank|banking|paypal|venmo|cash app|zelle|checkout|cart|payment|billing|wallet|coinbase|binance|"
                      r"kraken|robinhood|fidelity|schwab|etrade|webull|crypto|brokerage|tax|taxes|admin)\b", re.I)


@dataclass
class Target:
    """What is under the cursor, or has the keyboard."""
    name: str = ""
    kind: str = "Unknown"
    app: str = ""
    title: str = ""
    pid: int = 0
    password: bool = False


@dataclass
class Verdict:
    action: str  # "allow", "ask" or "block"
    reason: str = ""
    app_key: str = ""  # set when "allow in this app for this task" is a fair choice


ALLOW = Verdict("allow")


def looks_like_card(text: str) -> bool:
    for m in re.finditer(r"(?:\d[ -]?){13,19}", text):
        d = [int(c) for c in m.group() if c.isdigit()]
        if 13 <= len(d) <= 19:
            s = sum(x if i % 2 == 0 else (x * 2 - 9 if x > 4 else x * 2) for i, x in enumerate(reversed(d)))
            if s % 10 == 0:
                return True
    return False


# --- Looking things up in Windows -----------------------------------------------------------------------------
def _process_name(pid: int) -> str:
    h = kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return os.path.basename(buf.value) if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        kernel32.CloseHandle(h)


user32.WindowFromPoint.argtypes = (wintypes.POINT,)
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
user32.GetAncestor.restype = wintypes.HWND
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD))


def _window(hwnd) -> Target:
    root = user32.GetAncestor(hwnd, 2) or hwnd
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(root, ctypes.byref(pid))
    buf = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(root, buf, 300)
    return Target(app=_process_name(pid.value), title=buf.value, pid=pid.value)


class Inspector:
    """Reads names of on-screen controls. Slow or silent apps give an unnamed target, never a hang."""

    def __init__(self, timeout: float = 2.5):
        self.timeout = timeout
        self._pool = self._new_pool()

    @staticmethod
    def _new_pool() -> ThreadPoolExecutor:
        def init():
            import pythoncom
            pythoncom.CoInitializeEx(pythoncom.COINIT_MULTITHREADED)
        return ThreadPoolExecutor(1, thread_name_prefix="inspect", initializer=init)

    def _call(self, fn, *args):
        try:
            return self._pool.submit(fn, *args).result(self.timeout)
        except FutureTimeout:
            self._pool.shutdown(wait=False)
            self._pool = self._new_pool()
        except Exception:
            pass
        return None

    def at(self, pt: tuple[int, int]) -> Target:
        t = _window(user32.WindowFromPoint(wintypes.POINT(*pt)))
        found = self._call(self._control, pt)
        if found:
            t.name, t.kind, t.password = found
        return t

    def focused(self) -> Target:
        t = _window(user32.GetForegroundWindow())
        found = self._call(self._control, None)
        if found:
            t.name, t.kind, t.password = found
        return t

    @staticmethod
    def _control(pt):
        import uiautomation as auto
        c = auto.ControlFromPoint(*pt) if pt else auto.GetFocusedControl()
        if c is None:
            return None
        password = bool(c.GetPropertyValue(auto.PropertyId.IsPasswordProperty))
        kind, names, node = c.ControlTypeName, [c.Name or ""], c
        # An icon or label usually sits inside the button that matters, so look a few levels up.
        for _ in range(4):
            node = node.GetParentControl()
            if node is None or node.ControlTypeName in ("WindowControl", "DocumentControl"):
                break
            if node.ControlTypeName in ("ButtonControl", "HyperlinkControl", "MenuItemControl", "ListItemControl",
                                        "SplitButtonControl", "TabItemControl", "CheckBoxControl"):
                names.append(node.Name or "")
                kind = node.ControlTypeName
                break
        return " / ".join(dict.fromkeys(n.strip()[:120] for n in names if n.strip())), kind, password


class Reader:
    """Reads the words drawn on screen around a point, with the text recognition built into Windows."""

    def __init__(self, grab, width: int, height: int):
        self.grab, self.w, self.h = grab, width, height

    def near(self, pt: tuple[int, int]) -> str | None:
        """The words within a button's width of the point, or None if they can't be read."""
        x0, x1 = max(0, pt[0] - 130), min(self.w, pt[0] + 130)
        y0, y1 = max(0, pt[1] - 32), min(self.h, pt[1] + 32)
        try:
            img = self.grab((x0, y0, x1, y1))
            return asyncio.run(self._read(img.resize((img.width * 2, img.height * 2)).convert("RGBA")))
        except Exception:
            return None

    @staticmethod
    async def _read(img) -> str | None:
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            return None
        w = DataWriter()
        w.write_bytes(img.tobytes("raw", "BGRA"))
        bmp = SoftwareBitmap.create_copy_from_buffer(w.detach_buffer(), BitmapPixelFormat.BGRA8, img.width, img.height)
        return (await engine.recognize_async(bmp)).text


# --- The rules ------------------------------------------------------------------------------------------------
CLICKS = {"left_click", "double_click", "triple_click", "right_click", "middle_click", "left_mouse_down",
          "left_mouse_up", "left_click_drag"}
PASSIVE = {"screenshot", "zoom", "wait", "mouse_move", "scroll", "cursor_position", "save_picture"}


class Gate:
    def __init__(self, inspector, own_pid: int | None = None, ask_every_action: bool = False, reader=None):
        self.inspector, self.reader = inspector, reader
        self.own_pid = own_pid or os.getpid()
        self.ask_every_action = ask_every_action
        self.trusted: set[str] = set()  # apps the user has OK'd for this task
        self._judged: list[tuple] = []

    def new_task(self) -> None:
        self.trusted.clear()

    def check(self, name: str, args: dict, points: list[tuple[int, int]]) -> Verdict:
        if name in PASSIVE:
            return ALLOW
        verdict = self._check(name, args, points)
        if verdict.action == "allow" and self.ask_every_action:
            return Verdict("ask", "You chose to approve every action.")
        return verdict

    def check_field(self, text: str, target: Target) -> Verdict:
        """Filling in a field directly, rather than typing where the keyboard is."""
        self._judged = [(target.pid, target.name, target.kind)]
        verdict = self._keyboard("type", text, target)
        return Verdict("ask", "You chose to approve every action.") if verdict.action == "allow" and self.ask_every_action else verdict

    def _check(self, name: str, args: dict, points) -> Verdict:
        if name == "open_url":
            return self._url(str(args.get("url", "")))
        if name == "open_app":
            app = str(args.get("name", ""))
            return Verdict("ask", f"This opens {app}, which can change system settings or run commands.") \
                if RISKY_APPS.search(app) else ALLOW

        targets = self._targets(name, points)
        self._judged = [(t.pid, t.name, t.kind) for t in targets]
        for t in targets:
            if t.pid == self.own_pid:
                return Verdict("block", "That is PC Pilot's own window, which you can't use.")
            if t.app.lower() in OFF_LIMITS:
                return Verdict("block", f"{t.app} is off limits. Ask the user to do this part themselves.")
        if name in CLICKS:
            return self._click(name, targets[-1], targets, points)
        return self._keyboard(name, str(args.get("text", "")), targets[0])

    def _targets(self, name: str, points) -> list[Target]:
        return [self.inspector.at(p) for p in points] if name in CLICKS and points else [self.inspector.focused()]

    def label(self) -> str:
        """The name of what was last judged, if it has a sensible one."""
        if not self._judged:
            return ""
        _, name, kind = self._judged[-1]
        return "" if kind in VAGUE_TYPES else name.split(" / ")[-1][:40]

    def unchanged(self, name: str, points) -> bool:
        """Is the thing the user just approved still what the action would hit?"""
        if name in ("open_app", "open_url"):
            return True
        return [(t.pid, t.name, t.kind) for t in self._targets(name, points)] == self._judged

    def _click(self, name, t: Target, targets, points=()) -> Verdict:
        for x in targets:
            m = RISKY.search(x.name)
            if m and x.kind not in ("DocumentControl", "EditControl"):
                return Verdict("ask", f'This clicks "{x.name[:80]}" in {x.title[:60] or x.app}.')
        if t.kind in VAGUE_TYPES or not t.name:
            key = t.app.lower()
            if key and key in self.trusted:
                return ALLOW
            where = t.title[:60] or t.app or "this window"
            words = self.reader.near(points[-1]) if self.reader and points else None
            if words is not None:
                m = RISKY.search(words)
                if m:
                    return Verdict("ask", f'This clicks near "{m.group()}" in {where}.')
                if not (DELICATE.search(where) or self._chatty(t)):
                    return ALLOW
            return Verdict("ask", f"I can't tell what this clicks in {where}.", key)
        return ALLOW

    def _keyboard(self, name, text: str, t: Target) -> Verdict:
        if name == "type":
            if t.password:
                return Verdict("block", "That is a password box. Ask the user to fill it in themselves.")
            if looks_like_card(text) or SECRET.search(text):
                return Verdict("block", "That looks like a card number or secret key. Ask the user to enter it.")
            if t.app.lower() in TERMINALS or t.title == "Run":
                return Verdict("ask", f"This types a command into {t.title[:50] or t.app}: {text[:200]}")
            if "\n" in text and self._chatty(t):
                return Verdict("ask", f"This may send a message in {t.title[:60]}: {text[:200]}")
            return ALLOW
        keys = [k.strip().lower() for k in text.split("+")]
        enter = keys[-1] in ("return", "enter", "kp_enter")
        if t.app.lower() in TERMINALS and enter:
            return Verdict("ask", f"This runs a command in {t.title[:60] or t.app}.")
        if t.title == "Run" and enter:
            return Verdict("ask", "This runs a command from the Windows Run box.")
        if enter and (len(keys) > 1 or self._chatty(t)):
            return Verdict("ask", f"Pressing {text} may send something in {t.title[:60] or t.app}.")
        if (enter or keys == ["space"]) and t.kind != "EditControl" and RISKY.search(t.name):
            return Verdict("ask", f'This presses "{t.name[:80]}" in {t.title[:60] or t.app}.')
        if keys[-1] in ("delete", "del") and t.kind != "EditControl":
            return Verdict("ask", f"This may delete something in {t.title[:60] or t.app}.")
        if text.lower().replace(" ", "") in ("alt+f4", "ctrl+w", "ctrl+shift+w"):
            return Verdict("ask", f"This closes {t.title[:60] or 'a window'}, which could lose unsaved work.")
        return ALLOW

    @staticmethod
    def _chatty(t: Target) -> bool:
        return bool(CHAT.search(t.title) or CHAT.search(t.app))

    @staticmethod
    def _url(url: str) -> Verdict:
        try:
            u = urlsplit(url)
        except ValueError:
            return Verdict("block", "That web address isn't valid.")
        if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
            return Verdict("block", "Only normal http and https web addresses can be opened.")
        if len(u.query) + len(u.fragment) > 150:  # long queries could carry private data off the PC
            return Verdict("ask", f"This opens a web address with a lot of data in it, on {u.hostname}.")
        return ALLOW
