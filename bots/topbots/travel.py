"""One walk, from start to an outcome (AI-BOT-BUILD-SPEC 4.2, WP-1.3).

`move_to()` sends only the first leg of a long route (adapter_top.py: "on a long trip it
returns the first leg and the bot re-plans as it goes"). A `Travel` keeps sending legs
until the character is within the radius of its target, and measures progress: the
straight-line distance left must fall by `progress_units` every `progress_seconds`. If it
doesn't, it re-paths from where it stands, up to `max_repaths` times, then ends in
`no_progress`. Its outcome is "arrived" or "no_progress", never "started".

Choosing where to go is never done here: the target comes from the character's AI (or
the safety reflex). The route between the two points is the only thing decided here
(BUILD-SPEC 1.2, M1).
"""
from __future__ import annotations

import math

WALKING, ARRIVED, NO_PROGRESS = "walking", "arrived", "no_progress"


class Travel:
    def __init__(self, conn, target: tuple[float, float], radius: float = 700.0, label: str = "",
                 event=None, progress_units: float = 100.0, progress_seconds: float = 20.0,
                 max_repaths: int = 3, leg_every: float = 2.0, log_every: float = 10.0):
        self.conn = conn
        self.target = (float(target[0]), float(target[1]))
        self.radius = float(radius)
        self.label = label
        self.event = event or (lambda kind, **fields: None)
        self.progress_units = progress_units
        self.progress_seconds = progress_seconds
        self.max_repaths = max_repaths
        self.leg_every = leg_every
        self.log_every = log_every
        me = conn.me()
        now = conn.now()
        self.start = (me.x, me.y)
        self.best = self._remaining(me)
        self.best_at = now
        self.repaths = 0
        self.last_leg_at = -1e9
        self.last_pos = (me.x, me.y)
        self.last_moved_at = now
        self.last_log_at = -1e9
        self.outcome = WALKING
        self.started_at = now
        self.event("travel", phase="start", to=[int(self.target[0]), int(self.target[1])],
                   pos=[int(me.x), int(me.y)], remaining=int(self.best), why=label)

    def _remaining(self, me) -> float:
        return math.hypot(me.x - self.target[0], me.y - self.target[1])

    def done(self) -> bool:
        return self.outcome != WALKING

    def step(self, now: float | None = None) -> str:
        """Advance the walk; returns "walking", "arrived" or "no_progress"."""
        if self.outcome != WALKING:
            return self.outcome
        now = self.conn.now() if now is None else now
        me = self.conn.me()
        left = self._remaining(me)
        if left <= self.radius:
            self.outcome = ARRIVED
            self.event("travel", phase="arrived", to=[int(self.target[0]), int(self.target[1])],
                       pos=[int(me.x), int(me.y)], remaining=int(left), repaths=self.repaths,
                       seconds=round(now - self.started_at, 1), why=self.label)
            return self.outcome
        if left < self.best - self.progress_units:
            self.best, self.best_at = left, now
        if math.hypot(me.x - self.last_pos[0], me.y - self.last_pos[1]) > 20:
            self.last_pos, self.last_moved_at = (me.x, me.y), now
        if now - self.best_at > self.progress_seconds:
            if self.repaths >= self.max_repaths:
                self.outcome = NO_PROGRESS
                self.event("travel", phase="no_progress", to=[int(self.target[0]), int(self.target[1])],
                           pos=[int(me.x), int(me.y)], remaining=int(left), repaths=self.repaths,
                           seconds=round(now - self.started_at, 1), why=self.label)
                return self.outcome
            self.repaths += 1
            self.best_at = now
            self.last_leg_at = -1e9
            self.event("travel", phase="repath", pos=[int(me.x), int(me.y)], remaining=int(left),
                       repaths=self.repaths, why=self.label)
        # Send the next leg when the last one is done (no movement for a while) or old.
        stalled = now - self.last_moved_at >= self.leg_every
        if now - self.last_leg_at >= self.leg_every and (stalled or now - self.last_leg_at >= 3 * self.leg_every):
            self.conn.move_to(*self.target)
            self.last_leg_at = now
            if now - self.last_log_at >= self.log_every:
                self.last_log_at = now
                self.event("travel", phase="leg", pos=[int(me.x), int(me.y)], remaining=int(left),
                           why=self.label)
        return self.outcome
