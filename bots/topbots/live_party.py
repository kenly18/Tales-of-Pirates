"""A first live party: one leader and up to four followers on real TopConnections.

What it does (the minimum for "a party that plays together"):

* the leader invites the configured members by name until they are in its party;
* a follower accepts invites only from its configured leader and ignores everyone else;
* followers stay near the leader and attack whatever the leader is attacking (assist);
* the leader picks the nearest monster that the server's own tables confirm is a monster,
  within a level and distance limit;
* anyone below the HP floor stops attacking; anyone dead revives in town after a pause;
* between fights, everyone loots: it walks to the drops of monsters its party fought,
  picks them up, and gives up on what the server says belongs to someone else. When the
  bag is tight, it deletes only low-value general drops the server marks deletable and
  that no server Lua quest/crafting script references.

* with the server's tables loaded, everyone fights with their real kit: potions from the
  bag when low (``live_kit``), then heal > buff > debuff > damage skill > basic attack,
  and healers keep an SP reserve and heal party members they can see.
* near Argent town, the supply routine buys Cake from Ditto and XP items from Senna when
  missing; Cake is used directly from the bag whenever HP is not full.

Selling, stalls and the rest of the simulator's economy are not wired to the live
protocol yet. Safe in-place cleanup avoids losing travel time. Supply restocking is
limited to Argent and does not route back from other maps.
"""
from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from .adapter_top import ACTION_MOVE, POSE_CRY, POSE_DARE, POSE_JUMP, POSE_WAVE
from .live_items import LiveAppraiser
from .live_kit import KitSettings, LiveFighter
from .live_progress import LiveProgress, ProgressSettings
from .live_shopping import (CITY_CENTER, HEAVENS_BERRY_ID, PARTY_EXP_FRUIT_ID,
                            LiveSupplyBuyer)


