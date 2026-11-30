"""Lightweight live social and party-life state."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


@dataclass
class MemoryStream:
    events: list[tuple[float, str, str]] = field(default_factory=list)

    def record(self, now: float, kind: str, detail: str) -> None:
        detail = " ".join(str(detail).split())[:200]
        self.events.append((float(now), kind, detail))
        if len(self.events) > 500:
            del self.events[:-500]

    def recent(self, kind: str, limit: int = 10) -> list[tuple[float, str, str]]:
        return [event for event in reversed(self.events) if event[1] == kind][:limit]


@dataclass
class ActivityTracker:
    durations: dict[str, float] = field(default_factory=lambda: Counter())
    current: str = "idle"
    since: float = 0.0

    def switch(self, activity: str, now: float) -> None:
        activity = str(activity)
        if now < self.since:
            self.since = now
        if activity == self.current:
            return
        self.durations[self.current] = self.durations.get(self.current, 0.0) + max(0.0, now - self.since)
        self.current, self.since = activity, now

    def snapshot(self, now: float) -> dict[str, float]:
        out = dict(self.durations)
        out[self.current] = out.get(self.current, 0.0) + max(0.0, now - self.since)
        total = sum(out.values())
        return {name: round(seconds * 100 / total, 1) if total else 0.0
                for name, seconds in out.items()}


def parse_owner_command(text: str) -> str | None:
    words = " ".join(str(text).lower().strip().strip("!?").split())
    if words in ("follow me", "follow"):
        return "follow"
    if words in ("go sell", "sell", "go restock", "restock"):
        return "sell"
    if words.startswith("come to "):
        return "town:" + words.removeprefix("come to ").strip()
    if words in ("what is your plan", "what's your plan", "what are you doing"):
        return "plan"
    if words in ("brb", "hold position", "stay"):
        return "hold"
    return None
