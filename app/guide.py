"""How to use Murmur, with the user's own keys. Shown at the end of setup and on the How to use page."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout

from .hotkeys import MODS, command_modifier, join, keys_of, parse
from .look import Caps, card, label

OLLAMA, CLAUDE = "Ollama", "an API key"


def twice(hotkey):
    keys = keys_of(hotkey)
    return keys + [keys[-1] if hotkey.split("+")[-1] not in MODS else "twice"]


def topics(settings):
    """[(title, keys, what it does, things to say, what it needs)]. A topic whose hotkey is off is left out."""
    talk, agent, pilot = settings["hotkey"], settings["agent_hotkey"], settings["pilot_hotkey"]
    mods, last = parse(talk)
    command = join({*mods, command_modifier(settings)}, last)
    rows = [
        ("Dictate", keys_of(talk), "Hold the keys, talk, and let go. Your words appear where the cursor is, in any app, without the "
         "ums and false starts.", ["let’s meet at 4, sorry, 5"], None),
        ("Dictate hands-free", twice(talk), "Double-tap instead of holding, and talk as long as you like. Press the keys once more to "
         "finish.", [], None),
        ("Change text by voice", keys_of(command), "Select some text, hold the keys and say what to change. With nothing selected, it "
         "writes something new.", ["make this shorter", "write a thank-you note to my coach"], OLLAMA),
        ("Assistant", keys_of(agent), "Small jobs, done for free on this PC: open apps, search, play music, draft emails.",
         ["open Discord", "volume to 30", "set a timer for 10 minutes"], OLLAMA),
        ("PC Pilot", keys_of(pilot), "Bigger jobs. It looks at your screen and works with its own orange pointer. It asks before it "
         "sends, buys or deletes anything.", ["find a cheap flight to Denver in June and show me the best three"], CLAUDE),
        ("Keep your mouse", keys_of(pilot), "Add “in the background” and PC Pilot works in its own hidden browser while you do something else. "
         "Good for websites, and it can save what it finds as a Word document.",
         ["in the background, find three good laptops under $900 and put them in a Word doc"], CLAUDE),
        ("Explain it to me", keys_of(pilot), "Ask PC Pilot to explain something, and it draws it step by step and reads it aloud.",
         ["explain how a pulley works", "where do I click to change my wallpaper"], CLAUDE),
        ("Paste again", keys_of(settings["paste_last_hotkey"]), "Pastes your last dictation again.", [], None),
        ("Stop", ["Esc"], "Cancels a recording. Press Esc twice to stop PC Pilot, or use Ctrl + Alt + Q.", [], None),
    ]
    return [r for r in rows if r[1]]


def topic_card(title, keys, about, examples, needs, missing):
    c = card()
    v = QVBoxLayout(c)
    v.setContentsMargins(20, 15, 20, 16)
    v.setSpacing(6)
    top = QHBoxLayout()
    top.addWidget(label(title, "section"))
    top.addStretch(1)
    top.addWidget(Caps(keys))
    v.addLayout(top)
    v.addWidget(label(about, "sub", wrap=True))
    for ex in examples:
        v.addWidget(label(f"“{ex}”", "example", wrap=True))
    if needs in missing:
        v.addWidget(label(f"Needs {needs}", "needs"), 0, Qt.AlignLeft)
    v.addStretch(1)
    return c


def missing(ctl):
    """What the user hasn't set up."""
    return {n for n, ok in ((OLLAMA, ctl.polisher.available), (CLAUDE, ctl.can_pilot())) if not ok}
