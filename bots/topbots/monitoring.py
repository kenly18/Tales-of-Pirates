"""Structured bot telemetry, redaction, metrics and local rollups."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


SECRET_PATTERNS = (
    re.compile(r"(?i)(password|passwd|secret|token)\s*[:=]\s*\S+"),
    re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
)


def redact(text: str) -> str:
    out = str(text)
    for pattern in SECRET_PATTERNS:
        out = pattern.sub("[REDACTED]", out)
    return out


class StructuredLogger:
    def __init__(self, bot: str, path: str | Path | None = None, session: str = ""):
        self.bot = bot
        self.session = session
        self.path = Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event_type: str, reason: str = "", **fields) -> dict:
        event = {
            "schema": 1,
            "utc": datetime.now(timezone.utc).isoformat(),
            "bot": redact(self.bot),
            "session": redact(self.session),
            "event_type": event_type,
            "reason": redact(reason),
        }
        event.update({key: redact(str(value)) if isinstance(value, str) else value
                      for key, value in fields.items()})
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event


class Metrics:
    def __init__(self):
        self.counts: Counter = Counter()
        self.activity: Counter = Counter()
        self.decided_at: dict[str, float] = {}

    def record(self, name: str, amount: int = 1) -> None:
        self.counts[name] += amount

    def activity_switch(self, name: str, seconds: float) -> None:
        self.activity[name] += max(0.0, seconds)

    def snapshot(self) -> dict:
        return {"counts": dict(self.counts),
                "activity_seconds": dict(self.activity)}


def bot_likeness_score(events: Iterable[dict]) -> dict:
    rows = list(events)
    party_times = [float(e["duration_s"]) for e in rows
                   if e.get("event_type") == "party" and "duration_s" in e]
    deaths = sum(e.get("event_type") == "death" for e in rows)
    refusals = sum(e.get("event_type") == "refusal" for e in rows)
    activity = Counter(e.get("activity") for e in rows if e.get("activity"))
    entropy = 0.0
    total = sum(activity.values())
    if total:
        import math
        entropy = -sum((n / total) * math.log(n / total, 2) for n in activity.values())
    score = 100
    score -= min(40, refusals * 2)
    score -= min(20, deaths * 5)
    score -= min(15, abs((sum(party_times) / len(party_times) if party_times else 60) - 60) / 10)
    score += min(10, entropy * 2)
    return {"score": round(max(0.0, min(100.0, score)), 1),
            "deaths": deaths, "refusals": refusals,
            "party_count": len(party_times), "activity_entropy_bits": round(entropy, 2)}


def daily_rollup(events: Iterable[dict]) -> dict:
    rows = list(events)
    by_type = Counter(event.get("event_type") for event in rows)
    delays = [float(event["lag_ms"]) for event in rows if isinstance(event.get("lag_ms"), (int, float))]
    delays.sort()
    p50 = delays[len(delays) // 2] if delays else 0.0
    p95 = delays[min(len(delays) - 1, int(len(delays) * 0.95))] if delays else 0.0
    return {"events": len(rows), "event_counts": dict(by_type),
            "lag_p50_ms": p50, "lag_p95_ms": p95,
            "likeness": bot_likeness_score(rows)}
