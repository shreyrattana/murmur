"""Sees and controls the main screen: screenshots, mouse, keyboard, opening apps."""
from __future__ import annotations

import base64
import ctypes
import io
import os
import time
from ctypes import wintypes

import mss
from PIL import Image

from .clipboard import Clipboard

user32 = ctypes.WinDLL("user32", use_last_error=True)
VIEW_LONG_EDGE = 1280  # screenshots are sent at this width; zoom gives full detail


class ActionError(Exception):
    """An action could not be done. The message goes back to the model."""


# --- SendInput plumbing ---------------------------------------------------------------------------------------
ULONG_PTR = ctypes.c_size_t


class _MOUSE(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _KEY(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSE), ("ki", _KEY)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT

KEYUP, UNICODE, EXTENDED = 0x2, 0x4, 0x1
BUTTONS = {"left": (0x2, 0x4), "right": (0x8, 0x10), "middle": (0x20, 0x40)}

VK = {
    "return": 0x0D, "enter": 0x0D, "kp_enter": 0x0D, "tab": 0x09, "escape": 0x1B, "esc": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "page_up": 0x21, "pageup": 0x21, "prior": 0x21, "page_down": 0x22, "pagedown": 0x22, "next": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "ctrl": 0x11, "control": 0x11, "control_l": 0x11,
    "shift": 0x10, "shift_l": 0x10, "alt": 0x12, "alt_l": 0x12, "option": 0x12, "super": 0x5B, "super_l": 0x5B,
    "win": 0x5B, "windows": 0x5B, "cmd": 0x5B, "meta": 0x5B, "menu": 0x5D, "print": 0x2C, "caps_lock": 0x14,
    "plus": 0xBB, "equal": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE, "slash": 0xBF, "semicolon": 0xBA,
    "grave": 0xC0, "bracketleft": 0xDB, "backslash": 0xDC, "bracketright": 0xDD, "apostrophe": 0xDE,
    **{f"f{i}": 0x6F + i for i in range(1, 25)},
}
EXTENDED_VK = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5D, 0x2C}


def _send(*inputs: _INPUT) -> None:
    arr = (_INPUT * len(inputs))(*inputs)
    if user32.SendInput(len(inputs), arr, ctypes.sizeof(_INPUT)) != len(inputs):
        raise ActionError("Windows blocked the input. The window may be running as administrator.")


def _mouse(flags: int, data: int = 0) -> _INPUT:
    return _INPUT(0, _UNION(mi=_MOUSE(0, 0, data & 0xFFFFFFFF, flags, 0, 0)))


def _vk(vk: int, up: bool = False) -> _INPUT:
    flags = (KEYUP if up else 0) | (EXTENDED if vk in EXTENDED_VK else 0)
    return _INPUT(1, _UNION(ki=_KEY(vk, 0, flags, 0, 0)))


def _char(unit: int, up: bool = False) -> _INPUT:
    return _INPUT(1, _UNION(ki=_KEY(0, unit, UNICODE | (KEYUP if up else 0), 0, 0)))


def parse_keys(combo: str) -> list[int]:
    """'ctrl+shift+s' -> virtual key codes, in press order."""
    combo = combo.strip()
    parts = ["plus" if p == "" else p for p in combo.split("+")] if combo != "+" else ["plus"]
    if combo.endswith("++"):
        parts = parts[:-1]
    codes = []
    for p in parts:
        name = p.strip().lower().replace(" ", "_")
        if name in VK:
            codes.append(VK[name])
        elif len(name) == 1:
            scan = user32.VkKeyScanW(ord(name))
            if scan == -1 or scan & 0xFFFF == 0xFFFF:
                raise ActionError(f"Unknown key: {p!r}")
            codes.append(scan & 0xFF)
        else:
            raise ActionError(f"Unknown key: {p!r}")
    if not codes:
        raise ActionError("No key was given.")
    return codes


