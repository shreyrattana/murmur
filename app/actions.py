"""The things the voice agent can do on this PC.

Every action returns a short past-tense summary ("Opened Spotify") or raises ActionError with a
message the user can read in the overlay.
"""
import ctypes
import difflib
import json
import os
import re
import subprocess
import time
import urllib.parse
import webbrowser

import psutil
import win32con
import win32gui
import win32process

from . import system
from .config import DATA, log

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
APPS_CACHE = os.path.join(DATA, "apps.json")
HOME = os.path.expanduser("~")


class ActionError(Exception):
    pass


# ------------------------------------------------------------------ keys
def tap(vk, times=1, delay=0.0):
    for _ in range(times):
        system._key(vk)
        system._key(vk, True)
        if delay:
            time.sleep(delay)


def chord(*vks):
    for v in vks:
        system._key(v)
    time.sleep(0.02)
    for v in reversed(vks):
        system._key(v, True)


# ------------------------------------------------------------------ apps
_apps = []


def load_apps(refresh=False):
    """Start-menu apps as [{name, id}], cached in data/apps.json and refreshed in the background."""
    global _apps
    if os.path.exists(APPS_CACHE) and not refresh:
        try:
            _apps = json.load(open(APPS_CACHE, encoding="utf-8"))
            return _apps
        except Exception:
            pass
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
                             capture_output=True, text=True, timeout=30, creationflags=0x08000000).stdout
        data = json.loads(out)
        _apps = [{"name": a["Name"], "id": a["AppID"]} for a in data if a.get("Name")]
        json.dump(_apps, open(APPS_CACHE, "w", encoding="utf-8"))
    except Exception:
        log.exception("listing apps")
    return _apps


ALIASES = {
    "vs code": "visual studio code", "vscode": "visual studio code", "code": "visual studio code",
    "chrome": "google chrome", "explorer": "file explorer", "files": "file explorer",
    "file manager": "file explorer", "settings": "settings", "calculator": "calculator",
    "terminal": "terminal", "word": "word", "excel": "excel", "powerpoint": "powerpoint",
    "edge": "microsoft edge", "store": "microsoft store", "camera": "camera",
}

UNINSTALLERS = re.compile(r"(?i)uninstall|readme|help|documentation|release notes|website|license")


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def find_app(name):
    if not _apps:
        load_apps()
    q = _norm(ALIASES.get(_norm(name), name))
    apps = [a for a in _apps if not UNINSTALLERS.search(a["name"])]
    names = {_norm(a["name"]): a for a in apps}
    if q in names:
        return names[q]
    starts = [a for n, a in names.items() if n.startswith(q)]
    if starts:
        return sorted(starts, key=lambda a: len(a["name"]))[0]
    words = [a for n, a in names.items() if re.search(r"\b" + re.escape(q) + r"\b", n)]
    if words:
        return sorted(words, key=lambda a: len(a["name"]))[0]
    close = difflib.get_close_matches(q, list(names), n=1, cutoff=0.72)
    return names[close[0]] if close else None


def open_app(name):
    app = find_app(name)
    if not app:
        try:
            os.startfile(name)  # things like "notepad", "calc", "cmd" still work
            return f"Opened {name}"
        except OSError:
            raise ActionError(f"Couldn't find an app called {name}")
    app_id = app["id"]
    if re.match(r"^[a-zA-Z]:\\", app_id) or app_id.startswith("steam://"):
        os.startfile(app_id)
    else:
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app_id])
    return f"Opened {app['name']}"


# ------------------------------------------------------------------ windows
def _windows():
    out = []

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if not title or title in ("Program Manager",):
            return
        if win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
            return
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            exe = psutil.Process(pid).name().lower().replace(".exe", "")
        except Exception:
            exe = ""
        out.append((hwnd, title, exe))
    win32gui.EnumWindows(cb, None)
    return out


EXE_HINTS = {"visual studio code": "code", "vs code": "code", "file explorer": "explorer",
             "google chrome": "chrome", "microsoft edge": "msedge", "edge": "msedge", "word": "winword",
             "teams": "ms-teams", "unreal": "unrealeditor", "terminal": "windowsterminal"}


def find_window(name):
    q = _norm(name)
    exe_q = EXE_HINTS.get(q, q.replace(" ", ""))
    wins = _windows()
    for hwnd, title, exe in wins:
        if exe == exe_q or exe.startswith(exe_q):
            return hwnd, title
    for hwnd, title, exe in wins:
        if q and q in _norm(title):
            return hwnd, title
    close = difflib.get_close_matches(q, [_norm(t) for _, t, _ in wins], n=1, cutoff=0.6)
    if close:
        for hwnd, title, _ in wins:
            if _norm(title) == close[0]:
                return hwnd, title
    return None, None


