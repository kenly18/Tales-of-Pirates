"""A bot that plays like a person.

Each bot has a class path (e.g. Herbalist then Cleric), a personality, a memory of
where hunting went well, and the same daily needs a player has. Every second it:

  1. stays alive: revives, drinks potions
  2. fights with its whole class kit when anything threatens it or its party (combat.py)
  3. handles items: equips upgrades, hands gear and quest items to friends, picks up
     loot worth having, and never throws away anything valuable (items.py)
  4. talks a little: level-ups, looking for a party, rare finds, "brb, restocking"
  5. gets on with its current activity, re-thinking every few seconds:
       hunt    in the area that suits its level, quest and memory (or its party's)
       town    sell, store, withdraw, buy potions and gear, take and hand in class quests
       rest    sit down to recover health and spirit
       follow  stay with its party leader, a bot or you

Nobody gives it orders. Your bot friends join your party when you invite them, and
the society (society.py) helps the others find parties of their own.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import catalog as K
from .combat import Fighter
from .game import dist
from .items import Appraiser, better_for
from .market import worth_to_buyer


@dataclass
class Personality:
    caution: float = 0.5      # careful bots drink earlier, rest more, keep more potions
    aggression: float = 0.5   # aggressive bots pull more monsters and hunt higher
    sociability: float = 0.5  # social bots look for parties and chat more
    greed: float = 0.5        # greedy bots walk further for loot and keep more junk
    loyalty: float = 0.0      # loyal bots join you when you invite them

    @property
    def potion_at(self): return 25 + 25 * self.caution

    @property
    def rest_at(self): return 35 + 35 * self.caution

    @property
    def max_pull(self): return 1 + round(2 * self.aggression)

    @property
    def loot_radius(self): return 8 + 10 * self.greed

    @property
    def heal_at(self): return 55 + 20 * self.caution


class Memory:
    """What a bot has learned about hunting spots: experience per minute, and deaths."""

    def __init__(self):
        self.rate: dict[str, float] = {}
        self.deaths: dict[str, list[float]] = {}

    def record(self, area, per_min):
        old = self.rate.get(area)
        self.rate[area] = per_min if old is None else 0.6 * old + 0.4 * per_min

    def died(self, area, t):
        self.deaths.setdefault(area, []).append(t)

    def recent_deaths(self, area, t, window=900):
        return sum(1 for d in self.deaths.get(area, []) if t - d <= window)


def area_of(e) -> str:
    _, tx, ty, tr = K.TOWN
    if math.hypot(e.x - tx, e.y - ty) <= tr:
        return "town"
    for name, (x, y, r, _) in K.AREAS.items():
        if math.hypot(e.x - x, e.y - y) <= r + 3:
            return name
    return "travelling"


def quest_done(me) -> bool:
    q = me.quest
    return bool(q) and all(q["kills"].get(m, 0) >= n for m, n in q["need_kills"].items()) and \
        all(me.count(i) >= n for i, n in q["need_items"].items())


class Player:
    def __init__(self, name, model, path, conn, persona: Personality, rng, advisor=None, log=None, stand_in=False):
        self.name, self.model, self.path = name, model, path
        self.conn, self.p, self.rng = conn, persona, rng
        self.advisor, self.log = advisor, (log or (lambda t, s: None))
        self.stand_in = stand_in                  # True for the script that plays you
        caster = path[0] in ("Herbalist", "Explorer")
        self.fighter = Fighter(conn, heal_at=persona.heal_at)
        self.items = Appraiser(path, persona.greed, potion_goal=8 + int(4 * persona.caution),
                               spirit_goal=6 if caster else 0)
        self.memory = Memory()
        self.society = None
        self.alt = None                           # the Merchant running this bot's stall, if it has one
        self.questing = False                     # left a party to finish its class quest
        self._qprog = (-1, 0.0)                   # (quest progress, when it last moved)
        self._since = 0.0
        self._errands_done = -1e9
        self.to_stall: dict[str, int] = {}
        self.activity, self.area, self.errands = "start", None, None
        self.next_think, self.dead_since, self.status = 0.0, None, ""
        self.offset = (rng.uniform(-5, 5), rng.uniform(-5, 5))
        self._xp = None                           # (level, xp, xp_next) at the last look
        self._area_xp = (None, 0.0, 0)            # (area, since, xp gained there)
        self._said: dict[str, float] = {}
        self.last_level = 1

    # ---------------- helpers ----------------
    @property
    def id(self):
        return self.conn.c.id if hasattr(self.conn, "c") else self.conn.me().id

    def role(self, me) -> str:
        return K.ROLE_OF_JOB.get(me.job, "melee")

    def say(self, t, channel, text, key=None, every=120.0):
        """Talk, but not the same kind of thing too often."""
        key = key or text
        if t - self._said.get(key, -1e9) < every:
            return
        self._said[key] = t
        if self.advisor is not None:
            text = self.advisor.chat_line(self, text, t) or text
        self.conn.say(channel, text)

    def _track_xp(self, me, t):
        gained = 0
        if self._xp is not None:
            lvl, xp, nxt = self._xp
            gained = me.xp - xp if me.level == lvl else (nxt - xp) + me.xp if me.level > lvl else 0
        self._xp = (me.level, me.xp, me.xp_next)
        area = area_of(me)
        a, since, got = self._area_xp
        if area != a:
            if a in K.AREAS and t - since >= 60:
                self.memory.record(a, got / ((t - since) / 60))
            self._area_xp = (area, t, 0)
        else:
            self._area_xp = (a, since, got + max(0, gained))
            if a in K.AREAS and t - since >= 180:              # long stays count too
                self.memory.record(a, (got + max(0, gained)) / ((t - since) / 60))
                self._area_xp = (a, t, 0)

    def town_need(self, me) -> tuple[float, str]:
        best, why = 0.0, ""

        def need(score, reason):
            nonlocal best, why
            if score > best:
                best, why = score, reason
        pots, price = me.count("Health Potion"), K.SHOP["Health Potion"]
        if pots == 0 and me.gold >= 5 * price:          # poor players can't fix this in town: they hunt easy spots and rest
            need(1.0, "out of potions")
        elif pots < 3 and me.gold >= 3 * price:
            need(0.7, "low on potions")
        if self.items.spirit_goal and me.count("Spirit Potion") == 0:
            need(0.4, "out of spirit potions")
        free = me.bag_free()
        if free <= 1:
            need(0.95, "bag full")
        elif free <= 4:
            need(0.6, "bag nearly full")
        if quest_done(me):
            need(0.95, f"my {me.quest['job']} quest is done")
        nxt = self.items.next_job(me.job)
        lvl = K.FIRST_CLASS_LEVEL if me.job == "Newbie" else K.SECOND_CLASS_LEVEL
        if not me.quest and nxt and me.level >= lvl:
            need(0.9, f"time to become a {nxt}")
        if any(n in K.SHOP and K.ITEMS[n].kind in ("weapon", "armor") for n, _, _ in self.items.shopping(me, me.gold)):
            need(0.45, "can afford better gear")
        return best, why

    # ---------------- every second ----------------
    def step(self, t: float) -> str:
        me = self.conn.me()
        self._track_xp(me, t)
        self.status = self._step(t, me)
        return self.status

    def _step(self, t, me):
        if me.dead:
            if self.dead_since is None:
                self.dead_since = t
                self.memory.died(self.area or area_of(me), t)
                self.say(t, "party" if me.party_id else "say", f"ugh, died in {self.area or 'the field'}", key="died", every=300)
            if t - self.dead_since >= 5:
                self.conn.revive()
                self.dead_since = None
                self.errands = None
                self.activity = "town"
            return "dead"
        if me.level > self.last_level:
            self.last_level = me.level
            self.say(t, "party" if me.party_id else "world", f"Ding! level {me.level}", key="ding", every=60)

        if me.hp_pct() < self.p.potion_at and me.count("Health Potion") and self.conn.use_item("Health Potion"):
            return "drinking a health potion"
        seen = self.conn.nearby(25)
        monsters = [e for e in seen if e.kind == "monster" and e.hp > 0]
        friends = self.conn.party_members()
        if t >= self.next_think:
            self._choose(me, t, friends)
        friend_ids = {f.id for f in friends} if self.activity != "town" else set()
        threats = [m for m in monsters if m.target_id == me.id or (m.target_id in friend_ids and dist(m, me) <= 15)]
        if threats and me.max_sp and me.sp < 0.15 * me.max_sp and me.count("Spirit Potion") \
                and self.items.spirit_goal and self.conn.use_item("Spirit Potion"):
            return "drinking a spirit potion"

        act = self.fighter.heal(me, [f for f in friends if dist(f, me) <= 20])
        if act:
            return act
        target = self._pick_target(me, threats, monsters, friends)
        if target is not None:
            return self.fighter.buff(me, friends, True) or self.fighter.fight(me, target, monsters, self.role(me))
        act = self.fighter.buff(me, friends, False)
        if act:
            return act
        act = self._handle_items(me, seen, friends, t)
        if act:
            return act
        return self._do(me, t, monsters, friends)

    # ---------------- fighting choices ----------------
    def _pick_target(self, me, threats, monsters, friends):
        leader = next((f for f in friends if f.id == me.party_leader_id), None)
        if threats:
            if self.role(me) == "tank" or "Taunt" in me.skills:
                peel = [m for m in threats if m.target_id != me.id]
                if peel:
                    return min(peel, key=lambda m: dist(me, m))
            if leader is not None and leader.target_id:
                focus = next((m for m in threats if m.id == leader.target_id), None)
                if focus:
                    return focus
            return min(threats, key=lambda m: dist(me, m))
        if leader is not None and leader.target_id and dist(me, leader) <= 15:
            focus = next((m for m in monsters if m.id == leader.target_id), None)
            if focus:
                return focus                      # help the leader with what they're fighting
        if me.target_id and any(m.id == me.target_id for m in monsters):
            return next(m for m in monsters if m.id == me.target_id)
        if self.activity != "hunt" or self.area not in K.AREAS or area_of(me) != self.area:
            return None
        if me.hp_pct() < self.p.rest_at + 10:
            return None
        party_ids = {f.id for f in friends} | {me.id}
        size = len(friends) + 1
        allowance = 3 + (3 if size >= 3 else 0) + round(2 * self.p.aggression)
        quest_monsters = set(me.quest["need_kills"]) if me.quest else set()
        quest_items = self.items.quest_needs(me)
        free = [m for m in monsters if m.target_id is None or m.target_id in party_ids]   # don't steal kills
        free = [m for m in free if m.level <= me.level + allowance and area_of(m) == self.area]
        if not free:
            return None

        def score(m):
            wanted = m.name in quest_monsters or any(d in quest_items for d, _ in K.MONSTERS[m.name].drops)
            return dist(me, m) - (15 if wanted else 0)
        return min(free, key=score)

    # ---------------- items ----------------
    def _handle_items(self, me, seen, friends, t):
        for name in list(me.bag):
            if better_for(me.job, me.level, me.equipment, name) and self.conn.equip(name):
                self.log(t, f"{self.name} equipped {name}")
                return f"equipping {name}"
        loot = [e for e in seen if e.kind == "item" and e.owner_id in (None, me.id)
                and dist(e, me) <= self.p.loot_radius and self.items.worth_picking(e.name, me)]
        if not loot:
            return None
        it = min(loot, key=lambda e: dist(e, me))
        if me.bag_free() <= 0 and dist(it, me) <= 2:
            if self.items.judge(it.name, me).action == "drop":
                return None                                   # not worth room in a full bag
            room = self.items.make_room(me)
            if room is None:
                return None                                   # nothing safe to drop: go to town instead
            name, v = room
            self.conn.drop(name, me.count(name))
            self.log(t, f"{self.name} dropped {name} ({v.reason}) to pick up {it.name}")
        self.conn.pick_up(it.id)
        if K.ITEMS.get(it.name) and K.ITEMS[it.name].kind in ("gem", "rare") and dist(it, me) <= 2:
            self.say(t, "party" if me.party_id else "world", f"Found a {it.name}!", key="rare" + it.name, every=30)
            self.log(t, f"{self.name} found a {it.name}")
        return f"picking up {it.name}"

    # ---------------- what to do next ----------------
    def _choose(self, me, t, friends):
        self.next_think = t + 5
        if self.activity == "town" and self.errands is not None:
            return                                            # finish the errands first
        leader_id = me.party_leader_id
        need, why = self.town_need(me)
        if me.quest:
            prog = sum(me.quest["kills"].values()) + sum(min(me.count(i), n) for i, n in me.quest["need_items"].items())
            if prog != self._qprog[0]:
                self._qprog = (prog, t)
        else:
            self.questing, self._qprog = False, (-1, t)
        if leader_id and leader_id != me.id:
            if need >= 0.9 and not me.in_town:
                if self.activity != "town":
                    self.say(t, "party", f"brb, {why}", key="brb")
                    self._set(t, "town", None, why)
            elif me.quest and not quest_done(me) and t - self._qprog[1] > 600:
                self.say(t, "party", f"Off to finish my {me.quest['job']} quest, back later!", key="quest", every=900)
                self.conn.leave_party()
                self.questing = True
                self._set(t, "idle", None, "class quest")
                self.next_think = t
            elif self.activity not in ("follow", "town"):
                self._set(t, "follow", None, "with my party")
            return
        if self.society and leader_id == me.id:
            need, why = max((need, why), self.society.party_town_need(self))
        hp, sp = me.hp_pct(), (100.0 * me.sp / me.max_sp if me.max_sp else 100.0)
        rest = 1 - min(hp, sp) / 100 if min(hp, sp) < self.p.rest_at and not me.in_town else 0.0
        if self.activity == "rest" and min(hp, sp) < 90:
            return
        options = {"town": need, "rest": rest, "hunt": 0.5}
        choice = max(options, key=options.get)
        if choice == "town":
            if self.activity != "town":
                self._set(t, "town", None, why)
                if friends and leader_id == me.id:
                    self.say(t, "party", f"Town trip: {why}. Follow me!", key="town", every=60)
            return
        if choice == "rest":
            if self.activity != "rest":
                self._set(t, "rest", None, "recovering")
            return
        if self.activity == "hunt" and self.area and t - self._since < 240:
            return                                            # give a spot a fair try
        area, reason = self._choose_area(me, t, friends)
        if self.activity != "hunt" or area != self.area:
            self._set(t, "hunt", area, reason)
            if friends and leader_id == me.id:
                self.say(t, "party", f"Let's hunt {area}", key="hunt" + area, every=300)

    def _set(self, t, activity, area, reason):
        self.activity, self.area, self._since = activity, area, t
        if activity == "town":
            self.errands = None
        self.log(t, f"{self.name}: {activity}{' ' + area if area else ''} ({reason})", ) if not self.stand_in else None

    def _choose_area(self, me, t, friends) -> tuple[str, str]:
        if self.advisor is not None:
            plan = self.advisor.plan(self, me, friends, t)
            if plan:
                return plan
        party = [me] + list(friends)
        level = sum(p.level for p in party) / len(party)
        size = len(party)
        quest_bits = set()
        for who in ([me] + ([] if not self.society else self.society.party_players(self))):
            q = who.quest if hasattr(who, "quest") else None
            if q:
                quest_bits |= {m for m, n in q["need_kills"].items() if q["kills"].get(m, 0) < n}
        for item in self.items.quest_needs(me):
            quest_bits.add(item)
        for who in ([] if not self.society else self.society.party_players(self)):
            if who.quest:
                quest_bits |= {i for i, n in who.quest["need_items"].items() if who.count(i) < n}
        best, best_s, why = None, -1e9, ""
        top_rate = max(self.memory.rate.values(), default=0) or 1
        for area in K.AREAS:
            lo, hi = K.area_levels(area)
            mid = (lo + hi) / 2
            aim = level + (2 if size >= 3 else 0) + self.p.aggression - (3 if me.count("Health Potion") < 2 else 0)
            s = 1 - abs(mid - aim) / 6
            if hi > level + (7 if size >= 3 else 4) + 2 * self.p.aggression:
                s -= 1.5                                          # too dangerous
            if lo > level + 3:
                s -= 1.0
            kinds = K.AREAS[area][3]
            if any(m in quest_bits for m in kinds) or any(d in quest_bits for m in kinds for d, _ in K.MONSTERS[m].drops):
                s += 3.0                                          # a class quest beats a perfect level fit
            s += 0.5 * self.memory.rate.get(area, top_rate * 0.6) / top_rate
            s -= 0.4 * self.memory.recent_deaths(area, t)
            crowd = self.society.crowd(area, me.party_id) if self.society else 0
            s -= 0.12 * crowd
            s += self.rng.uniform(0, 0.15)                         # personal taste
            if s > best_s:
                best, best_s = area, s
                bits = []
                if any(m in quest_bits for m in kinds) or any(d in quest_bits for m in kinds for d, _ in K.MONSTERS[m].drops):
                    bits.append("quest")
                bits.append(f"levels {lo}-{hi}")
                if area in self.memory.rate:
                    bits.append(f"{self.memory.rate[area]:.0f} exp/min last time")
                if crowd:
                    bits.append(f"{crowd} others there")
                why = ", ".join(bits)
        return best, why

    # ---------------- doing it ----------------
    def _do(self, me, t, monsters, friends):
        a = self.activity
        passing = a in ("follow", "hunt", "idle") and self.town_need(me)[0] >= 0.4 and t >= self._errands_done + 120
        if me.in_town and (a == "town" or passing or self.errands):
            done = self._errand(me, t, friends)
            if done:
                return done
        if a == "town":
            if not me.in_town:
                _, tx, ty, _ = K.TOWN
                self.conn.move_to(tx + self.offset[0] / 2, ty + self.offset[1] / 2)
                return "walking to town"
            self.activity, self.next_think = "idle", t
            return "done in town"
        if a == "rest":
            if not me.sitting:
                self.conn.sit()
            return "resting"
        if a == "follow":
            leader = next((f for f in friends if f.id == me.party_leader_id), None)
            if leader is None:
                return "waiting for my party"
            x, y = leader.x + self.offset[0] / 2, leader.y + self.offset[1] / 2
            if math.hypot(me.x - x, me.y - y) > 3:
                self.conn.move_to(x, y)
                return f"following {leader.name}"
            return f"with {leader.name}"
        if a == "hunt" and self.area in K.AREAS:
            ax, ay, r, _ = K.AREAS[self.area]
            if area_of(me) != self.area:
                self.conn.move_to(ax + self.offset[0], ay + self.offset[1])
                return f"walking to {self.area}"
            if not me.target_id and (int(t) + int(self.offset[0] * 10)) % 8 == 0:
                ang = self.rng.uniform(0, 2 * math.pi)
                self.conn.move_to(ax + 0.7 * r * math.cos(ang), ay + 0.7 * r * math.sin(ang))
            return f"looking for monsters in {self.area}"
        return "idle"

    def _errand(self, me, t, friends):
        """One town job per second: class quests, the alt and its stall, storage, shops."""
        if self.errands is None:
            self.errands = ["quest", "collect", "plan", "stock", "equip", "browse", "shop"]
        demand = self.society.demand(exclude=self) if self.society else {}
        while self.errands:
            step = self.errands[0]
            if step == "quest":
                self.errands.pop(0)
                if me.quest and quest_done(me) and self.conn.complete_quest():
                    self.say(t, "party" if me.party_id else "world", f"I'm a {self.conn.me().job} now!", key="job", every=1)
                    return "handing in my class quest"
                nxt = self.items.next_job(me.job)
                if not me.quest and nxt and self.conn.accept_quest(nxt):
                    return f"taking the {nxt} quest"
                continue
            if step in ("collect", "stock"):
                if self.alt is None or (step == "stock" and not self.to_stall):
                    self.errands.pop(0)
                    continue
                am = self.alt.conn.me()
                if step == "collect" and am.gold < 20:
                    self.errands.pop(0)
                    continue
                if dist(me, am) > 3:
                    self.conn.move_to(am.x + 1, am.y + 1)
                    return f"walking to my stall ({am.name})"
                self.errands.pop(0)
                if step == "collect" and am.gold > 0:
                    gold = am.gold
                    if self.alt.conn.give_gold(gold, me.id):
                        self.log(t, f"{self.name} collected {gold} gold from {am.name}'s stall")
                        return f"collecting {gold} gold"
                if step == "stock":
                    handed = []
                    for name, qty in self.to_stall.items():
                        qty = min(qty, self.conn.me().count(name))
                        if qty > 0 and self.conn.give(name, qty, am.id):
                            handed.append(f"{qty} {name}")
                    self.to_stall = {}
                    if handed:
                        self.log(t, f"{self.name} put {', '.join(handed)} on {am.name}'s stall")
                        return "stocking my stall"
                continue
            if step == "plan":
                self.errands.pop(0)
                plan = self.items.town_plan(me, self.conn.storage(), demand)
                for action, name, qty, reason in plan:
                    if action == "stall":
                        self.to_stall[name] = self.to_stall.get(name, 0) + qty
                self.errands[0:0] = [("do",) + p for p in plan if p[0] != "stall"]
                continue
            if isinstance(step, tuple):
                self.errands.pop(0)
                _, action, name, qty, reason = step
                ok = getattr(self.conn, action)(name, qty)
                kind = K.ITEMS[name].kind if name in K.ITEMS else ""
                if ok and (action != "sell" or kind in ("weapon", "armor")):
                    did = {"sell": "sold", "store": "stored", "withdraw": "took out"}[action]
                    self.log(t, f"{self.name} {did} {qty} {name}: {reason}")
                if ok:
                    return f"{action} {qty} {name}"
                continue
            if step == "equip":
                self.errands.pop(0)
                for name in list(self.conn.me().bag):
                    if better_for(me.job, me.level, me.equipment, name) and self.conn.equip(name):
                        self.log(t, f"{self.name} equipped {name}")
                        return f"equipping {name}"
                continue
            if step == "browse":
                self.errands.pop(0)
                bought = self._browse(t)
                if bought:
                    return bought
                continue
            if step == "shop":
                self.errands.pop(0)
                me = self.conn.me()
                for name, qty, reason in self.items.shopping(me, me.gold):
                    if self.conn.buy(name, qty) and K.ITEMS[name].kind in ("weapon", "armor"):
                        self.log(t, f"{self.name} bought {name} at the blacksmith ({reason})")
                continue
        if self.activity == "town":
            self.activity, self.next_think = "idle", t
        self.errands, self._errands_done = None, t
        return None

    def _browse(self, t):
        """Look through other players' stalls for something I need, at a price I'd pay."""
        me = self.conn.me()
        reserve = 30 + 4 * me.level
        needs = self.items.quest_needs(me)
        own = self.alt.id if self.alt else None
        for owner, stall in self.conn.stalls().items():
            if owner == own:
                continue
            for name, (qty, price) in stall["items"].items():
                want = needs.get(name, 0)
                upgrade = better_for(me.job, me.level, me.equipment, name)
                if not want and not upgrade:
                    continue
                n = min(qty, want) if want else 1
                if price <= worth_to_buyer(name, me, want, upgrade) and me.gold - price * n >= reserve:
                    if self.conn.buy_from_stall(owner, name, n):
                        return f"buying {n} {name} from {stall['name']}"
        return None
