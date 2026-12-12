"""A live character with its own mind: no fixed leader, nobody just follows.

This is the body + mind of AGENCY-PLAN.md. The body is the proven party code
(`PartyMember`: reaction times, potions, healing, skills, looting, AFK, tilt, emotes,
stat points); what it *does* each moment now comes from the character's own `Mind`:

  hunt       at a hunting area the mind chose, or the one its party agreed on
  rest       stand back and recover (out of a fight)
  retreat    drop the target and get away from what's hitting it; never freeze
  town       go back to town (bag full, no potions, or someone suggested it)
  explore    walk to an area it has never seen
  socialize  take it easy, emote, say something

Inside a party everyone still decides for themselves: each picks its own targets near
the party's area, covers whoever is being attacked, may help a mate's fight, rests when
it needs to, and leaves when it has had enough. The society (live_society.py) handles
looking for a group and the party's shared plan; the manager AI talks to the mind only
through validated intents (manager.py).
"""
from __future__ import annotations

import math
import random
import statistics
import time

from .adapter_top import POSE_WAVE
from .live_party import PartyHuntRoute, PartyMember, _dist
from .career import LEVEL_GOAL, load_career, save_career
from .class_guides import BUILD_PLANS, SKILL_ORDER
from .knowledge import JOB_IDS, JOBS
from .mind import Decision, Intent, Mate, Mind, Situation, SpotView, load_self, save_self
from .selfcare import SelfCare
from .live_shopper import LiveBooster, LiveFairy, LiveShopper
from .live_promoter import LivePromoter
from .live_items import CLASS_QUEST_ITEMS
from .live_kit import ZERO_SP_FOOD
from .owner_rules import OwnerRules

CAREER_EVERY = 30.0       # seconds between career check-ups
EMERGENCY_RETURN_RETRY = 60.0
EMERGENCY_RETURN_MAX_ATTEMPTS = 2

AREA_JOIN = 2500          # spawn points of one monster this close together form one area
TRASH_AT_FREE = 2         # free bag slots at or below this: trash a junk stack
TRASH_CONFIRM = 4.0       # a deletion with no change in the bag after this long was refused
TRASH_RETRY_FIRST = 60.0  # an item the server refused to delete is left alone this long, doubling
TRASH_RETRY_MAX = 1800.0
# Ground this far under my (or my weakest mate's) level is not considered: 8 below, the server
# already divides a kill's XP by 2.6 (exp_and_level.lua; see mind.xp_divisor).
SPOT_LEVELS_BELOW = 8
SPOT_LEVELS_ABOVE = 10    # nor ground this far above mine
ARRIVED = 700             # "at the area" radius
CROWD_RADIUS = 1200       # other players this close to an area count as "there"
STUCK_AFTER = 25.0        # seconds without getting closer before a trip is given up
UNREACHABLE_FOR = 1800.0  # a spot with no way there is left alone this long (party-wide)
LONG_TRIP = 2500          # beyond this a walk follows a whole-trip route (terrain.long_route)
ROUTE_LOOKAHEAD = 12      # turning points sent in one move order
ROUTE_REACHED = 350       # a turning point this close counts as passed
ROUTE_RESEND = 700        # this close to the end of what was sent: send the next stretch now
STALL_AFTER = 30.0        # hunting with no move, XP or HP change this long: something is wrong
RUNNER_PAUSE = 2.0        # this long between two of my ticks: the runner was held up, not me
FIGHT_WHILE_BLOCKED = 6.0  # a walk not getting closer this long: fight what is here meanwhile
_PLAN_GATE = [0.0]        # long searches share the runner: the next one waits as long as the last took
# The server shares a kill's XP only with members within 4,000 units of the killer
# (exp_and_level.lua CheckExpShare). Monsters within 1,200 of the leader and a walk back past
# 1,700 keep two members on opposite sides (one a ranged attacker) within that.
PARTY_SPREAD = 1200       # a set party's members take monsters within this of the leader
REGROUP_SLACK = 500       # farther than spread + this from the leader: walk back first
LEADER_SIGHT = 8000       # beyond this the leader is "elsewhere": follow the party's spot instead
QUIET_RADIUS = 1100       # nothing to hunt within this of me = quiet
FORSAKEN_CITY_MIN_LEVEL = 30
FORSAKEN_CITY_MAX_LEVEL = 45
# Go-Live patches 006/011 move the always-open Forsaken entry to Argent City.
FORSAKEN_CITY_ENTRY_MAP = "garner"
FORSAKEN_CITY_ENTRY_SEARCH_RADIUS = 100_000
# Source touch range is 350; stopping within 100 leaves a 250-unit margin.
FORSAKEN_CITY_ENTRY_RADIUS = 100


STEALTH_TRIP = 3000         # a walk at least this long is worth Stealth (owner: travel or escape)
HUNT_LEASH = 5000          # beyond this from my spot, go back before taking more monsters
QUIET_BEFORE_WANDER = 5.0    # seconds with nothing to fight before looking around (was 20: bots stood still)
ELITE_ATTACK_FACTOR = 1.35   # hits this much harder than its level peers...
ELITE_HP_FACTOR = 1.5        # ...and has this much more HP: an elite, not an ordinary mob
ELITE_HP_ALONE = 2.25        # this many times its peers' HP is a boss even with an ordinary hit
ELITE_PEER_LEVELS = 5        # peers are the map's other monsters within this many levels
ELITE_MIN_PEERS = 2


def elite_monster_ids(catalog, map_name: str) -> set[int]:
    """Monsters on this map that are far tougher than others of about their level.

    Live run 2026-12-04: a lone level 15 "Great King Clam" (1080 HP, hits 73-110) spawns among
    level 9 "Bubble Clams" (129 HP, hits 23-34). Its spawn point was chosen as a hunting spot
    and seven characters lost about 85% of their HP in one step there. Its level looks safe, so
    the level checks never caught it; its HP against its peers does.
    """
    if catalog is None:
        return set()
    spots = catalog.spots_for_map(map_name)
    monsters = getattr(catalog, "monsters_by_id", {}) or {}
    seen: dict[int, tuple] = {}
    for spot in spots:
        monster = monsters.get(int(getattr(spot, "monster_id", -1)))
        hp = getattr(monster, "hp", 0) if monster is not None else 0
        attack = getattr(monster, "attack", 0) if monster is not None else 0
        if hp > 0:
            seen[int(spot.monster_id)] = (int(spot.monster_id), int(spot.level), int(hp), int(attack))
    rated = list(seen.values())
    elite: set[int] = set()
    for monster_id, level, hp, attack in rated:
        peers = {i: (h, a) for i, lv, h, a in rated
                 if i != monster_id and abs(lv - level) <= ELITE_PEER_LEVELS}
        if len(peers) < ELITE_MIN_PEERS or attack <= 0:
            continue
        median_hp = statistics.median(h for h, _a in peers.values())
        median_attack = statistics.median(a for _h, a in peers.values() if a > 0) \
            if any(a > 0 for _h, a in peers.values()) else 0
        if median_attack > 0 and attack >= ELITE_ATTACK_FACTOR * median_attack \
                and hp >= ELITE_HP_FACTOR * median_hp:
            elite.add(monster_id)
        elif hp >= ELITE_HP_ALONE * median_hp:
            # Live run 2026-12-10: a level 20 Armored King Crab (1,713 HP, level peers about 700) has an
            # ordinary hit, so the rule above missed it; a bot at full HP died to it in 16 s.
            elite.add(monster_id)
    return elite


