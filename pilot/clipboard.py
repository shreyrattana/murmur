"""Puts pictures on the clipboard, and gives the user's own clipboard back afterwards."""
from __future__ import annotations

import ctypes
import io
import time

import win32clipboard as cb
import win32con
from PIL import Image

PNG, HTML, RTF, HIDE = (cb.RegisterClipboardFormat(n) for n in (
    "PNG", "HTML Format", "Rich Text Format", "ExcludeClipboardContentFromMonitorProcessing"))
KEEP = (win32con.CF_UNICODETEXT, win32con.CF_DIB, win32con.CF_HDROP, HTML, RTF)  # text, pictures, files


def _write(items: dict[int, bytes]) -> bool:
    """Replace the clipboard. Marked so it stays out of Windows' clipboard history and cloud sync."""
    if not _open():
        return False
    try:
        cb.EmptyClipboard()
        for fmt, data in {**items, HIDE: b"\0"}.items():
            cb.SetClipboardData(fmt, data)
    finally:
        cb.CloseClipboard()
    return True


def _open() -> bool:
    for _ in range(20):  # another app may be using it for a moment
        try:
            cb.OpenClipboard()
            return True
        except cb.error:
            time.sleep(0.03)
    return False


def _read() -> dict[int, bytes]:
    out: dict[int, bytes] = {}
    if _open():
        try:
            for fmt in KEEP:
                if cb.IsClipboardFormatAvailable(fmt):
                    try:
                        out[fmt] = cb.GetGlobalMemory(cb.GetClipboardDataHandle(fmt))
                    except cb.error:
                        pass  # the app that copied it can't supply it any more
        finally:
            cb.CloseClipboard()
    return out


class Clipboard:
    def __init__(self) -> None:
        self._theirs: dict[int, bytes] | None = None
        self._mark = 0  # Windows' change counter after our last write

    def put(self, png: bytes) -> bool:
        img, dpi = Image.open(io.BytesIO(png)).convert("RGB"), ctypes.windll.user32.GetDpiForSystem()
        bmp, sized = io.BytesIO(), io.BytesIO()
        img.save(bmp, "BMP", dpi=(dpi, dpi))  # with the screen's dpi, it pastes at the size it looked on screen
        img.save(sized, "PNG", dpi=(dpi, dpi))
        if self._theirs is None or cb.GetClipboardSequenceNumber() != self._mark:
            self._theirs = _read()
        ok = _write({win32con.CF_DIB: bmp.getvalue()[14:], PNG: sized.getvalue()})
        self._mark = cb.GetClipboardSequenceNumber()
        return ok

    def give_back(self) -> None:
        """Restore what the user had copied, unless they have copied something new since."""
        if self._theirs is not None and cb.GetClipboardSequenceNumber() == self._mark:
            _write(self._theirs)
        self._theirs = None
