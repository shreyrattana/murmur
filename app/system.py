"""Windows plumbing: which app is in front, clipboard paste, selection copy, startup entry, shortcuts."""
import ctypes
import os
import sys
import time

import psutil
import win32clipboard
import win32con
import win32gui
import win32process

from .config import ROOT, ICON_PATH, log

user32 = ctypes.windll.user32

VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "lwin": 0x5B, "rwin": 0x5C, "v": 0x56, "c": 0x43}
KEYUP = 0x0002

PERSONAL = ("whatsapp", "discord", "telegram", "signal", "messenger", "instagram", "imessage", "snapchat")
WORK = ("slack", "teams", "ms-teams", "zoom", "mattermost", "chatwork", "webex")
EMAIL = ("outlook", "olk", "thunderbird", "mailspring", "hxoutlook", "spark", "gmail", "proton mail", "superhuman")
BROWSERS = ("chrome", "msedge", "firefox", "brave", "opera", "arc", "vivaldi")


def foreground_context():
    """Return {'app', 'title', 'category'} for the window that will receive the text."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        title = win32gui.GetWindowText(hwnd) or ""
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        exe = psutil.Process(pid).name().lower().replace(".exe", "")
    except Exception:
        return {"app": "", "title": "", "category": "other", "hwnd": None}
    hay = exe
    if exe in BROWSERS or exe in ("applicationframehost",):
        hay = exe + " " + title.lower()
    cat = "other"
    if any(k in hay for k in EMAIL) or (exe == "applicationframehost" and "mail" in title.lower()):
        cat = "email"
    elif any(k in hay for k in WORK):
        cat = "work"
    elif any(k in hay for k in PERSONAL):
        cat = "personal"
    label = exe.capitalize()
    if exe in BROWSERS and " - " in title:
        label = title.rsplit(" - ", 1)[0][-40:]
    return {"app": label, "title": title, "category": cat, "hwnd": hwnd}


# ------------------------------------------------------------------ keys
EXTENDED = {0x5B, 0x5C, 0xA3, 0xA5}


def _key(vk, up=False):
    sc = user32.MapVirtualKeyW(vk, 0) if vk != 0xE8 else 0
    flags = (KEYUP if up else 0) | (0x0001 if vk in EXTENDED else 0)
    user32.keybd_event(vk, sc, flags, 0)


def mask_menu_key():
    """Tap an unassigned key so releasing Win/Alt doesn't open the Start menu or a menu bar."""
    _key(0xE8)
    _key(0xE8, True)


def wait_modifiers_released(timeout=1.5):
    end = time.time() + timeout
    while time.time() < end:
        if not any(user32.GetAsyncKeyState(VK[k]) & 0x8000 for k in ("lwin", "rwin", "alt", "shift", "ctrl")):
            return True
        time.sleep(0.015)
    return False


def _chord(letter):
    _key(VK["ctrl"])
    _key(VK[letter])
    _key(VK[letter], True)
    _key(VK["ctrl"], True)


# ------------------------------------------------------------------ clipboard
def _open_clipboard():
    for _ in range(25):
        try:
            win32clipboard.OpenClipboard()
            return True
        except Exception:
            time.sleep(0.02)
    return False


def get_clipboard():
    if not _open_clipboard():
        return None
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        return None
    except Exception:
        return None
    finally:
        win32clipboard.CloseClipboard()


def set_clipboard(text):
    if not _open_clipboard():
        return False
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
        return True
    finally:
        win32clipboard.CloseClipboard()


def paste_text(text, restore=True):
    prev = get_clipboard() if restore else None
    if not set_clipboard(text):
        raise RuntimeError("Clipboard is busy")
    time.sleep(0.03)
    _chord("v")
    if restore and prev is not None:
        time.sleep(0.35)  # give the target app time to read the clipboard first
        if get_clipboard() == text:
            set_clipboard(prev)


def copy_selection():
    """Copy whatever is selected in the front app. Returns the text, or None if nothing was selected."""
    prev = get_clipboard()
    sentinel = f"⁣murmur{time.time()}"
    set_clipboard(sentinel)
    _chord("c")
    got = None
    for _ in range(25):
        time.sleep(0.02)
        cur = get_clipboard()
        if cur is not None and cur != sentinel:
            got = cur
            break
    if prev is not None:
        set_clipboard(prev)
    return got


# ------------------------------------------------------------------ install bits
def launch_command():
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    return pyw, os.path.join(ROOT, "Murmur.pyw")


def set_launch_at_startup(on):
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                         winreg.KEY_SET_VALUE)
    try:
        if on:
            exe, script = launch_command()
            winreg.SetValueEx(key, "Murmur", 0, winreg.REG_SZ, f'"{exe}" "{script}"')
        else:
            try:
                winreg.DeleteValue(key, "Murmur")
            except FileNotFoundError:
                pass
    finally:
        winreg.CloseKey(key)


def make_shortcut(path):
    import win32com.client
    exe, script = launch_command()
    sh = win32com.client.Dispatch("WScript.Shell").CreateShortcut(path)
    sh.TargetPath = exe
    sh.Arguments = f'"{script}"'
    sh.WorkingDirectory = ROOT
    sh.IconLocation = ICON_PATH
    sh.Description = "Murmur: talk instead of typing"
    sh.Save()


def start_menu_shortcut():
    return os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs", "Murmur.lnk")


def desktop_shortcut():
    import win32com.client
    return os.path.join(win32com.client.Dispatch("WScript.Shell").SpecialFolders("Desktop"), "Murmur.lnk")


def ensure_start_menu_shortcut():
    try:
        link = start_menu_shortcut()
        if not os.path.exists(link):
            make_shortcut(link)
    except Exception:
        log.exception("Start menu shortcut")
