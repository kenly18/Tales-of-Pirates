"""Validated daily plans and verified routine library."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DailyPlan:
    bot: str
    created_at: float = field(default_factory=time.time)
    goals: list[str] = field(default_factory=list)
    status: str = "planned"

    def revise(self, reason: str) -> None:
        self.status = "revised:" + " ".join(str(reason).split())[:120]

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "bot": self.bot, "created_at": self.created_at,
            "goals": self.goals, "status": self.status,
        }, ensure_ascii=False), encoding="utf-8")


class RoutineLibrary:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.routines: dict[str, dict] = {}
        if self.path.is_file():
            try:
                self.routines = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.routines = {}

    def verify(self, name: str, outcome: dict) -> bool:
        success = bool(outcome.get("success"))
        if success:
            self.routines[name] = {
                "verified": True,
                "last_outcome": outcome,
                "uses": int(self.routines.get(name, {}).get("uses", 0)) + 1,
            }
            self.save()
        return success

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.routines, ensure_ascii=False),
                             encoding="utf-8")
