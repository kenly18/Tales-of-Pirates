"""The safety reflex: keep the character alive, measure it, never choose a goal
(AI-BOT-BUILD-SPEC section 5, WP-1.4).

Runs first on every tick, whether or not the character's AI has answered. Three
phases, each measured:
  A heal       the first owned, off-cooldown item in the AI's heal_items (or, below the hard
               floor, any owned item with an HP row in the server's restore table);
               success = HP went up within 3 s
  B get away   stop, walk 600-900 away from the attackers (toward a living mate if any);
               success = moved >= 150 within 3 s, then no damage for 5 s, no attacker in 600
  C to town    walk to the map's town point; success = arrived; failure = no progress 15 s
Every episode ends in exactly one `safety_outcome`. Attempts never count as success.

Server facts it relies on: the Old Ticket is refused below 50% HP or SP (ItemEffect.lua
Ticket()), so escapes are on foot; food fails at 0 SP (ItemMedKit).
"""
from __future__ import annotations

import math
from collections import deque

from .orders import HARD_FLOOR_PCT
from .travel import ARRIVED, NO_PROGRESS, Travel

BURST_POINTS = 20.0
BURST_SECONDS = 5.0
HEAL_CHECK = 3.0
MOVE_CHECK = 3.0
ESCAPED_QUIET = 5.0
ESCAPED_DISTANCE = 600.0
EPISODE_LIMIT = 120.0
CRITICAL_PCT = 5.0


