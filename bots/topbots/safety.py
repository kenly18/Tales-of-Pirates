"""Fast, measured survival reflex; it never chooses the character's normal goals."""
from __future__ import annotations

import math
from collections import deque

from .travel import ARRIVED, NO_PROGRESS, Travel

HARD_FLOOR_PCT = 15.0
BURST_POINTS = 20.0
BURST_SECONDS = 5.0
HEAL_CHECK = 3.0
MOVE_CHECK = 4.0
ESCAPE_QUIET = 5.0
CRITICAL_PCT = 5.0
EPISODE_LIMIT = 120.0


class SafetyReflex:
    """Interrupt combat when needed; report success only after observing its result."""

    def __init__(self, conn, name, event, town_point=None, restores=None):
        self.conn = conn
        self.name = name
        self.event = event
        self.town_point = town_point or (lambda: None)
        self.restores = restores if restores is not None else getattr(conn, "restores", None)
        self.history = deque(maxlen=40)
        self.episode = None
        self.failed = False
        self.safe_hold_hp: float | None = None
        self._sequence = 0
        self._used: dict[int, float] = {}

    def attackers(self, me):
        return [e for e in self.conn.nearby(1500) if e.kind == "monster" and e.hp > 0
                and e.target_id == me.id]

    def _restore(self, item_id):
        row = self.restores.get(item_id) if self.restores is not None else None
        return row

    def _trigger(self, me, retreat_hp, now):
        hp = me.hp_pct()
        if hp < HARD_FLOOR_PCT:
            return "hard_floor"
        if hp < retreat_hp and self.attackers(me):
            return "retreat_hp"
        recent = [pct for at, pct in self.history if now - at <= BURST_SECONDS]
        if recent and max(recent) - hp >= BURST_POINTS:
            return "burst"
        return None

    def step(self, now, rules):
        """Return None, active, a successful terminal result, or failed."""
        if self.failed:
            return "failed"
        me = self.conn.me()
        if me.dead:
            return None
        hp = me.hp_pct()
        self.history.append((now, hp))
        ep = self.episode
        if ep is None:
            if self.safe_hold_hp is not None:
                if hp >= HARD_FLOOR_PCT + 5:
                    self.event("safety_phase", phase="safe_hold_end", hp=round(hp),
                               why="recovered above the hard floor")
                    self.safe_hold_hp = None
                elif self.attackers(me) or hp < self.safe_hold_hp - 0.5:
                    self.event("safety_phase", phase="safe_hold_end", hp=round(hp),
                               why="new threat or damage")
                    self.safe_hold_hp = None
                else:
                    self.safe_hold_hp = hp
                    return None
            retreat_hp = float(rules.get("safety", {}).get("retreat_hp", 35.0))
            trigger = self._trigger(me, retreat_hp, now)
            if trigger is None:
                return None
            self._sequence += 1
            ep = self.episode = {
                "id": f"{self.name}-safety-{self._sequence}", "trigger": trigger,
                "started": now, "hp_start": hp, "hp_min": hp, "last_hp": hp,
                # A low initial snapshot is not evidence that the character is
                # still taking damage. Only set this after observing an actual
                # HP decrease during the safety episode.
                "last_damage": None, "pos0": (me.x, me.y), "phase": None,
                "tried": [], "moved": False, "repath": False,
            }
            try:
                self.conn.stop_action()
            except (AttributeError, OSError, ConnectionError):
                pass
            self.event("safety_start", episode=ep["id"], trigger=trigger, hp=round(hp),
                       attackers=len(self.attackers(me)))
            outcome = self._heal_or_escape(me, rules, now)
            return outcome or ("failed" if self.failed else "active")

        if hp < ep["last_hp"] - 0.5:
            ep["last_damage"] = now
        ep["last_hp"] = hp
        ep["hp_min"] = min(ep["hp_min"], hp)
        if now - ep["started"] >= EPISODE_LIMIT:
            return self._end(me, now, "failed", "safety episode timed out")

        if ep["phase"] == "heal":
            if hp > ep["heal_hp"] + 0.5:
                if hp >= max(HARD_FLOOR_PCT + 5, ep["retreat_hp"] + 5) or not self.attackers(me):
                    return self._end(me, now, "healed")
                outcome = self._heal_or_escape(me, rules, now)
                if outcome is not None:
                    return outcome
            elif now - ep["heal_at"] >= HEAL_CHECK:
                ep["tried"].append({"phase": "heal", "item": ep["item"], "result": "no_hp_gain"})
                self.event("safety_phase", episode=ep["id"], phase="heal", result="no_hp_gain",
                           item=ep["item"])
                self._heal_or_escape(me, rules, now)
            return "active"

        if ep["phase"] == "escape":
            moved = math.hypot(me.x - ep["escape_from"][0], me.y - ep["escape_from"][1])
            ep["travel"].step(now)
            ep["moved"] = ep["moved"] or moved >= 150
            if not ep["moved"] and now - ep["escape_at"] >= MOVE_CHECK:
                if not ep["repath"]:
                    ep["repath"] = True
                    self._start_escape(me, now, angle=0.9)
                else:
                    ep["tried"].append({"phase": "escape", "result": "no_movement"})
                    self._start_town(me, now)
                return "failed" if self.failed else "active"
            near = [e for e in self.attackers(me)
                    if math.hypot(e.x - me.x, e.y - me.y) < 600]
            last_damage = ep["last_damage"]
            quiet_for = now - last_damage if last_damage is not None else now - ep["started"]
            if ep["moved"] and quiet_for >= ESCAPE_QUIET and not near:
                if hp < HARD_FLOOR_PCT:
                    return self._end(me, now, "safe_wait", "clear of attackers; recover here")
                return self._end(me, now, "escaped")
            if hp < CRITICAL_PCT and last_damage is not None and now - last_damage < 1.0:
                return self._end(me, now, "failed", "critical HP while still under attack")
            # After reaching an escape point, wait for the quiet window to finish.
            # Re-aim only if a nearby attacker is still present, and rate-limit that
            # re-aim so a completed leg cannot issue a fresh move every tick.
            if ep["travel"].done() and near and now - ep["escape_at"] >= MOVE_CHECK:
                self._start_escape(me, now)
            return "active"

        if ep["phase"] == "town":
            outcome = ep["travel"].step(now)
            if outcome == ARRIVED:
                return self._end(me, now, "arrived_town")
            if outcome == NO_PROGRESS:
                if not self.attackers(me):
                    return self._end(me, now, "safe_wait",
                                     "return route stalled; no attacker nearby")
                return self._end(me, now, "failed", "no progress walking to the safe map start")
            if hp < CRITICAL_PCT and ep["last_damage"] is not None \
                    and now - ep["last_damage"] < 1.0:
                return self._end(me, now, "failed", "critical HP while walking to safety")
        return "active"

    def _heal_or_escape(self, me, rules, now) -> str | None:
        ep = self.episode
        bag = getattr(me, "bag_ids", None) or {}
        choices = [int(h["item_id"]) for h in rules.get("heal_items", []) if h.get("in_fight", True)]
        if me.hp_pct() < HARD_FLOOR_PCT and self.restores is not None:
            choices += sorted(int(i) for i, count in bag.items()
                              if count > 0 and getattr(self._restore(int(i)), "hp", 0) > 0)
        scored = []
        for i in dict.fromkeys(choices):
            row = self._restore(i)
            if bag.get(i, 0) <= 0 or row is None or me.sp <= 0:
                continue  # source code rejects every consumable at zero SP
            cooldown = float(getattr(row, "cooldown", 1) or 1)
            if now - self._used.get(i, -1e9) < cooldown:
                continue
            gain = float(getattr(row, "hp", 0) or 0) + \
                   float(getattr(row, "hp_pct", 0) or 0) * me.max_hp
            if gain <= 0:
                continue
            missing = max(0, me.max_hp - me.hp)
            scored.append((max(0, gain - missing), -gain, i))
        item = min(scored)[2] if scored else None
        if item is None:
            if self.attackers(me):
                self._start_escape(me, now)
            elif me.hp_pct() < HARD_FLOOR_PCT:
                # If the character is no longer being attacked, a long walk back
                # to the map start adds risk and often cannot be completed from
                # remote shoreline spawn areas. Hold position and let normal
                # rest behavior recover health; the hold is broken by damage or
                # a new attacker.
                return self._end(me, now, "safe_wait", "no attacker nearby; recover here")
            else:
                return self._end(me, now, "escaped", "no attacker nearby")
            return
        sent = False
        try:
            sent = bool(self.conn.use_item(item))
        except (AttributeError, OSError, ConnectionError, ValueError):
            pass
        self._used[item] = now
        ep.update(phase="heal", item=item, heal_at=now, heal_hp=me.hp_pct(),
                  retreat_hp=float(rules.get("safety", {}).get("retreat_hp", 35.0)))
        ep["tried"].append({"phase": "heal", "item": item, "sent": sent})
        self.event("safety_phase", episode=ep["id"], phase="heal", item=item, sent=sent,
                   hp=round(me.hp_pct()))
        if not sent and self.attackers(me):
            self._start_escape(me, now)

    def _escape_point(self, me, angle=0.0):
        threats = self.attackers(me) or [e for e in self.conn.nearby(900)
                                        if e.kind == "monster" and e.hp > 0]
        if threats:
            tx = sum(e.x for e in threats) / len(threats)
            ty = sum(e.y for e in threats) / len(threats)
        else:
            tx, ty = me.x + 1, me.y
        dx, dy = me.x - tx, me.y - ty
        norm = math.hypot(dx, dy)
        if norm < 100:
            # A monster can overlap the player in the server snapshot. In that
            # case the vector away from the threat is undefined; choosing the
            # player's current tile makes Travel report a false arrival and
            # leaves the character taking hits in place. Pick a walkable
            # cardinal step that maximizes distance from nearby threats.
            candidates = [(me.x + 800, me.y), (me.x - 800, me.y),
                          (me.x, me.y + 800), (me.x, me.y - 800)]
            walkable = getattr(self.conn, "walkable", None)
            if walkable is not None and getattr(self.conn, "terrain", None) is not None:
                valid = [point for point in candidates if walkable(*point)]
                if valid:
                    candidates = valid
            if threats:
                return max(candidates, key=lambda point: min(
                    math.hypot(point[0] - e.x, point[1] - e.y) for e in threats))
            return candidates[0]
        gx, gy = me.x + 800 * dx / norm, me.y + 800 * dy / norm
        if angle:
            vx, vy = gx - me.x, gy - me.y
            gx, gy = me.x + vx * math.cos(angle) - vy * math.sin(angle), \
                     me.y + vx * math.sin(angle) + vy * math.cos(angle)
        walkable = getattr(self.conn, "walkable", None)
        if walkable is not None and getattr(self.conn, "terrain", None) is not None and not walkable(gx, gy):
            for a in (0.6, -0.6, 1.2, -1.2, math.pi):
                vx, vy = gx - me.x, gy - me.y
                x = me.x + vx * math.cos(a) - vy * math.sin(a)
                y = me.y + vx * math.sin(a) + vy * math.cos(a)
                if walkable(x, y):
                    return x, y
        return gx, gy

    def _start_escape(self, me, now, angle=0.0):
        ep = self.episode
        point = self._escape_point(me, angle)
        ep.update(phase="escape", escape_from=(me.x, me.y), escape_at=now,
                  travel=Travel(self.conn, point, radius=150, label=f"safety {ep['id']}",
                                event=self.event, progress_units=100, progress_seconds=MOVE_CHECK,
                                max_repaths=1, leg_every=2))
        self.event("safety_phase", episode=ep["id"], phase="escape",
                   to=[int(point[0]), int(point[1])], hp=round(me.hp_pct()))

    def _start_town(self, me, now):
        point = self.town_point()
        if point is None:
            self._end(me, now, "failed", "no safe map start is known")
            return
        ep = self.episode
        ep.update(phase="town", travel=Travel(
            self.conn, point, radius=700, label=f"safety {ep['id']}", event=self.event,
            progress_units=100, progress_seconds=15, max_repaths=1, leg_every=3))
        self.event("safety_phase", episode=ep["id"], phase="safe_point",
                   to=[int(point[0]), int(point[1])], hp=round(me.hp_pct()))

    def _end(self, me, now, result, why=""):
        ep = self.episode
        self.episode = None
        self.history.clear()
        moved = math.hypot(me.x - ep["pos0"][0], me.y - ep["pos0"][1])
        self.event("safety_outcome", episode=ep["id"], trigger=ep["trigger"], result=result,
                   why=why, hp_start=round(ep["hp_start"]), hp_min=round(ep["hp_min"]),
                   hp_end=round(me.hp_pct()), attackers_end=len(self.attackers(me)), moved=int(moved),
                   seconds=round(now - ep["started"], 1), tried=ep["tried"])
        if result in ("arrived_town", "safe_wait") and me.hp_pct() < HARD_FLOOR_PCT + 5 \
                and not self.attackers(me):
            self.safe_hold_hp = me.hp_pct()
            self.event("safety_phase", episode=ep["id"], phase="safe_hold",
                       hp=round(me.hp_pct()), why="wait without attackers for health recovery")
        if result == "failed":
            self.failed = True
            self.event("struggle", what="safety_failed", episode=ep["id"], why=why)
        return result