def hunting_areas(catalog, map_name: str, walkable=None) -> list[dict]:
    """Group the catalog's spawn points into areas a player would name ("the clams")."""
    if catalog is None:
        return []
    areas: list[dict] = []
    elites = elite_monster_ids(catalog, map_name)
    for spot in catalog.spots_for_map(map_name):
        if getattr(spot, "spawn_count", 1) < 1:
            continue
        if int(getattr(spot, "monster_id", -1)) in elites:
            continue                                  # never walk to an elite's spawn point
        x, y = spot.x, spot.y
        if walkable is not None:
            # Stand on the first walkable point: the spot itself, then its spawn points (a spawn
            # field's centre can be a rock or a pond; a field entirely in the sea drops out).
            x = y = None
            for px, py in ((spot.x, spot.y), *tuple(getattr(spot, "spawn_points", ()) or ())):
                try:
                    if walkable(px, py):
                        x, y = px, py
                        break
                except (TypeError, ValueError):
                    continue
            if x is None:
                continue
        weight = max(1, int(getattr(spot, "spawn_count", 1) or 1))
        home = next((a for a in areas if a["monster"] == spot.monster_name
                     and math.hypot(a["x"] - x, a["y"] - y) <= AREA_JOIN), None)
        if home is None:
            areas.append({"monster": spot.monster_name, "level": spot.level, "x": float(x),
                          "y": float(y), "n": weight, "points": [(x, y)]})
        else:
            n = home["n"] + weight
            home["x"] += (x - home["x"]) * weight / n
            home["y"] += (y - home["y"]) * weight / n
            home["n"] = n
            home["points"].append((x, y))
    out = []
    counts: dict[str, int] = {}
    for a in sorted(areas, key=lambda a: (a["monster"], a["x"], a["y"])):
        slug = "".join(ch for ch in a["monster"].lower() if ch.isalnum()) or "monster"
        counts[slug] = counts.get(slug, 0) + 1
        # Stand on a real spawn point near the middle (the centroid may be a rock or the sea).
        px, py = min(a["points"], key=lambda p: math.hypot(p[0] - a["x"], p[1] - a["y"]))
        out.append({"key": f"{map_name}:{slug}:{counts[slug]}", "monster": a["monster"],
                    "level": a["level"], "x": float(px), "y": float(py), "spawns": a["n"]})
    return out


