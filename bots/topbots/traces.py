"""Opt-in owner-trace recording and bounded replay helpers.

Passwords are never accepted. This module records only explicit bot-facing events
and never claims that movement is human-verified until H1 data exists.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class HumanTrace:
    map_name: str
    points: list[tuple[int, int]] = field(default_factory=list)
    actions: list[tuple[float, str]] = field(default_factory=list)


class TraceRecorder:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, map_name: str, x: int, y: int, action: str,
               now: float) -> None:
        event = {"map": str(map_name), "x": int(x), "y": int(y),
                 "action": str(action)[:80], "at": float(now)}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")


def trace_near(trace: HumanTrace, x: int, y: int, radius: int = 600) -> tuple[int, int] | None:
    if not trace.points:
        return None
    nearest = min(trace.points, key=lambda p: math.hypot(p[0] - x, p[1] - y))
    if math.hypot(nearest[0] - x, nearest[1] - y) > radius:
        return None
    index = trace.points.index(nearest)
    if index + 1 >= len(trace.points):
        return nearest
    return trace.points[index + 1]
