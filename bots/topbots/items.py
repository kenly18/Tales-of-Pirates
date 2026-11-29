"""How a bot judges items, the way a careful player does. Nothing is given away.

For every item it asks: can I use it now? soon, or after my next class? does my class
quest need it? is it worth more to other players than to a shop? The answer is one of:

  equip   wear or wield it now: it's better than what I have
  later   keep it: I can use it soon, or after my next class change
  quest   keep it: my class quest needs it (or my next one will: then it's stored)
  use     potions: keep enough to drink
  store   keep it in storage for my own future use
  stall   I don't need it, but players do or it's valuable: my alt sells it at its stall
  sell    basic stuff (junk, materials, spare potions, cheap gear): sell it to a shop
  drop    only worthless junk, and only to make room for something better

Gems and rare items are never sold to a shop or dropped: they go to the stall at a
proper price. Anything the bot doesn't recognise is kept until someone says what it is.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from . import catalog as K


@dataclass
class Verdict:
    action: str
    reason: str
    worth: float = 0.0             # how much the bot cares, for deciding what goes first


def gear_power(name) -> int:
    return K.ITEMS[name].power if name in K.ITEMS else 0


def better_for(job: str, level: int, equipment: dict, name: str, ahead: int = 0) -> bool:
    """Is this weapon or armor an upgrade for someone with this class and gear?"""
    it = K.ITEMS.get(name)
    if it is None or it.kind not in ("weapon", "armor") or not K.can_wield(job, it):
        return False
    if it.level > level + ahead:
        return False
    slot = "weapon" if it.kind == "weapon" else "armor"
    return it.power > gear_power(equipment.get(slot))


class Appraiser:
    def __init__(self, path: list[str], greed: float = 0.5, potion_goal: int = 10, spirit_goal: int = 0,
                 has_stall: bool = True):
        self.path, self.greed, self.has_stall = path, greed, has_stall
        self.potion_goal, self.spirit_goal = potion_goal, spirit_goal
        self.unknown_verdicts: dict[str, Verdict] = {}     # filled in by you or the AI

    def next_job(self, job: str) -> str | None:
        if job == "Newbie":
            return self.path[0]
        if len(self.path) > 1 and job == self.path[0]:
            return self.path[1]
        return None

    def quest_needs(self, me) -> dict:
        """Quest items still missing: for the current quest, or the next one."""
        job = me.quest["job"] if me.quest else self.next_job(me.job)
        if not job:
            return {}
        return {i: n - me.count(i) for i, n in K.QUESTS[job].items.items() if n > me.count(i)}

    def quest_total(self, me, item) -> int:
        job = me.quest["job"] if me.quest else self.next_job(me.job)
        return K.QUESTS[job].items.get(item, 0) if job else 0

    def judge(self, name: str, me, demand: Counter | None = None) -> Verdict:
        demand = demand or Counter()
        it = K.ITEMS.get(name)
        if it is None:
            return self.unknown_verdicts.get(name, Verdict("later", "I don't know this item, so I'm keeping it", 50))
        to_players = "stall" if self.has_stall else "sell"
        if it.kind == "potion":
            goal = self.potion_goal if name == "Health Potion" else self.spirit_goal
            if me.count(name) > 2 * goal + 5:
                return Verdict("sell", f"more {name}s than I need", it.value)
            return Verdict("use", "for fights", 30)
        if it.kind in ("weapon", "armor"):
            slot = "weapon" if it.kind == "weapon" else "armor"
            if better_for(me.job, me.level, me.equipment, name):
                return Verdict("equip", f"better than mine ({it.power} vs {gear_power(me.equipment.get(slot))})", 200)
            nxt = self.next_job(me.job)
            if better_for(me.job, me.level, me.equipment, name, ahead=6) or (
                    nxt and better_for(nxt, me.level, me.equipment, name, ahead=6)):
                return Verdict("later", "I can use it soon", 120)
            if demand.get(name, 0) > 0 or it.tier >= 1:
                return Verdict(to_players, "other players can use it", it.value * 2)
            return Verdict("sell", "cheap gear no one needs", it.value)
        if it.kind == "quest":
            have, total = me.count(name), self.quest_total(me, name)
            if have <= total:
                return Verdict("quest", "my class quest needs it", 180)
            if name in K.items_needed_for(self.path) and self.quest_total(me, name) == 0:
                return Verdict("store", "my next class quest will need it", 90)
            if demand.get(name, 0) > 0:
                return Verdict(to_players, "spare, and other players need it for their quests", it.value * 3)
            return Verdict("sell", "spare, and nobody needs it right now", it.value)
        if it.kind in ("gem", "rare"):
            return Verdict("stall" if self.has_stall else "store", "valuable: never sold to a shop or dropped", it.value)
        return Verdict("sell", "basic stuff for the shop", it.value)

    def worth_picking(self, name: str, me) -> bool:
        it = K.ITEMS.get(name)
        if it is None or it.kind != "junk":
            return True
        return me.bag_free() > 4 or self.greed > 0.7

    def make_room(self, me) -> tuple[str, Verdict] | None:
        """When the bag is full in the field: the one thing it's fine to drop, if any."""
        junk = [n for n in me.bag if n in K.ITEMS and K.ITEMS[n].kind == "junk"]
        if not junk:
            return None
        name = min(junk, key=lambda n: K.ITEMS[n].value)
        return name, Verdict("drop", "worthless, and I need the room", K.ITEMS[name].value)

    def town_plan(self, me, storage: dict, demand: Counter) -> list[tuple[str, str, int, str]]:
        """What to do with storage, shops and the alt: [(action, item, qty, reason)]."""
        plan = []
        for name in list(storage):
            if better_for(me.job, me.level, me.equipment, name):
                plan.append(("withdraw", name, 1, "an upgrade I stored"))
            elif self.quest_needs(me).get(name):
                plan.append(("withdraw", name, min(storage[name], self.quest_needs(me)[name]), "my quest needs it now"))
        for name, qty in me.bag.items():
            if name in me.equipment.values():
                continue
            v = self.judge(name, me, demand)
            kind = K.ITEMS[name].kind if name in K.ITEMS else ""
            movable = qty - self.quest_total(me, name) if kind == "quest" else qty   # never the ones I still need
            if kind == "potion":
                movable = qty - (2 * (self.potion_goal if name == "Health Potion" else self.spirit_goal) + 5)
            if movable <= 0:
                continue
            if v.action in ("sell", "stall", "store"):
                plan.append((v.action, name, movable, v.reason))
            elif v.action == "later" and me.bag_free() < 6:
                plan.append(("store", name, qty, v.reason))
        return plan

    def shopping(self, me, gold: int) -> list[tuple[str, int, str]]:
        """Potions first, then the best shop gear upgrade it can afford, keeping some gold back."""
        buys = []
        reserve = 30 + 4 * me.level
        for name, goal in (("Health Potion", self.potion_goal), ("Spirit Potion", self.spirit_goal)):
            want = goal - me.count(name)
            can = min(want, max(0, (gold - 10) // K.SHOP[name]))
            if can > 0:
                buys.append((name, can, "restock"))
                gold -= can * K.SHOP[name]
        for slot_kind in ("weapon", "armor"):
            options = [n for n, price in K.SHOP.items() if K.ITEMS[n].kind == slot_kind
                       and better_for(me.job, me.level, me.equipment, n) and price <= gold - reserve]
            if options:
                best = max(options, key=gear_power)
                buys.append((best, 1, "an upgrade I can afford"))
                gold -= K.SHOP[best]
        return buys
