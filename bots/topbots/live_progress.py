"""Spending points and wearing better gear, the way a player does (enhancements D2/D3).

Added in Claude's review of Copilot's D1-D8 (2026-11-29). Copilot added the packets
(`add_stat_points`, `upgrade_skill`, `equip`) but nothing used them, so bots kept every
point unspent and wore starter gear forever, which the backlog lists as a tell.

* Each bot has a build, seeded from its name, inside the usual builds for its class
  (e.g. a Swordsman goes STR/CON or STR/AGI). Points are not spent the instant they
  arrive: the bot waits from a few seconds to several minutes, sometimes saves a few,
  and spends in small batches.
* Skill points go to skills the bot has learned, with per-bot favourites. A skill the
  server won't raise (already at its maximum) is dropped after one try.
* Gear: a bag item the character can wear (ItemInfo body, level and job, as the
  server's CanEquipItem checks) replaces what is worn in its main slot when its
  required level is higher. That's a proxy for "better": gear stats are not read yet.
  Rings, necklaces and cosmetic slots are left alone.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

# Game-facing names used here are STR, ACC, AGI, CON, SPR. The source protocol uses
# legacy field names: ACC is sent as "dex" and SPR as "sta". Keep that translation
# at the edge so build logic never mistakes ACC for a generic Dexterity build.
STAT_WIRE_NAME = {"str": "str", "acc": "dex", "agi": "agi", "con": "con", "spr": "sta"}
STAT_LABEL = {wire: label.upper() for label, wire in STAT_WIRE_NAME.items()}
STATS = tuple(STAT_WIRE_NAME)

# What each stat does on this server (script/calculate/AttrCalculate.lua, ExAttrCheck):
#   STR  attack for every class except Hunter/Sharpshooter (1.5 a point, more as it grows)
#   ACC  attack for Hunter (1.7) and Sharpshooter (2.0), and hit rate for everyone
#   AGI  attack speed (65 + AGI x 1.1-1.25, capped at 300) and dodge
#   CON  max HP and defence
#   SPR  max SP and SP regeneration; healing and magic skills scale with it
# LUK exists in the tables but has no stat button in the client and nothing uses it.
#
# One build per class, the usual one for that class on ToP servers (owner 2026-12-10: "with the
# stats they should be using"). Points are spent toward these shares, so a character that put
# points in the wrong place earlier drifts back toward its build as it levels. Before the class
# change a Newbie already follows the class it is heading for (it used to follow a random
# "newbie family": Swordsmen with ACC 18 and Hunters with STR 18 on 2026-12-10).
CLASS_BUILDS: dict[str, dict[str, float]] = {
    "Champion": {"str": 6, "con": 3, "agi": 1},       # two-handed: hits hard, lots of HP
    "Crusader": {"str": 5, "agi": 4, "con": 1},       # dual swords: speed (AGI scales best here)
    "Sharpshooter": {"acc": 6, "agi": 3, "con": 1},   # bow: ACC is both damage and hit
    "Cleric": {"spr": 6, "con": 4},                   # heals scale with SPR; CON to stay alive
    "Seal Master": {"spr": 6, "con": 4},
    "Voyager": {"spr": 6, "con": 4},
}
# A first class builds toward the second class it is heading for.
SECOND_CLASSES = {"Swordsman": ("Champion", "Crusader"), "Hunter": ("Sharpshooter",),
                  "Herbalist": ("Cleric", "Seal Master"), "Explorer": ("Voyager",)}
BUILDS: dict[str, dict[str, float]] = dict(CLASS_BUILDS)
for _first, _seconds in SECOND_CLASSES.items():
    BUILDS[_first] = CLASS_BUILDS[_seconds[0]]
# The basic attack for each weapon kind. They take skill points but are not class skills
# (owner 2026-12-10: "block these"); bots had spent 273 points on them by 2026-12-10.
WEAPON_ATTACKS = frozenset(n.casefold() for n in (
    "Bare Hand", "Sword", "Greatsword", "Gold Pouch", "Dual Weapon", "Dagger", "Bow", "Firegun",
    "Blade", "Boxing Gloves", "Short Staff", "Hammer"))
STAT_RESET_BOOK = 997          # "Book of Stat Reset" (ItemEffect.lua Book_StatReset): all points back
RESPEC_MISPLACED = 6           # points this far outside the build are worth a reset book
NEWBIE_FAMILIES = ("Swordsman", "Hunter", "Herbalist", "Explorer")
GEAR_SLOTS = {0, 2, 3, 4, 6, 9}        # head, body, gloves, shoes, left hand, right hand


@dataclass
class ProgressSettings:
    enabled: bool = True
    spend_delay_min: float = 3         # seconds after points arrive before spending them
    spend_delay_max: float = 20        # (was up to 7 minutes, with some kept back: owner wants
    save_chance: float = 0.0           #  bots that kill quickly, 2026-12-10)
    gear_delay_min: float = 5          # seconds after new gear arrives before trying it on
    gear_delay_max: float = 60


@dataclass
class _ProgressState:
    stat_due: float | None = None
    skill_due: float | None = None
    gear_due: float | None = None
    seen_bag: frozenset = frozenset()
    maxed_skills: set = field(default_factory=set)
    tried_skill: tuple | None = None    # (skill ID, level before, points before, time)
    tried_gear: set = field(default_factory=set)
    # Live run 2026-12-04: a character that put on a weapon its class has no inborn skill for
    # (the server's m_sDefSkillNo became 0) could not attack at all. Check after each weapon swap.
    weapon_check: tuple | None = None   # (due, previous item ID, new item ID, new name)
    bad_weapons: set = field(default_factory=set)
    no_attack_since: float | None = None
    next_weapon_try: float = 0.0
    respec_at: float = -1e9


class LiveProgress:
    def __init__(self, conn, settings: ProgressSettings | None = None, rng: random.Random | None = None):
        self.conn = conn
        self.s = settings or ProgressSettings()
        self.state = _ProgressState()
        name = conn.me().name
        self.rng = rng or random.Random(f"progress:{name}")
        seeded = random.Random(f"build:{name}")
        self._build_index = seeded.randrange(6)
        self._newbie_family = NEWBIE_FAMILIES[self._build_index % len(NEWBIE_FAMILIES)]
        self._noise = {k: seeded.uniform(0.8, 1.2) for k in STATS}
        self._skill_taste = random.Random(f"skills:{name}")
        self._skill_weights: dict[int, float] = {}
        # The career's plan, (first class, second class) names; LiveCharacter wires it in.
        self.planned = lambda: (None, None)

    # ---------------- build ----------------
    def build_name(self) -> str | None:
        """The class whose build this character follows now."""
        job = str(self.conn.me().job or "").strip()
        first, second = self.planned() or (None, None)
        if job.casefold() in ("newbie", ""):
            job = first or self._newbie_family
        known = {name.casefold(): name for name in BUILDS}
        job = known.get(job.casefold())
        if job is None:
            return None
        if job in SECOND_CLASSES:
            seconds = SECOND_CLASSES[job]
            return second if second in seconds else seconds[0]
        return job

    def build(self) -> dict[str, float]:
        name = self.build_name()
        if name is None:
            # Unknown/custom jobs get a conservative CON fallback instead of an
            # unrelated class build that could put points into ACC or SPR by mistake.
            return {"con": 1.0}
        return dict(CLASS_BUILDS[name])

    def _spent(self) -> dict[str, int]:
        """Points already in each stat (game names), above the 5 every character starts with."""
        stats = getattr(self.conn.me(), "stats", None) or {}
        return {k: max(0, int(stats.get(STAT_WIRE_NAME[k], 5) or 5) - 5) for k in STATS}

    def misplaced(self) -> int:
        """Points sitting in stats this class's build doesn't use."""
        weights = self.build()
        return sum(v for k, v in self._spent().items() if k not in weights)

    def plan_points(self, points: int) -> dict[str, int]:
        """Each point goes where the build is furthest behind its share."""
        weights = self.build()
        total_w = sum(weights.values()) or 1.0
        have = self._spent()
        placed = {k: have.get(k, 0) for k in weights}
        target_total = sum(placed.values()) + points
        out: dict[str, int] = {}
        for _ in range(points):
            k = max(weights, key=lambda k: (weights[k] / total_w * target_total - placed[k], weights[k]))
            placed[k] += 1
            out[k] = out.get(k, 0) + 1
        return {STAT_WIRE_NAME[k]: value for k, value in out.items()}

    # ---------------- one decision ----------------
    def act(self, now: float, busy: bool) -> str | None:
        """At most one progress action per call; nothing while fighting."""
        if not self.s.enabled or busy:
            return None
        return (self._weapon_guard(now) or self._respec(now) or self._stats(now) or self._skills(now)
                or self._gear(now))

    def _respec(self, now: float) -> str | None:
        """With a Book of Stat Reset in the bag and points in the wrong stats, read it: every
        point comes back and is spent on the class build (the owner can hand out the books)."""
        st, c = self.state, self.conn
        bag = getattr(c.me(), "bag_ids", None) or {}
        if bag.get(STAT_RESET_BOOK, 0) <= 0 or now - st.respec_at < 120:
            return None
        misplaced = self.misplaced()
        if misplaced < RESPEC_MISPLACED or not hasattr(c, "use_item"):
            return None
        st.respec_at = now
        if c.use_item(STAT_RESET_BOOK):
            st.stat_due = now + 2.0
            return f"read a Book of Stat Reset: {misplaced} points were outside my {self.build_name()} build"
        return None

    def _delay(self) -> float:
        return self.rng.uniform(self.s.spend_delay_min, self.s.spend_delay_max)

    def _stats(self, now: float) -> str | None:
        st, c = self.state, self.conn
        points = c.stat_points()
        if points <= 0:
            st.stat_due = None
            return None
        if st.stat_due is None:
            st.stat_due = now + self._delay()
            return None
        if now < st.stat_due:
            return None
        spend = points
        if points > 2 and self.rng.random() < self.s.save_chance:
            spend = self.rng.randint(1, points - 1)
        plan = self.plan_points(spend)
        st.stat_due = None if spend == points else now + self._delay()
        if c.add_stat_points(plan):
            return "put points into " + ", ".join(
                f"{STAT_LABEL.get(k, k.upper())} +{v}" for k, v in sorted(plan.items()))
        return None

    def _skills(self, now: float) -> str | None:
        st, c = self.state, self.conn
        levels = c.skill_levels()
        if st.tried_skill is not None:
            sid, before, tp_before, sent = st.tried_skill
            if levels.get(sid, 0) > before or c.skill_points() < tp_before:
                st.tried_skill = None
            elif now - sent > 10:
                st.maxed_skills.add(sid)                       # the server didn't raise it
                st.tried_skill = None
            else:
                return None
        # Keep the points that unread class books in the bag will need (selfcare sets this).
        if c.skill_points() <= int(getattr(c, "reserved_skill_points", 0) or 0):
            st.skill_due = None
            return None
        if st.skill_due is None:
            st.skill_due = now + self._delay()
            return None
        if now < st.skill_due:
            return None
        basic = c.default_skill()
        table = getattr(c, "skills", None)

        def weapon_attack(sid: int) -> bool:
            rec = table.get(sid) if table is not None else None
            return rec is not None and str(rec.name).casefold() in WEAPON_ATTACKS

        options = [s for s in levels if s != basic and s not in st.maxed_skills and not weapon_attack(s)]
        if not options:
            return None
        for s in options:
            self._skill_weights.setdefault(s, self._skill_taste.uniform(0.5, 3.0))
        sid = self.rng.choices(options, [self._skill_weights[s] for s in options])[0]
        st.skill_due = now + self.rng.uniform(1.5, 6.0)        # several clicks, a moment apart
        if c.upgrade_skill(sid):
            st.tried_skill = (sid, levels[sid], c.skill_points(), now)
            rec = c.skills.get(sid) if getattr(c, "skills", None) is not None else None
            name = rec.name if rec is not None else f"skill#{sid}"
            return f"raised {name} to level {levels[sid] + 1}"
        return None

    def _weapon_guard(self, now: float) -> str | None:
        """Never keep a weapon the character cannot attack with (no basic-attack skill)."""
        st, c = self.state, self.conn
        if not hasattr(c, "default_skill"):
            return None
        items = getattr(c, "items", None)
        bag = c.me().bag_ids or {}
        if st.weapon_check is not None:
            due, previous, new_id, new_name = st.weapon_check
            if now < due:
                return None
            st.weapon_check = None
            if c.default_skill() == 0:
                st.bad_weapons.add(new_id)
                if previous and bag.get(previous, 0) > 0 and c.equip(previous):
                    return f"took off {new_name}: I can't attack with it"
            return None
        holding_tool = any(getattr(items.get(i), "kind", "") == "tool" for i in c.equipped().values()) \
            if items is not None else False
        if c.default_skill() != 0 and not holding_tool:
            st.no_attack_since = None
            return None
        if st.no_attack_since is None:
            st.no_attack_since = now
            return None
        if now - st.no_attack_since < 10 or now < st.next_weapon_try or items is None:
            return None
        # Already holding something it can't attack with (e.g. from an earlier session):
        # try the other weapons in the bag, one at a time, until a basic attack appears.
        worn = set(c.equipped().values())
        for item_id in sorted(bag, key=lambda i: getattr(items.get(i), "level", 0)):
            rec = items.get(item_id)
            if (rec is None or rec.kind != "weapon" or item_id in st.bad_weapons or item_id in worn
                    or not c.can_wear(item_id)):
                continue
            st.next_weapon_try = now + 8.0
            current = next(iter(i for i in worn if getattr(items.get(i), "kind", "") == "weapon"), None)
            if c.equip(item_id):
                st.weapon_check = (now + 4.0, current, item_id, rec.name)
                return f"switching to {rec.name}: my weapon gives me no basic attack"
        st.next_weapon_try = now + 60.0
        return None

    def _gear(self, now: float) -> str | None:
        st, c = self.state, self.conn
        items = getattr(c, "items", None)
        if items is None or not len(items):
            return None
        bag = frozenset(c.me().bag_ids or {})
        if bag != st.seen_bag:
            st.seen_bag = bag
            st.gear_due = now + self.rng.uniform(self.s.gear_delay_min, self.s.gear_delay_max)
        if st.gear_due is None or now < st.gear_due:
            return None
        st.gear_due = None
        worn = c.equipped()
        best = None
        for item_id in bag:
            rec = items.get(item_id)
            if (rec is None or item_id in st.tried_gear or item_id in st.bad_weapons
                    or rec.kind not in ("weapon", "armor")
                    or not rec.slots or rec.slots[0] not in GEAR_SLOTS or not c.can_wear(item_id)):
                continue
            current = items.get(worn.get(rec.slots[0], 0))
            current_level = current.level if current is not None else -1
            if rec.kind == "weapon" and current is not None and current.kind == "tool":
                current_level = -1  # holding a pickaxe: any weapon it can wear is better
            elif rec.kind == "weapon" and current is not None and current.type != rec.type:
                continue          # keep to the weapon kind it fights with
            if rec.level > current_level and (best is None or rec.level > best.level):
                best = rec
        if best is None:
            return None
        st.tried_gear.add(best.id)                             # one try each; the bag check confirms
        previous = worn.get(best.slots[0]) if best.slots else None
        if c.equip(best.id):
            if best.kind == "weapon":
                st.weapon_check = (now + 4.0, previous, best.id, best.name)
            return f"put on {best.name}"
        return None

