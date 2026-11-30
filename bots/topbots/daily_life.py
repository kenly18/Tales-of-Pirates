"""Daily play schedules for live bots.

Schedules are local-time planning only. The class never logs in or changes a server
connection; the runner owns credentials and reconnect behavior.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class PlaySchedule:
    profile: str = "evening"
    always_on: bool = False
    seed: str = ""

    def __post_init__(self):
        if self.profile not in {"evening", "weekend", "night_owl"}:
            raise ValueError("schedule profile must be evening, weekend, or night_owl")

    def _rng(self) -> random.Random:
        return random.Random(str(self.seed))

    def active_at(self, now: datetime) -> bool:
        if self.always_on:
            return True
        if self.profile == "night_owl":
            return now.hour >= 22 or now.hour < 3
        if self.profile == "weekend":
            return now.weekday() >= 5 and 10 <= now.hour < 23
        return now.weekday() < 5 and 18 <= now.hour < 24

    def session_bounds(self, now: datetime) -> tuple[datetime, datetime]:
        rng = self._rng()
        # Start in the profile window and draw a long-tailed session length.
        minimum = 90 * 60
        maximum = 5 * 60 * 60
        length = min(maximum, max(minimum, rng.gammavariate(2.2, 55 * 60)))
        return now, now + timedelta(seconds=length)

    def afk_bounds(self) -> tuple[float, float]:
        return (5 * 60, 20 * 60)
