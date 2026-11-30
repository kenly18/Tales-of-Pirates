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

from .adapter_top import ACTION_MOVE
from .live_items import LiveAppraiser
from .live_kit import KitSettings, LiveFighter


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

    # ---------------- one decision step ----------------
    def tick(self) -> None:
        c, st = self.conn, self.state
        me = c.me()
        now = c.now()
        if me.dead:
            if st.died_at is None:
                st.died_at = now
                self.log(f"{me.name}: died; reviving in town in {self.s.revive_after:.0f}s")
            elif now - st.died_at >= self.s.revive_after:
                c.revive()
                st.died_at = None
            return
        st.died_at = None
        self._read_item_news(now)
        if self._support(now):
            return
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
            if now - st.last_invite.get(name, -1e9) >= self.s.invite_every:
                if c.invite_name(name):
                    self.log(f"{c.me().name}: invited {name}")
                st.last_invite[name] = now
        if not self._in_fight() and self._loot(now):
            return
        self._hunt(now, pick_own=True)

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
            return  # out of sight; nothing safe to do without map routing
        me = c.me()
        # Assist: the leader's current target, as reported by its skill notifications.
        target = c.nearby(self.s.hunt_radius * 2)
        target = next((e for e in target if e.id == leader.target_id and e.kind != "player"
                       and e.hp > 0 and now - self.state.gone.get(e.id, -1e9) > 30), None)
        if target is not None and me.hp_pct() > self.s.hp_floor_pct:
            self._attack(target, now)
            return
        if leader.target_id:
            self.state.fought[leader.target_id] = now   # the leader's kills drop for the party too
        if self._loot(now):
            return
        if (_dist(me, leader) > self.s.follow_distance
                and now - self.state.last_move >= self.s.move_every
                and now >= self.state.move_retry_after):
            angle = random.uniform(0, 2 * math.pi)
            r = self.s.follow_distance * 0.4
            c.move_to(leader.x + r * math.cos(angle), leader.y + r * math.sin(angle))
            self.state.last_move = now

    # ---------------- shared ----------------
    def _hunt(self, now: float, pick_own: bool) -> None:
        c, me = self.conn, self.conn.me()
        if me.hp_pct() <= self.s.hp_floor_pct:
            return
        visible = {e.id: e for e in c.nearby(self.s.hunt_radius)}
        current = visible.get(self.state.target)
        if current is None or current.hp <= 0:
            candidates = [e for e in visible.values() if e.kind == "monster" and e.hp > 0
                          and e.level <= me.level + self.s.max_level_gap
                          and now - self.state.gone.get(e.id, -1e9) > 30]
            if not candidates:
                self.state.target = None
                return
            current = min(candidates, key=lambda e: _dist(me, e))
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
        target = next((e for e in self.conn.nearby(self.s.hunt_radius * 2) if e.id == self.state.target), None)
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
        drops = [e for e in c.nearby(s.loot_radius) if e.kind == "item"
                 and getattr(e, "appear", None) == 0 and getattr(e, "source_id", None) in recent
                 and e.id not in st.loot_skip and st.loot_tries.get(e.id, 0) < s.loot_tries]
        if self.appraiser and getattr(me, "bag_known", False):
            drops = [e for e in drops if self.appraiser.worth_picking(e.item_id, me)]
        if not drops:
            return False
        item = min(drops, key=lambda e: _dist(me, e))
        if now - st.last_pick < s.loot_every:
            return True
        st.last_pick = now
        if c.pick_up(item.id):
            st.loot_tries[item.id] = st.loot_tries.get(item.id, 0) + 1
        elif now - st.last_move >= s.move_every and now >= st.move_retry_after:
            c.move_to(item.x, item.y)
            st.last_move = now
        return True

    def _attack(self, target, now: float) -> None:
        st = self.state
        st.fought[target.id] = now
        if self.fighter is not None:
            done = self.fighter.act(target, self.conn.party_members(), now)
            if done:
                self.log(f"{self.conn.me().name}: {done}")
                # A skill ends the running attack; pick the basic attack up again in ~1 s.
                st.target, st.last_attack = target.id, now - self.s.attack_every + 1.0
                return
        if target.id == st.target and now - st.last_attack < self.s.attack_every:
            return
        swinging = getattr(self.conn, "swinging_at", None)
        if target.id == st.target and swinging and swinging(target.id):
            return  # still fighting it; re-sending would restart the swing
        self.conn.attack(target.id)
        if target.id != st.target:
            self.log(f"{self.conn.me().name}: attacking {target.name} ({target.id})")
        st.target, st.last_attack = target.id, now