@dataclass
class PartySettings:
    follow_distance: float = 350      # world units; 100 units is about one map tile
    hunt_radius: float = 900
    # Optional same-map waypoint used to get a freshly-created party out of town.
    # The leader hunts around this point; followers use it to reach the leader when
    # their initial spawn positions are too far apart for them to see one another.
    hunt_map: str = ""
    hunt_x: float | None = None
    hunt_y: float | None = None
    hunt_arrival_radius: float = 500
    travel_retry: float = 15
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
    revive_after: float = 2.0
    loot: bool = True
    loot_radius: float = 1200         # how far a bot walks for a drop
    loot_window: float = 120          # drops of monsters fought in the last two minutes
    loot_tries: int = 3               # pick-up requests per item before giving up
    loot_every: float = 1.0
    bag_full_pause: float = 120       # retry loot after local cleanup / a brief full-bag pause
    reaction_mu: float = 0.30
    reaction_sigma: float = 0.05
    reaction_tau: float = 0.15
    busy_reaction_multiplier: float = 1.5
    perception_radius: float = 1200
    drop_notice_min: float = 0.5
    drop_notice_max: float = 2.0
    second_target_chance: float = 0.03
    curiosity_chance: float = 0.10
    caution_after_death: float = 180
    caution_hp_bonus: float = 10
    idle_emote_min: float = 600
    idle_emote_max: float = 1800
    routine_check_every: float = 300
    afk_every_min: float = 1800
    afk_every_max: float = 5400
    afk_min: float = 300
    afk_max: float = 1200
    # Scripted stress runs can disable long pauses so every test character keeps
    # hunting, following, recovering, or changing locations unless disconnected.
    allow_afk: bool = True
    solo_progression: bool = False
    # B1: each bot gets its own reaction speed around the settings above
    per_bot_variation: bool = True
    # B2: seconds before noticing a party member's HP has dropped
    ally_notice_min: float = 0.3
    ally_notice_max: float = 1.5
    # B4: frustration ("tilt") after repeated deaths, and excitement after a valuable drop
    tilt_deaths: int = 2
    tilt_window: float = 1800
    tilt_break_min: float = 600
    tilt_break_max: float = 1200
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
        if self.tilt_deaths < 1 or self.tilt_break_max < self.tilt_break_min:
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
    unreachable: set[int] = field(default_factory=set)

    level_band: int = -1
    retry_at: float = 0.0
    avoid_until: dict[tuple[float, float], float] = field(default_factory=dict)

    def configure(self, conn, settings: PartySettings, log=print, *, force: bool = False) -> None:
        map_name = str(getattr(conn, "map_name", ""))
        me = conn.me()
        position = (float(me.x), float(me.y))
        solo = settings.solo_progression and me.level < 45
        band = me.level if solo else me.level // 5
        if (not force and self.points and self.level_band == band
                and self.map_name.casefold() == map_name.casefold()):
            return
        self.level_band = band
        self.map_name, self.points, self.index = map_name, [], 0
        self.spot_started_at = self.quiet_since = None
        self.unreachable.clear()
        if settings.hunt_map and map_name.casefold() not in ("abandonedcity", settings.hunt_map.casefold()):
            return  # live movement is same-map only; do not guess portal routes

        configured_anchor = (settings.hunt_x, settings.hunt_y)
        nearby_anchor = (settings.hunt_x is not None and
                         settings.hunt_map.casefold() == map_name.casefold() and
                         math.hypot(me.x - settings.hunt_x, me.y - settings.hunt_y) <= settings.roam_radius)
        anchor = (configured_anchor if not solo and nearby_anchor and me.level < 5
                  else (me.x, me.y))
        try:
            if not solo and conn.walkable(*anchor):
                self.points.append((float(anchor[0]), float(anchor[1])))
        except (AttributeError, TypeError, ValueError):
            pass

        catalog = getattr(conn, "world_catalog", None)
        spots = catalog.spots_for_map(map_name) if catalog is not None else ()
        min_level = max(1, me.level - (10 if solo else settings.max_level_gap))
        max_level = me.level + (min(3, settings.max_level_gap) if solo else settings.max_level_gap)
        now_fn = getattr(conn, "now", None)
        now = now_fn() if callable(now_fn) else time.monotonic()
        self.avoid_until = {point: until for point, until in self.avoid_until.items() if until > now}
        candidates = []
        for spot in spots:
            if not min_level <= spot.level <= max_level or spot.spawn_count < 1:
                continue
            if (spot.x, spot.y) in self.avoid_until:
                continue
            if not solo and math.hypot(spot.x - anchor[0], spot.y - anchor[1]) > settings.roam_radius:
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
            if solo:
                # Favor monsters at or just below our level. The map's spawn
                # gaps make a lower-level camp preferable to standing still.
                candidates.sort(key=lambda spot: (
                    abs(spot.level - me.level) * 6_000
                    + max(0, spot.level - me.level) * 4_000
                    + math.hypot(spot.x - origin[0], spot.y - origin[1]),
                    -spot.spawn_count,
                ))
            else:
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
            if solo:
                # Candidate order prioritizes level fit, so keep its best spot first
                # instead of pinning progression to the nearest old low-level camp.
                self.index = 0
            else:
                # For party routes, rebuild near the character to avoid a long reset.
                self.index = min(range(len(self.points)), key=lambda i: math.hypot(
                    self.points[i][0] - position[0], self.points[i][1] - position[1]))
            log(f"{me.name}: loaded a {len(self.points)}-spot hunt route on {map_name}")

    def current(self) -> tuple[float, float] | None:
        if not self.points:
            return None
        return self.points[self.index % len(self.points)]

    def start_spot(self, now: float) -> None:
        if self.spot_started_at is None:
            self.spot_started_at = now

    def advance(self, now: float) -> bool:
        if not self.points:
            return False
        for offset in range(1, len(self.points) + 1):
            candidate = (self.index + offset) % len(self.points)
            if candidate in self.unreachable:
                continue
            self.index = candidate
            self.spot_started_at = now
            self.quiet_since = None
            return True
        return False


