"""Keeps a running record of what each request cost, and which job it was for."""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

from .config import DATA

_lock = threading.Lock()  # a job may be adding a line while the names are being cleared
GAP = 90  # seconds between requests that aren't marked with a job, before they count as separate jobs


class Ledger:
    def __init__(self, path: Path = DATA / "spend.jsonl"):
        self.path = path

    def add(self, model: str, dollars: float, job: str = "", task: str = "") -> None:
        """`job` is the same for every request of one job, and `task` is what the user asked for."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"at": datetime.now().isoformat(timespec="seconds"), "model": model, "usd": round(dollars, 6)}
        if job:
            row |= {"job": job, "task": " ".join(task.split())[:120]}
        with _lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def rows(self) -> list[dict]:
        """Every request so far. Damaged lines are skipped."""
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                r = json.loads(line)
                datetime.fromisoformat(r["at"])
                out.append({"at": r["at"], "usd": float(r["usd"]), **{k: str(r.get(k, "")) for k in ("model", "job", "task")}})
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return out

    def month_total(self, now: datetime | None = None) -> float:
        month = (now or datetime.now()).strftime("%Y-%m")
        return sum(r["usd"] for r in self.rows() if r["at"].startswith(month))

    def summary(self, now: datetime | None = None) -> dict:
        """What has been spent: in total, this month, today and by model, and the day it started."""
        rows, now = self.rows(), now or datetime.now()
        since = lambda start: sum(r["usd"] for r in rows if r["at"].startswith(start))
        models: dict[str, float] = {}
        for r in rows:
            models[r["model"]] = models.get(r["model"], 0.0) + r["usd"]
        return {"total": since(""), "month": since(now.strftime("%Y-%m")), "today": since(now.strftime("%Y-%m-%d")),
                "models": models, "first": min((r["at"][:10] for r in rows), default="")}

    def jobs(self) -> list[dict]:
        """What each job cost, newest first. Older requests have no job marked, so those are grouped by time."""
        out: list[dict] = []
        for r in self.rows():
            last = out[-1] if out else None
            same = last and last["job"] == r["job"] and (r["job"] or (datetime.fromisoformat(r["at"]) - last["end"]).total_seconds() <= GAP)
            if not same:
                last = {"at": datetime.fromisoformat(r["at"]), "job": r["job"], "task": r["task"], "usd": 0.0, "requests": 0, "models": []}
                out.append(last)
            last["end"] = datetime.fromisoformat(r["at"])
            last["usd"] += r["usd"]
            last["requests"] += 1
            if r["model"] not in last["models"]:
                last["models"].append(r["model"])
        return out[::-1]

    def forget_tasks(self) -> None:
        """Remove what the user asked for, and keep what it cost."""
        with _lock:
            if not self.path.exists():
                return
            kept = []
            for line in self.path.read_text(encoding="utf-8").splitlines():
                try:
                    row = json.loads(line)
                    row.pop("task", None)
                    line = json.dumps(row)
                except (ValueError, AttributeError):
                    continue
                kept.append(line + "\n")
            new = self.path.with_suffix(".tmp")
            new.write_text("".join(kept), encoding="utf-8")
            os.replace(new, self.path)
