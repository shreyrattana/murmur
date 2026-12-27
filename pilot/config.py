"""Models, prices and settings."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "pilot"


@dataclass(frozen=True)
class Model:
    tier: str
    id: str
    label: str
    price_in: float  # dollars per million tokens
    price_out: float
    price_cache_read: float
    max_turns: int
    # The newest Sonnet and Opus can show short progress notes and retry a declined request.
    updates: bool = True


MODELS = {
    "haiku": Model("haiku", "claude-haiku-5-5", "Haiku 5.5", 0.10, 0.50, 0.01, 40, updates=False),
    "sonnet": Model("sonnet", "claude-sonnet-5-6", "Sonnet 5.6", 2.0, 10.0, 0.10, 50),
    "opus": Model("opus", "claude-opus-5-6", "Opus 5.6", 4.0, 20.0, 0.20, 60),
}
LADDER = ["haiku", "sonnet", "opus"]
CACHE_WRITE = 1.25  # five-minute cache writes cost 1.25x the input price


def cost_of(model_id: str, usage) -> float:
    """Dollar cost of one response. Unknown models are priced as Opus, so spend is never understated."""
    m = next((x for x in MODELS.values() if model_id.startswith(x.id)), MODELS["opus"])
    fresh = usage.input_tokens or 0
    read = getattr(usage, "cache_read_input_tokens", 0) or 0
    write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    out = usage.output_tokens or 0
    # Haiku 5.5 costs five times as much once a prompt passes 100K tokens.
    k = 5.0 if m.tier == "haiku" and fresh + read + write > 100_000 else 1.0
    total = fresh * m.price_in + write * m.price_in * CACHE_WRITE + read * m.price_cache_read + out * m.price_out
    return k * total / 1_000_000


@dataclass
class Settings:
    local_model: str = "qwen3:8b"
    ollama_url: str = "http://127.0.0.1:11434"
    month_cap: float = 100.0  # stop for the month at this much spend
    task_cap: float = 1.0  # ask before a single task goes past this
    ask_every_action: bool = False
    orb_spot: str = "center"  # or "left" / "right", along the top of the screen

    @classmethod
    def load(cls, path: Path = DATA / "settings.json") -> "Settings":
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self, path: Path = DATA / "settings.json") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
