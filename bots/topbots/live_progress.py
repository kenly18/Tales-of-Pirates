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
* Gear (owner 2026-12-11, topbots/gear.py): a bag item the character can wear (ItemInfo body,
  level and job, as the server's CanEquipItem checks) replaces what is worn when its real
  stats score clearly higher for this build. Its own rolled stats count, so good chest gear
  stays on until something beats it. Each class holds the weapon kind its skills need, and
  Swordsmen heading for Crusader and Crusaders hold a second sword. Rings, necklaces and
  cosmetic slots are left alone.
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
# The builds themselves are the owner's class guides: topbots/class_guides.py. A first class
# follows the second class it is heading for; points are placed one at a time toward the
# guide's shares, so stats spent elsewhere earlier drift back as the character levels.
from .class_guides import (BUILD_PLANS, BUILD_STATS, SECOND_CLASSES, SKILL_ORDER, build_for,  # noqa: E402
                           stat_weights)
from . import gear as G  # noqa: E402
# The basic attack for each weapon kind. They take skill points but are not class skills
# (owner 2026-12-10: "block these"); bots had spent 273 points on them by 2026-12-10.
WEAPON_ATTACKS = frozenset(n.casefold() for n in (
    "Bare Hand", "Sword", "Greatsword", "Gold Pouch", "Dual Weapon", "Dagger", "Bow", "Firegun",
    "Blade", "Boxing Gloves", "Short Staff", "Hammer"))
MAX_SKILL_LEVEL = 10           # class skills top out at 10 (skillinfo.txt job column)
STAT_RESET_BOOK = 997          # "Book of Stat Reset" (ItemEffect.lua Book_StatReset): all points back
RESPEC_MISPLACED = 6           # points this far outside the build are worth a reset book
NEWBIE_FAMILIES = ("Swordsman", "Hunter", "Herbalist", "Explorer")
GEAR_SLOTS = {0, 2, 3, 4, 5, 6, 7, 8, 9}  # head, body, gloves, shoes, necklace, hands and rings
G_WEAPON_KINDS = frozenset({1, 2, 3, 4, 7, 9})   # what a newbie holding nothing may pick up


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
    tried_gear: dict = field(default_factory=dict)   # (what, item, its stats) -> time tried
    next_gear_look: float = -1e18
    next_urgent_gear: float = -1e18    # rate limit for the "nothing in my hands" check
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
        # Champions: bold characters go full STR, careful ones the CON tank (owner: mix by bot).
        self.bold = seeded.random() < 0.5
        # A build the owner assigned in the world config (class_guides.BUILD_PLANS); it wins
        # over the bold/careful pick while the character is on that build's class path.
        self.fixed_build: str | None = None

    # ---------------- build ----------------
    def build_name(self) -> str | None:
        """The guide build this character follows now (topbots/class_guides.py)."""
        job = str(getattr(self.conn.me(), "job", "") or "").strip()
        if self.fixed_build in BUILD_PLANS:
            first, second, _ = BUILD_PLANS[self.fixed_build]
            if job.casefold() in ("", "newbie", first.casefold(), second.casefold()):
                return self.fixed_build
        first, second = self.planned() or (None, None)
        return build_for(job, first or self._newbie_family, second, self.bold, body=self._body())

    def _body(self) -> int | None:
        body = getattr(self.conn, "body", None)
        try:
            return (int(body()) or None) if callable(body) else None
        except (TypeError, ValueError):
            return None

    def build(self) -> dict[str, float]:
        """Where the next stat point goes, by the guide (it can change with level and stats)."""
        name = self.build_name()
        if name is None:
            # Unknown/custom jobs get a conservative CON fallback instead of an
            # unrelated class build that could put points into ACC or SPR by mistake.
            return {"con": 1.0}
        base = {k: v + 5 for k, v in self._spent().items()}
        return dict(stat_weights(name, int(self.conn.me().level or 1), base))

    def _spent(self) -> dict[str, int]:
        """Points already in each stat (game names), above the 5 every character starts with."""
        stats = getattr(self.conn.me(), "stats", None) or {}
        return {k: max(0, int(stats.get(STAT_WIRE_NAME[k], 5) or 5) - 5) for k in STATS}

    def misplaced(self) -> int:
        """Points sitting in stats this class's build never uses."""
        name = self.build_name()
        used = BUILD_STATS.get(name, set(self.build()))
        return sum(v for k, v in self._spent().items() if k not in used)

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
        """At most one progress action per call; nothing while fighting, except putting on a
        weapon or armor where nothing is worn at all."""
        if self.s.enabled and now >= self.state.next_urgent_gear:
            self.state.next_urgent_gear = now + 2.0
            if self.needs_gear_now():
                # Owner 2026-12-11: new characters went to fight the minute they spawned with the
                # Newbie Knife still in the bag and died. A player arms first, fight or not.
                st = self.state
                soon = now + self.rng.uniform(0.5, 2.0)
                st.gear_due = soon if st.gear_due is None else min(st.gear_due, soon)
                done = self._gear(now)
                if done:
                    return done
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
        sid, why = self.next_skill(levels)
        if sid is None:
            st.skill_due = None                     # nothing in the guide to raise: keep the points
            return None
        st.skill_due = now + self.rng.uniform(1.5, 6.0)        # several clicks, a moment apart
        if c.upgrade_skill(sid):
            st.tried_skill = (sid, levels[sid], c.skill_points(), now)
            return f"raised {why} to level {levels[sid] + 1}"
        return None

    def next_skill(self, levels: dict[int, int]) -> tuple[int | None, str]:
        """The next skill point by the owner's guide: the first skill in the class order that is
        learned and below its target, at the character's level. Skills not learned yet (books)
        are skipped; weapon attacks never get points. After the guide, the other class skills."""
        st, c = self.state, self.conn
        table = getattr(c, "skills", None)
        if table is None:
            return None, ""
        ids = {}
        for sid in levels:
            rec = table.get(sid)
            if rec is not None and str(rec.name).casefold() not in WEAPON_ATTACKS:
                ids.setdefault(str(rec.name).casefold(), sid)
        level = int(c.me().level or 1)
        for name, target, from_level in SKILL_ORDER.get(self.build_name() or "", []):
            if level < from_level:
                break                               # the guide saves points until then
            sid = ids.get(name.casefold())
            if sid is None or sid in st.maxed_skills or levels.get(sid, 0) <= 0:
                continue                            # not learned yet: needs its book
            if levels[sid] < target:
                return sid, name
        return self._max_the_rest(levels, table)

    def _max_the_rest(self, levels: dict[int, int], table) -> tuple[int | None, str]:
        """Owner 2026-12-11 (200 skill points each): "let them all get maxed out". Past the
        guide, every learned class skill goes up to 10: attacks first, then heals, buffs,
        debuffs and the rest, lowest level first. Weapon attacks, life skills, Sit and other
        any-class skills (and Newbie Strike) are left alone; a skill the server won't raise
        any more is left alone too."""
        st = self.state
        rank = {"damage": 0, "heal": 1, "buff": 2, "debuff": 3}
        best = None
        for sid, lv in levels.items():
            rec = table.get(sid)
            if rec is None or lv <= 0 or lv >= MAX_SKILL_LEVEL or sid in st.maxed_skills:
                continue
            jobs = getattr(rec, "jobs", frozenset()) or frozenset()
            if not jobs or -1 in jobs or 0 in jobs or str(rec.name).casefold() in WEAPON_ATTACKS:
                continue
            key = (rank.get(getattr(rec, "kind", ""), 4), lv, sid)
            if best is None or key < best[0]:
                best = (key, sid, str(rec.name))
        return (best[1], best[2]) if best is not None else (None, "")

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
                    or not c.can_wear(item_id) or G.is_apparel(rec)):
                continue
            st.next_weapon_try = now + 8.0
            current = next(iter(i for i in worn if getattr(items.get(i), "kind", "") == "weapon"), None)
            if c.equip(item_id):
                st.weapon_check = (now + 4.0, current, item_id, rec.name)
                return f"switching to {rec.name}: my weapon gives me no basic attack"
        st.next_weapon_try = now + 60.0
        return None

    # ---------------- gear ----------------
    GEAR_RETRY = 600.0          # a refused equip of one item is not tried again for this long
    GEAR_LOOK_EVERY = 300.0     # look over the gear this often even when the bag is unchanged

    def _bag_entries(self) -> list[tuple]:
        """(grid or None, item ID, count, its rolled stats); a connection without grids gives
        one entry per item ID with no rolled stats."""
        c = self.conn
        if hasattr(c, "bag_entries"):
            return list(c.bag_entries())
        return [(None, i, n, {}) for i, n in sorted((c.me().bag_ids or {}).items()) if n > 0]

    def gear_profile(self) -> G.GearProfile:
        me = self.conn.me()
        build = self.build_name()
        try:
            shares = self.build() if build else {}
        except Exception:
            shares = {}
        return G.GearProfile(str(getattr(me, "job", "") or ""), build, shares)

    def gear_score(self, profile, rec, rolled=None) -> float:
        """Real stats, plus a little for the required level (it only decides between items
        whose stats the table doesn't give)."""
        if rec is None:
            return -1e9
        return profile.score(G.item_stats(rec, rolled)) + 0.1 * rec.level

    def _tried(self, key, now: float) -> bool:
        return now - self.state.tried_gear.get(key, -1e18) < self.GEAR_RETRY

    def _put_on(self, grid, item_id: int, now: float, key, offhand: bool = False) -> bool:
        c = self.conn
        self.state.tried_gear[key] = now
        if grid is not None and hasattr(c, "equip_grid"):
            return bool(c.equip_grid(grid, offhand=offhand))
        return False if offhand else bool(c.equip(item_id))

    def needs_gear_now(self) -> bool:
        """Bare hands with a weapon in the bag, or an empty armor slot with a piece for it."""
        c = self.conn
        items = getattr(c, "items", None)
        if items is None or not len(items) or not hasattr(c, "equipped") or not hasattr(c, "can_wear"):
            return False
        worn = c.equipped()

        def held(slot):
            item_id = worn.get(slot)
            return items.get(item_id) if item_id and item_id != 9999 else None
        armed = any(rec is not None and rec.kind == "weapon" for rec in (held(G.MAIN_HAND), held(G.OFF_HAND)))
        for _grid, item_id, _n, _attrs in self._bag_entries():
            rec = items.get(item_id)
            if rec is None or item_id in self.state.bad_weapons or not c.can_wear(item_id) or G.is_apparel(rec):
                continue
            if rec.kind == "weapon" and not armed:
                return True
            if rec.kind == "armor":
                slots = rec.slots if rec.type in (25, 26) else (G.main_slot(rec),)
                if any(slot in GEAR_SLOTS and not worn.get(slot) for slot in slots):
                    return True
        return False

    def _gear(self, now: float) -> str | None:
        st, c = self.state, self.conn
        items = getattr(c, "items", None)
        if items is None or not len(items):
            return None
        entries = self._bag_entries()
        bag = frozenset(i for _g, i, _n, _a in entries)
        if bag != st.seen_bag or now >= st.next_gear_look:
            # New bag contents, and a look every few minutes anyway (a level-up makes more
            # gear wearable; a swap may have been interrupted).
            st.seen_bag = bag
            st.next_gear_look = now + self.GEAR_LOOK_EVERY
            soon = now + self.rng.uniform(self.s.gear_delay_min, self.s.gear_delay_max)
            st.gear_due = soon if st.gear_due is None else min(st.gear_due, soon)
        if st.gear_due is None or now < st.gear_due:
            return None
        st.gear_due = None
        profile = self.gear_profile()
        worn = c.equipped()
        rolled = c.worn_attrs() if hasattr(c, "worn_attrs") else {}
        return (self._armor(now, items, entries, worn, rolled, profile)
                or self._weapons(now, items, entries, worn, rolled, profile))

    def _armor(self, now, items, entries, worn, rolled, profile) -> str | None:
        c = self.conn
        for slot in (*G.ARMOR_SLOTS, *G.ACCESSORY_SLOTS):
            if slot not in GEAR_SLOTS:
                continue
            cur = items.get(worn.get(slot, 0)) if worn.get(slot) else None
            cur_score = self.gear_score(profile, cur, rolled.get(slot)) if cur is not None else None
            best = None
            for grid, item_id, _n, attrs in entries:
                rec = items.get(item_id)
                fits_slot = (slot in rec.slots if rec is not None and rec.type in (25, 26)
                             else G.main_slot(rec) == slot if rec is not None else False)
                if (rec is None or rec.kind != "armor" or not fits_slot or not c.can_wear(item_id)
                        or G.is_apparel(rec)):
                    continue
                key = ("wear", item_id, tuple(sorted(attrs.items())))
                if self._tried(key, now):
                    continue
                score = self.gear_score(profile, rec, attrs)
                if best is None or score > best[0]:
                    best = (score, grid, item_id, rec, key)
            if best is not None and G.better(best[0], cur_score):
                if self._put_on(best[1], best[2], now, best[4]):
                    return f"put on {best[3].name}"
        return None

    def _weapons(self, now, items, entries, worn, rolled, profile) -> str | None:
        st, c = self.state, self.conn
        me = c.me()
        learned = dict(c.skill_levels()) if hasattr(c, "skill_levels") else {}
        kinds, dual = G.weapon_plan(str(getattr(me, "job", "") or ""), self.build_name(), learned)

        def real(slot):
            item_id = worn.get(slot)
            return items.get(item_id) if item_id and item_id != 9999 else None
        right, left = real(G.MAIN_HAND), real(G.OFF_HAND)
        main = right if right is not None and right.kind == "weapon" else (
            left if left is not None and left.type == G.BOW else None)
        if not kinds:
            kinds = (main.type,) if main is not None else tuple(sorted(G_WEAPON_KINDS))

        def rank(rec):
            return kinds.index(rec.type) if rec is not None and rec.type in kinds else len(kinds)

        def scored(rec, attrs):
            return self.gear_score(profile, rec, attrs)

        main_score = scored(main, rolled.get(G.MAIN_HAND if main is right else G.OFF_HAND)) if main else None
        best = None
        for grid, item_id, _n, attrs in entries:
            rec = items.get(item_id)
            if (rec is None or rec.kind != "weapon" or rec.type not in kinds or item_id in st.bad_weapons
                    or G.main_slot(rec) is None or not c.can_wear(item_id) or G.is_apparel(rec)):
                continue
            key = ("main", item_id, tuple(sorted(attrs.items())))
            if self._tried(key, now):
                continue
            cand = (rank(rec), -scored(rec, attrs), grid, item_id, rec, key, attrs)
            if best is None or cand[:2] < best[:2]:
                best = cand
        # A main-hand sword held in the off hand counts as a candidate when the right is empty.
        if (main is None and left is not None and left.type == G.SWORD and left.type in kinds
                and hasattr(c, "unequip")):
            left_score = scored(left, rolled.get(G.OFF_HAND))
            if best is None or (rank(left), -left_score) < best[:2]:
                if c.unequip(G.OFF_HAND):
                    st.gear_due = now + 2.0
                    return f"moving {left.name} to my main hand"
        if best is not None:
            b_rank, b_neg, grid, item_id, rec, key, attrs = best
            if main is None or b_rank < rank(main) or (b_rank == rank(main) and G.better(-b_neg, main_score)):
                # A sword that can also go in the off hand lands there while the right hand is
                # held and the left is free (Cmd_UseEquipItem takes the first free slot), so
                # free the right hand first.
                if (rec.type == G.SWORD and G.OFF_HAND in rec.slots and right is not None
                        and left is None and worn.get(G.OFF_HAND) is None and hasattr(c, "unequip")
                        and hasattr(c, "equip_grid")):
                    if c.unequip(G.MAIN_HAND):
                        st.gear_due = now + 2.0
                        return f"taking off {right.name} for {rec.name}"
                    return None
                previous = worn.get(G.main_slot(rec))
                if self._put_on(grid, item_id, now, key):
                    st.weapon_check = (now + 4.0, previous, item_id, rec.name)
                    return f"put on {rec.name}"
                return None
        if not dual or right is None or right.type != G.SWORD or not hasattr(c, "equip_grid"):
            return None
        # The second sword: the best off-hand sword in the bag, if it beats the one held.
        off = left if left is not None and left.type == G.SWORD else None
        off_score = scored(off, rolled.get(G.OFF_HAND)) if off is not None else None
        best_off = None
        for grid, item_id, _n, attrs in entries:
            rec = items.get(item_id)
            if grid is None or not G.can_be_offhand(rec) or item_id in st.bad_weapons or not c.can_wear(item_id):
                continue
            key = ("off", item_id, tuple(sorted(attrs.items())))
            if self._tried(key, now):
                continue
            score = scored(rec, attrs)
            if best_off is None or score > best_off[0]:
                best_off = (score, grid, item_id, rec, key)
        if best_off is not None and (off is None or G.better(best_off[0], off_score)):
            if self._put_on(best_off[1], best_off[2], now, best_off[4], offhand=True):
                return f"put {best_off[3].name} in my other hand"
            return None
        # Keep the better of the two swords in the main hand (the off hand gives only part).
        if (off is not None and G.can_be_offhand(right) and hasattr(c, "unequip")
                and G.better(off_score, scored(right, rolled.get(G.MAIN_HAND)))):
            if c.unequip(G.MAIN_HAND):
                st.gear_due = now + 2.0
                return f"swapping hands: {off.name} is the better sword"
        return None