class SafetyReflex:
    def __init__(self, conn, name: str, event, town_point=None, restores=None):
        self.conn = conn
        self.name = name
        self.event = event                      # event(kind, **fields)
        self.town_point = town_point or (lambda: None)
        self.restores = restores if restores is not None else getattr(conn, "restores", None)
        self.history: deque = deque(maxlen=40)  # (time, hp%)
        self.episode: dict | None = None
        self.count = 0
        self.item_used_at: dict[int, float] = {}
        self.failed = False                     # True after safety_failed: the runner logs out

    # ---------------- helpers ----------------
    def attackers(self, me) -> list:
        # The live adapter can only label an actor as a monster when its optional name
        # table matches. A non-player actor already targeting us is an attacker even if
        # that label is "unknown"; ignoring it would disable the safety reflex.
        return [e for e in self.conn.nearby(1500) if e.kind not in ("player", "npc", "item") and e.hp > 0
                and e.target_id == me.id]

    def _restore_hp(self, item_id: int) -> float:
        if self.restores is None:
            return 0.0
        rec = self.restores.get(item_id) if hasattr(self.restores, "get") else None
        return float(getattr(rec, "hp", 0) or 0) if rec is not None else 0.0

    def _cooldown(self, item_id: int) -> float:
        rec = self.restores.get(item_id) if self.restores is not None and hasattr(self.restores, "get") else None
        return float(getattr(rec, "cooldown", 1) or 1)

    def _heal_choice(self, me, rules: dict, now: float, below_floor: bool):
        bag = getattr(me, "bag_ids", None) or {}
        listed = [int(h["item_id"]) for h in rules.get("heal_items", []) if h.get("in_fight", True)]
        for item in listed:
            if bag.get(item, 0) > 0 and now - self.item_used_at.get(item, -1e9) >= self._cooldown(item):
                return item, "rule"
        if below_floor:
            # A safety exception, not a choice: any owned item the server says heals HP.
            for item in sorted(bag):
                if bag[item] > 0 and self._restore_hp(item) > 0 and \
                        now - self.item_used_at.get(item, -1e9) >= self._cooldown(item):
                    return item, "any_heal"
        return None, None

    # ---------------- triggers ----------------
    def _trigger(self, me, rules: dict, now: float) -> str | None:
        hp = me.hp_pct()
        retreat = float(rules.get("safety", {}).get("retreat_hp", 0) or 0)
        if hp < HARD_FLOOR_PCT:
            return "hard_floor"
        if retreat and hp < retreat and self.attackers(me):
            return "retreat_hp"
        old = [p for t, p in self.history if now - t <= BURST_SECONDS]
        if old and max(old) - hp >= BURST_POINTS:
            return "burst"
        return None

    # ---------------- one tick ----------------
    def step(self, now: float, rules: dict) -> str | None:
        """Returns None when nothing is going on, "active" while an episode runs, or the
        episode's result on the tick it ends ("healed", "escaped", "arrived_town", "failed",
        "died")."""
        me = self.conn.me()
        if self.failed:
            return "failed"
        hp = me.hp_pct()
        self.history.append((now, hp))
        ep = self.episode
        if ep is None:
            if me.dead:
                return None
            why = self._trigger(me, rules, now)
            if why is None:
                return None
            self.count += 1
            ep = self.episode = {"id": f"ep-{self.name}-s{self.count}", "trigger": why, "started": now,
                                 "hp_start": hp, "hp_min": hp, "phase": None, "tried": [],
                                 "pos0": (me.x, me.y), "last_damage": now, "last_hp": hp}
            try:
                self.conn.stop_action()
            except (AttributeError, OSError, ConnectionError):
                pass
            self.event("safety_start", episode=ep["id"], trigger=why, hp=round(hp),
                       attackers=len(self.attackers(me)))
            self._start_heal(me, rules, now)
            return "active"
        if me.dead:
            return self._end(me, now, "died")
        if hp < ep["last_hp"] - 0.5:
            ep["last_damage"] = now
        ep["last_hp"] = hp
        ep["hp_min"] = min(ep["hp_min"], hp)
        if now - ep["started"] > EPISODE_LIMIT:
            return self._end(me, now, "failed", why="episode ran 120 s without a success")
        phase = ep["phase"]
        if phase == "A":
            if hp > ep["heal_hp"] + 0.5:
                retreat = float(rules.get("safety", {}).get("retreat_hp", 0) or 0)
                if hp >= max(HARD_FLOOR_PCT + 5, retreat + 5) or not self.attackers(me):
                    return self._end(me, now, "healed")
                self._start_heal(me, rules, now)       # better, not yet enough: next item
            elif now - ep["heal_at"] > HEAL_CHECK:
                ep["tried"].append({"phase": "A", "item": ep["heal_item"], "result": "no_hp_gain",
                                    "server": self._last_refusal(ep["heal_at"])})
                self.event("safety_phase", episode=ep["id"], phase="A", result="no_hp_gain",
                           item=ep["heal_item"], server=self._last_refusal(ep["heal_at"]))
                self._start_heal(me, rules, now)
            return "active"
        if phase == "B":
            moved = math.hypot(me.x - ep["b_from"][0], me.y - ep["b_from"][1])
            ep["b_travel"].step(now)
            if not ep["b_moved"] and moved >= 150:
                ep["b_moved"] = True
            if not ep["b_moved"] and now - ep["b_at"] > MOVE_CHECK:
                if not ep["b_repathed"]:
                    ep["b_repathed"] = True
                    self._start_away(me, now, angle=0.9)
                else:
                    ep["tried"].append({"phase": "B", "result": "no_movement"})
                    self.event("safety_phase", episode=ep["id"], phase="B", result="no_movement")
                    self._start_town(me, now)
                return "active"
            near = [a for a in self.attackers(me)
                    if math.hypot(a.x - me.x, a.y - me.y) < ESCAPED_DISTANCE]
            if ep["b_moved"] and now - ep["last_damage"] >= ESCAPED_QUIET and not near:
                if hp < HARD_FLOOR_PCT:
                    self._start_town(me, now)
                    return "active"
                return self._end(me, now, "escaped")
            if hp < CRITICAL_PCT and now - ep["last_damage"] < 1.0:
                return self._end(me, now, "failed", why="HP under 5% and still taking damage after getting away")
            if ep["b_travel"].done() and (near or now - ep["last_damage"] < ESCAPED_QUIET):
                self._start_away(me, now, angle=0.0)   # keep going: still being hit
            return "active"
        if phase == "C":
            result = ep["c_travel"].step(now)
            if result == ARRIVED:
                return self._end(me, now, "arrived_town")
            if result == NO_PROGRESS:
                return self._end(me, now, "failed", why="no progress walking to town")
            if hp < CRITICAL_PCT and now - ep["last_damage"] < 1.0 and ep.get("b_tried"):
                return self._end(me, now, "failed", why="HP under 5% and still taking damage")
            return "active"
        return "active"

    def _last_refusal(self, since: float):
        fails = getattr(self.conn, "item_failures", None) or []
        recent = [f for f in fails if f[0] >= since - 0.5]
        return recent[-1][2] if recent else None

    # ---------------- phases ----------------
    def _start_heal(self, me, rules: dict, now: float) -> None:
        ep = self.episode
        item, how = self._heal_choice(me, rules, now, me.hp_pct() < HARD_FLOOR_PCT)
        if item is None:
            if self.attackers(me):
                self._start_away(me, now)
            else:
                # Nothing hitting me and nothing to heal with: stand still is safe enough;
                # walk to town only when below the hard floor.
                if me.hp_pct() < HARD_FLOOR_PCT:
                    self._start_town(me, now)
                else:
                    self._end(me, now, "escaped", why="no attacker")
            return
        sent = False
        try:
            sent = bool(self.conn.use_item(item))
        except (AttributeError, OSError, ConnectionError, ValueError):
            sent = False
        self.item_used_at[item] = now
        ep.update(phase="A", heal_item=item, heal_at=now, heal_hp=me.hp_pct())
        ep["tried"].append({"phase": "A", "item": item, "how": how, "sent": sent})
        self.event("safety_phase", episode=ep["id"], phase="A", item=item, how=how, sent=sent, hp=round(me.hp_pct()))
        if not sent:
            self._start_away(me, now) if self.attackers(me) else None

    def _away_point(self, me, angle: float = 0.0):
        threats = self.attackers(me) or [e for e in self.conn.nearby(900)
                                         if e.kind not in ("player", "npc", "item") and e.hp > 0]
        mates = [m for m in (self.conn.party_members() if hasattr(self.conn, "party_members") else [])
                 if m.hp > 0]
        if threats:
            tx = sum(e.x for e in threats) / len(threats)
            ty = sum(e.y for e in threats) / len(threats)
        else:
            tx, ty = me.x + 1, me.y
        if mates:
            safe = max(mates, key=lambda m: math.hypot(m.x - tx, m.y - ty))
            gx, gy = safe.x, safe.y
        else:
            dx, dy = me.x - tx, me.y - ty
            norm = math.hypot(dx, dy) or 1.0
            gx, gy = me.x + 800 * dx / norm, me.y + 800 * dy / norm
        if angle:
            vx, vy = gx - me.x, gy - me.y
            gx = me.x + vx * math.cos(angle) - vy * math.sin(angle)
            gy = me.y + vx * math.sin(angle) + vy * math.cos(angle)
        walkable = getattr(self.conn, "walkable", None)
        if walkable is not None and getattr(self.conn, "terrain", None) is not None and not walkable(gx, gy):
            for a in (0.6, -0.6, 1.2, -1.2, math.pi):
                vx, vy = gx - me.x, gy - me.y
                rx = me.x + vx * math.cos(a) - vy * math.sin(a)
                ry = me.y + vx * math.sin(a) + vy * math.cos(a)
                if walkable(rx, ry):
                    return rx, ry
        return gx, gy

    def _start_away(self, me, now: float, angle: float = 0.0) -> None:
        ep = self.episode
        point = self._away_point(me, angle)
        ep.update(phase="B", b_from=(me.x, me.y), b_at=now, b_tried=True,
                  b_travel=Travel(self.conn, point, radius=150, label=f"safety {ep['id']}",
                                  event=self.event, progress_units=100, progress_seconds=3,
                                  max_repaths=1, leg_every=1.0))
        ep.setdefault("b_moved", False)
        ep.setdefault("b_repathed", False)
        self.event("safety_phase", episode=ep["id"], phase="B", to=[int(point[0]), int(point[1])],
                   hp=round(me.hp_pct()))

    def _start_town(self, me, now: float) -> None:
        ep = self.episode
        point = self.town_point()
        if point is None:
            self._end(me, now, "failed", why="no town point known for this map")
            return
        ep.update(phase="C", c_travel=Travel(self.conn, point, radius=700, label=f"safety {ep['id']}",
                                             event=self.event, progress_units=100,
                                             progress_seconds=15, max_repaths=1, leg_every=1.0))
        self.event("safety_phase", episode=ep["id"], phase="C", to=[int(point[0]), int(point[1])],
                   hp=round(me.hp_pct()))

    def _end(self, me, now: float, result: str, why: str = "") -> str:
        ep = self.episode
        self.episode = None
        self.history.clear()                    # a new burst is measured from here on
        moved = math.hypot(me.x - ep["pos0"][0], me.y - ep["pos0"][1])
        self.event("safety_outcome", episode=ep["id"], trigger=ep["trigger"], result=result, why=why,
                   hp_start=round(ep["hp_start"]), hp_min=round(ep["hp_min"]), hp_end=round(me.hp_pct()),
                   moved=int(moved), seconds=round(now - ep["started"], 1), tried=ep["tried"])
        if result == "failed":
            self.failed = True
            self.event("struggle", what="safety_failed", episode=ep["id"], why=why)
        self.last_result = (result, ep["id"])
        return result