class LiveCharacter(PartyMember):
    def __init__(self, conn, settings=None, log=print, kit=None, progress=None,
                 data_dir=None, society=None, events=None, think_every=(1.0, 1.0), knowledge=None,
                 level_phase: int = LEVEL_GOAL, build: str | None = None,
                 party: str | None = None, party_members=()):
        # The owner's build for this character (world config), or None to let it choose.
        self.assigned_build = build if build in BUILD_PLANS else None
        # Owner 2026-12-10: a set party (world config `party`), its members in order with the
        # leader first. Empty: the character finds its own groups (live_society._match).
        self.party_name = party
        self.party_members = [str(n).casefold() for n in party_members] if party else []
        super().__init__(conn, leader="", members=[], settings=settings, log=log, kit=kit,
                         progress=progress, hunt_route=PartyHuntRoute())
        self.name = conn.me().name
        self.offline = False
        self.data_dir = data_dir
        profile, memory = load_self(self.name, data_dir)
        self.profile = profile
        self.mind = Mind(profile, memory, rng=random.Random(f"mind:{self.name}:{time.time()}"))
        self.events = events
        self.think_every = think_every
        self.decision: Decision | None = None
        self._reset_life()
        self.society = society
        if society is not None:
            society.join(self)
        # Knowing yourself and where you're going (knowledge.py, selfcare.py, career.py).
        self.knowledge = knowledge
        self.selfcare = SelfCare(conn, knowledge, rng=random.Random(f"care:{self.name}"), event=self._event)
        # Owner 2026-12-10: vials, SP water, class books, the fairy and its food from the Argent
        # vendors (live_shopper). It replaces the cake-and-junk errand; nothing is sold now.
        build_now = lambda: (self.progress.build_name() if getattr(self, "progress", None) is not None  # noqa: E731
                             else None)
        self.shopper = LiveShopper(conn, build=build_now, knowledge=knowledge, career=None, log=log,
                                   event=self._event, progress=lambda: getattr(self, "progress", None))
        self.selfcare.guide_skills = lambda: {name.casefold() for name, _target, _from
                                              in SKILL_ORDER.get(build_now() or "", [])}
        self.selfcare.guide_order = lambda: [name.casefold() for name, _target, _from
                                             in SKILL_ORDER.get(build_now() or "", [])]
        self.fairy = LiveFairy(conn, build=build_now, career=None, log=log, event=self._event)
        self.booster = LiveBooster(conn, log=log, event=self._event)
        self.promoter = LivePromoter(conn, lambda: self.career, log=log, event=self._event)
        self.next_trash = 0.0
        self.next_leftover = 0.0
        # The owner's item rules from the Control Room (owner-rules/items.json, re-read live).
        self.owner_rules = OwnerRules(data_dir)
        conn.owner_rules = self.owner_rules
        if getattr(conn, "item_policy", None) is not None:
            conn.item_policy.owner_rules = self.owner_rules
        self.career = load_career(data_dir, self.name)
        self.shopper.career = self.fairy.career = self.career
        self.level_phase = level_phase
        self.mind.fixed_party = bool(self.party_members)
        self.party_invited: dict[str, float] = {}
        self.next_party_check = 0.0
        if self.knowledge is not None:
            self._follow_assigned_build()
            self.career.choose(self.knowledge, self.profile, self._body(),
                               random.Random(f"career:{self.name}"))
        self._wire_progress()
        self.next_career = 0.0
        self._career_intent_seq = 0
        self.death_times: list[float] = []
        self._event("login", profile=profile.summary(), traits=self._traits(),
                    career=self.career.summary()["class"] if knowledge is not None else None)

    # ---------------- bookkeeping ----------------
    def _reset_life(self) -> None:
        now = self.conn.now()
        self.next_think = 0.0
        self.session_start = now
        self.alone_since = now
        self.party_since: float | None = None
        self.party_names: frozenset = frozenset()
        self.area_key: str | None = None
        self.area_since = now
        self.area_quiet_since: float | None = None
        self.area_xp_start = self.conn.me().xp
        self.trip: list | None = None             # [point, closest distance, when it improved]
        self.route: dict | None = None            # whole-trip route: key, points, i, left, sent_end
        self.acting_by = ""                       # which part of _act ran last (stall reports)
        self._progress_mark: tuple | None = None
        self._progress_at = now
        self._refusal_logged: dict[str, float] = {}
        self.last_tick_at = now
        self.retreat_move_at = -1e9
        self.town_trip_at = -1e9
        self.town_until = -1e9
        self.emergency_return_attempts = 0
        self.emergency_return_until = -1e9
        self.emergency_return_position: tuple[float, float] | None = None
        self.emergency_return_map: str | None = None
        self.bag_full_town_done = False
        self.last_line_at = -1e9
        self.dead_noted = False
        self._areas_cache: tuple[str, list] = ("", [])
        self.forsaken_route_active = False
        self.forsaken_route_waiting = False
        self.forsaken_route_waiting_for_portal = False
        self.forsaken_route_position: tuple[float, float] | None = None
        self.forsaken_route_move_at = -1e9

    def _follow_assigned_build(self) -> None:
        """Set the career to the owner's build: its first and second class (owner's choice)."""
        if self.assigned_build is None:
            return
        first, second, _ = BUILD_PLANS[self.assigned_build]
        first_id, second_id = JOB_IDS[first.casefold()], JOB_IDS[second.casefold()]
        if (self.career.first_class, self.career.second_class) != (first_id, second_id):
            self.career.first_class, self.career.second_class = first_id, second_id
            self.career.chosen_by = "owner"
            self.career.class_reason = f"the owner made me a {self.assigned_build}"
            self.career.steps = []

    def heading_for(self) -> str | None:
        """The class this character is or is heading for: its second class, else its first."""
        if self.knowledge is None:
            return None
        return JOBS.get(self.career.second_class) or JOBS.get(self.career.first_class)

    def _wire_progress(self) -> None:
        """Stat points follow the class this character is heading for (career plan)."""
        if self.progress is not None:
            self.progress.planned = lambda: (JOBS.get(self.career.first_class),
                                             JOBS.get(self.career.second_class))
            # Champions (owner: mix by bot): bold ones full STR, careful ones the CON tank.
            self.progress.bold = self.profile.aggression >= self.profile.caution
            self.progress.fixed_build = getattr(self, "assigned_build", None)

    def replace_connection(self, conn) -> None:
        super().replace_connection(conn)
        # The helpers kept the old, closed connection after a reconnect: hand them the new one.
        for helper in (self.selfcare, self.promoter, self.shopper, self.fairy, self.booster):
            if helper is not None and hasattr(helper, "conn"):
                helper.conn = conn
        self.booster.reset()
        conn.owner_rules = self.owner_rules
        if getattr(conn, "item_policy", None) is not None:
            conn.item_policy.owner_rules = self.owner_rules
        self._wire_progress()
        self._reset_life()
        self._event("login", profile=self.profile.summary(), reconnect=True)

    def _traits(self) -> dict:
        p = self.profile
        return {k: getattr(p, k) for k in ("achievement", "social", "immersion", "caution",
                                            "aggression", "chattiness", "patience")}

    def _event(self, kind: str, **fields) -> None:
        if self.events is not None:
            self.events.log(self.name, kind, **fields)

    def save(self) -> None:
        save_self(self.profile, self.mind.memory, self.data_dir)
        if self.knowledge is not None:
            save_career(self.data_dir, self.career)

    def _body(self) -> int:
        body = getattr(self.conn, "body", None)
        try:
            return int(body()) if callable(body) else 0
        except (TypeError, ValueError):
            return 0

    # ---------------- knowing yourself, and the career ----------------
    def _self_care(self, now: float) -> bool:
        """Check an AI-selected item first, then use rule-based between-fight care."""
        busy = self._in_fight() or (self.decision is not None and self.decision.activity == "retreat")
        if busy:
            return False
        waiting_for_result = self.selfcare.pending is not None
        done = self.selfcare.check_pending(now)
        if done is None and not waiting_for_result:
            done = self.selfcare.step(now, busy)
        if done is None:
            return waiting_for_result or self.selfcare.pending is not None
        self.log(f"{self.name}: {done}")
        self.state.busy_until = now + 1.0
        if done.startswith("learned"):
            self._line(now, "new skill :)", "finally got " + done[8:], "nice, " + done, every=60)
        return True

    def _check_career(self, now: float) -> None:
        if (self.knowledge is None or self.career.first_class is None
                or now < self.next_career):
            return
        self.next_career = now + CAREER_EVERY
        c, me = self.conn, self.conn.me()
        job = c.job_id() if hasattr(c, "job_id") else 0
        # Keep what my own class quest asks for (and only that); the shop sells the rest.
        c.keep_items = dict(CLASS_QUEST_ITEMS.get(self.career.first_class, {})) if not job else {}
        if getattr(c, "item_policy", None) is not None:
            c.item_policy.keep_items = c.keep_items
        changes = self.career.update(self.knowledge, level=me.level, job=job,
                                     bag=dict(getattr(me, "bag_ids", None) or {}),
                                     skills=dict(c.skill_levels()), selfcare=self.selfcare)
        self._career_intent_seq += 1
        self.mind.add_intent(Intent(
            -self._career_intent_seq, "set_goal", {"kind": "level", "value": self.level_phase},
            f"keep progressing toward level {self.level_phase}, then farm Forsaken City sustainably",
            "career", now + 2 * CAREER_EVERY))
        for before, step in changes:
            self._event("career", step=step.title, status=step.status, was=before, why=step.why,
                        level=me.level)
            if step.status == "done" and before != "done":
                self.mind.memory.note("career", f"done: {step.title} (level {me.level})", importance=2)
        for s in self.career.check_struggles(level=me.level, playing_minutes=(now - self.session_start) / 60,
                                             deaths=self.death_times):
            self.log(f"{self.name}: struggling: {s['detail']}")
            self._event("struggle", what=s["kind"], detail=s["detail"])
        # Career steps remain observational; the level goal is also surfaced to the mind.

    def _line(self, now: float, *lines: str, every: float = 45) -> None:
        """Say something now and then, by how chatty this character is."""
        if now - self.last_line_at < every or random.random() > 0.3 + 0.7 * self.profile.chattiness:
            return
        self.last_line_at = now
        self._say(*lines)

    # ---------------- what the character perceives ----------------
    def areas(self) -> list[dict]:
        map_name = str(self.conn.map_name)
        if self._areas_cache[0] != map_name:
            catalog = getattr(self.conn, "world_catalog", None)
            walkable = getattr(self.conn, "walkable", None)
            if self.society is not None:
                found = self.society.areas_for(map_name, catalog, walkable)
            else:
                found = hunting_areas(catalog, map_name, walkable)
            self._areas_cache = (map_name, found)
        return self._areas_cache[1]

    def mates(self) -> list:
        """Party members I can see (entities), from the server's party roster."""
        return self.conn.party_members()

    def _threats(self, me) -> list:
        mine = {me.id} | {m.id for m in self.mates()}
        return [e for e in self._nearby(self.s.hunt_radius * 1.5)
                if e.kind == "monster" and e.hp > 0 and e.target_id in mine]

    def _potions(self, me) -> int:
        restores = getattr(self.conn, "restores", None)
        bag = getattr(me, "bag_ids", None) or {}
        if restores is None:
            return 99                    # unknown: don't send the character to town for it
        total = 0
        zero_sp = getattr(me, "sp", 1) <= 0
        for item_id, n in bag.items():
            if zero_sp and item_id not in ZERO_SP_FOOD:
                continue                 # the server refuses it at 0 SP (only cakes work then)
            rec = restores.get(item_id) if hasattr(restores, "get") else None
            if rec is not None and getattr(rec, "hp", 0) > 0:
                total += n
        return total

    def situation(self, now: float) -> Situation:
        me = self.conn.me()
        roster = [n for n in self.conn.party_roster() if n.casefold() != me.name.casefold()]
        seen = {e.name.casefold(): e for e in self.mates()}
        party = []
        for name in roster:
            e = seen.get(name.casefold())
            info = self.society.member_info(name) if self.society is not None else None
            level = e.level if e is not None and e.level else (info["level"] if info else me.level)
            hp = e.hp_pct() if e is not None and e.max_hp else (info["hp_pct"] if info else 100.0)
            dist = _dist(me, e) if e is not None else 1e6
            party.append(Mate(name, level, hp, dist, info["activity"] if info else ""))
        others = [e for e in self._nearby(self.s.perception_radius) if e.kind == "player"
                  and e.name.casefold() not in seen and e.name.casefold() != me.name.casefold()]
        # With the server's spawn regions there are ~2,000 areas on Ascaron; a character only
        # weighs ground near its own level (and anything it has been told to go to).
        low = min([me.level] + [m.level for m in party]) - SPOT_LEVELS_BELOW
        high = me.level + SPOT_LEVELS_ABOVE
        named = {str(i.args.get("spot")) for i in self.mind.active_intents(now) if i.args.get("spot")}
        spots = self._spot_views(me, low, high, named, others)
        plan = self.society.plan_for(self) if self.society is not None and roster else None
        # A full bag is the shop errand's job (LiveCakeBuyer: ticket to Argent, sell the junk at
        # Ditto, buy cakes), which runs before this mind every tick. A town trip that doesn't
        # sell anything changes nothing (live run 2026-12-09: it teleported, stood in town for
        # 90 s and then carried the full bag for the rest of the session), so the mind is not
        # told about the bag at all.
        bag_free = None
        threats = self._threats(me)
        return Situation(
            now=now, wall=time.time(), name=me.name, level=me.level, job=me.job,
            map_name=str(self.conn.map_name), hp_pct=me.hp_pct(),
            sp_pct=100.0 * me.sp / me.max_sp if me.max_sp else 100.0,
            potions=self._potions(me), bag_free=bag_free, gold=me.gold,
            threats=len(threats), fighting=self._in_fight() or bool(threats), party=party,
            party_spot=plan.spot if plan else None,
            party_minutes=(now - self.party_since) / 60 if self.party_since else 0.0,
            spots=spots, current_spot=self.area_key, spot_seconds=now - self.area_since,
            spot_quiet_seconds=(now - self.area_quiet_since) if self.area_quiet_since else 0.0,
            session_minutes=(now - self.session_start) / 60,
            minutes_alone=(now - self.alone_since) / 60 if not roster else 0.0,
            in_town=now < self.town_until, hp_floor=self._hp_floor(now),
            level_phase=self.level_phase)

    def _spot_views(self, me, low: int, high: int, named: set, others: list) -> list:
        """The hunting areas in my level window, with distance and how many others are there.

        The level-filtered list is kept per (map, window) and the crowd is counted through a
        grid of 1,200-unit cells: the old way measured every other player against every area
        (40 players x 700 areas) each time a situation was built (2026-12-10 profile).
        """
        areas = self.areas()
        key = (str(self.conn.map_name), low, high, frozenset(named), id(areas))
        cache = getattr(self, "_window_cache", None)
        region_of = getattr(self.conn, "region", None)
        if cache is None or cache[0] != key:
            window = [a for a in areas if low <= a["level"] <= high or a["key"] in named]
            grid: dict[tuple[int, int], list[int]] = {}
            for index, a in enumerate(window):
                grid.setdefault((int(a["x"] // CROWD_RADIUS), int(a["y"] // CROWD_RADIUS)), []).append(index)
            # Which walkable region each area is in (live run 2026-12-11: a party voted for
            # Vicious Baby Squids on a shore no walk reaches, 210,000 units off, and every
            # member's search for a way there froze all 50 bots for about 20 s).
            regions = ([region_of(a["x"], a["y"]) for a in window] if callable(region_of)
                       else [None] * len(window))
            cache = self._window_cache = (key, window, grid, regions)
        _key, window, grid, regions = cache
        mine = region_of(me.x, me.y) if callable(region_of) else None
        if mine is not None:
            keep = [i for i, r in enumerate(regions)
                    if r is None or r == mine or window[i]["key"] in named]
        else:
            keep = range(len(window))
        crowd = [0] * len(window)
        for o in others:
            cx, cy = int(o.x // CROWD_RADIUS), int(o.y // CROWD_RADIUS)
            for gx in (cx - 1, cx, cx + 1):
                for gy in (cy - 1, cy, cy + 1):
                    for index in grid.get((gx, gy), ()):
                        a = window[index]
                        if math.hypot(o.x - a["x"], o.y - a["y"]) < CROWD_RADIUS:
                            crowd[index] += 1
        mx, my = me.x, me.y
        return [SpotView(a["key"], a["monster"], a["level"], a["x"], a["y"],
                         math.hypot(mx - a["x"], my - a["y"]), crowd[index],
                         spawns=int(a.get("spawns", 1) or 1))
                for index, a in ((i, window[i]) for i in keep)]

    # ---------------- one tick ----------------
    def tick(self) -> None:
        self._after_runner_pause(self.conn.now())
        me = self.conn.me()
        if me.dead and not self.dead_noted:
            self.dead_noted = True
            where = self.area_key or str(self.conn.map_name)
            if self.area_key:
                self.mind.memory.spot(self.area_key).deaths.append(time.time())
            self.mind.memory.note("death", f"died at {where} (level {me.level})", importance=3)
            self._event("death", area=where, level=me.level)
            self.death_times = [t for t in self.death_times if time.time() - t < 3600] + [time.time()]
        elif not me.dead:
            self.dead_noted = False
        super().tick()

    def _in_fight(self) -> bool:
        if self.decision is not None and self.decision.activity == "retreat":
            return False             # a retreating character is leaving the fight
        return super()._in_fight()

    def _act(self, now: float) -> None:
        self._watch_for_stall(now)
        self._track_party(now)
        if not getattr(self, "character_ai_managed", False):
            self._handle_invites(now)
        if self.party_members:
            self._keep_party_together(now)
        self._check_career(now)
        if self._self_care(now):
            self.acting_by = "self-care"
            return
        retreating = self.decision is not None and self.decision.activity == "retreat"
        if self._trash_junk(now, busy=self._in_fight() or retreating):
            self.acting_by = "trash"
            return
        if self.promoter.step(now, in_fight=self._in_fight() or retreating):
            self.acting_by = "promotion"
            return
        if self.shopper.step(now, in_fight=self._in_fight() or retreating):
            self.acting_by = "shopping"
            return
        if self.fairy.step(now, in_fight=self._in_fight() or retreating):
            self.acting_by = "fairy"
            return
        if self.booster.step(now, hunting=self._at_hunting_ground() and not self._in_fight() and not retreating):
            self.acting_by = "booster"
            return
        if self._travel_to_forsaken_city(now):
            self.acting_by = "forsaken city"
            return
        self.acting_by = self.decision.activity if self.decision is not None else "thinking"
        me = self.conn.me()
        urgent = (me.hp_pct() < self.profile.retreat_hp and self.decision is not None
                  and self.decision.activity != "retreat")
        if now >= self.next_think or urgent or self.decision is None:
            self._think(now)
        d = self.decision
        if d.leave_party and self.conn.party_roster() and not self._in_fight():
            self._leave_party(now, d.leave_reason)
        handler = {"hunt": self._do_hunt, "rest": self._do_rest, "retreat": self._do_retreat,
                   "town": self._do_town, "explore": self._do_explore,
                   "socialize": self._do_socialize}.get(d.activity, self._do_rest)
        handler(now)

    def _at_hunting_ground(self) -> bool:
        """Hunting and at the spot (an Amplifier of Strive is not spent walking or in town)."""
        d = self.decision
        if d is None or d.activity != "hunt" or d.point is None:
            return False
        me = self.conn.me()
        return math.hypot(me.x - d.point[0], me.y - d.point[1]) <= self.s.hunt_radius

    def _watch_for_stall(self, now: float) -> None:
        """Live run 2026-12-10: bots stood beside monsters or at a dead end for up to an hour
        (62% of traced time with nothing happening). Whatever the cause, a character that is
        hunting but has not moved, gained XP or lost or gained HP in STALL_AFTER seconds drops
        its target and its walk, thinks again, and says why in the log."""
        me = self.conn.me()
        mark = (int(me.x // 80), int(me.y // 80), me.xp, me.level, me.hp, me.dead)
        d = self.decision
        orders = int(getattr(self.conn, "orders_sent", 0) or 0)
        if mark != self._progress_mark or d is None or me.dead or d.activity not in ("hunt", "explore", "retreat"):
            self._progress_mark, self._progress_at = mark, now
            self._progress_orders = orders
            return
        if now - self._progress_at < STALL_AFTER:
            return
        self._progress_at = now
        st = self.state
        target = next((e for e in self._nearby(self.s.hunt_radius * 2) if e.id == st.target), None)
        spot_gap = (int(math.hypot(me.x - d.point[0], me.y - d.point[1])) if d.point is not None else None)
        # What the server made of my orders meanwhile: moves and attacks sent since the last
        # progress, and how long since it last showed me moving or swinging.
        shown_at = getattr(self.conn, "last_self_action_at", None)
        quiet = int(now - shown_at) if isinstance(shown_at, (int, float)) and shown_at <= now else None
        self._event("stalled", activity=d.activity, spot=d.spot, by=self.acting_by, seconds=int(STALL_AFTER),
                    target=getattr(target, "name", None),
                    target_distance=int(_dist(me, target)) if target is not None else None,
                    spot_distance=spot_gap, route=bool(self.route), bag_free=me.bag_free()
                    if getattr(me, "bag_known", False) else None,
                    orders=orders - int(getattr(self, "_progress_orders", orders) or 0), server_quiet=quiet)
        self._progress_orders = orders
        if st.target is not None:
            st.gone[st.target] = now
            st.target = None
        stop = getattr(self.conn, "stop_action", None)
        if callable(stop):
            try:
                stop()                              # end whatever the server thinks I'm doing
            except Exception:
                pass
        if (d.spot and spot_gap is not None and spot_gap > ARRIVED and d.activity != "retreat"
                and self._walk_leads_to(d.point) is not True):
            # Struck off only when the map does not show a way there. Live run 2026-12-11:
            # 1,274 stalls struck off spots the map joins to where the bot stood, and each one
            # sent the whole party to another spot (4,339 plan changes in 50 minutes).
            self.mind.unreachable[d.spot] = now + UNREACHABLE_FOR / 3
            if self.society is not None and hasattr(self.society, "spot_unreachable"):
                self.society.spot_unreachable(self, d.spot, now)
        self.trip = None
        self.route = None
        st.travel_position = None
        st.last_travel_order = -1e9
        self.next_think = now

    def _after_runner_pause(self, now: float) -> None:
        """The runner ticks every character in turn; when it was held up (a long route search,
        a slow disk), nobody could act meanwhile. That time doesn't count against me: the
        progress and give-up clocks and the errands' deadlines move on by it.
        (Live run 2026-12-11: after 20-70 s pauses, bots were judged stuck all at once, and
        shops and promotions were given up as "could not reach" / "no menu arrived".)"""
        last = getattr(self, "_last_tick_at", None)
        self._last_tick_at = now
        if last is None or now - last <= RUNNER_PAUSE:
            return
        lost = now - last - 0.2                  # a round normally takes a fifth of a second
        if isinstance(getattr(self, "_progress_at", None), (int, float)):
            self._progress_at += lost
        trip = getattr(self, "trip", None)
        if trip is not None and trip[2] > 0:
            trip[2] += lost
        if getattr(self, "area_quiet_since", None) is not None:
            self.area_quiet_since += lost
        for helper in (getattr(self, "shopper", None), getattr(self, "promoter", None)):
            due = getattr(helper, "wait_until", None)
            if isinstance(due, (int, float)) and due > last:
                helper.wait_until = due + lost

    def _walk_leads_to(self, point) -> bool | None:
        """True or False from the map's walkable regions; None when it can't tell."""
        reachable = getattr(self.conn, "reachable", None)
        if point is None or not callable(reachable):
            return None
        try:
            return reachable(point[0], point[1])
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def _attack_refused(self, now: float, reason: str) -> None:
        if now - self._refusal_logged.get(reason, -1e9) >= 60:
            self._refusal_logged[reason] = now
            self._event("attack_refused", reason=reason)

    def _skill_benched(self, now: float, reason: str) -> None:
        """Owner 2026-12-11: a bolt left alone for 10 minutes was silent; now it is in the log."""
        benched = getattr(getattr(self, "fighter", None), "state", None)
        skills = sorted(getattr(benched, "benched", {}) or {})
        self._event("skill_benched", reason=reason, skills=skills)

    def _move_refused(self, now: float, reason: str) -> None:
        key = "move: " + reason
        if now - self._refusal_logged.get(key, -1e9) >= 60:
            self._refusal_logged[key] = now
            self._event("move_refused", reason=reason)

    def _trash_junk(self, now: float, busy: bool) -> bool:
        """Bag nearly full (or a chest waiting for room): drop one junk stack on the spot.

        Owner 2026-12-09: junk can be trashed instead of sold, which saves the trip to Ditto.
        One stack every couple of seconds, out of a fight, cheapest first (discard_candidate).
        """
        me = self.conn.me()
        if busy or not getattr(me, "bag_known", False) or now < self.next_trash:
            return False
        if not self._trash_settled(now, me):
            return False                              # the last one is not answered yet
        free = me.bag_free()
        held = dict(getattr(me, "bag_ids", None) or {})   # counts before this deletion
        refused = self.__dict__.setdefault("_trash_refused", {})
        blocked = tuple(item for item, (until, _n) in refused.items() if until > now)
        # Owner 2026-12-11: chest items a bot won't use go as soon as they turn up, not only
        # when the bag is full, so the next newbie chest always has room.
        leftover = getattr(self.conn, "discard_one_leftover", None)
        if callable(leftover) and now >= self.next_leftover:
            ok, name = leftover(blocked=blocked) if blocked else leftover()
            if ok:
                self.next_trash = now + 2.0
                self._trash_sent(now, held, name)
                self._event("trashed", item=name, free=free, why="chest leftover")
                return True
            self.next_leftover = now + 30.0           # none in the bag: look again later
        wanted = max(TRASH_AT_FREE, int(getattr(self.conn, "wanted_free_slots", 0) or 0))
        if free > TRASH_AT_FREE and free >= wanted:
            return False
        discard = getattr(self.conn, "discard_one_safe_stack", None)
        if not callable(discard):
            return False
        self.next_trash = now + 2.0
        ok, name = discard(blocked=blocked) if blocked else discard()
        if not ok:
            self.next_trash = now + 30.0              # nothing left that may be trashed
            return False
        self._trash_sent(now, held, name)
        self._event("trashed", item=name, free=free)
        return True

    def _trash_sent(self, now: float, held: dict, name) -> None:
        sent = getattr(self.conn, "last_delete_sent", None)
        if not sent:
            return
        item = sent[0]
        self._trash_pending = (item, int(held.get(item, 0)), now, name)

    def _trash_settled(self, now: float, me) -> bool:
        """Was the last deletion done? Live run 2026-12-11: the server refused to delete the
        new characters' Tier 1 Promotion Manual, and they asked again every 2.5 s (346 times).
        Now a refused item (the server's answer, or no change in the bag) is left alone for a
        minute, then 2, 4 ... up to 30, and the reason is written down once each time."""
        pending = getattr(self, "_trash_pending", None)
        if pending is None:
            return True
        item, before, at, name = pending
        have = int((getattr(me, "bag_ids", None) or {}).get(item, 0))
        failures = getattr(self.conn, "delete_failures", None) or []
        reason = next((r for t, i, r in reversed(failures) if i == item and t >= at - 0.5), None)
        if reason is None and have < before:
            self._trash_pending = None
            self.__dict__.setdefault("_trash_refused", {}).pop(item, None)
            return True
        if reason is None and now - at < TRASH_CONFIRM:
            return False
        refused = self.__dict__.setdefault("_trash_refused", {})
        times = refused.get(item, (0.0, 0))[1] + 1
        wait = min(TRASH_RETRY_MAX, TRASH_RETRY_FIRST * 2 ** (times - 1))
        refused[item] = (now + wait, times)
        self._trash_pending = None
        self._event("trash_refused", item=name, reason=reason or "no change in the bag",
                    retry_in=int(wait), times=times)
        return True

    def _cancel_forsaken_route(self, stop_action: bool = True) -> None:
        if stop_action and self.forsaken_route_active:
            end_action = getattr(self.conn, "stop_action", None)
            if end_action is not None:
                end_action()
        self.forsaken_route_active = False
        self.forsaken_route_waiting = False
        self.forsaken_route_waiting_for_portal = False
        self.forsaken_route_position = None
        self.forsaken_route_move_at = -1e9

    def _wait_for_forsaken_portal(self, map_name: str, level: int) -> bool:
        if not self.forsaken_route_waiting_for_portal:
            stop_action = getattr(self.conn, "stop_action", None)
            if stop_action is not None:
                stop_action()
            self.forsaken_route_active = True
            self.forsaken_route_waiting_for_portal = True
            self.forsaken_route_position = None
            self.forsaken_route_move_at = -1e9
            self.state.target = None
            self.trip = None
            self.log(f"{self.name}: waiting for the Forsaken City portal to be synchronized")
            self._event("forsaken_entry_unseen", map=map_name, level=level)
        return True

    def _forsaken_party_is_eligible(self, me) -> bool:
        # Owner decision 2026-12-04: every bot that enters is at the phase level (45). The server
        # admits 30-45 (FORSAKEN_CITY_MIN_LEVEL), but that range is for players.
        max_level = min(self.level_phase, FORSAKEN_CITY_MAX_LEVEL)
        min_level = max(FORSAKEN_CITY_MIN_LEVEL, max_level)
        if not min_level <= me.level <= max_level:
            return False

        visible = {member.name.casefold(): member.level for member in self.conn.party_members()}
        for name in self.conn.party_roster():
            if name.casefold() == me.name.casefold():
                continue
            info = self.society.member_info(name) if self.society is not None else None
            level = info.get("level") if info else visible.get(name.casefold())
            if level is None or not min_level <= level <= max_level:
                return False
        return True

    def _has_safe_forsaken_spot(self, situation: Situation) -> bool:
        catalog = getattr(self.conn, "world_catalog", None)
        if catalog is None or not hasattr(catalog, "spots_for_map"):
            return False
        for spot in catalog.spots_for_map("abandonedcity"):
            map_key = getattr(spot, "map_key", "abandonedcity")
            key = spot.key if ":" in spot.key else f"{map_key}:{spot.key}"
            view = SpotView(key, spot.monster_name, spot.level, spot.x, spot.y)
            score, _ = self.mind.score_spot(view, situation)
            if score > -1e8:
                return True
        return False

    def _travel_to_forsaken_city(self, now: float) -> bool:
        """Use the synchronized Go-Live portal only when the whole party can enter."""
        map_name = str(self.conn.map_name).casefold()
        if self.mind._is_forsaken_city_map(map_name):
            self._cancel_forsaken_route(stop_action=False)
            return False
        if map_name != FORSAKEN_CITY_ENTRY_MAP:
            self._cancel_forsaken_route()
            return False

        me = self.conn.me()
        if me.level < self.level_phase or not self._forsaken_party_is_eligible(me):
            self._cancel_forsaken_route()
            return False

        situation = self.situation(now)
        if (situation.fighting or me.hp_pct() < self.profile.retreat_hp
                or (situation.bag_free is not None and situation.bag_free <= 1)
                or not self._has_safe_forsaken_spot(situation)):
            self._cancel_forsaken_route()
            return False
        if self.forsaken_route_waiting:
            return True

        entry = next((entity for entity in self.conn.nearby(FORSAKEN_CITY_ENTRY_SEARCH_RADIUS)
                      if entity.event_name.strip().casefold() == "forsaken city"), None)
        if entry is None:
            return self._wait_for_forsaken_portal(map_name, me.level)
        self.forsaken_route_waiting_for_portal = False

        x, y = entry.x, entry.y
        distance = math.hypot(me.x - x, me.y - y)
        if distance <= FORSAKEN_CITY_ENTRY_RADIUS:
            stop_action = getattr(self.conn, "stop_action", None)
            if stop_action is not None:
                stop_action()
            self.forsaken_route_active = True
            self.forsaken_route_waiting = True
            self.forsaken_route_position = None
            self.state.target = None
            self.trip = None
            self.log(f"{self.name}: waiting at the Argent portal for Forsaken City")
            self._event("forsaken_entry_wait", map=map_name, x=x, y=y, level=me.level)
            return True

        if self.forsaken_route_position is not None and math.hypot(
                me.x - self.forsaken_route_position[0],
                me.y - self.forsaken_route_position[1]) > 100:
            self.forsaken_route_position = (me.x, me.y)
            self.forsaken_route_move_at = now
            return True
        if now - self.forsaken_route_move_at < self.s.travel_retry:
            return True

        self.forsaken_route_active = True
        self.forsaken_route_position = (me.x, me.y)
        self.forsaken_route_move_at = now
        if not self._walk_toward((x, y)):
            self.log(f"{self.name}: could not path to the Forsaken City portal; will retry")
            self._event("forsaken_entry_path_failed", map=map_name, x=x, y=y, level=me.level)
        else:
            self.log(f"{self.name}: walking to the Argent portal for Forsaken City")
            self._event("forsaken_entry_move", map=map_name, x=x, y=y, level=me.level)
        return True

    def _think(self, now: float) -> None:
        sit = self.situation(now)
        self._track_area(now, sit)
        before = self.decision
        d = self.mind.decide(sit)
        self.decision = d
        lo, hi = self.think_every
        self.next_think = now + random.uniform(lo, hi)
        changed = before is None or (before.activity, before.spot) != (d.activity, d.spot)
        if changed:
            self.log(f"{self.name}: {d.summary()}")
            self._event("decision", activity=d.activity, spot=d.spot, reason=d.reason, scores=d.scores,
                        hp=round(sit.hp_pct), sp=round(sit.sp_pct), level=sit.level,
                        party=[m.name for m in sit.party])
            if d.activity == "retreat":
                self.state.target = None
                stop = getattr(self.conn, "stop_action", None)
                if stop is not None:
                    stop()
                self._line(now, "too many!", "ouch, backing off", "help", "nope", every=20)
            elif d.activity == "rest" and before is not None and before.activity in ("hunt", "retreat"):
                self._line(now, "need a sec", "resting", "low hp", every=120)

    # ---------------- party life ----------------
    def _track_party(self, now: float) -> None:
        roster = frozenset(n.casefold() for n in self.conn.party_roster()) - {self.name.casefold()}
        if roster and not self.party_names:
            self.party_since = now
            self.mind.memory.note("party", f"joined a party with {', '.join(sorted(roster))}")
            for n in roster:
                self.mind.memory.person(n).parties += 1
            self._event("party_join", members=sorted(roster))
        elif not roster and self.party_names:
            self.party_since = None
            self.alone_since = now
            self._event("party_end", members=sorted(self.party_names))
        elif roster and self.party_names and roster != self.party_names:
            for gone in self.party_names - roster:
                self.mind.memory.person(gone).left_me += 1
        dt = max(0.0, now - self.last_tick_at)
        for n in roster:
            pm = self.mind.memory.person(n)
            pm.seconds_together += dt
            pm.last_seen = time.time()
        self.party_names = roster
        self.last_tick_at = now

    def _handle_invites(self, now: float) -> None:
        c = self.conn
        for inviter in c.invites():
            name = c.invite_from(inviter) or ""
            if self.party_members:
                ok = name.casefold() in self.party_members and not c.party_roster()
                (c.accept_invite if ok else c.refuse_invite)(inviter)
                why = "my party" if ok else "I have a set party"
                if ok:
                    self._line(now, "here", "ok!", "lets go", every=10)
                self._event("invite", inviter=name, accepted=ok, reason=why)
                continue
            info = self.society.member_info(name) if self.society is not None else None
            ok, why = self.mind.accept_invite(self.situation(now), name, info["level"] if info else None)
            if ok:
                c.accept_invite(inviter)
                self._line(now, "sure", "ok!", "hi", "lets go", every=10)
            else:
                c.refuse_invite(inviter)
            self.log(f"{self.name}: {'accepted' if ok else 'turned down'} {name}'s invite ({why})")
            self._event("invite", inviter=name, accepted=ok, reason=why)

    def acting_leader(self) -> str | None:
        """The set party's leader, or the first member online when the leader is not."""
        chars = getattr(self.society, "characters", {}) if self.society is not None else {}
        for name in self.party_members:
            ch = chars.get(name)
            if ch is not None and not getattr(ch, "offline", False):
                return name
        return None

    def _keep_party_together(self, now: float) -> None:
        """Leave any party that isn't mine; the acting leader invites the members missing."""
        if now < self.next_party_check:
            return
        self.next_party_check = now + 3.0
        c = self.conn
        roster = {n.casefold() for n in c.party_roster()}
        if roster - set(self.party_members):
            c.leave_party()
            self._event("party_leave", reason="not my set party", roster=sorted(roster))
            return
        if self.acting_leader() != self.name.casefold() or len(roster) >= 5:
            return
        chars = getattr(self.society, "characters", {}) if self.society is not None else {}
        for name in self.party_members:
            ch = chars.get(name)
            if (name == self.name.casefold() or name in roster or ch is None or getattr(ch, "offline", False)
                    or now - self.party_invited.get(name, -1e9) < 20):
                continue
            self.party_invited[name] = now
            if c.invite_name(ch.name):
                self._event("invite_sent", guest=ch.name, party=self.party_name)

    def _party_anchor(self, me):
        """Where my set party's acting leader stands, when it is someone else and in sight."""
        if not getattr(self, "party_members", None):
            return None
        leader = self.acting_leader()
        if leader is None or leader == self.name.casefold():
            return None
        try:
            mates = self.conn.party_members()
        except Exception:
            return None
        found = next((m for m in mates if str(getattr(m, "name", "")).casefold() == leader), None)
        if found is None or math.hypot(me.x - found.x, me.y - found.y) > LEADER_SIGHT:
            return None
        return (found.x, found.y)

    def _regroup(self, now: float, me) -> bool:
        """Drifted away from the leader (a chase, a revive): walk back before taking more."""
        anchor = self._party_anchor(me)
        if anchor is None or self._in_fight():
            return False
        if math.hypot(me.x - anchor[0], me.y - anchor[1]) <= PARTY_SPREAD + REGROUP_SLACK:
            return False
        if now - self.state.last_move >= 2.0 and self.conn.move_to(*anchor):
            self.state.last_move = now
        return True

    def _leave_party(self, now: float, why: str) -> None:
        self._line(now, "thanks all, heading off", "gotta go, ty", "ty for the party", "cya guys", every=5)
        self.conn.leave_party()
        self.mind.memory.note("party", f"left the party: {why}")
        self.log(f"{self.name}: leaving the party ({why})")
        self._event("party_leave", reason=why)
        self.decision.leave_party = False
        self.next_think = now

    # ---------------- activities ----------------
    def _track_area(self, now: float, sit: Situation) -> None:
        me = self.conn.me()
        here = next((s for s in sit.spots if math.hypot(me.x - s.x, me.y - s.y) <= ARRIVED), None)
        key = here.key if here else None
        if key != self.area_key:
            if self.area_key:
                mem = self.mind.memory.spot(self.area_key)
                mem.seconds += now - self.area_since
                mem.xp += max(0, me.xp - self.area_xp_start)
            if key:
                mem = self.mind.memory.spot(key)
                mem.visits += 1
                mem.last_visit = time.time()
                if mem.visits == 1:
                    self.mind.memory.note("place", f"found the {here.monster} area ({key})")
            self.area_key, self.area_since, self.area_xp_start = key, now, me.xp
            self.area_quiet_since = None

    def _travel(self, point, now: float, label: str) -> bool:
        """Walk toward a point; True while still on the way."""
        me, st = self.conn.me(), self.state
        dist = math.hypot(me.x - point[0], me.y - point[1])
        if dist > STEALTH_TRIP and getattr(self, "fighter", None) is not None and not self._in_fight():
            done = self.fighter.conceal(now)          # Crusader: Stealth for a long walk
            if done:
                self.log(f"{me.name}: {done} for the walk")
        if dist <= ARRIVED * 0.6:
            st.travel_position = None
            self.trip = None
            self.route = None
            return False
        key = (int(point[0]), int(point[1]))
        route = self._route_for(key, point, dist, now)
        left = self._route_left(me) if isinstance(route, list) else dist
        if self.trip is None or self.trip[0] != key:
            self.trip = [key, left, now]
        elif left < self.trip[1] - 150:
            self.trip[1], self.trip[2] = left, now
        if route == "wait":
            # Standing while another bot's route is searched is not being stuck (live run
            # 2026-12-11: bots that waited their turn were judged stuck after 25-30 s, their
            # spot was struck off and the whole party walked off elsewhere).
            self.trip[2] = now
            self._progress_at = now
        if dist <= ARRIVED and now - self.trip[2] > 8:
            # Close enough and not getting closer (the exact point may be rock or water):
            # that's arrived, not stuck (live run: "stuck" 533 units from a spot).
            st.travel_position = None
            self.trip = None
            self.route = None
            return False
        if route == "none":
            self.trip[2] = -1e9                      # no way there: give up now, not in 40 s
            return True
        sent_end = (self.route or {}).get("sent_end") if isinstance(route, list) else None
        nearly_done = sent_end is not None and math.hypot(me.x - sent_end[0], me.y - sent_end[1]) < ROUTE_RESEND
        if not nearly_done:
            if now - st.last_travel_order < self.s.travel_retry or now < st.move_retry_after:
                return True
            if st.travel_position is not None and math.hypot(
                    me.x - st.travel_position[0], me.y - st.travel_position[1]) > 100:
                st.travel_position, st.last_travel_order = (me.x, me.y), now
                return True
        elif now < st.move_retry_after:
            return True
        sent = False
        if isinstance(route, list):
            ahead = route[self.route["i"]:self.route["i"] + ROUTE_LOOKAHEAD]
            sent = bool(ahead) and self.conn.move_along(ahead)
            if sent:
                self.route["sent_end"] = ahead[-1]
        elif route != "wait":
            sent = self.conn.move_to(*point)
        if sent:
            self._event("move", to=[int(point[0]), int(point[1])], why=label)
        st.travel_position, st.last_travel_order = (me.x, me.y), now
        st.busy_until = now + 2.0
        return True

    def _route_for(self, key, point, dist: float, now: float):
        """The whole-trip route to a far point: a list of turning points, "none" when there is
        no way there, "wait" while another bot's search has the runner, or None for a short
        walk (move_to's own search is enough)."""
        long_route = getattr(self.conn, "long_route", None)
        if dist <= LONG_TRIP or not callable(long_route) or not callable(getattr(self.conn, "move_along", None)):
            return None
        if self.route is not None and self.route["key"] == key:
            return self.route["points"]
        if time.monotonic() < _PLAN_GATE[0]:
            return "wait"
        started = time.monotonic()
        points = long_route(*point)
        took = time.monotonic() - started
        _PLAN_GATE[0] = time.monotonic() + min(0.5, took)
        if not points:
            self.route = {"key": key, "points": "none"}
            self._event("no_route", to=[int(point[0]), int(point[1])], distance=int(dist))
            return "none"
        left = [0.0] * len(points)
        for j in range(len(points) - 2, -1, -1):
            a, b = points[j], points[j + 1]
            left[j] = left[j + 1] + math.hypot(b[0] - a[0], b[1] - a[1])
        self.route = {"key": key, "points": points, "i": 1, "left": left, "sent_end": None,
                      "retried": getattr(self, "_retried_route", None) == key}
        self.trip = None              # progress is measured along the route from now on
        return points

    def _route_left(self, me) -> float:
        """How far is still to walk along the route (it can bend away from the goal)."""
        r = self.route
        pts, i = r["points"], r["i"]
        # Catch up with the nearest turning point ahead, when it is a straight walk from here
        # (a route bending round a lake can pass close to itself across the water).
        window = range(i, min(len(pts), i + 2 * ROUTE_LOOKAHEAD + 1))
        j = min(window, key=lambda k: math.hypot(me.x - pts[k][0], me.y - pts[k][1]))
        if j > i and self._straight_ok((me.x, me.y), pts[j]):
            i = j
        while i < len(pts) - 1:
            here_next = math.hypot(me.x - pts[i + 1][0], me.y - pts[i + 1][1])
            leg = math.hypot(pts[i][0] - pts[i + 1][0], pts[i][1] - pts[i + 1][1])
            if math.hypot(me.x - pts[i][0], me.y - pts[i][1]) < ROUTE_REACHED or here_next < leg:
                i += 1
            else:
                break
        r["i"] = i
        return math.hypot(me.x - pts[i][0], me.y - pts[i][1]) + r["left"][i]

    def _walk_toward(self, point) -> bool:
        """One move order toward a point: along a whole-trip route when it is far."""
        me = self.conn.me()
        long_route, along = getattr(self.conn, "long_route", None), getattr(self.conn, "move_along", None)
        if math.hypot(me.x - point[0], me.y - point[1]) > LONG_TRIP and callable(long_route) and callable(along):
            route = long_route(*point)
            return bool(route) and along(route[1:1 + ROUTE_LOOKAHEAD])
        return self.conn.move_to(*point)

    def _straight_ok(self, a, b) -> bool:
        walkable = getattr(self.conn, "walkable", None)
        if not callable(walkable):
            return True
        steps = max(1, math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / 25))
        return all(walkable(a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps)
                   for k in range(steps + 1))

    def _do_hunt(self, now: float) -> None:
        d, me = self.decision, self.conn.me()
        threats = self._threats(me)
        if threats:                                  # cover myself and my mates first
            self._fight(min(threats, key=lambda e: _dist(me, e)), now)
            return
        if self._loot(now):
            return
        if self._regroup(now, me):
            return
        # Fight what is in reach first; walk to the spot only when nothing is, or when I have
        # drifted far from it. Live run 2026-12-05: walking back to the spot centre between kills
        # (and standing up to 15 s between travel orders) made bots shuttle back and forth while
        # monsters stood next to them.
        target = self._pick_target(me, now)
        far = d.point is not None and math.hypot(me.x - d.point[0], me.y - d.point[1]) > HUNT_LEASH
        if ((target is None or far) and d.point is not None and not self._in_fight()
                and self._travel(d.point, now, f"hunt {d.spot}")):
            self._give_up_if_stuck(now, d.spot)
            trip = getattr(self, "trip", None)
            if target is not None and trip is not None and now - trip[2] > FIGHT_WHILE_BLOCKED:
                self._fight(target, now)           # not getting closer: fight what is here meanwhile
            return
        if target is None:
            if self.area_quiet_since is None:
                self.area_quiet_since = now
            if self.area_key and now - self.area_quiet_since > QUIET_BEFORE_WANDER and d.point is not None:
                self._wander(d.point, now)
            else:
                self._maybe_idle_emote(now)
            return
        self.area_quiet_since = None
        self._fight(target, now)

    def _pick_target(self, me, now: float):
        """My own choice, near my hunting area; sometimes help a mate with theirs."""
        mates = self.mates()
        weakest = min([me.level] + [m.level for m in mates if m.level])
        visible = [e for e in self._nearby(self.s.hunt_radius) if e.kind == "monster" and e.hp > 0
                   and e.level <= weakest + self.s.max_level_gap
                   and now - self.state.gone.get(e.id, -1e9) > 30]
        anchor = self._party_anchor(me)
        if anchor is not None:
            # A set party spreads over the field around its leader: each member its own monster,
            # all close enough to share the kills.
            visible = [e for e in visible if math.hypot(e.x - anchor[0], e.y - anchor[1]) <= PARTY_SPREAD]
        current = next((e for e in visible if e.id == self.state.target), None)
        if current is not None:
            return current
        if not visible:
            return None
        mate_targets = {m.target_id for m in mates if m.target_id}
        helping = [e for e in visible if e.id in mate_targets]
        healer = self.fighter is not None and self.fighter.is_healer() and bool(mates)
        # Help a mate when it matters (the mate is hurt, or nothing else is free); otherwise take
        # my own monster. Live video 2026-12-05: three or four bots on one Bubble Clam while
        # others stood untouched beside them. A hurt mate gets the two nearest helpers, not all.
        hurt_mates = set()
        for m in mates:
            if m.target_id and getattr(m, "max_hp", 0) and m.hp < 0.6 * m.max_hp:
                helpers = sorted([me] + [o for o in mates if o.id != m.id],
                                 key=lambda o: math.hypot(o.x - m.x, o.y - m.y))
                if any(h.id == me.id for h in helpers[:2]):
                    hurt_mates.add(m.target_id)
        urgent = [e for e in helping if e.id in hurt_mates]
        if urgent or (helping and (healer or random.random() < 0.10 + 0.15 * self.profile.social)):
            return min(urgent or helping, key=lambda e: _dist(me, e))
        if healer and mates:
            return None                              # healers keep watch instead of pulling
        # Don't take a monster another (non-party) player is already fighting (F7 etiquette):
        # "the mob belongs to whoever hit it first".
        party = {m.id for m in mates}
        taken = {e.target_id for e in self._nearby(self.s.perception_radius)
                 if e.kind == "player" and e.id != me.id and e.id not in party and e.target_id}
        # A wounded monster nobody in my party has touched is someone else's fight too.
        ours = set(self.state.fought) | mate_targets
        free = [e for e in visible if e.id not in taken
                and not (e.max_hp and e.hp < e.max_hp and e.id not in ours and e.target_id not in party | {me.id})]
        return self._choose_target(free, me) if free else None

    def _fight(self, target, now: float) -> None:
        me = self.conn.me()
        if me.hp_pct() < self._hp_floor(now):
            # The same rule as the mind: with food and one monster, eat (the kit does) and keep
            # hitting instead of standing still under the floor.
            sit = self.situation(now)
            if self.mind.should_flee(sit):
                self.next_think = now          # don't stand there: let the mind decide now
                return
        self._attack(target, now)

    def _hp_floor(self, now: float) -> float:
        """The body stops fighting exactly where the mind starts retreating, so there is
        no gap in between where a character neither fights nor leaves (the party-3 freeze)."""
        remaining = max(0.0, self.state.cautious_until - now)
        bonus = (self.s.caution_hp_bonus * min(1.0, remaining / self.s.caution_after_death)
                 if self.s.caution_after_death > 0 else 0.0)
        return min(95.0, self.profile.retreat_hp + bonus)

    def _wander(self, around, now: float) -> None:
        """Look around the area for something to hunt, like a person would."""
        if not self._timer_due(now, self.state.last_move, 3.0, "wander"):
            return
        me = self.conn.me()
        # Head for the nearest monster I can see beyond my reach before walking at random.
        seen = [e for e in self._nearby(self.s.hunt_radius * 2.5) if e.kind == "monster" and e.hp > 0
                and e.level <= me.level + self.s.max_level_gap
                and now - self.state.gone.get(e.id, -1e9) > 30]
        if seen:
            e = min(seen, key=lambda e: _dist(me, e))
            self.conn.move_to(e.x, e.y)
            self.state.last_move = now
            self.state.timer_intervals.pop("wander", None)
            return
        r = 400 + 500 * random.random()
        a = random.uniform(0, 2 * math.pi)
        x, y = around[0] + r * math.cos(a), around[1] + r * math.sin(a)
        walkable = getattr(self.conn, "walkable", None)
        if walkable is None or walkable(x, y):
            self.conn.move_to(x, y)
            self.state.last_move = now
            self.state.timer_intervals.pop("wander", None)

    def _do_rest(self, now: float) -> None:
        self.state.target = None
        if self._loot(now):
            return
        self._maybe_idle_emote(now)

    def _do_retreat(self, now: float) -> None:
        """Get away from whatever is hitting me, toward my mates or the way I came."""
        me, st = self.conn.me(), self.state
        st.target = None
        if self._continue_emergency_return(now, me):
            return
        threats = self._threats(me) or [e for e in self._nearby(600) if e.kind == "monster" and e.hp > 0]
        if not threats:
            self.next_think = min(self.next_think, now + 1.0)
            return
        if now - self.retreat_move_at < 2.0:
            return
        if self.fighter is not None:
            done = self.fighter.conceal(now)          # Crusader: Stealth to get away
            if done:
                self.log(f"{me.name}: {done} to get away")
        tx = sum(e.x for e in threats) / len(threats)
        ty = sum(e.y for e in threats) / len(threats)
        mates = [m for m in self.mates() if m.hp > 0]
        if mates:
            safe = max(mates, key=lambda m: math.hypot(m.x - tx, m.y - ty))
            gx, gy = safe.x, safe.y
        else:
            dx, dy = me.x - tx, me.y - ty
            norm = math.hypot(dx, dy) or 1.0
            gx, gy = me.x + 900 * dx / norm, me.y + 900 * dy / norm
        walkable = getattr(self.conn, "walkable", None)
        if walkable is not None and not walkable(gx, gy):
            for angle in (0.6, -0.6, 1.2, -1.2, math.pi):
                rx = me.x + (gx - me.x) * math.cos(angle) - (gy - me.y) * math.sin(angle)
                ry = me.y + (gx - me.x) * math.sin(angle) + (gy - me.y) * math.cos(angle)
                if walkable(rx, ry):
                    gx, gy = rx, ry
                    break
        self.conn.move_to(gx, gy)
        self.retreat_move_at = now
        st.busy_until = now + 1.5

    def _at_town_spawn(self, me) -> bool:
        current_map = str(self.conn.map_name).casefold()
        if self.emergency_return_map and current_map != self.emergency_return_map:
            return True
        catalog = getattr(self.conn, "world_catalog", None)
        point = getattr(catalog, "map_starts", {}).get(current_map)
        return point is not None and math.hypot(me.x - point[0], me.y - point[1]) <= ARRIVED

    def _continue_emergency_return(self, now: float, me) -> bool:
        """Let an emergency town route run instead of overwriting it with a retreat step."""
        if self.emergency_return_attempts <= 0:
            return False
        if self._at_town_spawn(me):
            self.emergency_return_attempts = 0
            self.emergency_return_position = None
            self.emergency_return_map = None
            self.town_until = max(self.town_until, now + 90.0)
            self._event("emergency_town_arrived", position=[int(me.x), int(me.y)])
            return True
        current_position = (me.x, me.y)
        if self.emergency_return_position is not None and math.hypot(
                current_position[0] - self.emergency_return_position[0],
                current_position[1] - self.emergency_return_position[1]) > 100:
            self.emergency_return_position = current_position
            self.emergency_return_until = now + EMERGENCY_RETURN_RETRY
            return True
        if now < self.emergency_return_until:
            return True
        if self.emergency_return_attempts < EMERGENCY_RETURN_MAX_ATTEMPTS:
            self.town_trip_at = now
            if self.conn.go_to_town():
                self.emergency_return_attempts += 1
                self.emergency_return_position = current_position
                self.emergency_return_until = now + EMERGENCY_RETURN_RETRY
                self._event("emergency_town_retry", attempt=self.emergency_return_attempts)
                return True
            self._event("town_return_failed", map=str(self.conn.map_name), emergency=True)
        self._event("emergency_town_no_progress", attempts=self.emergency_return_attempts)
        self.emergency_return_attempts = 0
        self.emergency_return_position = None
        self.emergency_return_map = None
        return False

    def _do_town(self, now: float) -> None:
        if now < self.town_until:
            self._maybe_idle_emote(now)
            return
        if self._in_fight() or now - self.town_trip_at < 120:
            return
        me = self.conn.me()
        self.town_trip_at = now
        returned = self.conn.go_to_town()
        self.town_until = now + 90
        if getattr(me, "bag_known", False) and me.bag_free() <= 1:
            self.bag_full_town_done = True
        self._event("town", reason=self.decision.reason, return_started=bool(returned))
        if not returned:
            self._event("town_return_failed", map=str(self.conn.map_name))
        self._line(now, "brb town", "going to town", "back to town for a bit", every=60)

    def _do_explore(self, now: float) -> None:
        d = self.decision
        if self._threats(self.conn.me()):
            self._do_hunt(now)
            return
        if d.point is None or not self._travel(d.point, now, f"explore {d.spot}"):
            self.next_think = now                    # arrived (or nowhere to go): think again
        else:
            self._give_up_if_stuck(now, d.spot)

    def _give_up_if_stuck(self, now: float, spot: str | None) -> None:
        """No closer for a while: there is no way there from here (live run 2026-11-30:
        Bot2Blade stood still for minutes 'walking' to a Snail spot 29,000 units away)."""
        if self.trip is None or now - self.trip[2] < STUCK_AFTER:
            return
        route = self.route
        if isinstance(route, dict) and isinstance(route.get("points"), list) and not route.get("retried"):
            # The route may be off (a gate, a crowd): plan once more from where I stand.
            self.route = None
            self.trip[2] = now
            self._retried_route = route["key"]
            return
        dist = int(self.trip[1])
        self.trip = None
        self.route = None
        self.state.travel_position = None
        if spot:
            self.mind.unreachable[spot] = now + UNREACHABLE_FOR
            if self.society is not None and hasattr(self.society, "spot_unreachable"):
                self.society.spot_unreachable(self, spot, now)
        self.log(f"{self.name}: can't find a way to {spot or 'there'} ({dist} away); trying something else")
        self._event("stuck", spot=spot, distance=dist)
        self.next_think = now

    def _do_socialize(self, now: float) -> None:
        self.state.target = None
        if random.random() < 0.02:
            self._emote(POSE_WAVE, now)
        self._line(now, "anyone around?", "nice evening", "what lvl is everyone", "slow night", every=300)
