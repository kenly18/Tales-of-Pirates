"""What a bot can see and do in the game: the interface every game connection provides.

The simulator (sim.py) implements it today; the real Tales of Pirates connection
(adapter_top.py) will implement the same methods from your server's packet definitions.
The bots only use this interface, so they don't change when the real game arrives.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Entity:
    """Anything a bot can see: another player, a monster or an item on the ground."""
    id: int
    kind: str                      # "player", "monster" or "item"
    name: str
    x: float
    y: float
    level: int = 0
    hp: int = 0
    max_hp: int = 0
    target_id: int | None = None   # who this player or monster is attacking
    owner_id: int | None = None    # items: who may pick it up during the protection time
    job: str = ""
    party_id: int | None = None
    effects: frozenset = frozenset()   # monsters: seal, curse, cripple; players: buff_atk, buff_def
    qty: int = 1                   # items: how many
    event_name: str = ""               # event-backed objects: server-synchronized event label

    def hp_pct(self) -> float:
        return 100.0 * self.hp / self.max_hp if self.max_hp else 0.0


@dataclass
class Me(Entity):
    """Everything a bot knows about its own character."""
    model: str = ""
    sp: int = 0
    max_sp: int = 0
    xp: int = 0
    xp_next: int = 1
    gold: int = 0
    bag: dict = field(default_factory=dict)          # item name -> how many
    bag_size: int = 24
    equipment: dict = field(default_factory=dict)    # "weapon"/"armor" -> item name or None
    stats: dict = field(default_factory=dict)        # str, acc, agi, con, spr
    skills: tuple = ()
    dead: bool = False
    in_town: bool = False
    sitting: bool = False
    party_leader_id: int | None = None
    quest: dict | None = None    # {"job", "kills": {monster: done}, "need_kills", "need_items"}

    def count(self, item: str) -> int:
        return self.bag.get(item, 0)

    def slots_used(self) -> int:
        from .catalog import ITEMS
        return sum(math.ceil(q / ITEMS[n].stack) if n in ITEMS else 1 for n, q in self.bag.items())

    def bag_free(self) -> int:
        return self.bag_size - self.slots_used()


def dist(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


class GameConnection(Protocol):
    """One logged-in character. Methods send requests; the world answers on its own time."""

    # seeing
    def me(self) -> Me: ...
    def nearby(self, radius: float) -> list[Entity]: ...
    def party_members(self) -> list[Entity]: ...
    def chat_since(self, t: float) -> list[tuple]: ...            # (time, channel, name, text)
    def now(self) -> float: ...
    # fighting
    def skill_ready(self, skill: str) -> bool: ...
    def cast(self, skill: str, target_id: int) -> bool: ...
    def attack(self, target_id: int) -> None: ...
    # moving and resting
    def move_to(self, x: float, y: float) -> bool: ...
    def sit(self) -> None: ...
    def go_to_town(self) -> bool: ...
    def revive(self) -> None: ...
    # items
    def pick_up(self, item_id: int) -> None: ...
    def use_item(self, name: str) -> bool: ...
    def equip(self, name: str) -> bool: ...
    def drop(self, name: str, qty: int) -> bool: ...
    def give(self, name: str, qty: int, player_id: int) -> bool: ...   # a trade with someone close by
    # town services (only in town)
    def buy(self, name: str, qty: int) -> bool: ...
    def sell(self, name: str, qty: int) -> bool: ...
    def store(self, name: str, qty: int) -> bool: ...
    def withdraw(self, name: str, qty: int) -> bool: ...
    def storage(self) -> dict: ...
    def accept_quest(self, job: str) -> bool: ...
    def complete_quest(self) -> bool: ...
    # people
    def say(self, channel: str, text: str) -> None: ...             # "party", "world" or "say"
    def invite(self, player_id: int) -> bool: ...
    def invites(self) -> list[int]: ...                              # who has invited me
    def accept_invite(self, inviter_id: int) -> bool: ...
    def leave_party(self) -> None: ...
