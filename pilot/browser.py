"""PC Pilot's own browser: a separate Chrome or Edge that it uses without the user's screen, mouse or keyboard.

It runs on a Windows desktop of its own, like the ones Task View makes. That is what keeps it out of the way: an ordinary
window, even a minimised or off-screen one, takes the keyboard now and then. It has its own profile, so it is only signed
in where the user signed in for it. It is controlled over a private pipe between the two programs, so nothing else on the
PC or the network can connect to it.
"""
from __future__ import annotations

import base64
import io
import json
import msvcrt
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import psutil
import win32con
import win32gui
import win32process
import win32service
from PIL import Image

from .config import DATA
from .desktop import ActionError
from .safety import Target

VIEW = (1280, 720)
DESKTOP = "PCPilot"
PAGE_JS = Path(__file__).with_name("page.js").read_text(encoding="utf-8")
PROFILE = DATA / "browser"
BEHIND = ("--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows",
          "--disable-renderer-backgrounding")  # keep drawing pages while other windows cover this one
PLACES = (r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
          r"%LocalAppData%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
          r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")
KEYS = {  # name: (key, code, virtual key)
    "enter": ("Enter", "Enter", 13), "return": ("Enter", "Enter", 13), "tab": ("Tab", "Tab", 9), "escape": ("Escape", "Escape", 27),
    "esc": ("Escape", "Escape", 27), "backspace": ("Backspace", "Backspace", 8), "delete": ("Delete", "Delete", 46),
    "space": (" ", "Space", 32), "home": ("Home", "Home", 36), "end": ("End", "End", 35), "pageup": ("PageUp", "PageUp", 33),
    "pagedown": ("PageDown", "PageDown", 34), "page_up": ("PageUp", "PageUp", 33), "page_down": ("PageDown", "PageDown", 34),
    **{f"{p}{d}": (f"Arrow{d.title()}", f"Arrow{d.title()}", v) for p in ("", "arrow") for d, v in
       (("left", 37), ("up", 38), ("right", 39), ("down", 40))},
    **{f"f{i}": (f"F{i}", f"F{i}", 111 + i) for i in range(1, 13)},
}
MODS = {"alt": 1, "ctrl": 2, "control": 2, "meta": 4, "cmd": 4, "shift": 8}


class Gone(ActionError):
    """The browser was closed."""


def find_browser() -> str | None:
    return next((p for p in map(os.path.expandvars, PLACES) if os.path.exists(p)), None)


class Pipe:
    """Talks to the browser: requests out, answers and events back."""

    def __init__(self, exe: str, flags: list[str]):
        out_r, self.out = os.pipe()
        in_r, in_w = os.pipe()
        theirs = [msvcrt.get_osfhandle(out_r), msvcrt.get_osfhandle(in_w)]
        for h in theirs:
            os.set_handle_inheritable(h, True)
        self.desktop = win32service.CreateDesktop(DESKTOP, 0, win32con.MAXIMUM_ALLOWED, None)
        si = win32process.STARTUPINFO()
        si.lpDesktop = DESKTOP
        line = subprocess.list2cmdline([exe, "--remote-debugging-pipe", f"--remote-debugging-io-pipes={theirs[0]},{theirs[1]}", *flags])
        pid = win32process.CreateProcess(None, line, None, None, True, win32con.CREATE_NO_WINDOW, None, None, si)[2]
        self.process = psutil.Process(pid)
        os.close(out_r)
        os.close(in_w)
        self.back = os.fdopen(in_r, "rb", 0)
        self.on_event = lambda method, params, session: None
        self.waiting: dict[int, list] = {}
        self.lock, self.n, self.closed = threading.Lock(), 0, False
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        rest = b""
        try:
            while chunk := self.back.read(1 << 16):
                *whole, rest = (rest + chunk).split(b"\0")
                for m in whole:
                    d = json.loads(m)
                    if slot := self.waiting.get(d.get("id")):
                        slot[1] = d
                        slot[0].set()
                    elif "method" in d:
                        self.on_event(d["method"], d.get("params", {}), d.get("sessionId"))
        except (OSError, ValueError):
            pass
        self.closed = True
        for slot in list(self.waiting.values()):
            slot[0].set()

    def send(self, method: str, session: str | None = None, **params) -> int:
        with self.lock:
            self.n += 1
            i = self.n
            self.waiting[i] = [threading.Event(), None]
            data = {"id": i, "method": method, "params": params, **({"sessionId": session} if session else {})}
            try:
                os.write(self.out, json.dumps(data).encode() + b"\0")
            except OSError:
                self.closed = True
                raise Gone("The background browser was closed.") from None
        return i

    def call(self, method: str, session: str | None = None, timeout: float = 15, **params) -> dict:
        i = self.send(method, session, **params)
        done, _ = self.waiting[i]
        ok = done.wait(timeout)
        answer = self.waiting.pop(i)[1]
        if self.closed and answer is None:
            raise Gone("The background browser was closed.")
        if not ok:
            raise TimeoutError(method)
        if "error" in answer:
            raise RuntimeError(answer["error"].get("message", method))
        return answer["result"]


class Browser:
    """The actions PC Pilot can take in its own window. Coordinates are pixels in a 1280 by 720 view of the page."""
    view = VIEW

    def __init__(self, profile: Path = PROFILE, exe: str | None = None):
        self.profile, self.exe = profile, exe
        self.pipe: Pipe | None = None
        self.tabs: dict[str, dict] = {}  # tab id: {"target", "session", "title", "url"}
        self.active = ""
        self.count = 0
        self.notes: list[str] = []  # things the page did that Claude should hear about
        self.plain: subprocess.Popen | None = None  # an ordinary window, open for the user to sign in

    # --- opening and closing ----------------------------------------------------------------------------------
    def open(self) -> None:
        if self.pipe and not self.pipe.closed:
            self._sync()
            return
        self.signed_in()  # two copies can't share a profile
        self.exe = self.exe or find_browser()
        if not self.exe:
            raise ActionError("Background jobs need Google Chrome or Microsoft Edge.")
        self.profile.mkdir(parents=True, exist_ok=True)
        self.tabs, self.active = {}, ""
        self.pipe = Pipe(self.exe, [f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check",
                                    "--no-startup-window", *BEHIND])
        self.pipe.on_event = self._event
        self.new_tab(window=True)

    def close(self) -> None:
        pipe, self.pipe = self.pipe, None
        if pipe and not pipe.closed:
            try:
                pipe.call("Browser.close", timeout=3)
                pipe.process.wait(5)
            except (ActionError, RuntimeError, TimeoutError, psutil.Error):
                try:
                    pipe.process.kill()
                except psutil.Error:
                    pass

    @staticmethod
    def _windows(pid: int) -> list[int]:
        found: list[int] = []

        def look(h, _):
            if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] == pid and win32gui.GetWindowText(h):
                found.append(h)
        win32gui.EnumWindows(look, None)
        return found

    def sign_in(self, url: str) -> None:
        """Open an ordinary window with the same profile, in front, for the user to sign in themselves."""
        self.close()
        self.exe = self.exe or find_browser()
        if not self.exe:
            raise ActionError("Background jobs need Google Chrome or Microsoft Edge.")
        self.profile.mkdir(parents=True, exist_ok=True)
        self.plain = subprocess.Popen([self.exe, f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check",
                                       "--new-window", url])

    def signed_in(self) -> None:
        """Close that window properly, so what it saved is kept."""
        p, self.plain = self.plain, None
        if p and p.poll() is None:
            for h in self._windows(p.pid):
                win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
            try:
                p.wait(8)
            except subprocess.TimeoutExpired:
                for c in [*psutil.Process(p.pid).children(recursive=True), p]:
                    c.kill()

    # --- tabs -------------------------------------------------------------------------------------------------
    def _event(self, method: str, params: dict, session: str | None) -> None:
        if method == "Page.javascriptDialogOpening":  # answered at once, because the page is stuck until then
            kind, text = params.get("type"), params.get("message", "")[:300]
            yes = kind in ("alert", "beforeunload")
            self.pipe.send("Page.handleJavaScriptDialog", session, accept=yes)
            if kind != "beforeunload":
                self.notes.append(f'The page showed a message: "{text}".' + ("" if yes else " It was answered with Cancel. If the user wants "
                                  "OK, they have to do that part themselves."))
        elif method == "Page.downloadWillBegin":
            self.notes.append(f"A download started: {params.get('suggestedFilename', 'a file')[:120]}. It goes to the Downloads folder.")

    def _attach(self, target: str) -> str:
        session = self.pipe.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        self.count += 1
        tab = f"tab-{self.count}"
        self.tabs[tab] = {"target": target, "session": session, "title": "", "url": ""}
        self.pipe.call("Page.enable", session)
        self.pipe.call("Emulation.setDeviceMetricsOverride", session, width=VIEW[0], height=VIEW[1], deviceScaleFactor=1, mobile=False)
        self.pipe.call("Emulation.setFocusEmulationEnabled", session, enabled=True)
        return tab

    def _sync(self) -> list[str]:
        """Notice tabs the page opened or closed. Returns the new ones."""
        pages = {t["targetId"]: t for t in self.pipe.call("Target.getTargets")["targetInfos"]
                 if t["type"] == "page" and not t["url"].startswith("devtools:")}
        for tab in [k for k, v in self.tabs.items() if v["target"] not in pages]:
            del self.tabs[tab]
        known = {v["target"] for v in self.tabs.values()}
        new = [self._attach(t) for t in pages if t not in known]
        for v in self.tabs.values():
            v["title"], v["url"] = pages[v["target"]]["title"], pages[v["target"]]["url"]
        if new:
            self.active = new[-1]
        elif self.active not in self.tabs:
            self.active = next(reversed(self.tabs), "")
        if not self.tabs:
            self.new_tab(window=True)
        return new

    def new_tab(self, window: bool = False) -> str:
        target = self.pipe.call("Target.createTarget", url="about:blank", newWindow=window, background=True,
                                **({"width": VIEW[0] + 16, "height": VIEW[1] + 95} if window else {}))["targetId"]
        self.active = self._attach(target)
        return self.active

    def switch(self, tab: str) -> None:
        if tab not in self.tabs:
            raise ActionError(f"There is no tab called {tab}.")
        self.active = tab

    def close_tab(self, tab: str) -> None:
        self.switch(tab)
        self.pipe.call("Target.closeTarget", targetId=self.tabs[tab]["target"])
        time.sleep(0.2)
        self._sync()

    def state(self, opened: list[str] = ()) -> dict:
        clean = lambda s: re.sub(r"[\x00-\x1f\x7f\u2028\u2029]", " ", s)[:300]
        tabs = [{"tab_id": k, "title": clean(v["title"]), "url": clean(v["url"]), **({"active": True} if k == self.active else {})}
                for k, v in self.tabs.items()]
        changes = [{"type": "tab_opened", "tab_id": t} for t in opened if t in self.tabs]
        return {"type": "browser_state", "tabs": tabs, **({"state_changes": changes} if changes else {})}

    # --- the page ---------------------------------------------------------------------------------------------
    def _page(self, method: str, timeout: float = 15, **params) -> dict:
        try:
            return self.pipe.call(method, self.tabs[self.active]["session"], timeout, **params)
        except KeyError:
            raise Gone("That tab was closed.") from None
        except TimeoutError:
            raise ActionError("The page isn't responding. Wait a moment, or reload it.") from None
        except RuntimeError as e:
            raise ActionError(f"The browser couldn't do that: {e}") from None

    def js(self, call: str, *args):
        """Run one of page.js's functions, in a world of its own that the page can't tamper with."""
        frame = self._page("Page.getFrameTree")["frameTree"]["frame"]["id"]
        world = self._page("Page.createIsolatedWorld", frameId=frame, worldName="pilot")["executionContextId"]
        r = self._page("Runtime.evaluate", contextId=world, returnByValue=True,
                       expression=f"{PAGE_JS}\npilot.{call}({', '.join(json.dumps(a) for a in args)})")
        if "exceptionDetails" in r:
            raise ActionError("The page couldn't be read. Take a screenshot instead.")
        return r["result"].get("value")

    def title(self) -> str:
        t = self.tabs.get(self.active, {})
        return f"{t.get('title', '')[:80]} ({urlsplit(t.get('url', '')).hostname or 'new tab'})"

    def go(self, url: str) -> None:
        if url in ("back", "forward"):
            h = self._page("Page.getNavigationHistory")
            i = h["currentIndex"] + (1 if url == "forward" else -1)
            if not 0 <= i < len(h["entries"]):
                raise ActionError(f"There is no page to go {url} to.")
            self._page("Page.navigateToHistoryEntry", entryId=h["entries"][i]["id"])
        elif url == "reload":
            self._page("Page.reload")
        else:
            r = self._page("Page.navigate", timeout=30, url=url)
            if r.get("errorText") and r["errorText"] != "net::ERR_ABORTED":  # that one is a download
                raise ActionError(f"The page didn't open: {r['errorText']}")
        self.settle(6)

    def settle(self, most: float = 2.5) -> list[str]:
        """Wait until the page has loaded and stopped changing, and notice new tabs. Returns those."""
        end, before = time.monotonic() + most, None
        opened: list[str] = []
        while time.monotonic() < end:
            time.sleep(0.15)
            opened += self._sync()
            try:
                now = self._page("Runtime.evaluate", returnByValue=True, timeout=3, expression="document.readyState + ' ' + location.href + ' ' + "
                                 "document.getElementsByTagName('*').length + ' ' + (document.body ? document.body.innerText.length : 0)")["result"].get("value")
            except Gone:
                raise
            except ActionError:
                now = None  # between two pages
            if now and now.startswith("complete") and now == before:
                break
            before = now
        self._sync()
        return opened

    def picture(self, region=None) -> Image.Image:
        clip = {}
        if region:
            x0, y0, x1, y1 = region
            k = min(VIEW[0] / (x1 - x0), VIEW[1] / (y1 - y0), 4)
            top = self._page("Page.getLayoutMetrics")["cssVisualViewport"]
            clip = {"clip": {"x": x0 + top["pageX"], "y": y0 + top["pageY"], "width": x1 - x0, "height": y1 - y0, "scale": k}}
        for last in (False, True):
            try:
                data = self.pipe.call("Page.captureScreenshot", self.tabs[self.active]["session"], 5, format="png", **clip)["data"]
                return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
            except KeyError:
                raise Gone("That tab was closed.") from None
            except RuntimeError as e:
                raise ActionError(f"No picture: {e}") from None
            except TimeoutError:
                if last:
                    raise ActionError("The page couldn't be shown. Try reloading it.") from None

    # --- doing things -----------------------------------------------------------------------------------------
    def spot(self, target) -> tuple[int, int]:
        """A target from Claude (an element's ref, or a point) -> a point on the page."""
        target = target if isinstance(target, dict) else {}
        if target.get("type") == "ref":
            at = self.js("place", str(target.get("ref")))
            if not at:
                raise ActionError(f"{target.get('ref')} is stale or not found on the current page. Re-read the page to get fresh references.")
            x, y = at
        else:
            try:
                x, y = int(target["x"]), int(target["y"])
            except (KeyError, TypeError, ValueError):
                raise ActionError("That needs a target: a ref, or x and y.") from None
        if not (0 <= x < VIEW[0] and 0 <= y < VIEW[1]):
            raise ActionError(f"({x}, {y}) is outside the {VIEW[0]}x{VIEW[1]} page view.")
        return x, y

    def _mouse(self, kind: str, at, **more) -> None:
        self._page("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], **more)

    def click(self, at, button: str = "left", times: int = 1, held: str | None = None) -> None:
        mods = self._mods(held.split("+") if held else [])
        self._mouse("mouseMoved", at, modifiers=mods)
        for i in range(1, times + 1):
            self._mouse("mousePressed", at, button=button, clickCount=i, modifiers=mods)
            self._mouse("mouseReleased", at, button=button, clickCount=i, modifiers=mods)

    def hover(self, at) -> None:
        self._mouse("mouseMoved", at)

    def drag(self, a, b) -> None:
        self._mouse("mouseMoved", a)
        self._mouse("mousePressed", a, button="left", clickCount=1)
        for i in range(1, 13):
            self._mouse("mouseMoved", (a[0] + (b[0] - a[0]) * i / 12, a[1] + (b[1] - a[1]) * i / 12), button="left", buttons=1)
            time.sleep(0.015)
        self._mouse("mouseReleased", b, button="left", clickCount=1)

    def scroll(self, at, direction: str, amount: int = 3) -> None:
        step = 100 * min(max(int(amount or 3), 1), 10)
        dx, dy = {"up": (0, -step), "down": (0, step), "left": (-step, 0), "right": (step, 0)}.get(direction, (None, None))
        if dx is None:
            raise ActionError(f"Unknown scroll direction: {direction!r}")
        self._mouse("mouseWheel", at, deltaX=dx, deltaY=dy)

    @staticmethod
    def _mods(names) -> int:
        try:
            return sum({MODS[m.strip().lower()] for m in names})
        except KeyError as e:
            raise ActionError(f"Unknown key: {e.args[0]!r}") from None

    def type(self, text: str) -> None:
        for i, part in enumerate(re.split(r"(\n|\t)", text.replace("\r\n", "\n"))):
            if part in ("\n", "\t"):
                self.key("Enter" if part == "\n" else "Tab")
            elif part:
                self._page("Input.insertText", text=part)

    def key(self, combos: str, repeat: int = 1) -> None:
        for _ in range(min(max(int(repeat or 1), 1), 100)):
            for combo in combos.split():
                *mods, last = combo.split("+") if combo != "+" else ["+"]
                bits, name = self._mods(mods), last.strip()
                if bits & 6 and name.lower() in ("c", "x", "v"):
                    raise ActionError("The clipboard belongs to the user, so copy and paste are off here. Read the page and use type instead.")
                if name.lower() in KEYS:
                    key, code, vk = KEYS[name.lower()]
                elif len(name) == 1:
                    key, code, vk = name, f"Key{name.upper()}" if name.isalpha() else "", ord(name.upper())
                else:
                    raise ActionError(f"Unknown key: {name!r}")
                text = "\r" if key == "Enter" else key if len(key) == 1 and not bits & 7 else ""
                same = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "modifiers": bits}
                self._page("Input.dispatchKeyEvent", type="keyDown" if text else "rawKeyDown", **same, **({"text": text} if text else {}))
                self._page("Input.dispatchKeyEvent", type="keyUp", **same)


class PageInspector:
    """Tells the safety check what is under a point, or has the keyboard, in the background page."""

    def __init__(self, browser: Browser):
        self.b = browser

    def _target(self, d: dict | None) -> Target:
        d = d or {}
        return Target(d.get("name", ""), d.get("kind", "Unknown"), "browser", self.b.title(), 0, bool(d.get("password")))

    def at(self, pt) -> Target:
        return self._target(self.b.js("at", *pt))

    def focused(self) -> Target:
        return self._target(self.b.js("focused"))


class PageReader:
    """The words on something that has no name of its own."""

    def __init__(self, browser: Browser):
        self.b = browser

    def near(self, pt) -> str:
        return (self.b.js("at", *pt) or {}).get("near", "")
