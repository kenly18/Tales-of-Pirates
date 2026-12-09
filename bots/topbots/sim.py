"""A stand-in for the game world, so the bots can be built and tested before the real one.

It has what a player deals with every day: a town with a potion seller, a blacksmith,
storage and class trainers; nine hunting areas; monsters that fight back, chase a
little way and respawn; experience, levels and stat points; skills, buffs and debuffs;
gear with level and class limits; loot only its owner may pick up for a while (like
GameServer.cfg's item_prot_time); a 24-slot bag; parties with invites; trading;
job-change quests; and dying with an experience penalty. catalog.py says which parts
are real and which are made up.
"""
from __future__ import annotations

import math
import random
from collections import Counter

from . import catalog as K
from .game import Entity, Me, dist

SPEED = 5.0
ITEM_SHOW_TIME, ITEM_PROT_TIME = 60, 30
MONSTERS_PER_KIND = 8
PARTY_SHARE_RANGE = 30.0
MONSTER_AGGRO, MONSTER_LEASH, MONSTER_ATTACK_EVERY = 6.0, 24.0, 2.0
STAT_POINTS_PER_LEVEL = 4
STATS = ("str", "acc", "agi", "con", "spr")


def xp_to_next(level: int) -> int:
    return int(40 * level ** 1.8)


class Char:
    """A player character: one of the bots, or you."""

    def __init__(self, cid, name, model, x, y):
        self.id, self.name, self.model = cid, name, model
        self.job, self.level, self.xp = "Newbie", 1, 0
        self.stats = {s: 5 for s in STATS}
        self._frac = Counter()
        self.bag = {"Health Potion": 5}
        self.storage = {}
        self.equipment = {"weapon": "Short Sword", "armor": "Cloth Tunic"}
        self.gold = 60
        self.x, self.y = x, y
        self.dest = self.target = None
        self.cool, self.effects = {}, {}
        self.dead, self.last_hurt, self.sitting = False, -99.0, False
        self.party = None
        self.quest = None
        self.hp, self.sp = self.max_hp, self.max_sp

    def item(self, slot):
        n = self.equipment.get(slot)
        return K.ITEMS[n] if n else None

    @property
    def skills(self):
        return K.skills_for(self.job, self.level)

    @property
    def max_hp(self):
        return int(60 + 10 * self.level + 9 * self.stats["con"])

    @property
    def max_sp(self):
        return int(25 + 3 * self.level + 6 * self.stats["spr"])

    @property
    def atk(self):
        w = self.item("weapon")
        main = self.stats[K.MAIN_STAT.get(self.job, "spr")]
        bonus = 1.15 if "Range Mastery" in self.skills else 1.0
        return ((w.power if w else 2) + 1.6 * main) * bonus

    @property
    def magic(self):
        w = self.item("weapon")
        return (w.power if w else 2) + 1.8 * self.stats["spr"]

    @property
    def soak(self):
        a = self.item("armor")
        d = (a.power if a else 0) + 0.6 * self.stats["con"]
        return d / (d + 40)

    @property
    def interval(self):
        return 1.8 / (1 + self.stats["agi"] / 60)

    @property
    def reach(self):
        w = self.item("weapon")
        return K.REACH[w.wtype] if w else 1.8

    def slots_used(self, bag=None):
        bag = self.bag if bag is None else bag
        return sum(math.ceil(q / K.ITEMS[n].stack) for n, q in bag.items())


class Monster:
    def __init__(self, mid, mtype: K.MonsterType, level, area):
        self.id, self.type, self.level, self.area = mid, mtype, level, area
        self.name = mtype.name
        self.max_hp = 30 + 15 * level
        self.hp = self.max_hp
        self.atk = 4 + 3.0 * level
        self.x = self.y = 0.0
        self.target = None
        self.next_attack = 0.0
        self.effects = {}
        self.damage_by = Counter()
        self.dead, self.respawn_at = False, 0.0


class GroundItem:
    def __init__(self, iid, name, qty, x, y, owner, t):
        self.id, self.name, self.qty, self.x, self.y, self.owner, self.dropped = iid, name, qty, x, y, owner, t