# --- The desktop ----------------------------------------------------------------------------------------------
class Desktop:
    def __init__(self) -> None:
        try:  # per-monitor DPI awareness, so pixels here match pixels on screen
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass
        self.width, self.height = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        self.scale = max(1.0, max(self.width, self.height) / VIEW_LONG_EDGE)
        self.view = (round(self.width / self.scale), round(self.height / self.scale))
        self.at: tuple[int, int] | None = None  # PC Pilot's own pointer
        self.left = self.cursor()  # where the real pointer was when we last let go of it
        self._home: tuple[int, int] | None = None
        self.esc_at = 0.0  # when we last pressed Esc ourselves
        self.clip = Clipboard()

    # coordinates
    def to_screen(self, xy) -> tuple[int, int]:
        try:
            x, y = int(xy[0]), int(xy[1])
        except (TypeError, ValueError, IndexError):
            raise ActionError(f"Bad coordinate: {xy!r}") from None
        if not (0 <= x < self.view[0] and 0 <= y < self.view[1]):
            raise ActionError(f"({x}, {y}) is outside the {self.view[0]}x{self.view[1]} screenshot.")
        return min(self.width - 1, round((x + 0.5) * self.scale)), min(self.height - 1, round((y + 0.5) * self.scale))

    def cursor(self) -> tuple[int, int]:
        p = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    # seeing
    def grab(self, box: tuple[int, int, int, int] | None = None) -> Image.Image:
        x0, y0, x1, y1 = box or (0, 0, self.width, self.height)
        with mss.mss() as cam:
            shot = cam.grab({"left": x0, "top": y0, "width": x1 - x0, "height": y1 - y0})
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def screenshot(self) -> str:
        return _png(self.grab().resize(self.view, Image.LANCZOS))

    def _box(self, region) -> tuple[int, int, int, int]:
        """[x0, y0, x1, y1] in a screenshot -> the same area in screen pixels."""
        vw, vh = self.view
        try:
            left, top, right, bottom = (int(v) for v in region)
        except (TypeError, ValueError):
            raise ActionError("The area must be [x0, y0, x1, y1].") from None
        x0, x1 = sorted(min(max(x, 0), vw) for x in (left, right))
        y0, y1 = sorted(min(max(y, 0), vh) for y in (top, bottom))
        if x1 - x0 < 4 or y1 - y0 < 4:
            raise ActionError("That area is too small.")
        s = self.scale
        return int(x0 * s), int(y0 * s), min(self.width, int(x1 * s)), min(self.height, int(y1 * s))

    def zoom(self, region) -> str:
        img = self.grab(self._box(region))
        k = min(self.view[0] / img.width, self.view[1] / img.height)
        return _png(img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS))

    def cut_out(self, region) -> tuple[str, str]:
        """Part of the screen as a picture: in full detail to keep, and at screenshot size to check."""
        img = self.grab(self._box(region))
        small = (max(1, round(img.width / self.scale)), max(1, round(img.height / self.scale)))
        return _png(img), _png(img.resize(small, Image.LANCZOS))

    def paste_picture(self, png: str) -> None:
        if not self.clip.put(base64.b64decode(png)):
            raise ActionError("Another app is holding the clipboard. Try again.")
        self.key("ctrl+v")
        time.sleep(0.5)  # let the app start pasting, then wait until it has finished
        user32.SendMessageTimeoutW(user32.GetForegroundWindow(), 0, 0, 0, 0x2, 5000, None)
        time.sleep(0.2)

    # mouse
    def move(self, pt: tuple[int, int]) -> None:
        if self._home is None:
            self._home = self.cursor()
        user32.SetCursorPos(*pt)
        self.at = self.left = pt
        time.sleep(0.04)

    def give_back(self) -> None:
        """Put the user's pointer back where it was before we borrowed it."""
        if self._home is not None:
            user32.SetCursorPos(*self._home)
            self._home = None
        self.left = self.cursor()

    def click(self, pt=None, button="left", times=1, hold: str | None = None) -> None:
        pt = pt or self.at
        if pt:
            self.move(pt)
            time.sleep(0.08)  # lets buttons that only appear on hover show up
        down, up = BUTTONS[button]
        with _held(hold):
            for _ in range(times):
                _send(_mouse(down), _mouse(up))
                time.sleep(0.05)
        self.give_back()

    def button(self, down: bool) -> None:
        _send(_mouse(BUTTONS["left"][0 if down else 1]))

    def drag(self, a, b, hold: str | None = None) -> None:
        self.move(a)
        with _held(hold):
            self.button(True)
            try:
                for i in range(1, 13):
                    self.move((round(a[0] + (b[0] - a[0]) * i / 12), round(a[1] + (b[1] - a[1]) * i / 12)))
                    time.sleep(0.01)
            finally:
                self.button(False)
                self.give_back()

    def scroll(self, pt, direction: str, amount: int, hold: str | None = None) -> None:
        if direction not in ("up", "down", "left", "right"):
            raise ActionError(f"Unknown scroll direction: {direction!r}")
        if pt:
            self.move(pt)
        flag = 0x800 if direction in ("up", "down") else 0x1000
        step = 120 if direction in ("up", "right") else -120
        with _held(hold):
            for _ in range(min(max(int(amount), 1), 50)):
                _send(_mouse(flag, step))
                time.sleep(0.015)
        time.sleep(0.05)
        self.give_back()

    # keyboard
    def type(self, text: str, should_stop=lambda: False) -> None:
        for ch in text.replace("\r\n", "\n"):
            if should_stop():
                return
            if ch in "\n\t":
                vk = VK["return"] if ch == "\n" else VK["tab"]
                _send(_vk(vk), _vk(vk, True))
            else:
                raw = ch.encode("utf-16-le")
                for i in range(0, len(raw), 2):
                    unit = int.from_bytes(raw[i:i + 2], "little")
                    _send(_char(unit), _char(unit, True))
            time.sleep(0.006)

    def key(self, combo: str, repeat: int = 1) -> None:
        codes = parse_keys(combo)
        if VK["esc"] in codes:
            self.esc_at = time.monotonic()
        for _ in range(min(max(int(repeat or 1), 1), 50)):
            try:
                for c in codes:
                    _send(_vk(c))
            finally:
                for c in reversed(codes):
                    _send(_vk(c, True))
            time.sleep(0.03)

    def hold_key(self, combo: str, seconds: float) -> None:
        with _held(combo):
            time.sleep(min(max(float(seconds), 0), 10))

    # apps
    def find_app(self, name: str) -> tuple[str, str] | None:
        """Best Start menu match for a name, as (display name, app id)."""
        apps = self.apps()
        want = name.strip().lower()
        for test in (lambda n: n == want, lambda n: n.startswith(want), lambda n: want in n):
            hits = sorted((a for a in apps if test(a[0].lower())), key=lambda a: len(a[0]))
            if want and hits:
                return hits[0]
        return None

    def apps(self) -> list[tuple[str, str]]:
        """Every Start menu app, as (display name, app id)."""
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        try:
            folder = win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
            return [(i.Name, i.Path) for i in folder.Items()]
        finally:
            pythoncom.CoUninitialize()

    def launch(self, app_id: str) -> None:
        os.startfile("shell:AppsFolder\\" + app_id)

    def open_url(self, url: str) -> None:
        os.startfile(url)


class _held:
    """Holds modifier keys for the length of a with-block, and always lets go."""

    def __init__(self, combo: str | None):
        self.codes = parse_keys(combo) if combo else []

    def __enter__(self):
        for c in self.codes:
            _send(_vk(c))

    def __exit__(self, *_):
        for c in reversed(self.codes):
            _send(_vk(c, True))


def _png(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return base64.standard_b64encode(buf.getvalue()).decode("ascii")
