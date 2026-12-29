"""Picks the cheapest model that should manage a request, using the free local model."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from .config import Settings
from .teach import wants_lesson

TIERS = ("local", "quick", "bigger", "expert")

SORT_PROMPT = """You sort requests for a Windows assistant that can see and control the user's screen.

screen: true if the request means doing something on the PC or a website, or looking at what is on the screen.
False if a written answer alone is enough.

level:
- "local": screen is false, and the request already contains everything needed: rewording or fixing text it includes,
  simple sums, a greeting. Any question about the world (people, sport, history, how things work, news, prices, code,
  advice) is not local.
- "quick": screen tasks with a few obvious steps, such as opening an app or site, one search, changing one setting,
  playing something. Also short factual questions.
- "bigger": the normal choice for screen tasks with several steps: filling in forms, comparing a few things, moving
  information between pages or apps, tidying files, working through a list. Also questions that need a real explanation.
- "expert": only for expert work: 3D design, video editing, building complex spreadsheets, long research reports,
  or fixing something that keeps going wrong.

A stronger model can take over later, so if you are unsure between quick, bigger and expert, choose the lower one.

Examples:
"make this sound friendlier: send me the file" -> {"screen": false, "level": "local"}
"how tall is mount everest" -> {"screen": false, "level": "quick"}
"open the calculator" -> {"screen": true, "level": "quick"}
"look up five laptops under $900 and list them in a note" -> {"screen": true, "level": "bigger"}
"cut my gameplay clip into a 30 second edit in DaVinci Resolve" -> {"screen": true, "level": "expert"}"""

SORT_SCHEMA = {
    "type": "object",
    "properties": {"screen": {"type": "boolean"}, "level": {"type": "string", "enum": list(TIERS)}},
    "required": ["screen", "level"],
}


@dataclass
class Route:
    screen: bool
    tier: str
    by: str  # who decided: "local model", "keywords" or "you"
    teach: bool = False  # explain it by drawing


class Local:
    """A model running on this PC through Ollama."""

    def __init__(self, settings: Settings, context: int = 8192):
        self.s, self.context = settings, context

    def chat(self, system: str, user: str, schema: dict | None = None, timeout: float = 60) -> str:
        body = {
            "model": self.s.local_model, "stream": False, "think": False, "keep_alive": "5m",
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "options": {"temperature": 0 if schema else 0.4, "num_ctx": self.context, "num_predict": 60 if schema else 1200},
        }
        if schema:
            body["format"] = schema
        req = urllib.request.Request(self.s.ollama_url.rstrip("/") + "/api/chat", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())["message"]["content"].strip()


SCREEN_WORDS = re.compile(r"\b(open|click|go to|find|search|play|download|upload|install|close|turn (on|off)|switch|"
                          r"set|change|fill|book|buy|order|send|post|email|message|type|screen|window|tab|browser|app|"
                          r"website|file|folder|settings?|log ?in|scroll|move|copy|paste|screenshot|delete|rename)\b", re.I)
HARD_WORDS = re.compile(r"\b(research|compare|analy[sz]e|spreadsheet|excel|report|every|all of|each|plan|edit (a|the|my) "
                        r"video|cad|fusion|blender|resolve|premiere|debug|budget|taxes?)\b", re.I)


def by_keywords(task: str) -> Route:
    screen = bool(SCREEN_WORDS.search(task))
    hard = len(HARD_WORDS.findall(task)) + (len(task) > 300) + (len(re.findall(r"\b(then|and|after)\b", task, re.I)) > 2)
    return Route(screen, "expert" if hard >= 3 else "bigger" if hard else "quick", "keywords")


SIMPLE = re.compile(r"(?:please |can you |could you |hey |ok(?:ay)?,? )*(open|launch|start|play|pause|resume|skip|search|google|"
                    r"look up|go to|show me|turn (?:on|off|up|down)|mute|unmute|close|click|scroll|minimi[sz]e|maximi[sz]e)\b", re.I)


def pick(task: str, local: Local) -> Route:
    if wants_lesson(task):
        return Route(True, "explain", "keywords", teach=True)
    # Short, plain commands go straight to the quick model, without waiting for the local one to wake up.
    if SIMPLE.match(task.strip()) and len(task.split()) <= 14 and not HARD_WORDS.search(task):
        return Route(True, "quick", "keywords")
    if not getattr(getattr(local, "s", None), "local_model", "x"):  # sorting with a local model is switched off
        return by_keywords(task)
    try:
        raw = json.loads(local.chat(SORT_PROMPT, task, SORT_SCHEMA, timeout=45))
        screen, tier = bool(raw["screen"]), raw["level"]
        if tier not in TIERS:
            raise ValueError(tier)
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        return by_keywords(task)
    if screen and tier == "local":
        tier = "quick"  # the local model can't see the screen
    return Route(screen, tier, "local model")
