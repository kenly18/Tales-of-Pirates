"""A first live party: one leader and up to four followers on real TopConnections.

What it does (the minimum for "a party that plays together"):

* the leader invites the configured members by name until they are in its party;
* a follower accepts invites only from its configured leader and ignores everyone else;
* followers stay near the leader and attack whatever the leader is attacking (assist);
* the leader picks the nearest monster that the server's own tables confirm is a monster,
  within a level and distance limit;
* anyone below the HP floor stops attacking; anyone dead revives in town after a pause.

Healing, buffs, potions, looting rules and the economy from the simulator are not wired
to the live protocol yet; this module is the bridge they will plug into.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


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


@dataclass
class _State:
    last_invite: dict = field(default_factory=dict)
    last_move: float = -1e9
    last_attack: float = -1e9
    target: int | None = None
    died_at: float | None = None


def _dist(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


class PartyMember:
    """Drives one connection. ``leader`` is the leader's character name; ``members`` is
    the list of names the leader should invite (only used when this bot is the leader)."""

    def __init__(self, conn, leader: str, members: list[str] | None = None,
                 settings: PartySettings | None = None, log=print):
        self.conn = conn
        self.leader = leader
        self.members = [m for m in (members or []) if m.casefold() != leader.casefold()]
        self.s = settings or PartySettings()
        self.log = log
        self.state = _State()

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
                       and e.hp > 0), None)
        if target is not None and me.hp_pct() > self.s.hp_floor_pct:
            self._attack(target, now)
            return
        if _dist(me, leader) > self.s.follow_distance and now - self.state.last_move >= self.s.move_every:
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
                          and e.level <= me.level + self.s.max_level_gap]
            if not candidates:
                self.state.target = None
                return
            current = min(candidates, key=lambda e: _dist(me, e))
        self._attack(current, now)

    def _attack(self, target, now: float) -> None:
        st = self.state
        if target.id == st.target and now - st.last_attack < self.s.attack_every:
            return
        swinging = getattr(self.conn, "swinging_at", None)
        if target.id == st.target and swinging and swinging(target.id):
            return  # still fighting it; re-sending would restart the swing
        self.conn.attack(target.id)
        if target.id != st.target:
            self.log(f"{self.conn.me().name}: attacking {target.name} ({target.id})")
        st.target, st.last_attack = target.id, now
