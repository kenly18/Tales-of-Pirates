"""Small verified motivation profile for live bot planning."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Motivation:
    achievement: float = 0.34
    social: float = 0.33
    immersion: float = 0.33

    def __post_init__(self):
        values = (self.achievement, self.social, self.immersion)
        if any(v < 0 or v > 1 for v in values):
            raise ValueError("motivation weights must be between 0 and 1")

    @property
    def normalized(self) -> "Motivation":
        total = self.achievement + self.social + self.immersion
        if total <= 0:
            return Motivation()
        return Motivation(self.achievement / total, self.social / total,
                          self.immersion / total)

    def choose(self, activities: dict[str, float]) -> str:
        weights = {
            "achievement": self.achievement,
            "social": self.social,
            "immersion": self.immersion,
        }
        def score(name: float) -> float:
            return name
        ranked = sorted(activities, key=lambda name:
                        -activities[name] * (weights.get(name, 0.0)
                                             if name in weights else 0.34))
        return ranked[0] if ranked else "hunt"
