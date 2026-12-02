"""Measured movement for a character-selected destination.

Travel executes a destination already chosen by the character mind or safety reflex. It
keeps sending terrain-aware route requests, checks distance progress, and ends in an
explicit outcome instead of treating a movement request as an arrival.
"""
from __future__ import annotations

import math

WALKING, ARRIVED, NO_PROGRESS = "walking", "arrived", "no_progress"


class Travel:
    def __init__(self, conn, target, radius=700.0, label="", event=None,
                 progress_units=100.0, progress_seconds=20.0, max_repaths=3,
                 leg_every=3.0, max_retry_seconds=8.0):
        self.conn = conn
        self.target = (float(target[0]), float(target[1]))
        self.radius = max(0.0, float(radius))
        self.label = str(label)
        self.event = event or (lambda kind, **fields: None)
        self.progress_units = max(1.0, float(progress_units))
        self.progress_seconds = max(1.0, float(progress_seconds))
        self.max_repaths = max(0, int(max_repaths))
        self.leg_every = max(0.2, float(leg_every))
        self.max_retry_seconds = max(self.leg_every, float(max_retry_seconds))
        now = conn.now()
        me = conn.me()
        self.best = self._distance(me)
        self.best_at = now
        self.last_pos = (me.x, me.y)
        self.last_moved_at = now
        self.last_order_at = -1e9
        self.no_progress_orders = 0
        self.retry_after = self.leg_every
        self.repaths = 0
        self.started_at = now
        self.outcome = WALKING
        self.event("travel", phase="start", to=[int(self.target[0]), int(self.target[1])],
                   pos=[int(me.x), int(me.y)], remaining=int(self.best), why=self.label)

    def _distance(self, me):
        return math.hypot(me.x - self.target[0], me.y - self.target[1])

    def done(self):
        return self.outcome != WALKING

    def step(self, now=None):
        if self.done():
            return self.outcome
        now = self.conn.now() if now is None else now
        me = self.conn.me()
        remaining = self._distance(me)
        if remaining <= self.radius:
            self.outcome = ARRIVED
            self.event("travel", phase="arrived", to=[int(self.target[0]), int(self.target[1])],
                       pos=[int(me.x), int(me.y)], remaining=int(remaining), repaths=self.repaths,
                       seconds=round(now - self.started_at, 1), why=self.label)
            return self.outcome
        if remaining < self.best - self.progress_units:
            self.best, self.best_at = remaining, now
        if math.hypot(me.x - self.last_pos[0], me.y - self.last_pos[1]) > 20:
            self.last_pos = (me.x, me.y)
            self.last_moved_at = now
            self.no_progress_orders = 0
            self.retry_after = self.leg_every
        if now - self.best_at >= self.progress_seconds:
            if self.repaths >= self.max_repaths:
                self.outcome = NO_PROGRESS
                self.event("travel", phase="no_progress", to=[int(self.target[0]), int(self.target[1])],
                           pos=[int(me.x), int(me.y)], remaining=int(remaining), repaths=self.repaths,
                           seconds=round(now - self.started_at, 1), why=self.label)
                return self.outcome
            self.repaths += 1
            self.best_at = now
            self.last_order_at = -1e9
            self.no_progress_orders = 0
            self.retry_after = self.leg_every
            self.event("travel", phase="repath", pos=[int(me.x), int(me.y)],
                       remaining=int(remaining), repaths=self.repaths, why=self.label)
        first_order = self.last_order_at < -1e8
        stopped = first_order or now - self.last_moved_at >= self.leg_every
        due = first_order or now - self.last_order_at >= self.retry_after
        if due and stopped:
            if self.last_order_at > -1e8:
                self.no_progress_orders += 1
                self.retry_after = min(self.max_retry_seconds,
                                       self.leg_every * (2 ** self.no_progress_orders))
            accepted = bool(self.conn.move_to(*self.target))
            self.last_order_at = now
            if not accepted:
                self.retry_after = min(self.max_retry_seconds, max(self.retry_after, 2 * self.leg_every))
            self.event("travel", phase="leg", pos=[int(me.x), int(me.y)],
                       remaining=int(remaining), accepted=accepted,
                       retry_in=round(self.retry_after, 1), why=self.label)
        return self.outcome