def focus_hwnd(hwnd):
    fg = user32.GetForegroundWindow()
    fg_tid = user32.GetWindowThreadProcessId(fg, None)
    me = kernel32.GetCurrentThreadId()
    user32.AttachThreadInput(me, fg_tid, True)
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, win32con.SW_RESTORE)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        user32.AttachThreadInput(me, fg_tid, False)
    time.sleep(0.15)
    return user32.GetForegroundWindow() == hwnd


def _target(app):
    if app:
        hwnd, title = find_window(app)
        if not hwnd:
            raise ActionError(f"{app} isn't open")
        focus_hwnd(hwnd)
        return hwnd, title
    hwnd = user32.GetForegroundWindow()
    return hwnd, win32gui.GetWindowText(hwnd)


def switch_to(app):
    hwnd, title = find_window(app)
    if not hwnd:
        return open_app(app)
    focus_hwnd(hwnd)
    return f"Switched to {app}"


def window(action, app=None):
    LWIN, LEFT, RIGHT, UP, DOWN = 0x5B, 0x25, 0x27, 0x26, 0x28
    if action == "show_desktop":
        chord(LWIN, 0x44)
        return "Showed the desktop"
    hwnd, title = _target(app)
    label = app or "the window"
    if action == "minimize":
        user32.ShowWindow(hwnd, win32con.SW_MINIMIZE)
        return f"Minimized {label}"
    if action == "maximize":
        user32.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        return f"Maximized {label}"
    if action == "restore":
        user32.ShowWindow(hwnd, win32con.SW_RESTORE)
        return f"Restored {label}"
    if action in ("snap_left", "snap_right"):
        user32.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.1)
        chord(LWIN, LEFT if action == "snap_left" else RIGHT)
        time.sleep(0.25)
        tap(0x1B)  # dismiss the Snap Assist picker
        return f"Moved {label} to the {'left' if action == 'snap_left' else 'right'}"
    if action == "close":
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        return f"Closed {label}"
    raise ActionError(f"Unknown window action {action}")


# ------------------------------------------------------------------ web
SEARCH_URLS = {
    "google": "https://www.google.com/search?q={}",
    "youtube": "https://www.youtube.com/results?search_query={}",
    "images": "https://www.google.com/search?tbm=isch&q={}",
    "maps": "https://www.google.com/maps/search/{}",
    "amazon": "https://www.amazon.com/s?k={}",
    "reddit": "https://www.reddit.com/search/?q={}",
    "github": "https://github.com/search?q={}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={}",
    "spotify": "spotify:search:{}",
}


def open_url(url):
    if not re.match(r"^[a-z][a-z0-9+.-]*:", url):
        url = "https://" + url
    if url.startswith(("http://", "https://")):
        webbrowser.open(url)
    else:
        os.startfile(url)
    host = re.sub(r"^[a-z]+:(//)?(www\.)?", "", url).split("/")[0].split("?")[0]
    return f"Opened {host}"


def web_search(query, site="google"):
    tpl = SEARCH_URLS.get((site or "google").lower(), SEARCH_URLS["google"])
    q = urllib.parse.quote(query) if tpl.startswith("spotify") else urllib.parse.quote_plus(query)
    open_url(tpl.format(q))
    return f"Searched {site.title() if site else 'Google'} for “{query}”"


def compose_email(to="", subject="", body="", app="gmail"):
    to = to if "@" in (to or "") else ""
    q = urllib.parse.quote
    if app == "outlook":
        url = f"https://outlook.live.com/mail/0/deeplink/compose?to={q(to)}&subject={q(subject)}&body={q(body)}"
    elif app == "default":
        url = f"mailto:{q(to)}?subject={q(subject)}&body={q(body)}"
    else:
        url = f"https://mail.google.com/mail/?view=cm&fs=1&to={q(to)}&su={q(subject)}&body={q(body)}"
    open_url(url)
    return "Opened an email draft" + (f" to {to}" if to else "") + " (not sent)"


# ------------------------------------------------------------------ media / volume / system
MEDIA = {"play_pause": 0xB3, "play": 0xB3, "pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2,
         "mute": 0xAD, "unmute": 0xAD}


def media(action):
    vk = MEDIA.get(action)
    if not vk:
        raise ActionError(f"Unknown media action {action}")
    tap(vk)
    return {"next": "Skipped to the next track", "previous": "Went back a track", "mute": "Muted",
            "unmute": "Unmuted", "stop": "Stopped playback"}.get(action, "Toggled play/pause")


