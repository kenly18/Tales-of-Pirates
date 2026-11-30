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

from .adapter_top import ACTION_MOVE, POSE_WAVE
from .live_items import LiveAppraiser
from .live_kit import KitSettings, LiveFighter
from .social_life import ActivityTracker, MemoryStream, parse_owner_command


@dataclass
class PartySettings:
    follow_distance: float = 350      # world units; 100 units is about one map tile
    hunt_radius: float = 900
    max_level_gap: int = 5
    hp_floor_pct: float = 35
    invite_every: float = 15          # seconds between repeat invites to the same member
    move_every: float = 2.0           # seconds between follow moves (GateServer counts commands)
    attack_every: float = 3.0         # seconds between attack requests on the same target
    revive_after: float = 8.0
    loot: bool = True
    loot_radius: float = 1200         # how far a bot walks for a drop
    loot_window: float = 120          # drops of monsters fought in the last two minutes
    loot_tries: int = 3               # pick-up requests per item before giving up
    loot_every: float = 1.0
    bag_full_pause: float = 120       # after "bag full", don't try again for this long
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
    owner_name: str = ""
    party_goal_minutes_min: float = 30
    party_goal_minutes_max: float = 120
    break_party_after: float = 3600
    routine_check_every: float = 300
    afk_every_min: float = 1800
    afk_every_max: float = 5400
    afk_min: float = 300
    afk_max: float = 1200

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
        if (self.routine_check_every <= 0 or self.afk_every_min <= 0
                or self.afk_every_max < self.afk_every_min
                or self.afk_min <= 0 or self.afk_max < self.afk_min):
            raise ValueError("daily-life timing settings are invalid")
        if (self.party_goal_minutes_min <= 0
                or self.party_goal_minutes_max < self.party_goal_minutes_min
                or self.break_party_after <= 0):
            raise ValueError("party timing settings are invalid")


