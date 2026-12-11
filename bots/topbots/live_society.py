"""How live characters find each other and play together (the Society layer).

There is no configured leader. Characters that want company look for it; whoever starts a
group invites people whose level, role and history fit, and each invitee's own mind accepts
or turns it down (live_character.LiveCharacter._handle_invites). The game needs one member
to hold the invite right, so the starter becomes the in-game leader, but the party decides
together:

* **Shared plan.** Every member votes on hunting areas with its own mind (`Mind.vote`); the
  plan takes the area with the best total that is safe for the *weakest* member. It changes
  when the area goes quiet, when the party clearly prefers somewhere else, or after a while,
  and a member says so in chat.
* **Working together.** Members hunt the same area, each picks its own targets, everyone
  covers whoever is attacked, and healers watch the group (live_character).
* **Parties end.** Each member leaves when its mind has had enough (time, level gap, an
  intent), so parties last tens of minutes to a couple of hours, like people's do.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .class_guides import HEALER_CLASSES
from .live_character import hunting_areas

MAX_PARTY = 5
LEVEL_GAP = 5
PLAN_MIN_STAY = 300.0     # seconds a party keeps its spot unless it is quiet
PLAN_MARGIN = 2.0         # per member: how much better a rival spot must vote
QUIET_PARTY_SPOT = 30.0   # seconds with nothing to hit before a party moves on
EMPTY_SPOT_AVOID = 300.0  # how long an emptied spot is left alone afterwards
# How often a party re-votes its spot. Every member scores every spot in its level window,
# so a vote is the costliest thing the runner does: at once a second for 50 characters it was
# 624 ms of every runner round (2026-12-10 profile), and the whole world slowed down with it.
# A new party (no spot yet) votes at once; a quiet spot is noticed within this many seconds.
PLAN_EVERY = 10.0
HEALER_BONUS = 0.5        # how much a party without a healer prefers inviting one
VOTES_KEPT = 10           # best-voted spots kept for the log and the Control Room (was all 300+)
LEADER_VOTE = 2.0         # a set party's leader's vote counts this many times
BOOKED_RADIUS = 5000      # a spot this close to another party's spot is theirs


def heading_for(ch) -> str | None:
    """The class a character is or is heading for (its career's second class, else first)."""
    f = getattr(ch, "heading_for", None)
    try:
        return f() if callable(f) else None
    except Exception:
        return None


def fits_party(members, guest) -> bool:
    """Owner 2026-12-10: never two Champions in one party ("will slow them down")."""
    return not (heading_for(guest) == "Champion"
                and any(heading_for(m) == "Champion" for m in members))


def healer_bonus(members, guest) -> float:
    """A party with no Cleric, Seal Master or Herbalist yet prefers one."""
    if heading_for(guest) not in HEALER_CLASSES:
        return 0.0
    return 0.0 if any(heading_for(m) in HEALER_CLASSES for m in members) else HEALER_BONUS


@dataclass
class PartyPlan:
    members: frozenset
    formed_at: float
    spot: str | None = None
    since: float = 0.0
    votes: dict = field(default_factory=dict)
    reviewed_at: float = -1e9


class Society:
    def __init__(self, log=print, events=None, rng: random.Random | None = None, every=(1.0, 1.0)):
        self.log = log
        self.events = events
        self.rng = rng or random.Random()
        self.every = every
        self.characters: dict[str, object] = {}      # casefolded name -> LiveCharacter
        self.plans: dict[frozenset, PartyPlan] = {}
        self.next_step = 0.0
        self.invited_at: dict[tuple, float] = {}
        self._areas: dict[str, list] = {}

    # ---------------- membership ----------------
    def join(self, ch) -> None:
        self.characters[ch.name.casefold()] = ch

    def leave(self, ch) -> None:
        self.characters.pop(ch.name.casefold(), None)

    def online(self) -> list:
        out = []
        for ch in self.characters.values():
            try:
                ch.conn.me()
            except Exception:
                continue
            if getattr(ch, "offline", False):
                continue
            out.append(ch)
        return out

    def member_info(self, name: str) -> dict | None:
        ch = self.characters.get(name.casefold())
        if ch is None or getattr(ch, "offline", False):
            return None
        try:
            me = ch.conn.me()
        except Exception:
            return None
        return {"level": me.level, "hp_pct": me.hp_pct(), "job": me.job,
                "activity": ch.decision.activity if ch.decision else ""}

    def areas_for(self, map_name: str, catalog, walkable) -> list:
        if map_name not in self._areas:
            self._areas[map_name] = hunting_areas(catalog, map_name, walkable)
        return self._areas[map_name]

    def party_key(self, ch) -> frozenset | None:
        roster = ch.conn.party_roster()
        return frozenset(n.casefold() for n in roster) if roster else None

    def plan_for(self, ch) -> PartyPlan | None:
        key = self.party_key(ch)
        return self.plans.get(key) if key else None

    # ---------------- frequent shared-world review ----------------
    def step(self, now: float) -> None:
        if now < self.next_step:
            return
        self.next_step = now + self.rng.uniform(*self.every)
        chars = self.online()
        self._plan_parties(now, chars)
        self._match(now, chars)

    def _plan_parties(self, now: float, chars: list) -> None:
        groups: dict[frozenset, list] = {}
        for ch in chars:
            key = self.party_key(ch)
            if key:
                groups.setdefault(key, []).append(ch)
        for key in [k for k in self.plans if k not in groups]:
            del self.plans[key]
        for key, members in groups.items():
            plan = self.plans.get(key)
            if plan is None:
                plan = self.plans[key] = PartyPlan(members=key, formed_at=now)
            if plan.spot is not None and now - plan.reviewed_at < PLAN_EVERY:
                continue
            plan.reviewed_at = now
            totals: dict[str, float] = {}
            ordered = None                            # the owner's order for one of the members
            leader = next((ch.acting_leader() for ch in members
                           if callable(getattr(ch, "acting_leader", None)) and getattr(ch, "party_members", None)),
                          None)
            for ch in members:
                sit = ch.situation(now)
                sit.party_spot = None                 # vote freely, not for the current plan
                weight = LEADER_VOTE if leader is not None and ch.name.casefold() == leader else 1.0
                for spot, score in ch.mind.vote(sit).items():
                    totals[spot] = totals.get(spot, 0.0) + weight * score
                owner_spot = ch.mind.owner_spot(sit)[0] if hasattr(ch.mind, "owner_spot") else None
                if owner_spot is not None and ordered is None:
                    ordered = owner_spot.key
            # A spot any member found no way to is out of the vote (live run 2026-12-10: one
            # member's "can't get there" was outvoted by four others, and the whole party stood
            # at a dead end, giving up and re-voting the same spot every 40 s).
            blocked = {spot for ch in members
                       for spot, until in getattr(ch.mind, "unreachable", {}).items() if until > now}
            for spot in blocked:
                totals.pop(spot, None)
            no_way = plan.spot is not None and plan.spot in blocked
            # Owner 2026-12-10: two parties never share a field. Spots near another party's
            # spot are taken (unless nothing else is left).
            booked = self._booked_near(key, members)
            if booked and set(totals) - booked:
                for spot in booked:
                    if spot != plan.spot:
                        totals.pop(spot, None)
            if not totals:
                continue
            quiet = any(ch.area_key == plan.spot and ch.area_quiet_since is not None
                        and now - ch.area_quiet_since > QUIET_PARTY_SPOT for ch in members)
            if quiet and plan.spot is not None:
                # Live run 2026-12-09: when a party's spot went quiet the vote picked the same
                # spot again, so five bots stood at an empty spawn waiting (idle 30-72% of the
                # time, never with a monster in sight). The emptied spot is left for a while.
                for ch in members:
                    crowded = getattr(ch.mind, "crowded", None)
                    if crowded is not None:
                        crowded[plan.spot] = now + EMPTY_SPOT_AVOID
                totals.pop(plan.spot, None)
                if not totals:
                    continue
            best = max(totals, key=totals.get)
            if ordered is not None:
                best = ordered                        # the owner's order beats the vote
            stale = plan.spot is not None and now - plan.since > self.rng.uniform(900, 1500)
            # Live run 2026-12-05: 167 party plan changes in 28 minutes (one a minute per party),
            # each a walk to a new spot. A party now stays at least PLAN_MIN_STAY seconds unless
            # the spot is quiet, and a rival must win by a clear margin.
            settled = plan.spot is not None and now - plan.since < PLAN_MIN_STAY
            clearly_better = plan.spot is None or (
                not settled and totals[best] > totals.get(plan.spot, -1e9) + PLAN_MARGIN * len(members))
            if best != plan.spot and (clearly_better or quiet or stale or no_way or ordered is not None):
                old = plan.spot
                top = sorted(totals.items(), key=lambda kv: -kv[1])[:VOTES_KEPT]
                plan.spot, plan.since, plan.votes = best, now, {k: round(v, 2) for k, v in top}
                speaker = next((c for c in members if leader is not None and c.name.casefold() == leader), None) \
                    or max(members, key=lambda c: c.profile.chattiness + self.rng.random() * 0.5)
                monster = next((a["monster"] for a in speaker.areas() if a["key"] == best), best)
                if old is not None:
                    speaker._line(now, f"lets try the {monster.lower()}s", f"{monster.lower()}s?",
                                  "this spot is dead, moving", every=30)
                why = "the owner's order" if ordered is not None else "first plan" if old is None \
                    else "no way there" if no_way else "area quiet" if quiet \
                    else "been here a while" if stale else "the party prefers it"
                self.log(f"party {', '.join(sorted(key))}: hunting {best} ({why})")
                if self.events is not None:
                    for ch in members:
                        self.events.log(ch.name, "party_plan", spot=best, previous=old, reason=why,
                                        votes=plan.votes)
                for ch in members:
                    ch.next_think = now              # everyone reconsiders with the new plan

    def _booked_near(self, key, members) -> set:
        """Spots within BOOKED_RADIUS of where other parties are hunting now."""
        others = [p.spot for k, p in self.plans.items() if k != key and p.spot]
        if not others or not members:
            return set()
        try:
            areas = {a["key"]: (a["x"], a["y"]) for a in members[0].areas()}
        except Exception:
            return set()
        spots = [areas[s] for s in others if s in areas]
        return {k for k, (x, y) in areas.items()
                if any(math.hypot(x - sx, y - sy) <= BOOKED_RADIUS for sx, sy in spots)}

    def spot_unreachable(self, ch, spot: str, now: float) -> None:
        """A member found no way to the party's spot: vote again now, without it."""
        plan = self.plan_for(ch)
        if plan is not None:
            plan.reviewed_at = -1e9
            self.next_step = min(self.next_step, now)

    def _match(self, now: float, chars: list) -> None:
        """Looking for group: fill parties that have room, or start one."""
        def solo_and_looking(ch) -> bool:
            d = ch.decision
            if ch.conn.party_roster() or d is None or not d.wants_party:
                return False
            if d.activity in ("hunt", "explore", "socialize"):
                return True
            if d.activity == "rest":
                sit = ch.situation(now)
                low = min(sit.hp_pct, sit.sp_pct if sit.sp_pct > 0 else 100)
                return not sit.threats and low >= ch.profile.rested_at
            return False

        looking = [ch for ch in chars if solo_and_looking(ch) and not getattr(ch, "party_members", None)]
        if not looking:
            return
        for ch in looking:
            ch._line(now, f"lf party lv {ch.conn.me().level}", "anyone want to group?", "lfg", every=300)

        # Parties with room whose in-game leader is one of ours invite the best fit.
        for key, plan in self.plans.items():
            if len(key) >= MAX_PARTY:
                continue
            members = [c for c in chars if self.party_key(c) == key]
            host = next((c for c in members if c.conn.party_leader()
                         and c.conn.party_leader().casefold() == c.name.casefold()), None)
            if host is None or getattr(host, "party_members", None):
                continue                                # a set party takes no strangers
            levels = [c.conn.me().level for c in members]
            # Within LEVEL_GAP of everyone already in it, so the party's spread never grows past
            # it (live run 2026-12-09: chained invites made a level 9-17 party that hunted
            # level-9 Clams for its weakest member while the 17s got almost nothing).
            fit = [c for c in looking if max(levels) - LEVEL_GAP <= c.conn.me().level <= min(levels) + LEVEL_GAP
                   and fits_party(members, c)]
            if not fit:
                continue
            pick = max(fit, key=lambda c: host.mind.memory.person(c.name).liking()
                       + healer_bonus(members, c) + self.rng.random() * 0.3)
            if self._invite(host, pick, now):
                looking.remove(pick)

        # Nobody to join: the most sociable one starts a group with one or two others.
        while len(looking) >= 2:
            starter = max(looking, key=lambda c: c.profile.social + self.rng.random() * 0.2)
            lv = starter.conn.me().level
            others = sorted((c for c in looking if c is not starter and abs(c.conn.me().level - lv) <= LEVEL_GAP
                             and fits_party([starter], c)),
                            key=lambda c: (-(starter.mind.memory.person(c.name).liking()
                                             + healer_bonus([starter], c)),
                                           abs(c.conn.me().level - lv), self.rng.random()))
            if not others:
                looking.remove(starter)
                continue
            group = [lv]
            chosen = [starter]
            for other in others[:self.rng.choice((1, 2))]:
                olv = other.conn.me().level
                if max(group + [olv]) - min(group + [olv]) > LEVEL_GAP or not fits_party(chosen, other):
                    continue
                self._invite(starter, other, now)
                group.append(olv)
                chosen.append(other)
                looking.remove(other)
            looking.remove(starter)

    def _invite(self, host, guest, now: float) -> bool:
        # Recheck after the online snapshot: a connection can drop before the send.
        if getattr(host, "offline", False) or getattr(guest, "offline", False):
            if self.events is not None:
                self.events.log(host.name, "invite_skipped_offline", guest=guest.name)
            return False
        try:
            host.conn.me()
            guest.conn.me()
        except Exception:
            if self.events is not None:
                self.events.log(host.name, "invite_skipped_offline", guest=guest.name)
            return False
        pair = (host.name.casefold(), guest.name.casefold())
        if now - self.invited_at.get(pair, -1e9) < 120:
            return False
        self.invited_at[pair] = now
        if host.conn.invite_name(guest.name):
            self.log(f"{host.name}: invited {guest.name}")
            if self.events is not None:
                self.events.log(host.name, "invite_sent", guest=guest.name)
            return True
        return False


def party_spread(chars: list) -> float:
    """Average distance between members of each party (for status and tests)."""
    total, n = 0.0, 0
    for a in chars:
        for b in chars:
            if a is not b:
                total += math.hypot(a.conn.me().x - b.conn.me().x, a.conn.me().y - b.conn.me().y)
                n += 1
    return total / n if n else 0.0
