"""Editable character identity traits shared by the simulator and live mind prompt."""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class Profile:
    """A stable identity seed. These traits describe a character; they do not pick actions."""
    name: str
    achievement: float = 0.5
    social: float = 0.5
    immersion: float = 0.5
    caution: float = 0.5
    aggression: float = 0.5
    chattiness: float = 0.5
    patience: float = 0.5

    @classmethod
    def for_name(cls, name: str) -> "Profile":
        rng = random.Random(f"profile:{name}")

        def trait(mean: float = 0.5, spread: float = 0.22) -> float:
            return round(min(1.0, max(0.0, rng.gauss(mean, spread))), 2)

        return cls(name=name, achievement=trait(), social=trait(), immersion=trait(),
                   caution=trait(), aggression=trait(0.45), chattiness=trait(0.45), patience=trait())

    def summary(self) -> str:
        traits = {"achiever": self.achievement, "socializer": self.social, "explorer": self.immersion}
        top = max(traits, key=traits.get)
        mood = "careful" if self.caution > 0.6 else "bold" if self.aggression > 0.6 else "easygoing"
        return f"{mood} {top}"