def set_volume(percent):
    p = max(0, min(100, int(percent)))
    tap(0xAE, 50)                    # volume down to 0 (each press is 2%)
    tap(0xAF, round(p / 2))
    return f"Set volume to {p}%"


def change_volume(amount):
    a = int(amount)
    tap(0xAF if a > 0 else 0xAE, max(1, round(abs(a) / 2)))
    return f"Turned the volume {'up' if a > 0 else 'down'}"


SETTINGS_PAGES = {
    "bluetooth": "bluetooth", "wifi": "network-wifi", "network": "network", "display": "display",
    "sound": "sound", "notifications": "notifications", "focus": "focus", "do not disturb": "notifications",
    "battery": "batterysaver", "power": "powersleep", "apps": "appsfeatures", "default apps": "defaultapps",
    "updates": "windowsupdate", "windows update": "windowsupdate", "background": "personalization-background",
    "wallpaper": "personalization-background", "themes": "themes", "mouse": "mousetouchpad",
    "keyboard": "keyboard", "privacy": "privacy", "storage": "storagesense", "night light": "nightlight",
    "printers": "printers", "about": "about", "accounts": "yourinfo", "language": "regionlanguage",
    "time": "dateandtime", "microphone": "privacy-microphone", "startup": "startupapps",
}


def open_settings(page="home"):
    key = (page or "").lower().strip()
    uri = SETTINGS_PAGES.get(key)
    if not uri:
        close = difflib.get_close_matches(key, list(SETTINGS_PAGES), n=1, cutoff=0.6)
        uri = SETTINGS_PAGES[close[0]] if close else ""
    os.startfile("ms-settings:" + uri)
    return f"Opened {page or 'Settings'} settings"


def system_action(action):
    if action == "lock":
        user32.LockWorkStation()
        return "Locked the PC"
    if action == "screenshot":
        chord(0x5B, 0x10, 0x53)  # Win+Shift+S
        return "Opened the screenshot tool"
    if action == "task_manager":
        chord(0x11, 0x10, 0x1B)
        return "Opened Task Manager"
    if action == "sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return "Putting the PC to sleep"
    if action == "restart":
        subprocess.Popen(["shutdown", "/r", "/t", "5"])
        return "Restarting in 5 seconds"
    if action == "shutdown":
        subprocess.Popen(["shutdown", "/s", "/t", "5"])
        return "Shutting down in 5 seconds"
    if action == "empty_clipboard":
        system.set_clipboard("")
        return "Cleared the clipboard"
    raise ActionError(f"Unknown system action {action}")


# ------------------------------------------------------------------ files
KNOWN_FOLDERS = {
    "desktop": os.path.join(HOME, "Desktop"), "downloads": os.path.join(HOME, "Downloads"),
    "documents": os.path.join(HOME, "Documents"), "pictures": os.path.join(HOME, "Pictures"),
    "photos": os.path.join(HOME, "Pictures"), "videos": os.path.join(HOME, "Videos"),
    "music": os.path.join(HOME, "Music"), "home": HOME, "user": HOME,
    "recycle bin": "shell:RecycleBinFolder", "this pc": "shell:MyComputerFolder",
}


def find_folder(name):
    q = _norm(name)
    if q in KNOWN_FOLDERS:
        return KNOWN_FOLDERS[q]
    if os.path.isdir(name):
        return name
    roots = [HOME] + [p for p in KNOWN_FOLDERS.values() if os.path.isdir(p)]
    cands = []
    for r in dict.fromkeys(roots):
        try:
            for d in os.scandir(r):
                if d.is_dir() and not d.name.startswith("."):
                    cands.append(d.path)
                    if r != HOME:
                        try:
                            cands += [s.path for s in os.scandir(d.path) if s.is_dir() and not s.name.startswith(".")]
                        except OSError:
                            pass
        except OSError:
            pass
    by_name = {}
    for c in cands:
        by_name.setdefault(_norm(os.path.basename(c)).replace(" ", ""), c)
    q = q.replace(" ", "")
    if q in by_name:
        return by_name[q]
    close = difflib.get_close_matches(q, list(by_name), n=1, cutoff=0.75)
    return by_name[close[0]] if close else None


def open_folder(name):
    path = find_folder(name)
    if not path:
        raise ActionError(f"Couldn't find a folder called {name}")
    os.startfile(path)
    return f"Opened {os.path.basename(path.rstrip(os.sep)) or name}"


