"""Settings, paths and logging for Murmur."""
import copy
import json
import logging
import os
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
MODELS = os.path.join(DATA, "models")
SOUNDS = os.path.join(DATA, "sounds")
for _d in (DATA, MODELS, SOUNDS):
    os.makedirs(_d, exist_ok=True)

SETTINGS_PATH = os.path.join(DATA, "settings.json")
HISTORY_PATH = os.path.join(DATA, "history.db")
ICON_PATH = os.path.join(DATA, "murmur.ico")
LOG_PATH = os.path.join(DATA, "murmur.log")

logging.basicConfig(
    filename=LOG_PATH,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("murmur")

HOTKEY_PRESETS = [
    ("alt+c", "Alt + C"),
    ("ctrl+windows", "Ctrl + Win"),
    ("right ctrl", "Right Ctrl"),
    ("right alt", "Right Alt"),
    ("ctrl+shift", "Ctrl + Shift"),
]

WHISPER_MODELS = [
    ("large-v3-turbo", "Large v3 Turbo — most accurate (GPU)"),
    ("distil-large-v3", "Distil Large v3 — English, fast"),
    ("small.en", "Small — English, light on memory"),
    ("base.en", "Base — English, runs on any PC"),
]

LANGUAGES = [
    ("en", "English"),
    ("auto", "Detect automatically"),
    ("es", "Spanish"),
    ("fr", "French"),
    ("de", "German"),
    ("hi", "Hindi"),
    ("pt", "Portuguese"),
    ("it", "Italian"),
    ("ja", "Japanese"),
    ("zh", "Chinese"),
]

DEFAULTS = {
    "hotkey": "alt+c",
    "command_modifier": "auto",
    "agent_hotkey": "alt+v",
    "pilot_hotkey": "alt+x",
    "voice": "af_heart",
    "email_app": "gmail",
    "paste_last_hotkey": "alt+shift+z",
    "language": "en",
    "whisper_model": "large-v3-turbo",
    "device": "auto",
    "ai_cleanup": True,
    "ollama_model": "qwen2.5:7b-instruct",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_keep_alive": "15m",
    "reasoning_model": "qwen3:8b",
    "mic_device": None,
    "sounds": True,
    "show_idle_bar": True,
    "sidebar_open": False,
    "launch_at_startup": False,
    "trailing_space": True,
    "voice_commands": True,
    "styles": {"personal": "casual", "work": "formal", "email": "formal", "other": "formal"},
    "dictionary": [],
    "replacements": [],
    "snippets": [],
}


class Settings:
    def __init__(self):
        self._lock = threading.Lock()
        self._data = copy.deepcopy(DEFAULTS)
        if os.path.exists(SETTINGS_PATH):
            try:
                with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                for k, v in saved.items():
                    if k == "styles" and isinstance(v, dict):
                        self._data["styles"].update(v)
                    else:
                        self._data[k] = v
            except Exception:
                log.exception("Could not read settings; using defaults")
        self.save()

    def __getitem__(self, key):
        with self._lock:
            return copy.deepcopy(self._data.get(key, DEFAULTS.get(key)))

    def __setitem__(self, key, value):
        with self._lock:
            self._data[key] = value
        self.save()

    def save(self):
        with self._lock:
            tmp = SETTINGS_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, SETTINGS_PATH)
