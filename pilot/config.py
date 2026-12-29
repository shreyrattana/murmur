"""Models, prices and settings."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "pilot"


@dataclass(frozen=True)
class Model:
    id: str
    label: str
    price_in: float  # dollars per million tokens
    price_out: float
    price_cache_read: float
    updates: bool = False  # can show short progress notes while it works
    fallbacks: bool = False  # can pass a wrongly declined request to another Claude model
    think: bool = False  # only thinks when it's told to
    keeps: bool = False  # Anthropic has to keep requests for 30 days
    role: str = ""  # what it is doing for us: one of ROLES
    max_turns: int = 50


# Every Claude model that can use both a screen and a browser (checked with the API on 2026-12-29).
# Prices: https://platform.claude.com/docs/en/about-claude/pricing
CATALOGUE = {m.id: m for m in (
    Model("claude-haiku-5-5", "Haiku 5.5", 0.10, 0.50, 0.01),
    Model("claude-sonnet-5-6", "Sonnet 5.6", 2.0, 10.0, 0.10, updates=True, fallbacks=True),
    Model("claude-sonnet-5-5", "Sonnet 5.5", 2.0, 10.0, 0.10, updates=True, fallbacks=True),
    Model("claude-sonnet-5", "Sonnet 5", 2.0, 10.0, 0.20),
    Model("claude-opus-5-6", "Opus 5.6", 4.0, 20.0, 0.20, updates=True, fallbacks=True, keeps=True),
    Model("claude-opus-5-5", "Opus 5.5", 4.0, 20.0, 0.20, updates=True, fallbacks=True),
    Model("claude-opus-5", "Opus 5", 5.0, 25.0, 0.50, fallbacks=True),
    Model("claude-opus-4-8", "Opus 4.8", 5.0, 25.0, 0.50, think=True),
    Model("claude-fable-5-2", "Fable 5.2", 8.0, 40.0, 0.20, updates=True, fallbacks=True, keeps=True),
    Model("claude-fable-5-1", "Fable 5.1", 10.0, 50.0, 0.25, updates=True, fallbacks=True, keeps=True),
    Model("claude-fable-5", "Fable 5", 10.0, 50.0, 1.0, keeps=True),
)}
TOO_OLD = re.compile(r"claude-(3|(opus|sonnet|haiku)-4)(-|$)")  # these can't use the screen and browser tools

LADDER = ["quick", "bigger", "expert"]  # a job starts on one of these, and moves up if its model gets stuck
ROLES = (*LADDER, "explain")
TURNS = {"quick": 40, "bigger": 50, "expert": 60}
HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"
PRESETS = {
    "balanced": {"quick": HAIKU, "bigger": SONNET, "expert": OPUS, "explain": SONNET},
    "cheapest": {"quick": HAIKU, "bigger": HAIKU, "expert": SONNET, "explain": HAIKU},
    "best": dict.fromkeys(ROLES, OPUS),
}
CACHE_WRITE = 1.25  # five-minute cache writes cost 1.25x the input price
CENTS_PER_STEP = 0.7  # for each dollar of input price. Measured on real jobs with Haiku and Sonnet, so only a rough guide


_others: dict[str, Model] = {}  # models from other services that the user has chosen, with their prices


def remember(model_id: str, facts: dict) -> None:
    """Keep the name and price of a model from another service. Without a price, it counts as the most expensive."""
    dear = find_model("?")
    _others[model_id] = Model(model_id, str(facts.get("label") or model_id), *(float(facts.get(k, getattr(dear, k))) for k in ("price_in", "price_out", "price_cache_read")))


def find_model(model_id: str) -> Model:
    """A model by its id. One we don't know, such as a newer one, counts as the most expensive, so spend is never understated."""
    if model_id.startswith("ollama:"):  # on this PC, so always free
        return Model(model_id, model_id.removeprefix("ollama:"), 0.0, 0.0, 0.0)
    m = CATALOGUE.get(model_id) or _others.get(model_id) or CATALOGUE.get(re.sub(r"-\d{8}$", "", model_id))
    if m:
        return m
    label = re.sub(r"(\d) (\d)", r"\1.\2", model_id.removeprefix("claude-").replace("-", " ")).title()
    return Model(model_id, label, *(max(getattr(x, k) for x in CATALOGUE.values()) for k in ("price_in", "price_out", "price_cache_read")))


def cost_of(model_id: str, usage) -> float:
    """Dollar cost of one response."""
    m = find_model(model_id)
    fresh = usage.input_tokens or 0
    read = getattr(usage, "cache_read_input_tokens", 0) or 0
    write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    out = usage.output_tokens or 0
    # Haiku 5.5 costs five times as much once a prompt passes 100K tokens.
    k = 5.0 if m.id == HAIKU and fresh + read + write > 100_000 else 1.0
    if m.id.startswith("openai:") and fresh + read + write > 272_000:  # and OpenAI's cost twice as much past this
        k = 2.0
    total = fresh * m.price_in + write * m.price_in * CACHE_WRITE + read * m.price_cache_read + out * m.price_out
    return k * total / 1_000_000


@dataclass
class Settings:
    models: dict = field(default_factory=lambda: dict(PRESETS["balanced"]))  # which Claude model does what
    others: dict = field(default_factory=dict)  # name and prices of chosen models from other services
    custom_url: str = ""  # any other service that works like OpenAI's
    local_model: str = "qwen3:8b"  # sorts requests. "" uses simple rules instead
    free_model: str = "qwen3.5:9b"  # does simple background look-ups, if it is installed
    use_free_model: bool = True
    ollama_url: str = "http://127.0.0.1:11434"
    month_cap: float = 10.0  # stop for the month at this much spend
    task_cap: float = 1.0  # ask before a single task goes past this
    ask_every_action: bool = False
    orb_spot: str = "center"  # or "left" / "right", along the top of the screen

    def model(self, role: str) -> Model:
        return replace(find_model(self.models[role]), role=role, max_turns=TURNS.get(role, 50))

    def stronger(self, role: str) -> str | None:
        """Where a job goes when its model gets stuck: the next step up that has a different model."""
        if role in LADDER:
            return next((r for r in LADDER[LADDER.index(role) + 1:] if self.models[r] != self.models[role]), None)
        return None

    @classmethod
    def load(cls, path: Path = DATA / "settings.json") -> "Settings":
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name for f in fields(cls)}
        s = cls(**{k: v for k, v in raw.items() if k in known})
        saved = s.models if isinstance(s.models, dict) else {}
        s.models = {r: saved[r] if isinstance(saved.get(r), str) and saved[r] else PRESETS["balanced"][r] for r in ROLES}
        s.others = s.others if isinstance(s.others, dict) else {}
        for model_id, facts in s.others.items():
            remember(model_id, facts if isinstance(facts, dict) else {})
        return s

    def choose(self, role: str, model_id: str, facts: dict | None = None) -> None:
        """Use a model for something. `facts` holds the name and price of one from another service."""
        self.models[role] = model_id
        if facts and model_id not in CATALOGUE:
            self.others[model_id] = {k: facts[k] for k in ("label", "price_in", "price_out", "price_cache_read") if k in facts}
            remember(model_id, facts)
        self.others = {k: v for k, v in self.others.items() if k in self.models.values()}

    def save(self, path: Path = DATA / "settings.json") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
