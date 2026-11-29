"""How the bots find each other: parties, friends, and who needs what.

Real players form parties by asking around ("LF party, level 9 Herbalist") and inviting
people whose level and class fit. The society does the same for the bots, every 15
seconds, with in-game invites that each bot accepts or turns down by its personality:

  - Bot-led parties with room invite players near their level, preferring the roles
    they lack (a tank, a healer).
  - Bots still looking group up: the most sociable one invites the others.
  - A bot leaves a party whose levels have drifted too far apart.
  - Your loyal bot friends accept your invites; the others play their own game.

It also knows what players need (missing quest items, gear upgrades), which is the
demand that sets prices at the stalls.
"""
from __future__ import annotations

from . import catalog as K
from collections import Counter

from .items import better_for


class Society:
    def __init__(self, players, you=None, log=None, max_party=5):
        self.max_party = max_party
        self.players = [p for p in players if not p.stand_in]
        self.you = you                                    # the Player playing you, if any
        self.everyone = self.players + ([you] if you else [])
        for p in self.everyone:
            p.society = self
        self.log = log or (lambda t, s: None)
        self.next_match = 0.0
        self.asked_at: dict[int, float] = {}
        self._now = 0.0
        self._demand_cache = (None, Counter())

    def _me(self, p):
        return p.conn.me()

    def by_id(self, pid):
        return next((p for p in self.everyone if p.id == pid), None)

    def party_players(self, p) -> list:
        me = self._me(p)
        if me.party_id is None:
            return []
        return [self._me(o) for o in self.everyone if o is not p and self._me(o).party_id == me.party_id]

    def demand(self, exclude=None) -> Counter:
        """How many players need each item: missing quest items, and gear that would be an upgrade."""
        key = (self._now, id(exclude))
        if self._demand_cache[0] == key:
            return self._demand_cache[1]
        need = Counter()
        gear = [n for n, it in K.ITEMS.items() if it.kind in ("weapon", "armor")]
        for o in self.everyone:
            if o is exclude:
                continue
            om = self._me(o)
            for item, n in o.items.quest_needs(om).items():
                need[item] += 1
            for name in gear:
                if better_for(om.job, om.level, om.equipment, name, ahead=3):
                    need[name] += 1
        self._demand_cache = (key, need)
        return need

    def party_town_need(self, leader) -> tuple[float, str]:
        best = (0.0, "")
        for o in self.players:
            if o is not leader and self._me(o).party_id == self._me(leader).party_id and self._me(o).party_id:
                n, why = o.town_need(self._me(o))
                if n >= 0.9 and n > best[0]:
                    best = (n, f"{o.name} is {why}")
        return best

    def crowd(self, area, exclude_party) -> int:
        from .player import area_of
        return sum(1 for o in self.everyone if area_of(self._me(o)) == area and self._me(o).party_id != exclude_party)

    # ---------------- every second ----------------
    def step(self, t):
        self._now = t
        for p in self.players:
            me = self._me(p)
            for inviter in p.conn.invites():
                if self.wants_to_join(p, me, inviter):
                    if p.conn.accept_invite(inviter):
                        p.activity, p.next_think = "follow", t
                        host = self.by_id(inviter)
                        p.say(t, "party", "Hi! Count me in." if host is not self.you else "On my way!", key="join", every=60)
        if t < self.next_match:
            return
        self.next_match = t + 15
        self._maintain(t)
        self._match(t)

    def wants_to_join(self, p, me, inviter_id) -> bool:
        if me.party_id is not None or me.dead or p.questing:
            return False
        host = self.by_id(inviter_id)
        if host is None:
            return False
        if host is self.you:
            return p.p.loyalty >= 0.5
        if p.p.sociability < 0.3:
            return False
        return abs(self._me(host).level - me.level) <= 6

    def _maintain(self, t):
        for p in self.players:
            me = self._me(p)
            if me.party_id is None or me.party_leader_id == me.id:
                continue
            leader = self.by_id(me.party_leader_id)
            if leader is self.you:
                if p.p.loyalty < 0.3:
                    p.conn.leave_party()
                continue
            if leader is not None and abs(self._me(leader).level - me.level) > 8:
                p.say(t, "party", "Thanks all, I'm off to find a spot for my level.", key="leave", every=600)
                p.conn.leave_party()
                p.activity, p.next_think = "idle", t

    def _match(self, t):
        solo = []
        for p in self.players:
            me = self._me(p)
            if me.party_id is None and not me.dead and me.level >= 3 and p.p.sociability >= 0.3 \
                    and p.activity not in ("town",):
                solo.append((p, me))
        for p, me in solo:
            if self.asked_at.get(p.id, -1e9) < t - 300:
                self.asked_at[p.id] = t
                where = f", {p.area}" if p.area else ""
                p.say(t, "world", f"LF party, lv {me.level} {me.job}{where}", key="lfg", every=300)
        leaders = {}
        for p in self.players:
            me = self._me(p)
            if me.party_id is not None and me.party_leader_id == me.id:
                leaders[p] = me
        for leader, lm in leaders.items():
            have = [self._me(o) for o in self.everyone if self._me(o).party_id == lm.party_id]
            room = self.max_party - len(have)
            roles = {K.ROLE_OF_JOB.get(m.job, "melee") for m in have}
            options = sorted([(p, me) for p, me in solo if abs(me.level - lm.level) <= 5],
                             key=lambda pm: (self._role_gap(pm[1], roles), abs(pm[1].level - lm.level)))
            for p, me in options[:max(0, room)]:
                leader.conn.invite(me.id)
            solo = [pm for pm in solo if pm not in options[:max(0, room)]]
        while len(solo) >= 2:
            starter, sm = max(solo, key=lambda pm: pm[0].p.sociability)
            group = [pm for pm in solo if pm[0] is not starter and abs(pm[1].level - sm.level) <= 5][:self.max_party - 1]
            if not group:
                solo.remove((starter, sm))
                continue
            for p, me in group:
                starter.conn.invite(me.id)
            starter.say(t, "world", f"Forming a party for {starter.area or 'hunting'}, lv {sm.level}", key="form", every=300)
            solo = [pm for pm in solo if pm is not (starter, sm) and pm not in group and pm[0] is not starter]

    @staticmethod
    def _role_gap(me, roles) -> int:
        role = K.ROLE_OF_JOB.get(me.job, "melee")
        if role == "healer" and "healer" not in roles:
            return 0
        if role == "tank" and "tank" not in roles:
            return 0
        return 1 if role not in roles else 2