def find_files(query, folder=""):
    root = find_folder(folder) if folder else HOME
    root = root or HOME
    url = "search-ms:displayname=" + urllib.parse.quote(f"Results for {query}") + \
          "&crumb=System.Generic.String%3A" + urllib.parse.quote(query) + \
          "&crumb=location:" + urllib.parse.quote(root)
    os.startfile(url)
    return f"Searching for “{query}”"


def create_folder(name, location="desktop"):
    base = find_folder(location) or os.path.join(HOME, "Desktop")
    safe = re.sub(r'[<>:"/\\|?*]', "", name).strip()
    if not safe:
        raise ActionError("That folder name won't work")
    path = os.path.join(base, safe)
    os.makedirs(path, exist_ok=True)
    os.startfile(base)
    return f"Made a folder “{safe}” in {os.path.basename(base)}"


# ------------------------------------------------------------------ typing / keys
KEY_ALIASES = {"control": "ctrl", "return": "enter", "escape": "esc", "windows": "windows", "win": "windows",
               "del": "delete", "page down": "page down", "pgdn": "page down", "pgup": "page up"}


def press_keys(keys):
    import keyboard
    combo = "+".join(KEY_ALIASES.get(k.strip().lower(), k.strip().lower()) for k in re.split(r"\s*\+\s*", keys))
    system.wait_modifiers_released()
    keyboard.send(combo)
    return f"Pressed {keys}"


def type_text(text):
    system.wait_modifiers_released()
    system.paste_text(text)
    return "Typed it in"


# ------------------------------------------------------------------ clicking by name (UI Automation)
CLICKABLE = {"ButtonControl", "MenuItemControl", "HyperlinkControl", "TabItemControl", "ListItemControl",
             "TreeItemControl", "CheckBoxControl", "RadioButtonControl", "SplitButtonControl",
             "ComboBoxControl", "DataItemControl", "ImageControl", "TextControl"}
RISKY_WORDS = re.compile(r"(?i)\b(send|delete|remove|buy|purchase|pay|order|checkout|check out|submit|post|"
                         r"publish|confirm|unsubscribe|uninstall|sign out|log out|logout|transfer|discard|"
                         r"reply all|empty|format|reset|erase|place order|tweet)\b")


def find_control(name, hwnd=None, timeout=3.0):
    import uiautomation as auto
    hwnd = hwnd or user32.GetForegroundWindow()
    root = auto.ControlFromHandle(hwnd)
    if root is None:
        return None
    q = _norm(name)
    best, best_score = None, 0
    t0 = time.time()
    for ctrl, depth in auto.WalkControl(root, includeTop=False, maxDepth=40):
        if time.time() - t0 > timeout:
            break
        try:
            n = ctrl.Name
            if not n or len(n) > 120:
                continue
            nn = _norm(n)
            if not nn:
                continue
            if nn == q:
                score = 100
            elif nn.startswith(q) or q.startswith(nn) and len(nn) > 3:
                score = 70
            elif q in nn:
                score = 50
            else:
                r = difflib.SequenceMatcher(None, q, nn).ratio()
                score = int(r * 60) if r > 0.8 else 0
            if not score:
                continue
            ct = ctrl.ControlTypeName
            if ct in CLICKABLE:
                score += 10 if ct not in ("TextControl", "ImageControl") else 0
            else:
                score -= 15
            if ctrl.IsOffscreen:
                score -= 40
            if score > best_score:
                best, best_score = ctrl, score
                if score >= 110:
                    break
        except Exception:
            continue
    return best if best_score >= 40 else None


def click(name, app=None):
    import uiautomation as auto
    with auto.UIAutomationInitializerInThread():
        hwnd = _target(app)[0] if app else None
        ctrl = find_control(name, hwnd)
        if ctrl is None:
            raise ActionError(f"Couldn't find “{name}” on screen")
        label = ctrl.Name
        for getter, call in (("GetInvokePattern", "Invoke"), ("GetSelectionItemPattern", "Select"),
                             ("GetTogglePattern", "Toggle"), ("GetExpandCollapsePattern", "Expand")):
            try:
                pat = getattr(ctrl, getter)()
                if pat:
                    getattr(pat, call)()
                    return f"Clicked “{label}”"
            except Exception:
                continue
        ctrl.Click(simulateMove=False)
        return f"Clicked “{label}”"


def control_name_for_confirm(name, app=None):
    """Look up the real label of what would be clicked, so the confirm card can show it."""
    import uiautomation as auto
    with auto.UIAutomationInitializerInThread():
        hwnd = find_window(app)[0] if app else None
        ctrl = find_control(name, hwnd)
        return ctrl.Name if ctrl else name