class World:
    def __init__(self, seed=1, max_party=5):
        self.rng = random.Random(seed)
        self.t, self.max_party = 0.0, max_party
        self.chars: dict[int, Char] = {}
        self.monsters: dict[int, Monster] = {}
        self.items: dict[int, GroundItem] = {}
        self.parties: dict[int, list[int]] = {}       # party id -> [leader, members...]
        self.invites: dict[int, set[int]] = {}
        self.chat: list[tuple] = []                     # (time, channel, party, name, text)
        self.events: list[tuple[float, str]] = []
        self.stalls: dict[int, dict[str, list[int]]] = {}  # owner id -> {item: [qty, unit price]}
        self.sales: list[tuple] = []                      # (time, seller id, buyer id, item, qty, unit price)
        self.kills = 0
        self._next = 1
        for area, (_, _, _, kinds) in K.AREAS.items():
            for kind in kinds:
                mt = K.MONSTERS[kind]
                for _ in range(MONSTERS_PER_KIND):
                    m = Monster(self._id(), mt, self.rng.randint(mt.lo, mt.hi), area)
                    self._place(m)
                    self.monsters[m.id] = m

    # ---------------- set-up and helpers ----------------
    def _id(self):
        self._next += 1
        return self._next

    def _place(self, m):
        ax, ay, r = K.AREAS[m.area][:3]
        a, d = self.rng.uniform(0, 2 * math.pi), r * math.sqrt(self.rng.random())
        m.x, m.y = ax + d * math.cos(a), ay + d * math.sin(a)

    def add_char(self, name, model):
        _, tx, ty, _ = K.TOWN
        c = Char(self._id(), name, model, tx + self.rng.uniform(-3, 3), ty + self.rng.uniform(-3, 3))
        self.chars[c.id] = c
        return c

    def event(self, text):
        self.events.append((self.t, text))

    def in_town(self, o):
        _, tx, ty, r = K.TOWN
        return math.hypot(o.x - tx, o.y - ty) <= r

    def _step(self, o, x, y, stop=0.0):
        d = math.hypot(x - o.x, y - o.y)
        if d <= stop + 1e-6:
            return True
        k = min(SPEED, d - stop) / d
        o.x += (x - o.x) * k
        o.y += (y - o.y) * k
        return d - SPEED <= stop

    def party_of(self, c):
        return [self.chars[i] for i in self.parties.get(c.party, [c.id])]

    def _add(self, c, name, qty) -> bool:
        trial = dict(c.bag)
        trial[name] = trial.get(name, 0) + qty
        if c.slots_used(trial) > K.BAG_SIZE:
            return False
        c.bag = trial
        return True

    def _take(self, c, name, qty) -> bool:
        if c.bag.get(name, 0) < qty or qty <= 0:
            return False
        c.bag[name] -= qty
        if c.bag[name] == 0:
            del c.bag[name]
        return True

    # ---------------- fighting ----------------
    def _hurt_char(self, c, amount):
        c.hp -= max(1, int(amount))
        c.last_hurt, c.sitting = self.t, False
        if c.hp <= 0:
            c.hp, c.dead, c.target, c.dest = 0, True, None, None
            lost = int(xp_to_next(c.level) * 0.05)
            c.xp = max(0, c.xp - lost)
            self.event(f"{c.name} died (lost {lost} experience)")

    def _hurt_monster(self, m, c, amount):
        if self.t < m.effects.get("curse", -1):
            amount *= 1.3
        amount = max(1, int(amount))
        m.hp -= amount
        m.damage_by[c.id] += amount
        if m.target is None:
            m.target = c.id
        if m.hp <= 0:
            self._kill(m)

    def _kill(self, m):
        m.dead, m.respawn_at, m.target, m.effects = True, self.t + 25, None, {}
        self.kills += 1
        by_party = Counter()
        for cid, dmg in m.damage_by.items():
            c = self.chars.get(cid)
            if c:
                by_party[c.party or -c.id] += dmg
        total = sum(by_party.values()) or 1
        credited = set()
        for party, dmg in by_party.items():
            mates = [c for c in self.chars.values() if not c.dead and (c.party or -c.id) == party
                     and math.hypot(c.x - m.x, c.y - m.y) <= PARTY_SHARE_RANGE]
            pool = 12 * m.level * dmg / total * (1 + 0.1 * (len(mates) - 1))
            for c in mates:
                gap = m.level - c.level
                self._gain(c, int(pool / len(mates) * (0.3 if gap < -6 else 0.6 if gap > 6 else 1.0)))
                credited.add(c.id)
        for cid in credited:                               # quest kill counts
            c = self.chars[cid]
            if c.quest and m.name in K.QUESTS[c.quest["job"]].kills:
                c.quest["kills"][m.name] += 1
        owner_id = max(m.damage_by, key=m.damage_by.get) if m.damage_by else None
        owner = self.chars.get(owner_id)
        if owner:
            if self.rng.random() < 0.6:
                owner.gold += self.rng.randint(1, 2 * m.level)
            for name, chance in m.type.drops + K.COMMON_DROPS:
                if self.rng.random() < chance:
                    self._drop(name, m, owner)
            if self.rng.random() < K.GEAR_DROP_CHANCE:
                tier = min(5, m.level // 8 + (1 if self.rng.random() < 0.15 else 0))
                kind = self.rng.choice(list(K.WEAPON_NAMES) + ["armor", "armor"])
                name = K.ARMOR_NAMES[tier] if kind == "armor" else K.WEAPON_NAMES[kind][tier]
                self._drop(name, m, owner)
        m.damage_by = Counter()

    def _drop(self, name, m, owner):
        it = GroundItem(self._id(), name, 1, m.x + self.rng.uniform(-1, 1), m.y + self.rng.uniform(-1, 1), owner.id, self.t)
        self.items[it.id] = it

    def _gain(self, c, xp):
        c.xp += xp
        while c.xp >= xp_to_next(c.level):
            c.xp -= xp_to_next(c.level)
            before = set(c.skills)
            c.level += 1
            for stat, share in K.BUILDS[c.job].items():          # stat points, by the class's build
                c._frac[stat] += STAT_POINTS_PER_LEVEL * share
                whole = int(c._frac[stat])
                c.stats[stat] += whole
                c._frac[stat] -= whole
            c.hp, c.sp = c.max_hp, c.max_sp
            new = [s for s in c.skills if s not in before]
            self.event(f"{c.name} reached level {c.level}" + (f", learned {', '.join(new)}" if new else ""))

    def try_cast(self, c, name, target_id):
        s = K.SKILLS.get(name)
        if c.dead or s is None or name not in c.skills or s.kind == "passive":
            return False
        if self.t < c.cool.get(name, 0) or c.sp < s.sp:
            return False
        friendly = s.kind in ("heal", "party_heal", "buff_atk", "buff_def")
        tgt = self.chars.get(target_id) if friendly else self.monsters.get(target_id)
        if tgt is None or getattr(tgt, "dead", False):
            return False
        reach = s.reach or c.reach
        if math.hypot(tgt.x - c.x, tgt.y - c.y) > reach + 0.01:
            return False
        c.sp -= s.sp
        c.cool[name] = self.t + s.cooldown
        c.sitting = False
        power = (c.magic if s.magic else c.atk) * s.power * (1.25 if self.t < c.effects.get("buff_atk", -1) else 1)
        if s.kind == "damage":
            self._hurt_monster(tgt, c, power * self.rng.uniform(0.9, 1.1))
            c.target = tgt.id if not tgt.dead else None
        elif s.kind == "aoe":
            for m in [m for m in self.monsters.values() if not m.dead and dist(m, tgt) <= 3.5]:
                self._hurt_monster(m, c, power * self.rng.uniform(0.9, 1.1))
        elif s.kind == "heal":
            tgt.hp = min(tgt.max_hp, tgt.hp + int(20 + power))
        elif s.kind == "party_heal":
            for p in self.party_of(c):
                if not p.dead and dist(p, c) <= reach:
                    p.hp = min(p.max_hp, p.hp + int(15 + power))
        elif s.kind in ("buff_atk", "buff_def"):
            for p in (self.party_of(c) if s.party else [c]):
                if not p.dead and dist(p, c) <= max(reach, 8):
                    p.effects[s.kind] = self.t + s.lasts
        elif s.kind == "debuff":
            tgt.effects[s.effect] = self.t + s.lasts
            if tgt.target is None:
                tgt.target = c.id
        elif s.kind == "taunt":
            tgt.target = c.id
        return True

    # ---------------- parties ----------------
    def invite(self, c, target_id):
        t = self.chars.get(target_id)
        if t is None or t.party is not None or t is c or len(self.party_of(c)) >= self.max_party:
            return False
        self.invites.setdefault(t.id, set()).add(c.id)
        return True

    def accept(self, c, inviter_id):
        inv = self.chars.get(inviter_id)
        if inv is None or inviter_id not in self.invites.get(c.id, set()) or c.party is not None:
            return False
        if len(self.party_of(inv)) >= self.max_party:
            return False
        if inv.party is None:
            inv.party = self._id()
            self.parties[inv.party] = [inv.id]
        self.parties[inv.party].append(c.id)
        c.party = inv.party
        self.invites.pop(c.id, None)
        self.event(f"{c.name} joined {inv.name}'s party")
        return True

    def leave(self, c):
        if c.party is None:
            return
        members = self.parties[c.party]
        members.remove(c.id)
        pid, c.party = c.party, None
        if len(members) <= 1:
            for i in members:
                self.chars[i].party = None
            del self.parties[pid]
            self.event(f"{c.name} left; the party broke up")
        else:
            self.event(f"{c.name} left {self.chars[members[0]].name}'s party")

    # ---------------- one second of game time ----------------
    def tick(self):
        self.t += 1.0
        for c in self.chars.values():
            if c.dead:
                continue
            m = self.monsters.get(c.target) if c.target else None
            if m is not None and m.dead:
                c.target = m = None
            if m is not None:
                c.sitting = False
                if math.hypot(m.x - c.x, m.y - c.y) > c.reach:
                    self._step(c, m.x, m.y, stop=c.reach * 0.9)
                elif self.t >= c.cool.get("attack", 0):
                    c.cool["attack"] = self.t + c.interval
                    buff = 1.25 if self.t < c.effects.get("buff_atk", -1) else 1
                    self._hurt_monster(m, c, c.atk * buff * self.rng.uniform(0.85, 1.15))
            elif c.dest is not None:
                c.sitting = False
                if self._step(c, *c.dest):
                    c.dest = None
            town, quiet = self.in_town(c), self.t - c.last_hurt > 6
            rate = 0.10 if town else 0.05 if c.sitting and quiet else 0.015 if quiet else 0.0
            c.hp = min(c.max_hp, c.hp + int(c.max_hp * rate))
            sp_rate = (0.10 if town else 0.06 if c.sitting else 0.02) * (1.2 if "Diligence" in c.skills else 1)
            c.sp = min(c.max_sp, c.sp + max(1, int(c.max_sp * sp_rate)))

        for m in self.monsters.values():
            if m.dead:
                if self.t >= m.respawn_at:
                    m.dead, m.hp, m.effects = False, m.max_hp, {}
                    self._place(m)
                continue
            ax, ay, r = K.AREAS[m.area][:3]
            tgt = self.chars.get(m.target) if m.target else None
            if tgt is not None and (tgt.dead or self.in_town(tgt) or math.hypot(m.x - ax, m.y - ay) > MONSTER_LEASH):
                m.target, tgt, m.damage_by, m.hp = None, None, Counter(), m.max_hp   # gives up, goes home
            if tgt is None:
                near = [c for c in self.chars.values() if not c.dead and not self.in_town(c)
                        and math.hypot(c.x - m.x, c.y - m.y) <= MONSTER_AGGRO]
                if near:
                    tgt = min(near, key=lambda c: math.hypot(c.x - m.x, c.y - m.y))
                    m.target = tgt.id
            if tgt is None:
                if math.hypot(m.x - ax, m.y - ay) > r:
                    self._step(m, ax, ay)
                continue
            if math.hypot(tgt.x - m.x, tgt.y - m.y) > 1.5:
                self._step(m, tgt.x, tgt.y, stop=1.4)
            elif self.t >= m.next_attack:
                slow = 1.6 if self.t < m.effects.get("cripple", -1) else 1.0
                m.next_attack = self.t + MONSTER_ATTACK_EVERY * slow
                dmg = m.atk * (1 - tgt.soak) * self.rng.uniform(0.85, 1.15)
                dmg *= 0.6 if self.t < m.effects.get("seal", -1) else 1.0
                dmg *= 0.75 if self.t < tgt.effects.get("buff_def", -1) else 1.0
                self._hurt_char(tgt, dmg)

        for iid in [i for i, it in self.items.items() if self.t - it.dropped > ITEM_SHOW_TIME]:
            del self.items[iid]


class SimConnection:
    """One character's view of the simulated world. Implements game.GameConnection."""

    def __init__(self, world: World, char: Char):
        self.w, self.c = world, char

    # ---------------- seeing ----------------
    def now(self):
        return self.w.t

    def _ent(self, c: Char) -> Entity:
        fx = frozenset(k for k, until in c.effects.items() if self.w.t < until)
        return Entity(c.id, "player", c.name, c.x, c.y, c.level, c.hp, c.max_hp, c.target,
                      job=c.job, party_id=c.party, effects=fx)

    def me(self) -> Me:
        c, w = self.c, self.w
        q = None
        if c.quest:
            qd = K.QUESTS[c.quest["job"]]
            q = {"job": qd.job, "kills": dict(c.quest["kills"]), "need_kills": dict(qd.kills), "need_items": dict(qd.items)}
        members = w.parties.get(c.party)
        e = self._ent(c)
        return Me(**e.__dict__, model=c.model, sp=c.sp, max_sp=c.max_sp, xp=c.xp, xp_next=xp_to_next(c.level),
                  gold=c.gold, bag=dict(c.bag), bag_size=K.BAG_SIZE, equipment=dict(c.equipment),
                  stats=dict(c.stats), skills=tuple(c.skills), dead=c.dead, in_town=w.in_town(c),
                  sitting=c.sitting, party_leader_id=members[0] if members else None, quest=q)

    def nearby(self, radius):
        out, w = [], self.w
        for c in w.chars.values():
            if c is not self.c and not c.dead and dist(c, self.c) <= radius:
                out.append(self._ent(c))
        for m in w.monsters.values():
            if not m.dead and dist(m, self.c) <= radius:
                fx = frozenset(k for k, until in m.effects.items() if w.t < until)
                out.append(Entity(m.id, "monster", m.name, m.x, m.y, m.level, m.hp, m.max_hp, m.target, effects=fx))
        for it in w.items.values():
            if dist(it, self.c) <= radius:
                owner = it.owner if w.t - it.dropped < ITEM_PROT_TIME else None
                out.append(Entity(it.id, "item", it.name, it.x, it.y, owner_id=owner, qty=it.qty))
        return out

    def party_members(self):
        return [self._ent(c) for c in self.w.party_of(self.c) if c is not self.c]

    def chat_since(self, t):
        return [(ct, ch, name, text) for ct, ch, party, name, text in self.w.chat
                if ct > t and (ch != "party" or party == self.c.party)]

    # ---------------- fighting ----------------
    def skill_ready(self, skill):
        s = K.SKILLS[skill]
        return skill in self.c.skills and self.w.t >= self.c.cool.get(skill, 0) and self.c.sp >= s.sp

    def cast(self, skill, target_id):
        return self.w.try_cast(self.c, skill, target_id)

    def attack(self, target_id):
        if not self.c.dead and target_id in self.w.monsters:
            self.c.target, self.c.dest, self.c.sitting = target_id, None, False

    # ---------------- moving and resting ----------------
    def move_to(self, x, y):
        if not self.c.dead:
            self.c.dest, self.c.target, self.c.sitting = (x, y), None, False

    def sit(self):
        if not self.c.dead:
            self.c.sitting, self.c.dest, self.c.target = True, None, None

    def go_to_town(self):
        _, tx, ty, _ = K.TOWN
        self.move_to(tx + self.w.rng.uniform(-4, 4), ty + self.w.rng.uniform(-4, 4))
        return True

    def revive(self):
        c, w = self.c, self.w
        if c.dead:
            _, tx, ty, _ = K.TOWN
            c.dead, c.x, c.y = False, tx + w.rng.uniform(-3, 3), ty + w.rng.uniform(-3, 3)
            c.hp, c.sp, c.dest, c.target = c.max_hp // 2, c.max_sp // 2, None, None
            w.event(f"{c.name} revived in town")

    # ---------------- items ----------------
    def pick_up(self, item_id):
        it, c, w = self.w.items.get(item_id), self.c, self.w
        if it is None or c.dead or (w.t - it.dropped < ITEM_PROT_TIME and it.owner not in (c.id, None)):
            return
        if math.hypot(it.x - c.x, it.y - c.y) > 2.0:
            c.dest, c.target, c.sitting = (it.x, it.y), None, False
            return
        if w._add(c, it.name, it.qty):
            del w.items[item_id]

    def use_item(self, name):
        c, w = self.c, self.w
        if c.dead or w.t < c.cool.get("potion", 0) or not w._take(c, name, 1):
            return False
        c.cool["potion"] = w.t + 3
        if name == "Health Potion":
            c.hp = min(c.max_hp, c.hp + int(c.max_hp * 0.45))
        elif name == "Spirit Potion":
            c.sp = min(c.max_sp, c.sp + int(c.max_sp * 0.5))
        return True

    def equip(self, name):
        c, it = self.c, K.ITEMS.get(name)
        if it is None or c.bag.get(name, 0) < 1 or it.kind not in ("weapon", "armor"):
            return False
        if it.level > c.level or not K.can_wield(c.job, it):
            return False
        slot = "weapon" if it.kind == "weapon" else "armor"
        old = c.equipment.get(slot)
        self.w._take(c, name, 1)
        c.equipment[slot] = name
        if old:
            self.w._add(c, old, 1)
        return True

    def drop(self, name, qty):
        return self.w._take(self.c, name, qty)

    def give(self, name, qty, player_id):
        c, w = self.c, self.w
        other = w.chars.get(player_id)
        if other is None or other.dead or dist(other, c) > 4 or c.bag.get(name, 0) < qty:
            return False
        if not w._add(other, name, qty):
            return False
        w._take(c, name, qty)
        w.event(f"{c.name} gave {qty} {name} to {other.name}")
        return True

    # ---------------- stalls (Set Stall) ----------------
    def set_stall(self, listings: dict) -> bool:
        """Open (or update) a stall: {item: (qty, unit price)}. The items stay in the bag until sold."""
        c, w = self.c, self.w
        if not self._town():
            return False
        clean = {n: [min(q, c.bag.get(n, 0)), max(1, int(p))] for n, (q, p) in listings.items() if c.bag.get(n, 0) > 0 and q > 0}
        if clean:
            w.stalls[c.id] = clean
            c.sitting, c.dest, c.target = True, None, None
        else:
            w.stalls.pop(c.id, None)
        return True

    def close_stall(self):
        self.w.stalls.pop(self.c.id, None)

    def stalls(self) -> dict:
        """Every open stall you can see: {owner id: {"name", "items": {item: (qty, price)}}}."""
        if not self._town():
            return {}
        return {oid: {"name": self.w.chars[oid].name, "items": {n: tuple(v) for n, v in items.items()}}
                for oid, items in self.w.stalls.items() if oid != self.c.id}

    def buy_from_stall(self, owner_id, name, qty) -> bool:
        c, w = self.c, self.w
        stall = w.stalls.get(owner_id, {})
        seller = w.chars.get(owner_id)
        if not self._town() or seller is None or name not in stall or stall[name][0] < qty:
            return False
        price = stall[name][1] * qty
        if c.gold < price or seller.bag.get(name, 0) < qty or not w._add(c, name, qty):
            return False
        w._take(seller, name, qty)
        c.gold -= price
        seller.gold += price
        stall[name][0] -= qty
        if stall[name][0] <= 0:
            del stall[name]
        w.sales.append((w.t, seller.id, c.id, name, qty, price // qty))
        w.event(f"{c.name} bought {qty} {name} from {seller.name}'s stall for {price} gold")
        return True

    def stall_sales_since(self, t) -> list[tuple]:
        """Sales from my stall: (time, item, qty, unit price, buyer name)."""
        return [(st, n, q, p, self.w.chars[b].name) for st, s, b, n, q, p in self.w.sales if s == self.c.id and st > t]

    def give_gold(self, amount, player_id) -> bool:
        c, w = self.c, self.w
        other = w.chars.get(player_id)
        if other is None or dist(other, c) > 4 or c.gold < amount or amount <= 0:
            return False
        c.gold -= amount
        other.gold += amount
        return True

    # ---------------- town services ----------------
    def _town(self):
        return not self.c.dead and self.w.in_town(self.c)

    def buy(self, name, qty):
        c, w = self.c, self.w
        price = K.SHOP.get(name)
        if not self._town() or price is None or c.gold < price * qty or not w._add(c, name, qty):
            return False
        c.gold -= price * qty
        return True

    def sell(self, name, qty):
        c, w = self.c, self.w
        if not self._town() or not w._take(c, name, qty):
            return False
        c.gold += K.ITEMS[name].value * qty
        return True

    def store(self, name, qty):
        c, w = self.c, self.w
        trial = dict(c.storage)
        trial[name] = trial.get(name, 0) + qty
        if not self._town() or c.slots_used(trial) > K.STORAGE_SIZE or not w._take(c, name, qty):
            return False
        c.storage = trial
        return True

    def withdraw(self, name, qty):
        c, w = self.c, self.w
        if not self._town() or c.storage.get(name, 0) < qty or not w._add(c, name, qty):
            return False
        c.storage[name] -= qty
        if c.storage[name] == 0:
            del c.storage[name]
        return True

    def storage(self):
        return dict(self.c.storage) if self._town() else {}

    def accept_quest(self, job):
        c = self.c
        q = K.QUESTS.get(job)
        if not self._town() or q is None or c.quest is not None or job not in K.LEGAL_JOBS[c.model]:
            return False
        base_ok = c.job == "Newbie" if job not in K.BASE_OF else c.job == K.BASE_OF[job]
        need = K.FIRST_CLASS_LEVEL if job not in K.BASE_OF else K.SECOND_CLASS_LEVEL
        if not base_ok or c.level < need:
            return False
        c.quest = {"job": job, "kills": Counter()}
        self.w.event(f"{c.name} took the {job} quest from {q.trainer}")
        return True

    def complete_quest(self):
        c, w = self.c, self.w
        if not self._town() or c.quest is None:
            return False
        q = K.QUESTS[c.quest["job"]]
        if any(c.quest["kills"][m] < n for m, n in q.kills.items()):
            return False
        if any(c.bag.get(i, 0) < n for i, n in q.items.items()):
            return False
        for i, n in q.items.items():
            w._take(c, i, n)
        before = set(c.skills)
        c.job, c.quest = q.job, None
        if q.reward:
            w._add(c, q.reward, 1)
        new = [s for s in c.skills if s not in before]
        w.event(f"{c.name} became a {q.job}" + (f", learned {', '.join(new)}" if new else ""))
        return True

    # ---------------- people ----------------
    def say(self, channel, text):
        self.w.chat.append((self.w.t, channel, self.c.party, self.c.name, text))

    def invite(self, player_id):
        return self.w.invite(self.c, player_id)

    def invites(self):
        return sorted(self.w.invites.get(self.c.id, set()))

    def accept_invite(self, inviter_id):
        return self.w.accept(self.c, inviter_id)

    def leave_party(self):
        self.w.leave(self.c)