@dataclass
class _State:
    last_invite: dict = field(default_factory=dict)
    last_move: float = -1e9
    last_attack: float = -1e9
    target: int | None = None
    died_at: float | None = None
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
    next_routine_at: float = 0.0
    next_afk_at: float = 0.0
    afk_until: float = 0.0
    routine_paused: bool = False
    party_started: float = 0.0
    owner_hold_until: float = 0.0
    owner_follow: bool = False
    owner_destination: str | None = None
    activity: ActivityTracker = field(default_factory=ActivityTracker)
    memory: MemoryStream = field(default_factory=MemoryStream)
    seen_chat: float = 0.0
    party_goal_minutes: float = 60.0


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
                 settings: PartySettings | None = None, log=print, kit: KitSettings | None = None):
        self.conn = conn
        self.leader = leader
        self.members = [m for m in (members or []) if m.casefold() != leader.casefold()]
        self.s = settings or PartySettings()
        self.log = log
        self.kit = kit
        self.state = _State()
        table = getattr(conn, "items", None)
        self.appraiser = LiveAppraiser(table) if table is not None and len(table) else None
        skills, restores = getattr(conn, "skills", None), getattr(conn, "restores", None)
        self.fighter = (LiveFighter(conn, skills, restores, kit)
                        if skills is not None and len(skills) and restores is not None else None)

    def replace_connection(self, conn) -> None:
        """Bind a fresh login and discard state tied to the previous world session."""
        self.conn = conn
        self.state = _State()
        table = getattr(conn, "items", None)
        self.appraiser = LiveAppraiser(table) if table is not None and len(table) else None
        skills, restores = getattr(conn, "skills", None), getattr(conn, "restores", None)
        self.fighter = (LiveFighter(conn, skills, restores, self.kit)
                        if skills is not None and len(skills) and restores is not None else None)

    @property
    def is_leader(self) -> bool:
        return self.conn.me().name.casefold() == self.leader.casefold()

    def _reaction_delay(self) -> float:
        gaussian = random.gauss(self.s.reaction_mu, self.s.reaction_sigma)
        tail = random.expovariate(1 / self.s.reaction_tau) if self.s.reaction_tau > 0 else 0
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
        emote = getattr(self.conn, "emote", None)
        if emote is not None:
            emote(POSE_WAVE)
            st.busy_until = now + 1.0
        st.idle_emote_at = now + random.uniform(self.s.idle_emote_min, self.s.idle_emote_max)

    def _daily_routine(self, now: float) -> bool:
        """Run source-verifiable bag/AFK checks; stop before unsupported economy actions."""
        c, st = self.conn, self.state
        if st.next_routine_at == 0:
            st.next_routine_at = now + self.s.routine_check_every
        if now >= st.next_routine_at:
            me = c.me()
            bag_free = getattr(me, "bag_free", 0)
            bag_free = bag_free() if callable(bag_free) else bag_free
            if bag_free <= 0:
                st.routine_paused = True
                c.go_to_town()
                self.log(f"{me.name}: bag full; pausing before unsupported restock/sell routines")
            else:
                st.routine_paused = False
            st.next_routine_at = now + self._jitter_interval(self.s.routine_check_every)

        if st.next_afk_at == 0:
            st.next_afk_at = now + random.uniform(self.s.afk_every_min, self.s.afk_every_max)
        if st.afk_until and now < st.afk_until:
            return True
        if now >= st.next_afk_at:
            st.afk_until = now + random.uniform(self.s.afk_min, self.s.afk_max)
            st.next_afk_at = st.afk_until + random.uniform(self.s.afk_every_min, self.s.afk_every_max)
            self.log(f"{c.me().name}: short AFK break")
            return True
        return st.routine_paused

    def _jitter_interval(self, interval: float) -> float:
        return max(1.0, interval * random.uniform(0.85, 1.15))

    def _read_owner_commands(self, now: float) -> bool:
        if not self.s.owner_name:
            return False
        c, st = self.conn, self.state
        seen = st.seen_chat
        for at, channel, name, text in c.chat_since(seen):
            st.seen_chat = max(st.seen_chat, at)
            if name.casefold() != self.s.owner_name.casefold():
                continue
            command = parse_owner_command(text)
            st.memory.record(now, "owner", f"{channel}: {text}")
            if command == "follow":
                st.owner_follow = True
                st.owner_destination = None
                st.owner_hold_until = 0
                self.log(f"{c.me().name}: following the owner")
            elif command == "hold":
                st.owner_follow = False
                st.owner_hold_until = now + 300
            elif command == "sell":
                st.routine_paused = True
                c.go_to_town()
                self.log(f"{c.me().name}: going to town to sell/restock")
            elif command and command.startswith("town:"):
                st.owner_destination = command.split(":", 1)[1]
                c.go_to_town()
            elif command == "plan":
                share = st.activity.snapshot(now)
                self.log(f"{c.me().name}: plan: hunt/loot; activity {share}")
        return bool(st.owner_hold_until > now)

    def _party_goal_elapsed(self, now: float) -> bool:
        st = self.state
        roster = self.conn.party_roster()
        if not roster:
            st.party_started = 0.0
            return False
        if st.party_started == 0:
            st.party_started = now
            st.party_goal_minutes = random.uniform(
                self.s.party_goal_minutes_min, self.s.party_goal_minutes_max)
        return now - st.party_started >= st.party_goal_minutes * 60

    # ---------------- one decision step ----------------
    def tick(self) -> None:
        c, st = self.conn, self.state
        me = c.me()
        now = c.now()
        if self._read_owner_commands(now):
            st.activity.switch("idle", now)
            return
        if now < st.next_decision_at:
            return
        delay = self._reaction_delay()
        if now < st.busy_until:
            delay *= self.s.busy_reaction_multiplier
        st.next_decision_at = now + min(5.0, max(0.05, delay))
        if me.dead:
            if st.died_at is None:
                st.died_at = now
                st.cautious_until = now + self.s.caution_after_death
                if st.last_target_type:
                    st.grudge_type = st.last_target_type
                    st.grudge_level = st.last_target_level
                self.log(f"{me.name}: died; reviving in town in {self.s.revive_after:.0f}s")
            elif self._timer_due(now, st.died_at, self.s.revive_after, "revive"):
                c.revive()
                st.died_at = None
                st.timer_intervals.pop("revive", None)
            return
        st.died_at = None
        self._read_item_news(now)
        if self._daily_routine(now):
            return
        if self._support(now):
            return
        if self.is_leader:
            self._lead(now)
        else:
            self._follow(now)

    # ---------------- leader ----------------
    def _lead(self, now: float) -> None:
        c, st = self.conn, self.state
        st.activity.switch("hunt", now)
        if len(c.party_roster()) > 1 and self._party_goal_elapsed(now):
            st.memory.record(now, "party", "goal duration reached; leaving party")
            c.leave_party()
            st.party_started = 0.0
            self.log(f"{c.me().name}: party goal complete; leaving")
            return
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
        self._hunt(now, pick_own=True)
        if self.state.target is None:
            self._maybe_idle_emote(now)

    # ---------------- follower ----------------
    def _follow(self, now: float) -> None:
        c = self.conn
        self.state.activity.switch("follow", now)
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
            return  # out of sight; nothing safe to do without map routing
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
        players_fighting = {e.target_id for e in self._nearby(self.s.hunt_radius)
                            if e.kind == "player" and e.target_id is not None}
        current = visible.get(self.state.target)
        if current is None or current.hp <= 0 or current.id in players_fighting:
            candidates = [e for e in visible.values() if e.hp > 0
                          and e.level <= me.level + self.s.max_level_gap
                          and now - self.state.gone.get(e.id, -1e9) > 30
                          and e.id not in players_fighting]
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
        if not f.is_healer():
            return False
        done = f.act(None, self.conn.party_members(), now)
        if done:
            self.log(f"{self.conn.me().name}: {done}")
        return bool(done)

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
            if action == ACTION_MOVE and reason in ("bad path", "can't move"):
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

    def _attack(self, target, now: float) -> None:
        st = self.state
        st.fought[target.id] = now
        st.last_target_type, st.last_target_level = target.name, target.level
        st.seen_monster_types.add(target.name.casefold())
        if self.fighter is not None:
            done = self.fighter.act(target, self.conn.party_members(), now)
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
