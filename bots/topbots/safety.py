"""Fail-safe bot ground rules and kill switch."""
from __future__ import annotations

import time
from pathlib import Path


GROUND_RULES = (
    "never solve an anti-bot picture check",
    "never PK the owner unless explicitly asked",
    "never scam or spam world chat",
    "only trade with the owner or party",
)


def kill_switch_active(path: str | Path) -> bool:
    return Path(path).is_file()


class SendRateLimiter:
    def __init__(self, per_second: float = 8.0):
        if per_second <= 0:
            raise ValueError("per-second limit must be positive")
        self.minimum_gap = 1.0 / per_second
        self.last_sent = 0.0

    def wait(self) -> float:
        now = time.monotonic()
        delay = max(0.0, self.last_sent + self.minimum_gap - now)
        if delay:
            time.sleep(delay)
        self.last_sent = time.monotonic()
        return delay


def owner_trade_allowed(owner_name: str, character_name: str,
                        party_names: tuple[str, ...]) -> bool:
    needle = character_name.casefold()
    if owner_name and needle == owner_name.casefold():
        return True
    return needle in {name.casefold() for name in party_names}
