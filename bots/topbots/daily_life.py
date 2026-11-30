"""Daily play schedules for live bots (enhancements C1/C2).

Schedules are local-time planning only. Nothing here logs in or touches a connection;
the runner owns credentials and decides when to connect.

Why it looks like this (review, 2026-11-29): the first version gave every bot the same
fixed window (18:00 sharp, weekdays only for "evening") and the same session length
every day, so a whole party logged in and out in the same second, every day. Bot
detection work (Kang et al.) uses exactly that regularity. Now:

* each day is drawn from its own seed (seed + date), so start time, length and days
  off change from day to day, but a given day is reproducible for debugging;
* session lengths are long-tailed (lognormal, plus a few quick check-ins), from 15
  minutes to 6 hours, and weekends run longer;
* party members join the leader's session a little late, sometimes leave early and
  sometimes skip a night, so logins are staggered like friends meeting up.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo

PROFILES = ("evening", "weekend", "night_owl")
MIN_SESSION = timedelta(minutes=15)
MAX_SESSION = timedelta(hours=6)


@dataclass(frozen=True)
class Session:
    start: datetime
    end: datetime

    def contains(self, moment: datetime) -> bool:
        return self.start <= moment < self.end

    @property
    def minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60


def _at(day: date, minutes: float, tz: tzinfo | None) -> datetime:
    """Local time ``minutes`` after midnight of ``day`` (may roll into the next day)."""
    return datetime.combine(day, time(0, 0), tzinfo=tz) + timedelta(minutes=minutes)


def _length(rng: random.Random, weekend: bool) -> timedelta:
    if rng.random() < 0.12:                                  # "just checking in"
        minutes = rng.uniform(15, 40)
    else:
        minutes = rng.lognormvariate(math.log(110), 0.6) * (1.3 if weekend else 1.0)
    return max(MIN_SESSION, min(MAX_SESSION, timedelta(minutes=minutes)))


@dataclass
class PlaySchedule:
    profile: str = "evening"
    always_on: bool = False
    seed: str = ""

    def __post_init__(self):
        if self.profile not in PROFILES:
            raise ValueError("schedule profile must be evening, weekend, or night_owl")

    def _rng(self, day: date, salt: str = "") -> random.Random:
        return random.Random(f"{self.seed}:{self.profile}:{day.isoformat()}{salt}")

    def sessions_on(self, day: date, tz: tzinfo | None = None) -> list[Session]:
        """The sessions that start on ``day`` (a night session may end the next day)."""
        rng = self._rng(day)
        weekend = day.weekday() >= 5
        if self.profile == "evening":
            plays, start = (0.70, rng.uniform(11 * 60, 21 * 60)) if weekend else (0.85, rng.uniform(17.5 * 60, 20.5 * 60))
        elif self.profile == "weekend":
            plays, start = (0.90, rng.uniform(10 * 60, 20 * 60)) if weekend else (0.25, rng.uniform(19 * 60, 21.5 * 60))
        else:                                                # night_owl: 21:30 to 00:30
            plays, start = 0.85, rng.uniform(21.5 * 60, 24.5 * 60)
        if rng.random() >= plays:
            return []                                        # a day off
        first = Session(_at(day, start, tz), _at(day, start, tz) + _length(rng, weekend))
        sessions = [first]
        if weekend and rng.random() < 0.30:                  # back again later in the day
            again = first.end + timedelta(minutes=rng.uniform(60, 240))
            if again.date() == day and again.hour < 23:
                sessions.append(Session(again, again + _length(rng, False) * 0.6))
        return sessions

    def session_at(self, moment: datetime) -> Session | None:
        if self.always_on:
            return Session(moment, moment + MAX_SESSION)
        day = moment.date()
        for d in (day - timedelta(days=1), day):             # yesterday's night may still run
            for s in self.sessions_on(d, moment.tzinfo):
                if s.contains(moment):
                    return s
        return None

    def next_session(self, moment: datetime, days: int = 8) -> Session | None:
        """The session running now, or the next one to start within ``days``."""
        current = self.session_at(moment)
        if current is not None:
            return current
        for offset in range(days + 1):
            for s in self.sessions_on(moment.date() + timedelta(days=offset), moment.tzinfo):
                if s.start > moment:
                    return s
        return None

    def active_at(self, moment: datetime) -> bool:
        return self.session_at(moment) is not None

    def session_bounds(self, moment: datetime) -> tuple[datetime, datetime]:
        """The session running at ``moment``; outside one, a fresh session from now."""
        current = self.session_at(moment)
        if current is not None:
            return current.start, current.end
        rng = self._rng(moment.date(), salt=":adhoc")
        return moment, moment + _length(rng, moment.weekday() >= 5)

    def afk_bounds(self) -> tuple[float, float]:
        return (5 * 60, 20 * 60)


def member_session(leader: Session, member: str, seed: str = "") -> Session | None:
    """A party member's part of the leader's session: joins 0-45 min late, leaves with
    the leader or up to an hour early, and skips about one night in ten."""
    rng = random.Random(f"{seed}:{member}:{leader.start.isoformat()}")
    if rng.random() < 0.10:
        return None
    start = leader.start + timedelta(minutes=rng.uniform(0, 45))
    end = leader.end - (timedelta(minutes=rng.uniform(5, 60)) if rng.random() < 0.35 else
                        timedelta(seconds=rng.uniform(0, 90)))
    if end - start < MIN_SESSION:
        return None
    return Session(start, end)


def party_plan(schedule: PlaySchedule, leader: str, members: list[str],
               moment: datetime) -> dict[str, Session | None]:
    """Who should be online at ``moment``: each character's current session, or None."""
    lead = schedule.session_at(moment)
    plan: dict[str, Session | None] = {}
    for name in members:
        if lead is None:
            plan[name] = None
        elif name.casefold() == leader.casefold() or schedule.always_on:
            plan[name] = lead
        else:
            mine = member_session(lead, name, schedule.seed)
            plan[name] = mine if mine is not None and mine.contains(moment) else None
    return plan
