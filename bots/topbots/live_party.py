"""A first live party: one leader and up to four followers on real TopConnections.

What it does (the minimum for "a party that plays together"):

* the leader invites the configured members by name until they are in its party;
* a follower accepts invites only from its configured leader and ignores everyone else;
* followers stay near the leader and attack whatever the leader is attacking (assist);
* the leader picks the nearest monster that the server's own tables confirm is a monster,
  within a level and distance limit;
* anyone below the HP floor stops attacking; anyone dead revives in town after a pause;
* between fights, everyone loots: it walks to the drops of monsters its party fought,
  picks them up, and gives up on what the server says belongs to someone else. Each new
  item is judged by the live appraiser and logged (keep, use, sell, stall...); nothing is
  sold, dropped or equipped yet.

* with the server's tables loaded, everyone fights with their real kit: potions from the
  bag when low (``live_kit``), then heal > buff > debuff > damage skill > basic attack,
  and healers keep an SP reserve and heal party members they can see.

Selling, stalls and the rest of the simulator's economy are not wired to the live
protocol yet.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .adapter_top import ACTION_MOVE, ACTION_SKILL, POSE_CRY, POSE_DARE, POSE_JUMP, POSE_WAVE
from .live_items import LiveAppraiser
from .live_kit import (SHADOW_SLASH, SLOW_STATES, STUN_STATES, KitSettings, LiveFighter, _job_name,
                       is_boss)
from .live_progress import LiveProgress, ProgressSettings

# A hurt character that is not healing and not moving for this long is stuck (live run
# 2026-12-04: seven characters stood at 6-48 HP for 1 to 25 minutes, one holding its whole
# party idle). The watchdog runs for every character, whatever its mind or the kit decides.
HURT_STALL_PCT = 40.0
HURT_STEP_AWAY_AFTER = 45.0
HURT_TO_TOWN_AFTER = 120.0
HURT_GIVE_UP_AFTER = 600.0
HURT_LEG_EVERY = 6.0            # move_to sends only the first leg of a long path: repeat it


@dataclass
class PartySettings:
    follow_distance: float = 350      # world units; 100 units is about one map tile
    hunt_radius: float = 2000         # live run 2026-12-05: at 900 bots stood among monsters just out of reach
    # Optional same-map waypoint used to get a freshly-created party out of town.
    # The leader hunts around this point; followers use it to reach the leader when
    # their initial spawn positions are too far apart for them to see one another.
    hunt_map: str = ""
    hunt_x: float | None = None
    hunt_y: float | None = None
    hunt_arrival_radius: float = 500
    # Seconds after a walk stops before the next leg is ordered (a long trip is sent in legs).
    # At 15 a bot stood still up to 15 s at the end of every leg (2026-12-10).
    travel_retry: float = 3
    roam_radius: float = 35000
    max_hunt_spots: int = 8
    spot_quiet_seconds: float = 20
    spot_min_seconds: float = 30
    spot_max_seconds: float = 120
    max_level_gap: int = 5
    hp_floor_pct: float = 35
    invite_every: float = 15          # seconds between repeat invites to the same member
    move_every: float = 2.0           # seconds between follow moves (GateServer counts commands)
    attack_every: float = 3.0         # seconds between attack requests on the same target
    revive_after: float = 8.0
    # Owner 2026-12-11: Clerics revive fallen party members. A fallen bot with a living
    # Herbalist, Cleric or Seal Master mate close by waits this long before going to town, and
    # says yes to a Revival after this short pause (the server waits for the answer).
    wait_for_revival: float = 75.0
    revival_accept_delay: float = 1.5
    loot: bool = True
    loot_radius: float = 1200         # how far a bot walks for a drop
    loot_window: float = 120          # drops of monsters fought in the last two minutes
    loot_tries: int = 3               # pick-up requests per item before giving up
    loot_every: float = 1.0
    bag_full_pause: float = 120       # after "bag full", don't try again for this long
    # Live run 2026-12-10: 0.45 s on average (0.67 s while busy) on top of the runner's round
    # made bots slow to answer a hit or take the next monster. About 0.3 s now, still human.
    reaction_mu: float = 0.22
    reaction_sigma: float = 0.05
    reaction_tau: float = 0.10
    busy_reaction_multiplier: float = 1.25
    # About what the game client shows around a character (B2: react only to what a player
    # could see). It was 1200, under half the screen, and it capped hunting too: the 2000 hunt
    # radius and the 5000 look-around never applied, so bots stood still with monsters in view
    # (owner's screenshots; live run 2026-12-09).
    perception_radius: float = 3000
    drop_notice_min: float = 0.5
    drop_notice_max: float = 2.0
    second_target_chance: float = 0.03
    curiosity_chance: float = 0.10
    caution_after_death: float = 180
    caution_hp_bonus: float = 10
    idle_emote_min: float = 600
    idle_emote_max: float = 1800
    routine_check_every: float = 300
    # Owner 2026-12-09: bots should be out hunting, not standing about. A short "brb" now and
    # then (1-3 minutes every 1-2 hours) instead of 5-20 minutes every 30-90 minutes.
    afk_every_min: float = 3600
    afk_every_max: float = 7200
    afk_min: float = 60
    afk_max: float = 180
    # B1: each bot gets its own reaction speed around the settings above
    per_bot_variation: bool = True
    # B2: seconds before noticing a party member's HP has dropped
    ally_notice_min: float = 0.3
    ally_notice_max: float = 1.5
    # B4: a short grumble after repeated deaths (an emote and a line), and excitement after a
    # valuable drop. The 10-20 minute sulk in town after a second death is gone (owner
    # 2026-12-10: "if they die, heal and run back"); live run 2026-12-10 had bots standing in
    # Argent for 17-20 minutes after dying twice.
    tilt_deaths: int = 2
    tilt_window: float = 1800
    excitement_worth: float = 1000    # appraiser worth (shop price, x2 for high gear) worth celebrating
    # C2: AFK only when it is safe, and come back if attacked
    afk_min_hp_pct: float = 60
    afk_quiet_after_fight: float = 20
    chat_lines: bool = True           # short local "brb" / "back" / "hi" / "bye" lines

    def __post_init__(self):
        if min(self.reaction_mu, self.reaction_sigma, self.reaction_tau) < 0:
            raise ValueError("reaction-time parameters must be non-negative")
        if self.busy_reaction_multiplier <= 0 or self.perception_radius <= 0:
            raise ValueError("busy reaction multiplier and perception radius must be positive")
        if self.drop_notice_min < 0 or self.drop_notice_max < self.drop_notice_min:
            raise ValueError("drop-notice delay range is invalid")
        if not 0 <= self.second_target_chance <= 1 or not 0 <= self.curiosity_chance <= 1:
            raise ValueError("behavior probabilities must be between 0 and 1")
        if (self.caution_after_death < 0 or self.caution_hp_bonus < 0
                or self.idle_emote_min < 0 or self.idle_emote_max < self.idle_emote_min):
            raise ValueError("mood and idle-action settings must be non-negative and ordered")
        if self.ally_notice_min < 0 or self.ally_notice_max < self.ally_notice_min:
            raise ValueError("ally-notice delay range is invalid")
        if self.tilt_deaths < 1:
            raise ValueError("tilt settings are invalid")
        if (self.routine_check_every <= 0 or self.afk_every_min <= 0
                or self.afk_every_max < self.afk_every_min
                or self.afk_min <= 0 or self.afk_max < self.afk_min):
            raise ValueError("daily-life timing settings are invalid")
        if (self.hunt_x is None) != (self.hunt_y is None):
            raise ValueError("hunt_x and hunt_y must be set together")
        if self.hunt_x is not None and not self.hunt_map.strip():
            raise ValueError("hunt_map is required when a hunt waypoint is set")
        if self.hunt_arrival_radius < 0 or self.travel_retry <= 0:
            raise ValueError("hunt waypoint distances and retry time are invalid")
        if (self.roam_radius <= 0 or self.max_hunt_spots < 1 or self.spot_quiet_seconds <= 0
                or self.spot_min_seconds < 0 or self.spot_max_seconds <= self.spot_min_seconds):
            raise ValueError("hunt roaming settings are invalid")


@dataclass
class PartyHuntRoute:
    """One shared route keeps the leader and followers moving between source-backed
    monster spawns instead of each character camping or choosing a different target."""

    map_name: str = ""
    points: list[tuple[float, float]] = field(default_factory=list)
    index: int = 0
    spot_started_at: float | None = None
    quiet_since: float | None = None

    def configure(self, conn, settings: PartySettings, log=print) -> None:
        map_name = str(getattr(conn, "map_name", ""))
        if self.points and self.map_name.casefold() == map_name.casefold():
            return
        self.map_name, self.points, self.index = map_name, [], 0
        self.spot_started_at = self.quiet_since = None
        if settings.hunt_map and settings.hunt_map.casefold() != map_name.casefold():
            return  # live movement is same-map only; do not guess portal routes

        me = conn.me()
        anchor = ((settings.hunt_x, settings.hunt_y)
                  if settings.hunt_x is not None else (me.x, me.y))
        try:
            if conn.walkable(*anchor):
                self.points.append((float(anchor[0]), float(anchor[1])))
        except (AttributeError, TypeError, ValueError):
            pass

        catalog = getattr(conn, "world_catalog", None)
        spots = catalog.spots_for_map(map_name) if catalog is not None else ()
        min_level = max(1, me.level - settings.max_level_gap)
        max_level = me.level + settings.max_level_gap
        candidates = []
        for spot in spots:
            if not min_level <= spot.level <= max_level or spot.spawn_count < 1:
                continue
            if math.hypot(spot.x - anchor[0], spot.y - anchor[1]) > settings.roam_radius:
                continue
            try:
                if not conn.walkable(spot.x, spot.y):
                    continue
            except (AttributeError, TypeError, ValueError):
                continue
            candidates.append(spot)

        # Greedy nearest-neighbour order keeps each leg short. Nearby clusters that
        # would be the same practical hunting area are represented by one waypoint.
        while len(self.points) < settings.max_hunt_spots and candidates:
            origin = self.points[-1] if self.points else anchor
            candidates.sort(key=lambda spot: (math.hypot(spot.x - origin[0], spot.y - origin[1]),
                                              spot.level, spot.monster_name))
            next_spot = next((spot for spot in candidates
                              if all(math.hypot(spot.x - x, spot.y - y) >= 1500
                                     for x, y in self.points)), None)
            if next_spot is None:
                break
            self.points.append((float(next_spot.x), float(next_spot.y)))
            candidates.remove(next_spot)

        if self.points:
            log(f"{me.name}: loaded a {len(self.points)}-spot hunt route on {map_name}")

    def current(self) -> tuple[float, float] | None:
        if not self.points:
            return None
        return self.points[self.index % len(self.points)]

    def start_spot(self, now: float) -> None:
        if self.spot_started_at is None:
            self.spot_started_at = now

    def advance(self, now: float) -> bool:
        if len(self.points) < 2:
            return False
        self.index = (self.index + 1) % len(self.points)
        self.spot_started_at = now
        self.quiet_since = None
        return True


@dataclass
class _State:
    last_invite: dict = field(default_factory=dict)
    last_move: float = -1e9
    last_attack: float = -1e9
    target: int | None = None
    died_at: float | None = None
    revival_accepted_at: float | None = None          # said yes to a mate's Revival
    backing_off: bool = False                          # Crusader: stepping back to be healed
    kited: set = field(default_factory=set)            # Sharpshooter: monsters already stepped back from
    last_step: float = -1e9                            # last footwork move
    fought: dict = field(default_factory=dict)       # monster ID -> last time we or the party hit it
    loot_tries: dict = field(default_factory=dict)   # ground item ID -> requests sent
    loot_skip: set = field(default_factory=set)      # ground items the server refused for good
    last_pick: float = -1e9
    bag_full_until: float = -1e9
    seen_failures: int = 0
    seen_stalls: int = 0                              # kit stall events already logged
    hurt_sig: tuple | None = None                     # (x, y) while hurt; incoming damage is not progress
    hurt_hp: int | None = None                        # HP when the clock started; recovery = above it by a margin
    hurt_revive_sent: bool = False                   # one revive request per frozen stretch
    hurt_since: float | None = None
    hurt_stage: int = 0                               # 0 none, 1 stepped away, 2 walking to town, 3 gave up
    hurt_walk_at: float = -1e9
    hurt_walk_from: tuple | None = None
    seen_action_failures: int = 0
    move_refusals: int = 0
    attack_refusals: int = 0                          # in a row; reset by a landed swing
    move_retry_after: float = 0.0
    gone: dict = field(default_factory=dict)         # target ID -> time the server said "no target"
    seen_bag_events: int = 0
    next_decision_at: float = 0.0
    busy_until: float = 0.0
    timer_intervals: dict = field(default_factory=dict)
    noticed_items: dict = field(default_factory=dict)
    cautious_until: float = 0.0
    grudge_type: str | None = None
    grudge_level: int = 0
    last_target_type: str | None = None
    last_target_level: int = 0
    seen_monster_types: set = field(default_factory=set)
    last_mistake_type: str | None = None
    idle_emote_at: float = 0.0
    next_routine_at: float = 0.0
    next_afk_at: float = 0.0
    afk_until: float = 0.0
    routine_paused: bool = False
    bag_full_since: float | None = None                  # C3: one town trip per full-bag episode
    death_times: list = field(default_factory=list)      # B4
    last_excited: float = -1e9
    ally_hurt_seen: dict = field(default_factory=dict)   # B2: ally ID -> time we notice it
    last_fight_at: float = -1e9                           # C2
    greeted: bool = False
    afk_hp: int = 0
    last_travel_order: float = -1e9
    travel_position: tuple[float, float] | None = None


# Refusals that will not change by trying again (EItemOptRet, see adapter_top.ITEM_ERRORS).
_GIVE_UP = {"protected for another player", "can't be picked up", "wrong terrain",
            "no such item", "invalid item"}
_MOVE_REFUSAL_BACKOFF = (2.0, 4.0, 8.0, 16.0, 30.0)
# EFailedActionReason answers to an attack that mean "pick another monster" (not "still busy").
_ATTACK_GIVE_UP = {"bad path", "can't move", "no such skill", "wrong caster", "actions forbidden now"}


REVIVER_JOBS = {"Herbalist", "Cleric", "Seal Master"}
CRUSADER_BACK_OFF_PCT, CRUSADER_BACK_IN_PCT = 40.0, 70.0
BOSS_STANDOFF = 550          # out of a boss's melee reach while waiting for the next stun


def _dist(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


class PartyMember:
    """Drives one connection. ``leader`` is the leader's character name; ``members`` is
    the list of names the leader should invite (only used when this bot is the leader)."""

    def __init__(self, conn, leader: str, members: list[str] | None = None,
                 settings: PartySettings | None = None, log=print, kit: KitSettings | None = None,
                 progress: ProgressSettings | None = None, hunt_route: PartyHuntRoute | None = None):
        self.conn = conn
        self.leader = leader
        self.members = [m for m in (members or []) if m.casefold() != leader.casefold()]
        self.s = settings or PartySettings()
        self.log = log
        self.hunt_route = hunt_route or PartyHuntRoute()
        self.hunt_route.configure(conn, self.s, self.log)
        self.kit = kit
        self.state = _State()
        self._profile = self._reaction_profile()
        table = getattr(conn, "items", None)
        self.appraiser = LiveAppraiser(table) if table is not None and len(table) else None
        skills, restores = getattr(conn, "skills", None), getattr(conn, "restores", None)
        self.fighter = (LiveFighter(conn, skills, restores, kit)
                        if skills is not None and len(skills) and restores is not None else None)
        self._progress_settings = progress
        self.progress = self._make_progress(conn)
        self._wire_fighter()

    def _wire_fighter(self) -> None:
        if self.fighter is not None:
            self.fighter.build = lambda: (self.progress.build_name()
                                          if getattr(self, "progress", None) is not None else None)

    def _make_progress(self, conn):
        """D2/D3: spend points and wear better gear, on connections that support it."""
        if not hasattr(conn, "stat_points"):
            return None
        return LiveProgress(conn, self._progress_settings)

    def replace_connection(self, conn) -> None:
        """Bind a fresh login and discard state tied to the previous world session."""
        self.conn = conn
        self.state = _State()
        self.hunt_route.configure(conn, self.s, self.log)
        table = getattr(conn, "items", None)
        self.appraiser = LiveAppraiser(table) if table is not None and len(table) else None
        skills, restores = getattr(conn, "skills", None), getattr(conn, "restores", None)
        self.fighter = (LiveFighter(conn, skills, restores, self.kit)
                        if skills is not None and len(skills) and restores is not None else None)
        self.progress = self._make_progress(conn)
        self._wire_fighter()

    @property
    def is_leader(self) -> bool:
        return self.conn.me().name.casefold() == self.leader.casefold()

    def _reaction_profile(self) -> tuple[float, float, float]:
        """B1: one reaction speed per bot, stable across sessions (seeded by its name).
        With the defaults, mu is about 0.25-0.40 s and tau about 0.10-0.30 s, as in the
        backlog; identical timing across bots would itself be a tell."""
        mu, sigma, tau = self.s.reaction_mu, self.s.reaction_sigma, self.s.reaction_tau
        if not self.s.per_bot_variation:
            return mu, sigma, tau
        try:
            name = self.conn.me().name
        except Exception:
            name = ""
        rng = random.Random(f"reaction:{name}")
        return mu * rng.uniform(0.83, 1.33), sigma, tau * rng.uniform(0.67, 2.0)

    def _reaction_delay(self) -> float:
        mu, sigma, tau = self._profile
        gaussian = random.gauss(mu, sigma)
        tail = random.expovariate(1 / tau) if tau > 0 else 0
        return max(0.05, gaussian + tail)

    def _timer_due(self, now: float, last: float, interval: float, key: str) -> bool:
        threshold = self.state.timer_intervals.get(key)
        if threshold is None:
            threshold = max(0.0, interval * random.uniform(0.85, 1.15))
            self.state.timer_intervals[key] = threshold
        return now - last >= threshold

    def _nearby(self, radius: float):
        return self.conn.nearby(min(radius, self.s.perception_radius))

    def _hp_floor(self, now: float) -> float:
        remaining = max(0.0, self.state.cautious_until - now)
        if self.s.caution_after_death <= 0:
            return self.s.hp_floor_pct
        return min(100.0, self.s.hp_floor_pct + self.s.caution_hp_bonus * min(
            1.0, remaining / self.s.caution_after_death))

    def _choose_target(self, candidates: list, me):
        ordered = sorted(candidates, key=lambda e: _dist(me, e))
        st = self.state
        if me.level > st.grudge_level and st.grudge_type:
            grudge = [e for e in ordered if e.name.casefold() == st.grudge_type.casefold()]
            if grudge:
                return grudge[0]
        if random.random() < self.s.curiosity_chance:
            unseen = [e for e in ordered if e.name.casefold() not in st.seen_monster_types]
            if unseen:
                return unseen[0]
        if (len(ordered) > 1 and random.random() < self.s.second_target_chance
                and ordered[1].name.casefold() != st.last_mistake_type):
            st.last_mistake_type = ordered[1].name.casefold()
            return ordered[1]
        return ordered[0]

    def _maybe_idle_emote(self, now: float) -> None:
        st = self.state
        if st.idle_emote_at == 0:
            st.idle_emote_at = now + random.uniform(self.s.idle_emote_min, self.s.idle_emote_max)
            return
        if now < st.idle_emote_at or now < st.busy_until:
            return
        self._emote(random.choice((POSE_WAVE, POSE_WAVE, POSE_DARE, POSE_JUMP)), now)
        st.idle_emote_at = now + random.uniform(self.s.idle_emote_min, self.s.idle_emote_max)

    def _emote(self, pose: int, now: float) -> None:
        emote = getattr(self.conn, "emote", None)
        if emote is not None:
            emote(pose)
            self.state.busy_until = now + 1.0

    def _say(self, *lines: str) -> None:
        """C2: a short local line, only when chat lines are enabled (never world chat)."""
        say = getattr(self.conn, "say", None)
        if self.s.chat_lines and say is not None and lines:
            say("say", random.choice(lines))

    def _travel_to_hunt_area(self, now: float) -> bool:
        """Walk to the party's current shared hunting spot on this map."""
        if self.s.hunt_map and self.conn.map_name.casefold() != self.s.hunt_map.casefold():
            return False
        point = self.hunt_route.current()
        if point is None and self.s.hunt_x is not None:
            point = (self.s.hunt_x, self.s.hunt_y)
        if point is None:
            return False
        me, st = self.conn.me(), self.state
        distance = math.hypot(me.x - point[0], me.y - point[1])
        if distance <= self.s.hunt_arrival_radius:
            st.travel_position = None
            st.last_travel_order = -1e9
            return False
        if now - st.last_travel_order < self.s.travel_retry:
            return True
        if st.travel_position is not None and math.hypot(
                me.x - st.travel_position[0], me.y - st.travel_position[1]) > 100:
            # The previous path is making progress; let it finish without restarting it.
            st.travel_position = (me.x, me.y)
            st.last_travel_order = now
            return True
        if self.conn.move_to(*point):
            route = self.hunt_route
            if route.points and route.current() is not None:
                label = f"hunt spot {route.index + 1}/{len(route.points)}"
            else:
                label = "starter hunt area"
            self.log(f"{me.name}: walking to {label} at ({int(point[0])},{int(point[1])})")
        else:
            self.log(f"{me.name}: could not path to the hunt spot at ({int(point[0])},{int(point[1])}); will retry")
        st.travel_position = (me.x, me.y)
        st.last_travel_order = now
        return True

    def greet(self, now: float) -> None:
        """C2: on arrival, once: wave, and maybe a short hello."""
        if self.state.greeted:
            return
        self.state.greeted = True
        self._emote(POSE_WAVE, now)
        if random.random() < 0.6:
            self._say("hi", "hey all", "yo", "hello", "evening")

    def say_goodbye(self) -> None:
        """C2: before a scheduled logout."""
        try:
            self._emote(POSE_WAVE, self.conn.now())
            self._say("gtg", "bye all", "night", "cya", "off for today")
        except (ConnectionError, OSError):
            pass

    def _safe_to_step_away(self, now: float) -> bool:
        me = self.conn.me()
        return (not self._in_fight() and now - self.state.last_fight_at >= self.s.afk_quiet_after_fight
                and me.hp_pct() >= self.s.afk_min_hp_pct and not me.dead)

    def _noticed_allies(self, now: float) -> list:
        """B2: party members, but a fresh HP drop is only "seen" after a short delay."""
        allies = self.conn.party_members()
        heal_pct = self.fighter.s.heal_pct if self.fighter is not None else 60
        seen, out = self.state.ally_hurt_seen, []
        for a in allies:
            hurt = a.max_hp and 100 * a.hp / a.max_hp < heal_pct
            if not hurt:
                seen.pop(a.id, None)
                out.append(a)
                continue
            due = seen.setdefault(a.id, now + random.uniform(self.s.ally_notice_min, self.s.ally_notice_max))
            if now >= due:
                out.append(a)
        live = {a.id for a in allies}
        for gone in [i for i in seen if i not in live]:
            del seen[gone]
        return out

    def _daily_routine(self, now: float) -> bool:
        """Run source-verifiable bag/AFK checks; stop before unsupported economy actions."""
        c, st = self.conn, self.state
        if st.next_routine_at == 0:
            st.next_routine_at = now + self.s.routine_check_every
        if now >= st.next_routine_at:
            me = c.me()
            # C3: only a bag the server has actually described can be "full"; an unknown bag
            # (no ItemInfo.txt) reports 0 free slots and must not send the bot to town.
            full = bool(getattr(me, "bag_known", False)) and me.bag_free() <= 0
            if full and st.bag_full_since is None and self._safe_to_step_away(now):
                st.bag_full_since = now                   # finish any fight first; checked again later
                c.go_to_town()                            # one trip per full-bag episode, never a ticket per check
                self.log(f"{me.name}: bag full; going to town (selling is not wired yet, so it keeps "
                         f"playing without looting)")
            elif not full:
                st.bag_full_since = None
            st.routine_paused = False                     # a full bag never freezes the bot
            st.next_routine_at = now + self._jitter_interval(self.s.routine_check_every)

        if st.next_afk_at == 0:
            st.next_afk_at = now + random.uniform(self.s.afk_every_min, self.s.afk_every_max)
        if st.afk_until and now < st.afk_until:
            me = c.me()
            if me.hp < st.afk_hp:
                st.afk_until = 0.0                        # attacked while away: come back
                self._say("wtf", "omg", "back back")
                self.log(f"{me.name}: back early from AFK (attacked)")
                return False
            st.afk_hp = max(st.afk_hp, me.hp)             # regeneration while away is not an attack
            return True
        if st.afk_until:
            st.afk_until = 0.0
            self._say("back", "re", "back, sorry", "ok back")
        if now >= st.next_afk_at:
            if not self._safe_to_step_away(now):
                st.next_afk_at = now + random.uniform(45, 120)   # C2: wait for a quiet moment
                return False
            st.afk_until = now + random.uniform(self.s.afk_min, self.s.afk_max)
            st.next_afk_at = st.afk_until + random.uniform(self.s.afk_every_min, self.s.afk_every_max)
            st.afk_hp = c.me().hp
            self._say("brb", "brb 5", "afk a sec", "1 sec", "brb food")
            self.log(f"{c.me().name}: short AFK break")
            return True
        return False

    def _jitter_interval(self, interval: float) -> float:
        return max(1.0, interval * random.uniform(0.85, 1.15))

    # ---------------- one decision step ----------------
    def tick(self) -> None:
        c, st = self.conn, self.state
        me = c.me()
        now = c.now()
        if now < st.next_decision_at:
            return
        delay = self._reaction_delay()
        if now < st.busy_until:
            delay *= self.s.busy_reaction_multiplier
        st.next_decision_at = now + min(5.0, max(0.05, delay))
        if not st.greeted and not me.dead:
            self.greet(now)
        if me.dead:
            self._death_step(me, now)
            return
        st.died_at = None
        st.revival_accepted_at = None
        self._read_item_news(now)
        if self._daily_routine(now):
            return
        if self._support(now):
            return
        if self._hurt_watchdog(now):
            return
        if self.progress is not None:
            done = self.progress.act(now, busy=self._in_fight())
            if done:
                self.log(f"{me.name}: {done}")
                self.state.busy_until = now + 1.0
                return
        self._act(now)

    def _death_step(self, me, now: float) -> None:
        """Dead: wait for a mate's Revival when a Herbalist, Cleric or Seal Master is close, say
        yes to one, otherwise revive in town after a short while."""
        c, st = self.conn, self.state
        if st.died_at is None:
            st.died_at = now
            st.death_times = [t for t in st.death_times if now - t <= self.s.tilt_window] + [now]
            st.cautious_until = now + self.s.caution_after_death
            if st.last_target_type:
                st.grudge_type = st.last_target_type
                st.grudge_level = st.last_target_level
            if self._reviver_near(me):
                self.log(f"{me.name}: died; waiting up to {self.s.wait_for_revival:.0f}s for a Revival")
            else:
                self.log(f"{me.name}: died; reviving in town in {self.s.revive_after:.0f}s")
        offer = getattr(c, "relive_offer", None)
        if offer is not None and c.now() - offer[0] >= self.s.revival_accept_delay:
            c.accept_revival()                        # a mate's Revival: get up right here
            st.revival_accepted_at = now
            self.log(f"{me.name}: accepted a Revival")
            return
        if st.revival_accepted_at is not None and now - st.revival_accepted_at < 20.0:
            return                                    # being revived: don't pick the town
        wait = self.s.revive_after
        if self._reviver_near(me):
            wait = max(wait, self.s.wait_for_revival)  # a Cleric may revive me where I fell
        if self._timer_due(now, st.died_at, wait, "revive"):
            c.revive()
            st.died_at = None
            st.revival_accepted_at = None
            st.timer_intervals.pop("revive", None)
            if len(st.death_times) >= self.s.tilt_deaths:
                # B4: annoyed, but back to it: revived in town, it heals up and goes back to
                # what it was doing (the mind still holds its decision).
                st.death_times.clear()
                self._emote(POSE_CRY, now)
                self._say("ugh", "this map hates me", "rip again", "not again")
                self.log(f"{me.name}: died {self.s.tilt_deaths} times; healing up and going back")

    def _act(self, now: float) -> None:
        """The part of a tick that decides what to do; LiveCharacter replaces it."""
        if self.is_leader:
            self._lead(now)
        else:
            self._follow(now)

    # ---------------- leader ----------------
    def _lead(self, now: float) -> None:
        c, st = self.conn, self.state
        roster = {n.casefold() for n in c.party_roster()}
        for name in self.members:
            if name.casefold() in roster:
                continue
            key = f"invite:{name.casefold()}"
            if self._timer_due(now, st.last_invite.get(name, -1e9), self.s.invite_every, key):
                if c.invite_name(name):
                    self.log(f"{c.me().name}: invited {name}")
                st.last_invite[name] = now
                st.timer_intervals.pop(key, None)
        if not self._in_fight() and self._loot(now):
            return
        if self._travel_to_hunt_area(now):
            return
        self._hunt(now, pick_own=True)
        self._maybe_advance_hunt_route(now)
        if self.state.target is None:
            self._maybe_idle_emote(now)

    def _maybe_advance_hunt_route(self, now: float) -> None:
        """Leave an empty spawn pocket, and rotate after a bounded stay when fighting."""
        route = self.hunt_route
        point = route.current()
        if point is None or not route.points:
            return
        me = self.conn.me()
        if math.hypot(me.x - point[0], me.y - point[1]) > self.s.hunt_arrival_radius:
            return
        route.start_spot(now)
        elapsed = now - route.spot_started_at
        if self._in_fight():
            route.quiet_since = None
            return
        visible = [e for e in self._nearby(self.s.hunt_radius) if e.kind == "monster" and e.hp > 0
                   and e.level <= me.level + self.s.max_level_gap]
        if visible:
            route.quiet_since = None
        else:
            if route.quiet_since is None:
                route.quiet_since = now
                self.log(f"{me.name}: hunt spot {route.index + 1}/{len(route.points)} is quiet")
        quiet_long_enough = (route.quiet_since is not None
                             and now - route.quiet_since >= self.s.spot_quiet_seconds
                             and elapsed >= self.s.spot_min_seconds)
        time_to_rotate = elapsed >= self.s.spot_max_seconds
        if not (quiet_long_enough or time_to_rotate):
            return
        if self._loot(now):
            return
        if route.advance(now):
            self.state.target = None
            next_point = route.current()
            self.log(f"{me.name}: moving party to hunt spot {route.index + 1}/{len(route.points)} "
                     f"at ({int(next_point[0])},{int(next_point[1])}) "
                     f"({'area quiet' if quiet_long_enough else 'time limit reached'})")
            self._travel_to_hunt_area(now)

    # ---------------- follower ----------------
    def _follow(self, now: float) -> None:
        c = self.conn
        for inviter in c.invites():
            name = c.invite_from(inviter) or ""
            if name.casefold() == self.leader.casefold() and not c.party_roster():
                c.accept_invite(inviter)
                self.log(f"{c.me().name}: accepted {name}'s invite")
            else:
                c.refuse_invite(inviter)
                self.log(f"{c.me().name}: refused an invite from {name or inviter}")
        roster = [n.casefold() for n in c.party_roster()]
        if self.leader.casefold() not in roster:
            return
        leader = next((p for p in c.party_members() if p.name.casefold() == self.leader.casefold()), None)
        if leader is None:
            self._travel_to_hunt_area(now)
            return  # follow the leader's current same-map hunt route; never guess a portal route
        me = c.me()
        # Assist: the leader's current target, as reported by its skill notifications.
        target = self._nearby(self.s.hunt_radius * 2)
        target = next((e for e in target if e.id == leader.target_id and e.kind != "player"
                       and e.hp > 0 and now - self.state.gone.get(e.id, -1e9) > 30), None)
        if target is not None and me.hp_pct() > self._hp_floor(now):
            self._attack(target, now)
            return
        if leader.target_id:
            self.state.fought[leader.target_id] = now   # the leader's kills drop for the party too
        if self._loot(now):
            return
        if (_dist(me, leader) > self.s.follow_distance
                and self._timer_due(now, self.state.last_move, self.s.move_every, "move")
                and now >= self.state.move_retry_after):
            angle = random.uniform(0, 2 * math.pi)
            r = self.s.follow_distance * 0.4
            c.move_to(leader.x + r * math.cos(angle), leader.y + r * math.sin(angle))
            self.state.last_move = now
            self.state.timer_intervals.pop("move", None)
            self.state.busy_until = now + 2.0
        elif self.state.target is None:
            self._maybe_idle_emote(now)

    # ---------------- shared ----------------
    def _hunt(self, now: float, pick_own: bool) -> None:
        c, me = self.conn, self.conn.me()
        if me.hp_pct() <= self._hp_floor(now):
            return
        visible = {e.id: e for e in self._nearby(self.s.hunt_radius) if e.kind == "monster"}
        current = visible.get(self.state.target)
        if current is None or current.hp <= 0:
            candidates = [e for e in visible.values() if e.hp > 0
                          and e.level <= me.level + self.s.max_level_gap
                          and now - self.state.gone.get(e.id, -1e9) > 30]
            if not candidates:
                self.state.target = None
                return
            current = self._choose_target(candidates, me)
        self._attack(current, now)

    def _support(self, now: float) -> bool:
        """Potions first, then heals for anyone in the party, in or out of a fight."""
        f = self.fighter
        if f is None:
            return False
        if f.drink_if_needed(now):
            return True
        self._note_potion_stalls(f, now)
        if not f.is_healer():
            return False
        done = f.act(None, self._noticed_allies(now), now)
        if done:
            self.log(f"{self.conn.me().name}: {done}")
        return bool(done)

    def _note_potion_stalls(self, fighter, now: float) -> None:
        """Say so once when a restore item keeps not working (and was paused), with what the
        server last told us, so the next run shows why instead of a silent loop."""
        st = self.state
        events = fighter.state.stall_events
        if st.seen_stalls > len(events):
            st.seen_stalls = 0                        # the list is trimmed
        for _t, item, tries, pause in events[st.seen_stalls:]:
            c = self.conn
            name = c.items.name(item) if getattr(c, "items", None) is not None else f"item#{item}"
            refusals = [r for _a, _i, r in getattr(c, "item_failures", [])[-3:]]
            notices = [text for t, text in getattr(c, "sysinfo", [])[-3:] if now - t <= 30]
            if notices:
                why = f"; the server said {notices[-1]!r}"
            elif refusals:
                why = f"; the server said {refusals[-1]!r}"
            else:
                why = "; the server gave no reason"
            me = c.me()
            self.log(f"{me.name}: {name} did not take effect after {tries} tries at "
                     f"{me.hp}/{me.max_hp} HP{why}; pausing it for {pause:.0f}s")
            event = getattr(self, "_event", None)
            if event is not None:
                event("potion_stalled", item=int(item), tries=tries, pause=pause, hp=me.hp, max_hp=me.max_hp,
                      server=why.removeprefix("; the server said ").strip() or None,
                      dead=bool(getattr(me, "dead", False)))
        st.seen_stalls = len(events)

    def _hurt_watchdog(self, now: float) -> bool:
        """Un-stick a character that is hurt, not healing and not moving.

        45 s: step away from whatever is near (breaks a stuck fight state). 120 s: walk to the
        map's town point on foot, a leg every 6 s (the Old Ticket is refused under 50% HP,
        and move_to sends only the first leg). 10 min: say so loudly; a person or the runner
        decides. Moving, or HP recovering above where the clock started (by 2% of max HP), resets it;
        taking damage does not, so a character that is being hit still gets pulled out.
        """
        c, st = self.conn, self.state
        me = c.me()
        if not me.max_hp or me.dead or me.hp_pct() >= HURT_STALL_PCT:
            st.hurt_since, st.hurt_sig, st.hurt_hp, st.hurt_stage = None, None, None, 0
            st.hurt_revive_sent = False
            return False
        sig = (round(me.x / 100), round(me.y / 100))
        # Recovery means HP above where the clock started, by a margin: a +1 regeneration tick
        # between two hits is not recovery while the net trend is still down.
        healed = st.hurt_hp is not None and me.hp > st.hurt_hp + max(1, 0.02 * me.max_hp)
        if st.hurt_sig != sig or st.hurt_since is None or healed:
            st.hurt_sig, st.hurt_hp, st.hurt_since, st.hurt_stage = sig, me.hp, now, 0
            st.hurt_revive_sent = False
            return False
        waited = now - st.hurt_since
        event = getattr(self, "_event", None)
        if waited >= HURT_GIVE_UP_AFTER:
            if st.hurt_stage < 3:
                st.hurt_stage = 3
                self.log(f"{me.name}: stuck at {me.hp}/{me.max_hp} HP for {waited / 60:.0f} minutes "
                         "and nothing helped; needs a person or a restart")
                if event is not None:
                    event("stuck_hurt", seconds=round(waited), hp=me.hp, max_hp=me.max_hp,
                          position=[int(me.x), int(me.y)])
            return False
        if waited >= HURT_TO_TOWN_AFTER and not st.hurt_revive_sent:
            # Still at the same spot and HP after stepping away: a living character would have
            # moved or regenerated. The likeliest cause is a death the bot did not see, so ask to
            # revive in town (the server ignores it for a living character until it next dies).
            st.hurt_revive_sent = True
            if hasattr(c, "revive"):
                c.revive()
                self.log(f"{me.name}: frozen at {me.hp}/{me.max_hp} HP and could not move; asking to revive in town")
                if event is not None:
                    event("hurt_revive_attempt", seconds=round(waited), hp=me.hp, max_hp=me.max_hp)
        if waited >= HURT_TO_TOWN_AFTER:
            point = getattr(getattr(c, "world_catalog", None), "map_starts", {}).get(str(c.map_name).casefold())
            if point is not None and now - st.hurt_walk_at >= HURT_LEG_EVERY:
                if st.hurt_stage < 2:
                    st.hurt_stage = 2
                    self.log(f"{me.name}: still stuck at {me.hp}/{me.max_hp} HP after {waited:.0f}s; "
                             "walking to town on foot")
                    if event is not None:
                        event("hurt_walk_to_town", seconds=round(waited), hp=me.hp, max_hp=me.max_hp)
                st.hurt_walk_at = now
                c.move_to(point[0], point[1])
                st.target = None
                st.busy_until = now + 2.0
                return True
        if waited >= HURT_STEP_AWAY_AFTER and st.hurt_stage < 1:
            st.hurt_stage = 1
            near = [e for e in self._nearby(1500) if e.kind == "monster" and e.hp > 0]
            if near:
                tx = sum(e.x for e in near) / len(near)
                ty = sum(e.y for e in near) / len(near)
            else:
                tx, ty = me.x - 1, me.y
            dx, dy = me.x - tx, me.y - ty
            norm = math.hypot(dx, dy) or 1.0
            gx, gy = me.x + 1200 * dx / norm, me.y + 1200 * dy / norm
            walkable = getattr(c, "walkable", None)
            if walkable is not None and not walkable(gx, gy):
                for angle in (0.6, -0.6, 1.2, -1.2, math.pi):
                    rx = me.x + (gx - me.x) * math.cos(angle) - (gy - me.y) * math.sin(angle)
                    ry = me.y + (gx - me.x) * math.sin(angle) + (gy - me.y) * math.cos(angle)
                    if walkable(rx, ry):
                        gx, gy = rx, ry
                        break
            self.log(f"{me.name}: stuck at {me.hp}/{me.max_hp} HP for {waited:.0f}s with nothing healing "
                     "it; stepping away")
            if event is not None:
                event("hurt_step_away", seconds=round(waited), hp=me.hp, max_hp=me.max_hp,
                      monsters_near=len(near))
            c.move_to(gx, gy)
            st.target = None
            st.busy_until = now + 2.0
            return True
        return False

    def _in_fight(self) -> bool:
        target = next((e for e in self._nearby(self.s.hunt_radius * 2) if e.id == self.state.target), None)
        return target is not None and target.hp > 0 and target.id not in self.state.gone

    # ---------------- loot ----------------
    def _read_item_news(self, now: float) -> None:
        """Learn from the server's pick-up refusals and log what arrived in the bag."""
        c, st = self.conn, self.state
        failures = getattr(c, "item_failures", [])
        for _t, item, reason in failures[st.seen_failures:]:
            if reason == "bag full":
                st.bag_full_until = now + self.s.bag_full_pause
                self.log(f"{c.me().name}: bag full; looting paused")
            elif item is not None and reason in _GIVE_UP:
                st.loot_skip.add(item)
        st.seen_failures = len(failures)
        refusals = getattr(c, "action_failures", [])
        if st.seen_action_failures > len(refusals):
            st.seen_action_failures = 0
        for _t, action, reason in refusals[st.seen_action_failures:]:
            # CharacterCmd.cpp refuses moves with ACTFORBID (stunned, asleep, speed 0) or
            # MOVEPATH (a point off the map); CANTMOVE is never sent for moves.
            if action == ACTION_MOVE and reason in ("actions forbidden now", "bad path", "can't move"):
                st.move_refusals = min(st.move_refusals + 1, len(_MOVE_REFUSAL_BACKOFF))
                delay = _MOVE_REFUSAL_BACKOFF[st.move_refusals - 1]
                st.move_retry_after = now + delay
                self.log(f"{c.me().name}: movement refused; retrying in {delay:.0f}s")
                self._move_refused(now, reason)
            elif reason == "no target" and st.target is not None:
                st.gone[st.target] = now          # our view was stale: stop chasing it
                st.target = None
            elif (action == ACTION_SKILL and getattr(self, "fighter", None) is not None
                  and self.fighter.skill_refused(now, reason)):
                self.log(f"{c.me().name}: a skill was refused ({reason}); leaving it for a while")
                self._skill_benched(now, reason)
            elif action == ACTION_SKILL and st.target is not None and reason in _ATTACK_GIVE_UP:
                # Live run 2026-12-10: refused attacks were never read, so a bot sent the same
                # doomed attack every 3 s for half an hour. Leave that monster for a while.
                st.gone[st.target] = now
                st.target = None
                st.attack_refusals += 1
                self._attack_refused(now, reason)
        st.seen_action_failures = len(refusals)
        events = getattr(c, "bag_events", [])
        if st.seen_bag_events > len(events):
            st.seen_bag_events = 0                # the adapter trims its list
        for _t, item_id, change in events[st.seen_bag_events:]:
            if change <= 0:
                continue
            name = c.items.name(item_id) if getattr(c, "items", None) is not None else f"item#{item_id}"
            verdict = self.appraiser.judge(item_id, c.me()) if self.appraiser else None
            note = f" -> {verdict.action}: {verdict.reason}" if verdict else ""
            self.log(f"{c.me().name}: got {change} x {name}{note}")
            if (verdict is not None and verdict.worth >= self.s.excitement_worth
                    and now - st.last_excited >= 600):
                st.last_excited = now                     # B4: a real drop is worth a little joy
                self._emote(POSE_JUMP, now)
                if random.random() < 0.5:
                    self._say("nice drop", "wow", "finally!", "ooh", "lucky")
        st.seen_bag_events = len(events)

    def _loot(self, now: float) -> bool:
        """Walk to or pick up one drop; True while looting is under way."""
        c, st, s = self.conn, self.state, self.s
        if not s.loot or now < st.bag_full_until:
            return False
        me = c.me()
        recent = {m for m, t in st.fought.items() if now - t <= s.loot_window}
        for m in [m for m, t in st.fought.items() if now - t > s.loot_window]:
            del st.fought[m]
        drops = [e for e in self._nearby(s.loot_radius) if e.kind == "item"
                 and getattr(e, "appear", None) == 0 and getattr(e, "source_id", None) in recent
                 and e.id not in st.loot_skip and st.loot_tries.get(e.id, 0) < s.loot_tries]
        visible_ids = {item.id for item in drops}
        for item in drops:
            st.noticed_items.setdefault(
                item.id, now + random.uniform(s.drop_notice_min, s.drop_notice_max))
        st.noticed_items = {item_id: due for item_id, due in st.noticed_items.items()
                            if item_id in visible_ids}
        drops = [item for item in drops if now >= st.noticed_items[item.id]]
        if self.appraiser and getattr(me, "bag_known", False):
            drops = [e for e in drops if self.appraiser.worth_picking(e.item_id, me)]
        if not drops:
            return False
        item = min(drops, key=lambda e: _dist(me, e))
        if not self._timer_due(now, st.last_pick, s.loot_every, "loot"):
            return True
        st.last_pick = now
        st.timer_intervals.pop("loot", None)
        if c.pick_up(item.id):
            st.loot_tries[item.id] = st.loot_tries.get(item.id, 0) + 1
        elif self._timer_due(now, st.last_move, s.move_every, "move") and now >= st.move_retry_after:
            c.move_to(item.x, item.y)
            st.last_move = now
            st.timer_intervals.pop("move", None)
            st.busy_until = now + 2.0
        return True

    def _attack_refused(self, now: float, reason: str) -> None:
        """Hook for a refused or impossible attack (LiveCharacter logs it)."""

    def _move_refused(self, now: float, reason: str) -> None:
        """Hook for a move the server refused (LiveCharacter logs it)."""

    def _skill_benched(self, now: float, reason: str) -> None:
        """Hook for a skill the server refused and the kit left alone (LiveCharacter logs it)."""

    def _reviver_near(self, me) -> bool:
        for a in self.conn.party_members():
            if a.hp > 0 and _job_name(getattr(a, "job", "")) in REVIVER_JOBS \
                    and math.hypot(a.x - me.x, a.y - me.y) <= 2000:
                return True
        return False

    # ---- footwork (owner 2026-12-11: "maybe find a mix") ----
    def _step_away(self, target, to_dist: float, now: float) -> None:
        """Walk to a point to_dist from the target, on my side of it."""
        st, c, me = self.state, self.conn, self.conn.me()
        if now - st.last_step < 1.2:
            return
        dx, dy = me.x - target.x, me.y - target.y
        norm = math.hypot(dx, dy) or 1.0
        self._step_to(target.x + to_dist * dx / norm, target.y + to_dist * dy / norm, now)

    def _step_to(self, gx: float, gy: float, now: float) -> None:
        st, c, me = self.state, self.conn, self.conn.me()
        if now - st.last_step < 1.2:
            return
        walkable = getattr(c, "walkable", None)
        if walkable is not None and not walkable(gx, gy):
            for angle in (0.5, -0.5, 1.0, -1.0):
                rx = me.x + (gx - me.x) * math.cos(angle) - (gy - me.y) * math.sin(angle)
                ry = me.y + (gx - me.x) * math.sin(angle) + (gy - me.y) * math.cos(angle)
                if walkable(rx, ry):
                    gx, gy = rx, ry
                    break
        st.last_step = now
        c.move_to(gx, gy)

    def _footwork(self, target, now: float) -> bool:
        """True when this tick goes on moving instead of hitting."""
        f = self.fighter
        if f is None:
            return False
        build = str(f.build() or "").casefold()
        if "crusader" in build:
            return self._crusader_footwork(target, now)
        if "sharpshooter" in build:
            return self._sharpshooter_footwork(target, now)
        return False

    def _crusader_footwork(self, target, now: float) -> bool:
        """Stands and slashes. Under 40% HP, unless the monster is stunned, steps back to the
        party's healer and comes back once healed (70%). On a boss: stun (Shadow Slash), hit
        while it lasts, back off when it ends and come in again when Shadow Slash is ready."""
        st, f, me = self.state, self.fighter, self.conn.me()
        stunned = bool((f._states(target.id) or frozenset()) & STUN_STATES)
        healer = None
        for a in self.conn.party_members():
            if a.hp > 0 and _job_name(getattr(a, "job", "")) in REVIVER_JOBS:
                if healer is None or _dist(me, a) < _dist(me, healer):
                    healer = a
        if st.backing_off:
            if me.hp_pct() >= CRUSADER_BACK_IN_PCT or healer is None:
                st.backing_off = False
            else:
                if _dist(me, healer) > 200:
                    self._step_to(healer.x, healer.y, now)
                return True
        if me.hp_pct() < CRUSADER_BACK_OFF_PCT and not stunned and healer is not None:
            st.backing_off = True
            self.log(f"{me.name}: low on HP, stepping back to {healer.name}")
            self._step_to(healer.x, healer.y, now)
            return True
        if is_boss(target) and f.knows(SHADOW_SLASH) and not stunned:
            if f._ready(SHADOW_SLASH) is not None:
                return False                       # go in: the kit opens with Shadow Slash
            if _dist(me, target) < BOSS_STANDOFF:
                self._step_away(target, BOSS_STANDOFF + 150, now)
            return True                            # stun over: wait out of reach for the next one
        return False

    def _sharpshooter_footwork(self, target, now: float) -> bool:
        """Stands and shoots. A slowed monster (Cripple, Frozen Arrow) that reaches it gets one
        step back to gun range; a boss is kept at full range."""
        st, f, me = self.state, self.fighter, self.conn.me()
        d = _dist(me, target)
        if is_boss(target):
            if d < BOSS_STANDOFF:
                self._step_away(target, BOSS_STANDOFF + 200, now)
                return True
            return False
        slowed = bool((f._states(target.id) or frozenset()) & SLOW_STATES)
        if d <= 300 and slowed and target.id not in st.kited:
            st.kited.add(target.id)
            if len(st.kited) > 200:
                st.kited.clear()
            self._step_away(target, 700, now)
            return True
        return False

    def _attack(self, target, now: float) -> None:
        st = self.state
        st.fought[target.id] = now
        st.last_fight_at = now
        st.last_target_type, st.last_target_level = target.name, target.level
        st.seen_monster_types.add(target.name.casefold())
        footwork = getattr(self, "_footwork", None)    # (some tests drive _attack on a stand-in)
        if footwork is not None and footwork(target, now):
            return
        if self.fighter is not None:
            done = self.fighter.act(target, self._noticed_allies(now), now)
            if done:
                self.log(f"{self.conn.me().name}: {done}")
                # A skill ends the running attack; pick the basic attack up again in ~1 s.
                st.target, st.last_attack = target.id, now - self.s.attack_every + 1.0
                st.timer_intervals.pop("attack", None)
                st.busy_until = now + 2.0
                return
            if self.fighter.waits_for_bolt(now):
                st.target = target.id          # a bolt caster keeps its target, no weapon swing
                return
        if (target.id == st.target
                and not self._timer_due(now, st.last_attack, self.s.attack_every, "attack")):
            return
        swinging = getattr(self.conn, "swinging_at", None)
        if target.id == st.target and swinging and swinging(target.id):
            return  # still fighting it; re-sending would restart the swing
        if self.conn.attack(target.id) is False:
            # No way to walk into range from here (rock, water): leave it, take another.
            st.gone[target.id] = now
            st.target = None
            self._attack_refused(now, "no way to reach it")
            return
        st.busy_until = now + 2.0
        st.timer_intervals.pop("attack", None)
        if target.id != st.target:
            self.log(f"{self.conn.me().name}: attacking {target.name} ({target.id})")
        st.target, st.last_attack = target.id, now

