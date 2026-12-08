"""Read-only live comparison for an offline policy under the existing supervisor lease."""
from __future__ import annotations

from pathlib import Path

from stable_baselines3 import PPO

from .bridge import ACTIONS, observe


class ShadowPolicy:
    def __init__(self, model_path, knowledge=None, every_seconds=30):
        if every_seconds < 1:
            raise ValueError("shadow interval must be at least one second")
        if not Path(model_path).is_file():
            raise FileNotFoundError(model_path)
        self.model = PPO.load(str(model_path), device="cpu")
        self.knowledge = knowledge
        self.every_seconds = float(every_seconds)
        self.last = {}

    def observe(self, name, conn, now, events):
        if now - self.last.get(name, float("-inf")) < self.every_seconds:
            return
        self.last[name] = now
        state, target, _ = observe(conn, self.knowledge, radius=2000.0)
        action, _ = self.model.predict(state, deterministic=True)
        # No action packet is sent. Current live gameplay remains with the reviewed mind.
        events.log(name, "rl_shadow", action=ACTIONS[int(action)],
                   target_id=target.id if target else None,
                   hp_fraction=round(float(state[0]), 3),
                   source="offline_simulator_unvalidated")
