"""Offline Gymnasium combat practice using the existing GameConnection interface.

The simulator is deliberately approximate. A policy trained here is an experiment,
not a verified Tales of Pirates live policy.
"""
from __future__ import annotations

import gymnasium as gym
from gymnasium import spaces

from topbots import catalog
from topbots.sim import SimConnection, World
from .bridge import ACTIONS, FEATURES, apply_action, observe


SCENARIOS = ("beginner", "no_target", "distant_target", "low_health", "no_potions", "full_bag", "overlevel")


def configure_scenario(world, char, scenario):
    """Deterministic stress cases drawn from failures in the live 20-character trace."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}")
    if scenario == "no_target":
        world.monsters.clear()
    elif scenario == "distant_target":
        for index, monster in enumerate(world.monsters.values()):
            monster.x, monster.y = char.x + 35 + index * 3, char.y
    elif scenario == "low_health":
        char.hp = max(1, char.max_hp // 5)
    elif scenario == "no_potions":
        char.bag.clear()
    elif scenario == "full_bag":
        # One of each item occupies exactly 24 slots; retain the starting potion.
        char.bag = {name: 1 for name in list(catalog.ITEMS)[:24]}
        char.bag.setdefault("Health Potion", 1)
        if char.slots_used() > catalog.BAG_SIZE:
            char.bag.pop(next(name for name in char.bag if name != "Health Potion"))
    elif scenario == "overlevel":
        for monster in world.monsters.values():
            monster.level = char.level + 10


class TalesCombatEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, max_steps=256, knowledge=None):
        super().__init__()
        self.max_steps = int(max_steps)
        self.knowledge = knowledge
        self.action_space = spaces.Discrete(len(ACTIONS))
        self.observation_space = spaces.Box(low=0.0, high=1.0, shape=(len(FEATURES),), dtype="float32")
        self.world = self.conn = None
        self.steps = 0

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.world = World(seed=int(self.np_random.integers(1, 2**31)))
        char = self.world.add_char("TrainingLance", "Lance")
        # Begin near level-appropriate monsters; this trains local play, not route planning.
        char.x, char.y = catalog.AREAS["Belmont Plains"][:2]
        # Isolate a beginner encounter. The full invented simulator spawns eight Piglets
        # here; all eight attacking at once ends an episode before a potion can matter.
        piglets = [m for m in self.world.monsters.values() if m.name == "Piglet"][:2]
        self.world.monsters = {m.id: m for m in piglets}
        for index, monster in enumerate(piglets):
            monster.level = 1
            monster.max_hp = monster.hp = 45
            monster.atk = 7
            monster.x, monster.y = char.x + 4 + index * 3, char.y
        scenario = (options or {}).get("scenario", "beginner")
        configure_scenario(self.world, char, scenario)
        self.conn = SimConnection(self.world, char)
        self.steps = 0
        state, _, _ = observe(self.conn, self.knowledge)
        return state, {"source": "approximate_simulator", "features": FEATURES, "scenario": scenario}

    def step(self, action):
        if self.conn is None:
            raise RuntimeError("reset the environment before stepping")
        if not self.action_space.contains(action):
            raise ValueError(f"unknown action {action!r}")
        before = self.conn.me()
        _, target, drop = observe(self.conn, self.knowledge)
        old_target = self.conn.c.target
        target_hp = target.hp if target is not None else None
        valid = apply_action(self.conn, int(action), target, drop)
        kills_before = self.world.kills
        self.world.tick()
        after = self.conn.me()
        self.steps += 1
        xp = max(0, (after.level - before.level) * before.xp_next + after.xp - before.xp)
        reward = xp / max(1, before.xp_next) * 8.0
        reward += (self.world.kills - kills_before) * 2.0
        if int(action) == 1 and target is not None and old_target != target.id:
            reward += 0.12  # engaging a valid enemy, once per target
        if target is not None and target_hp is not None:
            changed = self.world.monsters[target.id]
            reward += max(0, target_hp - max(0, changed.hp)) / max(1, changed.max_hp) * 0.5
        reward -= max(0, before.hp - after.hp) / max(1, before.max_hp)
        reward -= 0.05 if int(action) == 0 and target is not None and old_target is None else 0.0
        reward -= 0.1 if not valid else 0.0
        if after.dead:
            reward -= 5.0
        state, _, _ = observe(self.conn, self.knowledge)
        terminated = bool(after.dead or after.level >= 3)
        truncated = self.steps >= self.max_steps
        return state, float(reward), terminated, truncated, {
            "source": "approximate_simulator", "valid_action": valid,
            "level": after.level, "kills": self.world.kills, "xp": after.xp,
        }