@dataclass
class _State:
    last_invite: dict = field(default_factory=dict)
    last_move: float = -1e9
    last_attack: float = -1e9
    observed_target: int | None = None
    target_hp: int = 0
    damage_seen_at: float = 0.0
    last_hp: int | None = None
    under_attack_until: float = 0.0
    recovering: bool = False
    retreat_due: float = 0.0
    last_level: int | None = None
    target: int | None = None
    died_at: float | None = None
    revive_sent_at: float | None = None
    revive_attempts: int = 0
    fought: dict = field(default_factory=dict)       # monster ID -> last time we or the party hit it
    loot_tries: dict = field(default_factory=dict)   # ground item ID -> requests sent
    loot_skip: set = field(default_factory=set)      # ground items the server refused for good
    last_pick: float = -1e9
    bag_full_until: float = -1e9
    seen_failures: int = 0
    seen_action_failures: int = 0
    move_refusals: int = 0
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
    next_afk_at: float = 0.0
    afk_until: float = 0.0
    routine_paused: bool = False
    inventory_cleanup_active: bool = False
    discard_pending: tuple[int, int, int, float, str] | None = None
    discard_blocked: set = field(default_factory=set)
    discard_none_logged: bool = False
    death_times: list = field(default_factory=list)      # B4
    tilted_until: float = 0.0
    last_excited: float = -1e9
    ally_hurt_seen: dict = field(default_factory=dict)   # B2: ally ID -> time we notice it
    last_fight_at: float = -1e9                           # C2
    greeted: bool = False
    afk_hp: int = 0
    last_travel_order: float = -1e9
    last_party_fallback_log: float = -1e9
    travel_position: tuple[float, float] | None = None
    travel_target: tuple[float, float] | None = None
    travel_best_distance: float | None = None
    travel_failures: int = 0
    travel_blocked_until: dict[tuple[float, float], float] = field(default_factory=dict)


# Refusals that will not change by trying again (EItemOptRet, see adapter_top.ITEM_ERRORS).
_GIVE_UP = {"protected for another player", "can't be picked up", "wrong terrain",
            "no such item", "invalid item"}
