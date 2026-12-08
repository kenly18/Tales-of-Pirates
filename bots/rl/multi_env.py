"""PettingZoo parallel view of multiple characters in the same offline world."""
from __future__ import annotations

import numpy as np
from gymnasium import spaces
from pettingzoo import ParallelEnv

from topbots import catalog
from topbots.sim import SimConnection, World
from .bridge import ACTIONS, FEATURES, apply_action, observe


class TalesPartyEnv(ParallelEnv):
    metadata = {"name": "tales_party_offline_v0", "render_modes": [], "is_parallelizable": True}

    def __init__(self, count=2, max_steps=256):
        if not 2 <= count <= 5:
            raise ValueError("party count must be 2..5")
        self.possible_agents = [f"player_{i}" for i in range(count)]
        self.agents = []
        self.max_steps = max_steps
        self.steps = 0
        self.world = None
        self.connections = {}
        self._observation_space = spaces.Box(0.0, 1.0, (len(FEATURES),), dtype=np.float32)
        self._action_space = spaces.Discrete(len(ACTIONS))

    def observation_space(self, agent):
        return self._observation_space

    def action_space(self, agent):
        return self._action_space

    def reset(self, seed=None, options=None):
        self.world = World(seed=seed if seed is not None else 1)
        self.connections = {}
        self.agents = self.possible_agents[:]
        self.steps = 0
        x, y = catalog.AREAS["Belmont Plains"][:2]
        for index, name in enumerate(self.agents):
            char = self.world.add_char(name, "Lance")
            char.x, char.y = x + index * 2, y
            self.connections[name] = SimConnection(self.world, char)
        observations = {a: observe(self.connections[a])[0] for a in self.agents}
        infos = {a: {"source": "approximate_simulator"} for a in self.agents}
        return observations, infos

    def step(self, actions):
        if not self.agents:
            return {}, {}, {}, {}, {}
        active = self.agents[:]
        before = {a: self.connections[a].me() for a in active}
        valid = {}
        for name in active:
            action = int(actions[name])
            if not self.action_space(name).contains(action):
                raise ValueError(f"unknown action for {name}: {action}")
            _, target, drop = observe(self.connections[name])
            valid[name] = apply_action(self.connections[name], action, target, drop)
        self.world.tick()
        self.steps += 1
        observations, rewards, terminated, truncated, infos = {}, {}, {}, {}, {}
        for name in active:
            after = self.connections[name].me()
            old = before[name]
            xp = max(0, (after.level - old.level) * old.xp_next + after.xp - old.xp)
            rewards[name] = float(8 * xp / max(1, old.xp_next) -
                                  max(0, old.hp - after.hp) / max(1, old.max_hp) -
                                  (5 if after.dead else 0) - (0.1 if not valid[name] else 0))
            terminated[name] = bool(after.dead or after.level >= 3)
            truncated[name] = self.steps >= self.max_steps
            observations[name] = observe(self.connections[name])[0]
            infos[name] = {"valid_action": valid[name], "level": after.level}
        self.agents = [a for a in active if not (terminated[a] or truncated[a])]
        return observations, rewards, terminated, truncated, infos
