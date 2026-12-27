"""Keeps a running record of what each request cost."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .config import DATA


class Ledger:
    def __init__(self, path: Path = DATA / "spend.jsonl"):
        self.path = path

    def add(self, model: str, dollars: float) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"at": datetime.now().isoformat(timespec="seconds"), "model": model, "usd": round(dollars, 6)}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def month_total(self, now: datetime | None = None) -> float:
        month = (now or datetime.now()).strftime("%Y-%m")
        total = 0.0
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return 0.0
        for line in lines:
            try:
                row = json.loads(line)
                if row["at"].startswith(month):
                    total += float(row["usd"])
            except (ValueError, KeyError, TypeError):
                continue
        return total