_MOVE_REFUSAL_BACKOFF = (2.0, 4.0, 8.0, 16.0, 30.0)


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
        self.supply_buyer = LiveSupplyBuyer(conn, log, solo=self.s.solo_progression)
        # The supply routine already owns the shared chest/book observer; use the
        # same instance for inventory planning so item-use confirmations cannot race.
        self.selfcare = self.supply_buyer.care
        self.xp_boost_due: dict[int, float] = {}
        self.xp_boost_pending: tuple[int, int, float] | None = None
        self._profile = self._reaction_profile()
        table = getattr(conn, "items", None)
        self.appraiser = (LiveAppraiser(table, resource_dir=getattr(conn, "resource_dir", None))
                          if table is not None and len(table) else None)
        skills, restores = getattr(conn, "skills", None), getattr(conn, "restores", None)
        self.fighter = (LiveFighter(conn, skills, restores, kit)
                        if skills is not None and len(skills) and restores is not None else None)
        self._progress_settings = progress
        self.progress = self._make_progress(conn)

    def _make_progress(self, conn):
        """D2/D3: spend points and wear better gear, on connections that support it."""
        if not hasattr(conn, "stat_points"):
            return None
        return LiveProgress(conn, self._progress_settings)

    def replace_connection(self, conn) -> None:
        """Bind a fresh login and discard state tied to the previous world session."""
        self.conn = conn
        self.state = _State()
        self.supply_buyer = LiveSupplyBuyer(conn, self.log, solo=self.s.solo_progression)
        self.selfcare = self.supply_buyer.care
        self.xp_boost_pending = None
        self.hunt_route.configure(conn, self.s, self.log)
        table = getattr(conn, "items", None)
        self.appraiser = (LiveAppraiser(table, resource_dir=getattr(conn, "resource_dir", None))
                          if table is not None and len(table) else None)
        skills, restores = getattr(conn, "skills", None), getattr(conn, "restores", None)
        self.fighter = (LiveFighter(conn, skills, restores, self.kit)
                        if skills is not None and len(skills) and restores is not None else None)
        self.progress = self._make_progress(conn)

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
        if self.s.hunt_map and self.conn.map_name.casefold() not in ("abandonedcity", self.s.hunt_map.casefold()):
            return False
        point = self.hunt_route.current()
        if point is None and self.s.hunt_x is not None and not self.s.solo_progression:
            me = self.conn.me()
            if math.hypot(me.x - self.s.hunt_x, me.y - self.s.hunt_y) <= self.s.roam_radius:
                point = (self.s.hunt_x, self.s.hunt_y)
        if point is None:
            return False
        me, st = self.conn.me(), self.state
        destination = (float(point[0]), float(point[1]))
        blocked_until = st.travel_blocked_until.get(destination, 0.0)
        if now < blocked_until:
            return False
        st.travel_blocked_until.pop(destination, None)
        if st.travel_target is None or math.hypot(
                destination[0] - st.travel_target[0], destination[1] - st.travel_target[1]) > 100:
            st.travel_target = destination
            st.travel_position = None
            st.travel_best_distance = None
            st.travel_failures = 0
            st.last_travel_order = -1e9
        distance = math.hypot(me.x - point[0], me.y - point[1])
        if distance <= self.s.hunt_arrival_radius:
            st.travel_position = None
            st.travel_target = None
            st.travel_best_distance = None
            st.travel_failures = 0
            st.last_travel_order = -1e9
            return False
        if now < st.move_retry_after or now - st.last_travel_order < self.s.travel_retry:
            return True
        if st.travel_position is not None:
            moved = math.hypot(me.x - st.travel_position[0], me.y - st.travel_position[1]) >= 35
            closer = (st.travel_best_distance is not None
                      and distance <= st.travel_best_distance - 35)
            if moved or closer:
                # Count small but steady movement as progress, and also notice a
                # shorter route to the goal even when the path bends around terrain.
                st.travel_position = (me.x, me.y)
                st.travel_best_distance = (distance if st.travel_best_distance is None
                                           else min(st.travel_best_distance, distance))
                st.travel_failures = 0
                # Move packets can contain only a bounded path segment. Re-request
                # the destination after reaching that segment's end for every mode,
                # otherwise long solo and party routes stop halfway across the map.
                self.conn.move_to(*point)
                st.last_travel_order = now
                return True
        if st.travel_position is not None:
            st.travel_failures += 1
            if st.travel_failures >= 3 and not self.is_leader:
                self.log(f"{me.name}: cannot reach the party hunt spot; hunting nearby while I wait for the leader")
                st.travel_blocked_until[destination] = now + 300
                st.travel_position = None
                st.travel_target = None
                st.travel_best_distance = None
                st.travel_failures = 0
                st.last_travel_order = -1e9
                return False
            if st.travel_failures >= 3 and self.is_leader:
                route = self.hunt_route
                blocked = route.index + 1
                route.unreachable.add(route.index)
                route.avoid_until[point] = now + 300
                if route.advance(now):
                    st.target = None
                    st.travel_position = None
                    st.travel_target = None
                    st.travel_best_distance = None
                    st.travel_failures = 0
                    st.last_travel_order = -1e9
                    next_point = route.current()
                    self.log(f"{me.name}: no progress to hunt spot {blocked}/{len(route.points)} "
                             f"after 3 attempts; moving the party to spot {route.index + 1} "
                             f"at ({int(next_point[0])},{int(next_point[1])})")
                    return True
                if route.points:
                    route.points.clear()
                    route.unreachable.clear()
                    route.retry_at = now + 3
                    route.index = 0
                    route.spot_started_at = route.quiet_since = None
                    st.travel_position = None
                    st.travel_target = None
                    st.travel_best_distance = None
                    st.travel_failures = 0
                    st.last_travel_order = -1e9
                    self.log(f"{me.name}: no route spot was reachable after 3 attempts; "
                             "hunting this area instead")
                    return False
        if self.conn.move_to(*point):
            route = self.hunt_route
            if route.points and route.current() is not None:
                label = f"hunt spot {route.index + 1}/{len(route.points)}"
            else:
                label = "starter hunt area"
            self.log(f"{me.name}: walking to {label} at ({int(point[0])},{int(point[1])})")
        else:
            self.log(f"{me.name}: could not path to the hunt spot at ({int(point[0])},{int(point[1])}); will retry")
        # Keep the last confirmed progress position across retries. Otherwise tiny
        # movements are measured only against the last 15-second sample and never
        # add up, so a moving character is incorrectly declared stuck.
        if st.travel_position is None:
            st.travel_position = (me.x, me.y)
        st.travel_best_distance = distance if st.travel_best_distance is None else min(
            st.travel_best_distance, distance)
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
        """Run AFK checks; inventory cleanup is handled in place during looting."""
        c, st = self.conn, self.state
        if self.s.allow_afk:
            if st.next_afk_at == 0:
                st.next_afk_at = now + random.uniform(self.s.afk_every_min, self.s.afk_every_max)
            if st.afk_until and now < st.afk_until:
                me = c.me()
                if me.hp < st.afk_hp:
                    st.afk_until = 0.0                     # attacked while away: come back
                    self._say("wtf", "omg", "back back")
                    self.log(f"{me.name}: back early from AFK (attacked)")
                    return False
                st.afk_hp = max(st.afk_hp, me.hp)           # regeneration while away is not an attack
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
            if st.died_at is None:
                st.died_at = now
                st.revive_sent_at = None
                st.revive_attempts = 0
                st.travel_position = st.travel_target = None
                st.travel_best_distance = None
                st.travel_failures = 0
                self.hunt_route.spot_started_at = None
                st.death_times = [t for t in st.death_times if now - t <= self.s.tilt_window] + [now]
                st.cautious_until = now + self.s.caution_after_death
                if self.s.solo_progression:
                    point = self.hunt_route.current()
                    if point is not None:
                        self.hunt_route.avoid_until[point] = now + 300
                    self.hunt_route.points.clear()
                    st.recovering = True
                    self.supply_buyer.interrupt()
                if st.last_target_type:
                    st.grudge_type = st.last_target_type
                    st.grudge_level = st.last_target_level
                self.log(f"{me.name}: died; reviving in town in {self.s.revive_after:.0f}s")
            last_request = st.revive_sent_at if st.revive_sent_at is not None else st.died_at
            wait = min(1.0, self.s.revive_after) if st.revive_sent_at is not None else self.s.revive_after
            if self._timer_due(now, last_request, wait, "revive"):
                c.revive()
                st.revive_sent_at = now
                st.revive_attempts += 1
                st.timer_intervals.pop("revive", None)
                if st.revive_attempts == 1 or st.revive_attempts % 3 == 0:
                    self.log(f"{me.name}: sent revive request {st.revive_attempts}; waiting for town respawn")
            return
        if st.died_at is not None:
            elapsed = max(0.0, now - st.died_at)
            attempts = st.revive_attempts
            self.log(f"{me.name}: respawn confirmed after {elapsed:.1f}s ({attempts} revive request(s))")
            st.died_at = st.revive_sent_at = None
            st.revive_attempts = 0
            st.timer_intervals.pop("revive", None)
            if self.s.allow_afk and len(st.death_times) >= self.s.tilt_deaths:
                # Only take the optional break after the server confirms revival.
                st.tilted_until = now + random.uniform(self.s.tilt_break_min, self.s.tilt_break_max)
                st.afk_until, st.afk_hp = st.tilted_until, 0
                st.death_times.clear()
                self._emote(POSE_CRY, now)
                self._say("ugh", "this map hates me", "brb, need a break", "rip again")
                self.log(f"{me.name}: died {self.s.tilt_deaths} times; taking a break in town")
        st.died_at = None
        if st.last_hp is not None and me.hp < st.last_hp:
            st.under_attack_until = now + 5
        st.last_hp = me.hp
        if me.level != st.last_level:
            self.log(f"{me.name}: level {me.level}; solo goal is level 45" if self.s.solo_progression
                     else f"{me.name}: level {me.level}")
            st.last_level = me.level
        self._read_item_news(now)
        if self._daily_routine(now):
            return
        if self._support(now):
            return
        if self._defend_during_travel(now):
            return
        if self.s.solo_progression and self._recover_solo(now):
            return
        busy = self._in_fight()
        if not busy and getattr(me, "bag_known", False) and me.bag_free() <= 2:
            if self._discard_for_space(now, target_free=4):
                return
        if not busy and self.selfcare is not None:
            chest_space = self.selfcare.chest_space_needed()
            if chest_space and self._discard_for_space(now, target_free=chest_space):
                return
        if self.supply_buyer.step(now, is_leader=self.is_leader, in_fight=busy,
                                  berry_needed=now >= self.xp_boost_due.get(HEAVENS_BERRY_ID, 0),
                                  has_party=bool(self.members)):
            return
        route = self.hunt_route
        band = me.level if self.s.solo_progression and me.level < 45 else me.level // 5
        route_point = route.current()
        route_too_far = (not self.s.solo_progression and st.travel_target is None and route_point is not None and
                         math.hypot(me.x - route_point[0], me.y - route_point[1]) >
                         self.s.roam_radius + self.s.hunt_arrival_radius)
        if self.is_leader and not busy and (route.map_name != c.map_name or route.level_band != band or
                self.s.solo_progression and not route.points and now >= route.retry_at or route_too_far):
            if route_too_far:
                self.log(f"{me.name}: hunt waypoint is outside the local roam area; rebuilding near current position")
            route.configure(c, self.s, self.log, force=route_too_far)
            route.retry_at = now + 15
        if (c.map_name == "abandonedcity" and not self._in_fight() and c.combine_inputs()
                and now >= getattr(self, "_return_due", 0)):
            self._return_due = now + 60
            if c.return_to_spawn():
                self.log(f"{me.name}: returning to combine matching gems")
                return
        if me.level >= 45 and c.map_name == "garner" and not self._in_fight() and now >= getattr(self, "_portal_retry", 0):
            if now >= getattr(self, "_portal_due", 0):
                distance = math.hypot(me.x - 229900, me.y - 275400)
                last = getattr(self, "_portal_distance", math.inf)
                self._portal_stalls = getattr(self, "_portal_stalls", 0) + 1 if distance >= last - 50 else 0
                self._portal_distance = distance
                if self._portal_stalls >= 3:
                    self._portal_stalls = 0
                    self._portal_retry = now + 60
                    self.log(f"{me.name}: portal transfer unconfirmed; hunting before retry")
                else:
                    self._portal_due = now + 5
                    if not c.enter_forsaken_city():
                        c.move_to(229900, 275400)
            return
        if self._use_xp_boosts(now):
            return
        if self.progress is not None:
            done = self.progress.act(now, busy=self._in_fight())
            if done:
                self.log(f"{me.name}: {done}")
                self.state.busy_until = now + 1.0
                return
        self._act(now)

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
        if (not self.s.solo_progression or not self._in_fight()) and self._travel_to_hunt_area(now):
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
                   and e.level <= self._target_ceiling(me)
                   and now - self.state.gone.get(e.id, -math.inf) > 30]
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

    def _recover_solo(self, now: float) -> bool:
        c, st, me = self.conn, self.state, self.conn.me()
        if not me.max_hp:
            return False
        if me.hp_pct() >= 70:
            st.recovering = False
        if me.hp_pct() <= self._hp_floor(now) and not st.recovering:
            st.recovering = True
            st.target = None
            c.stop_action()
            self.supply_buyer.interrupt()
            point = self.hunt_route.current()
            if point is not None:
                self.hunt_route.avoid_until[point] = now + 180
                self.hunt_route.points.clear()
            self.log(f"{me.name}: critical HP; retreating to recover")
        if not st.recovering:
            return False
        if now >= st.retreat_due and self.supply_buyer.phase == "idle":
            st.retreat_due = now + 5
            if c.map_name != "garner" or math.hypot(me.x - CITY_CENTER[0], me.y - CITY_CENTER[1]) > 500:
                if c.return_to_spawn():
                    st.retreat_due = now + 10
                    return True
                if c.map_name == "garner":
                    c.move_to(*CITY_CENTER)
        self.supply_buyer.recover(now)
        return True

    # ---------------- follower ----------------
    def _hunt_nearby_while_party_unavailable(self, now: float, reason: str) -> bool:
        """Keep followers useful when party/target visibility is incomplete."""
        c, st = self.conn, self.state
        if c.me().hp_pct() <= self._hp_floor(now):
            return False
        if st.target is None and now - st.last_party_fallback_log >= 30:
            self.log(f"{c.me().name}: {reason}; hunting nearby safe monsters")
            st.last_party_fallback_log = now
        self._hunt(now, pick_own=True)
        return st.target is not None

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
            if not self._hunt_nearby_while_party_unavailable(
                    now, "leader is not in the party roster"):
                self._travel_to_hunt_area(now)
            return
        leader = next((p for p in c.party_members()
                       if p.name.casefold() == self.leader.casefold()), None)
        if leader is None:
            if not self._hunt_nearby_while_party_unavailable(
                    now, "leader is not visible on this map"):
                self._travel_to_hunt_area(now)
            return
        me = c.me()
        target = self._nearby(self.s.hunt_radius * 2)
        target = next((e for e in target if e.id == leader.target_id and e.kind != "player"
                       and e.hp > 0 and now - self.state.gone.get(e.id, -1e9) > 30), None)
        if leader.target_id:
            self.state.fought[leader.target_id] = now
        if target is not None and me.hp_pct() > self._hp_floor(now):
            self._attack(target, now)
            return
        if self._hunt_nearby_while_party_unavailable(
                now, "leader has no visible target"):
            return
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
    def _target_ceiling(self, me) -> int:
        gap = min(3, self.s.max_level_gap) if self.s.solo_progression and me.level < 45 else self.s.max_level_gap
        return me.level + gap

    def _hunt(self, now: float, pick_own: bool) -> None:
        c, me = self.conn, self.conn.me()
        if me.hp_pct() <= self._hp_floor(now):
            return
        visible = {e.id: e for e in self._nearby(self.s.hunt_radius) if e.kind == "monster"}
        current = visible.get(self.state.target)
        if current is None or current.hp <= 0:
            candidates = [e for e in visible.values() if e.hp > 0
                          and e.level <= self._target_ceiling(me)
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
        previous_drink = f.state.drinking
        if f.drink_if_needed(now):
            current_drink = f.state.drinking
            if (current_drink is not None and current_drink != previous_drink
                    and current_drink[0] == 10000):
                me = self.conn.me()
                self.log(f"{me.name}: used Ditto Cake at {me.hp}/{me.max_hp} HP")
            return True
        if not f.is_healer():
            return False
        done = f.act(None, self._noticed_allies(now), now)
        if done:
            self.log(f"{self.conn.me().name}: {done}")
        return bool(done)

    def _use_xp_boosts(self, now: float) -> bool:
        c, me = self.conn, self.conn.me()
        bag = me.bag_ids or {}
        pending = self.xp_boost_pending
        if pending:
            item, before, sent = pending
            if bag.get(item, 0) < before:
                self.xp_boost_due[item] = now + 900
                self.xp_boost_pending = None
                self.log(f"{me.name}: XP boost {item} consumed")
            elif now - sent >= 8:
                self.xp_boost_due[item] = now + 60
                self.xp_boost_pending = None
            else:
                return False
        if self._in_fight():
            return False
        outside = c.map_name.casefold() != "garner" or math.hypot(
            me.x - CITY_CENTER[0], me.y - CITY_CENTER[1]) > 5_000
        for item, eligible in ((HEAVENS_BERRY_ID, outside),
                               (PARTY_EXP_FRUIT_ID, self.is_leader and len(c.party_roster()) > 1)):
            if eligible and bag.get(item, 0) and now >= self.xp_boost_due.get(item, 0) and c.use_item(item):
                self.xp_boost_pending = (item, bag[item], now)
                return True
        return False

    def _in_fight(self) -> bool:
        target = next((e for e in self._nearby(self.s.hunt_radius * 2) if e.id == self.state.target), None)
        return target is not None and target.hp > 0 and target.id not in self.state.gone

    def _defend_during_travel(self, now: float) -> bool:
        """Interrupt a travel order when a monster starts hitting this character."""
        if now > self.state.under_attack_until:
            return False
        me = self.conn.me()
        threats = [entity for entity in self._nearby(self.s.hunt_radius)
                   if entity.kind == "monster" and entity.hp > 0 and
                   (entity.target_id == me.id or _dist(me, entity) <= 700)]
        if not threats:
            return False
        threats.sort(key=lambda entity: (entity.target_id != me.id, _dist(me, entity)))
        threat = threats[0]
        if threat.level > self._target_ceiling(me) or me.hp_pct() <= self._hp_floor(now):
            if now >= self.state.retreat_due:
                self.state.retreat_due = now + 5
                self.conn.stop_action()
                if self.conn.return_to_spawn():
                    self.log(f"{me.name}: retreating from level {threat.level} {threat.name} during travel")
                else:
                    dx, dy = me.x - threat.x, me.y - threat.y
                    distance = max(1.0, math.hypot(dx, dy))
                    if self.conn.move_to(me.x + dx / distance * 1500,
                                         me.y + dy / distance * 1500):
                        self.log(f"{me.name}: moving away from level {threat.level} "
                                 f"{threat.name} during travel")
            return True
        self._attack(threat, now)
        return True

    # ---------------- loot ----------------
    def _read_item_news(self, now: float) -> None:
        """Learn from the server's pick-up refusals and log what arrived in the bag."""
        c, st = self.conn, self.state
        failures = getattr(c, "item_failures", [])
        for _t, item, reason in failures[st.seen_failures:]:
            if reason == "bag full":
                st.bag_full_until = now + self.s.bag_full_pause
                self.log(f"{c.me().name}: bag full; checking for safe-to-delete junk before retrying loot")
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
            elif reason == "no target" and st.target is not None:
                st.gone[st.target] = now          # our view was stale: stop chasing it
                st.target = None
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
        if not s.loot:
            return False
        me = c.me()
        # Keep several bag slots open for supplies and drops. If any safe candidate is
        # exhausted, preserve the rest and keep fighting rather than deleting blindly.
        if self.appraiser is not None and getattr(me, "bag_known", False):
            free = me.bag_free()
            if free <= 2:
                st.inventory_cleanup_active = True
            if st.inventory_cleanup_active:
                cleaned = self._discard_for_space(now, target_free=4)
                if cleaned:
                    return True
                st.inventory_cleanup_active = False
                if free > 2:
                    st.discard_blocked.clear()
                    st.discard_none_logged = False
            if now < st.bag_full_until:
                return False
        elif now < st.bag_full_until:
            return False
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

    def _discard_for_space(self, now: float, target_free: int) -> bool:
        """Delete and confirm one explicitly safe stack before trying another."""
        c, st = self.conn, self.state
        bag_slots = getattr(c, "bag_slots", None)
        discard_grid = getattr(c, "discard_grid", None)
        if not callable(bag_slots) or not callable(discard_grid) or self.appraiser is None:
            return False
        me = c.me()
        pending = st.discard_pending
        if pending is not None:
            item_id, before_count, before_free, sent_at, name = pending
            current = int((me.bag_ids or {}).get(item_id, 0))
            if current < before_count or me.bag_free() > before_free:
                st.discard_pending = None
                st.bag_full_until = -1e9
                st.discard_none_logged = False
                self.log(f"{me.name}: deleted {name} to open bag space")
                if me.bag_free() >= target_free:
                    st.inventory_cleanup_active = False
                    st.discard_blocked.clear()
                return True
            if now - sent_at < 3.0:
                return True
            st.discard_pending = None
            st.discard_blocked.add(item_id)

        if me.bag_free() >= target_free:
            st.inventory_cleanup_active = False
            st.discard_blocked.clear()
            st.discard_none_logged = False
            return False

        candidate = self.appraiser.discard_candidate(bag_slots(), st.discard_blocked)
        if candidate is None:
            if not st.discard_none_logged:
                self.log(f"{me.name}: no safely deletable junk; keeping remaining items")
                st.discard_none_logged = True
            return False
        grid, item_id, count, name = candidate
        before_count, before_free = int((me.bag_ids or {}).get(item_id, 0)), me.bag_free()
        if discard_grid(grid, item_id):
            st.discard_pending = (item_id, before_count, before_free, now, name)
            st.discard_none_logged = False
            return True
        st.discard_blocked.add(item_id)
        return False

    def _attack(self, target, now: float) -> None:
        st = self.state
        if target.id != st.observed_target or target.hp < st.target_hp:
            st.observed_target, st.damage_seen_at = target.id, now
        st.target_hp = target.hp
        if self.s.solo_progression and now - st.damage_seen_at >= 20:
            self.conn.stop_action()
            st.gone[target.id] = now
            st.target = st.observed_target = None
            self.log(f"{self.conn.me().name}: no damage to {target.name}; trying another target")
            return
        st.fought[target.id] = now
        st.last_fight_at = now
        st.last_target_type, st.last_target_level = target.name, target.level
        st.seen_monster_types.add(target.name.casefold())
        if self.fighter is not None:
            done = self.fighter.act(target, self._noticed_allies(now), now)
            if done:
                self.log(f"{self.conn.me().name}: {done}")
                # A skill ends the running attack; pick the basic attack up again in ~1 s.
                st.target, st.last_attack = target.id, now - self.s.attack_every + 1.0
                st.timer_intervals.pop("attack", None)
                st.busy_until = now + 2.0
                return
        if (target.id == st.target
                and not self._timer_due(now, st.last_attack, self.s.attack_every, "attack")):
            return
        swinging = getattr(self.conn, "swinging_at", None)
        if target.id == st.target and swinging and swinging(target.id):
            return  # still fighting it; re-sending would restart the swing
        self.conn.attack(target.id)
        st.busy_until = now + 2.0
        st.timer_intervals.pop("attack", None)
        if target.id != st.target:
            self.log(f"{self.conn.me().name}: attacking {target.name} ({target.id})")
        st.target, st.last_attack = target.id, now

