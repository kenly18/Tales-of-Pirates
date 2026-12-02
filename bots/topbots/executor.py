"""The executor: carries out the character AI's order exactly (AI-BOT-BUILD-SPEC section 4).

The character's AI (ChatGPT during tests) is the only chooser. This code runs its queue of
steps and its standing rules, measures what happened, holds safely when nothing chosen is
left, and asks the AI to think. The only decisions made here are mechanical (BUILD-SPEC
1.2): the route (travel.py), the tie-break between targets the AI allowed, timing jitter,
ground rules (no stealing another player's monster, chat rate), protocol upkeep, the
safety reflex (safety.py), and ending a step when its condition is met or it can't go on.

States: NO_ORDER, RUNNING, HOLD, SAFETY, DEAD (4.1).
"""
from __future__ import annotations

import json
import hashlib
import math
import random
import re
import time
from pathlib import Path

from .orders import (HARD_FLOOR_PCT, RULE_KEYS, Context, Order, ThinkQueue, utc_now, write_json_atomic)
from .safety import SafetyReflex
from .travel import ARRIVED, NO_PROGRESS, Travel

NO_ORDER, RUNNING, HOLD, SAFETY, DEAD = "NO_ORDER", "RUNNING", "HOLD", "SAFETY", "DEAD"
ARRIVE_AREA = 700.0
RESUME_WINDOW = 600.0           # seconds: a transient disconnect resumes the AI's own order
HOLD_ALERT = 120.0
AI_ABSENT = 600.0
CHAT_EVERY = 4.0             # at least this long between two lines of my chat
CHAT_PER_MINUTE = 6          # and no more than this many lines a minute (no spam)
CONVERSATION_S = 120.0       # after I answer someone, their next lines are for me too
FOLLOW_LOST_S = 30.0         # can't see the player I follow for this long: the step fails
TRANSIENT = ("disconnect", "server_down")
_TRANSIENT_RUNTIME_KEYS = {"travel", "search", "retreat", "b_travel", "c_travel"}


def _saved_runtime(value):
    """Keep progress data while dropping live route objects that must be rebuilt after login."""
    if isinstance(value, Travel):
        return None
    if isinstance(value, set):
        return sorted(value)
    if isinstance(value, dict):
        return {str(k): saved for k, v in value.items()
                if (saved := _saved_runtime(v)) is not None}
    if isinstance(value, (list, tuple)):
        return [saved for v in value if (saved := _saved_runtime(v)) is not None]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return None


def jitter(lo: float = 0.3, hi: float = 1.5) -> float:
    """The only randomness in the executor: *when* to react, never *what* to do (M3)."""
    return random.uniform(lo, hi)


def _dist(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


class Executor:
    def __init__(self, conn, name: str, events, think: ThinkQueue, state_dir: Path | None = None,
                 areas_fn=None, town_fn=None, alerts=None, context_extra=None):
        self.conn = conn
        self.name = name
        self.events = events
        self.think = think
        self.state_path = Path(state_dir) / f"{name}.state.json" if state_dir is not None else None
        self.areas_fn = areas_fn or (lambda: [])
        self.town_fn = town_fn or (lambda: None)
        self.alerts = alerts or (lambda level, what, **detail: None)
        self.context_extra = context_extra or (lambda: {})
        self.safety = SafetyReflex(conn, name, self._event, town_point=self.town_fn)
        self.status = NO_ORDER
        self.hold_reason = "login"
        self.hold_since = conn.now()
        self.hold_alerted = False
        self.order: Order | None = None
        self.order_loaded_at = conn.now()
        self.rules: dict = {}
        self.queue: list[dict] = []
        self.index = 0
        self.step_rt: dict = {}
        self.suspended: dict | None = None
        self.paused_episode: str | None = None
        self.next_act = 0.0
        self.last_say = -1e9
        self.said_at: list[float] = []
        self.said_log: list[tuple[float, str]] = []  # my own recent lines, for the conversation
        self.heard_until = conn.now()            # chat before this login isn't mine to answer
        self.heard: list[dict] = []              # recent lines said to me, newest last
        self.talking_with: dict[str, float] = {}  # name (casefold) -> conversation open until
        self.friends: set[str] = set()           # casefold names this character knows (config)
        self.dead_since: float | None = None
        self.pause_count = 0
        self.last_save = -1e9
        self.wants_logout = False
        self.level_seen = conn.me().level
        self.asked_queue_low = False
        self.asked_think_again = False
        self.memory: list[str] = []
        self.rule_heal_pending: dict | None = None

    # ---------------- logging ----------------
    def _event(self, kind: str, **fields) -> None:
        if self.events is not None:
            try:
                encoded = json.dumps(self.rules, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                fields.setdefault("rules_hash", hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:16])
            except (TypeError, ValueError):
                fields.setdefault("rules_hash", "unknown")
            if self.index < len(self.queue):
                fields.setdefault("area", self.queue[self.index].get("args", {}).get("area"))
            self.events.log(self.name, kind, **fields)

    def _ask(self, reason: str, **detail) -> None:
        if self.think is not None:
            self.think.request(self.name, reason, self.conn.now(), **detail)

    # ---------------- continuity (BUILD-SPEC section 6) ----------------
    def restore(self, offline_reason: str | None) -> None:
        """At login: resume the AI's own order after a short transient drop, otherwise wait
        for the AI with the old order suspended."""
        data = None
        if self.state_path is not None:
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
        if not data:
            self._hold("login")
            return
        self.rules = data.get("rules") or {}
        queue, index = data.get("queue") or [], int(data.get("index", 0))
        reason = data.get("offline_reason") or offline_reason
        age = time.time() - float(data.get("saved_wall", 0))
        self.suspended = data.get("suspended")
        order_data = data.get("order")
        if isinstance(order_data, dict):
            try:
                self.order = Order(**order_data)
            except (TypeError, ValueError):
                self.order = None
        if queue and index < len(queue) and reason in TRANSIENT and age <= RESUME_WINDOW:
            self.queue, self.index = queue, index
            self.status = RUNNING
            self.order_loaded_at = self.conn.now()
            self.step_rt = data.get("step_rt") or {}
            now = self.conn.now()
            elapsed = max(0.0, min(float(data.get("step_elapsed", 0.0)), 60 * 120))
            self.step_rt["started"] = now - elapsed
            self.step_rt["last_tick"] = now
            self.step_rt["counted"] = {int(v) for v in self.step_rt.get("counted", [])}
            self.step_rt["fought"] = {int(k): v for k, v in self.step_rt.get("fought", {}).items()}
            if "skills_before" in self.step_rt:
                self.step_rt["skills_before"] = set(self.step_rt["skills_before"])
            # Relative timers from the old process are stale. The next tick rechecks the
            # server; it must not inherit a timeout caused only by being offline.
            for key in ("sent", "sent_at", "ticket_at", "last_pick", "quiet_since", "next_try", "rest_at"):
                if key in self.step_rt:
                    self.step_rt[key] = now
            for key in _TRANSIENT_RUNTIME_KEYS:
                self.step_rt.pop(key, None)
            self._event("resume", episode=data.get("episode"), how="auto_transient", after_s=round(age),
                        step=queue[index].get("id"))
            if not self.step_rt:
                self._start_step()
            return
        if queue and index < len(queue):
            self.suspended = {"queue": queue, "index": index, "reason": reason, "order_id": data.get("order_id")}
        self.order = None
        self.status = NO_ORDER
        self.hold_reason = "session_start"
        self.hold_since = self.conn.now()
        self._event("hold", reason="session_start", suspended=self.suspended is not None,
                    suspended_reason=reason)
        self._ask("session_start", suspended=bool(self.suspended))

    def pause_for(self, reason: str) -> None:
        """The character is going offline (runner): remember why and where."""
        self.pause_count += 1
        episode = f"ep-{self.name}-p{self.pause_count}"
        me = None
        try:
            me = self.conn.me()
        except (RuntimeError, OSError, ConnectionError):
            pass
        step = self.queue[self.index] if self.status == RUNNING and self.index < len(self.queue) else None
        self._event("pause", episode=episode, reason=reason, step=step.get("id") if step else None,
                    pos=[int(me.x), int(me.y)] if me else None, map=str(getattr(self.conn, "map_name", "")))
        self.save(force=True, offline_reason=reason, episode=episode)

    def save(self, force: bool = False, offline_reason: str | None = None, episode: str | None = None) -> None:
        now = self.conn.now()
        if self.state_path is None or (not force and now - self.last_save < 10):
            return
        self.last_save = now
        data = {"order_id": self.order.order_id if self.order else None, "queue": self.queue,
                "index": self.index, "rules": self.rules, "status": self.status,
                "hold_reason": self.hold_reason if self.status in (HOLD, NO_ORDER) else None,
                "offline_reason": offline_reason, "episode": episode,
                "needs_review": self.safety.failed, "saved_at": utc_now(), "saved_wall": time.time(),
                "suspended": self.suspended,
                "order": ({"raw": self.order.raw, "order_id": self.order.order_id, "mode": self.order.mode,
                           "queue": self.order.queue, "rules": self.order.rules,
                           "think_again_minutes": self.order.think_again_minutes,
                           "reflection": self.order.reflection, "answers": self.order.answers,
                           "by": self.order.by, "memory": self.order.memory, "career": self.order.career,
                           "experiment": self.order.experiment} if self.order else None),
                "step_rt": _saved_runtime(self.step_rt),
                "step_elapsed": max(0.0, now - float(self.step_rt.get("started", now)))
                if self.step_rt else 0.0}
        try:
            write_json_atomic(self.state_path, data)
        except OSError:
            pass

    # ---------------- validation context ----------------
    def context(self) -> Context:
        me = self.conn.me()
        skills = None
        if hasattr(self.conn, "skill_levels"):
            try:
                skills = set(self.conn.skill_levels())
            except (OSError, ConnectionError):
                skills = None
        restores = getattr(self.conn, "restores", None)
        rows = getattr(restores, "rows", None)
        ctx = Context(name=self.name, areas=list(self.areas_fn()),
                      restores={i: r.hp for i, r in rows.items()} if rows is not None and len(rows) else None,
                      level=me.level, skills=skills,
                      bag=dict(getattr(me, "bag_ids", None) or {}) if getattr(me, "bag_known", False) else None,
                      party=self.conn.party_roster() if hasattr(self.conn, "party_roster") else None,
                      has_rules=bool(self.rules) and all(k in self.rules for k in RULE_KEYS),
                      has_suspended=self.suspended is not None,
                      town_known=self.town_fn() is not None,
                      map_name=str(getattr(self.conn, "map_name", "")) or None)
        for k, v in self.context_extra().items():
            setattr(ctx, k, v)
        return ctx

    # ---------------- a new order (from OrderBox) ----------------
    def load(self, order: Order | None, refusals: list, raw: dict) -> dict:
        now = self.conn.now()
        req_id, latency = (self.think.answered(self.name, raw.get("order_id") if isinstance(raw, dict) else None,
                                               now) if self.think is not None else (None, None))
        self._event("order", order_id=raw.get("order_id") if isinstance(raw, dict) else None,
                    by=raw.get("by") if isinstance(raw, dict) else None,
                    mode=raw.get("mode") if isinstance(raw, dict) else None,
                    status="refused" if order is None else ("partly_accepted" if refusals else "accepted"),
                    refused=refusals, answers=req_id, latency_s=latency,
                    reflection=(raw.get("reflection") or "")[:600] if isinstance(raw, dict) else "")
        if order is None:
            self._ask("order_refused", refused=refusals[:5])
            return {"think_request_answered": req_id, "latency_s": latency}
        if order.mode == "interject":
            return self._interject(order, req_id, latency)
        self.rules = {**self.rules, **order.rules}
        self.order = order
        self.order_loaded_at = now
        self.asked_queue_low = self.asked_think_again = False
        self.memory = (self.memory + list(order.memory))[-50:]
        if order.mode == "resume" and self.suspended:
            self.queue, self.index = self.suspended["queue"], self.suspended["index"]
            self._event("resume", how="ai_resume", order_id=order.order_id,
                        step=self.queue[self.index].get("id"))
            self.suspended = None
            self.status = RUNNING
            self.step_rt = {}
            self._start_step()
        elif order.mode == "append" and self.status == RUNNING:
            self.queue = self.queue + order.queue
        elif order.mode == "replace" and self.status == RUNNING and self.step_rt:
            self.step_rt["replace_with"] = order.queue        # ends at its next safe point (4.4)
        else:
            self.queue, self.index = list(order.queue), 0
            self.suspended = None
            if self.status == SAFETY:
                self.order_during_safety = True       # start it once the character is safe
            else:
                self.status = RUNNING
                self.step_rt = {}
                self._start_step()
        self.save(force=True)
        return {"think_request_answered": req_id, "latency_s": latency,
                "running": self.queue[self.index].get("id") if self.status == RUNNING and self.index < len(self.queue) else None}

    def _interject(self, order: Order, req_id, latency) -> dict:
        """Run the mind's quick steps now (a reply, a follow, a party answer), then carry
        on with the running order. The running order, its think-again timer and its
        expectations are left as they are; the interrupted step starts again afterwards."""
        self.rules = {**self.rules, **order.rules}
        steps = [dict(s, id=f"{order.order_id}:{s.get('id')}", interject=order.order_id) for s in order.queue]
        if self.status == RUNNING and self.index < len(self.queue):
            current = self.queue[self.index]
            self._event("step_end", order_id=self.order.order_id if self.order else None,
                        step=current.get("id"), do=current["do"], result="interrupted",
                        why="interject", seconds=round(self.conn.now() - self.step_rt.get("started", self.conn.now()), 1),
                        measures={"kills": self.step_rt.get("kills", 0)}, expect={}, expect_met={})
            pending = self.step_rt.get("replace_with")
            if pending is not None:                   # a replace was waiting: it follows the reply
                self.queue, self.index = steps + list(pending), 0
            else:
                self.queue = self.queue[:self.index] + steps + self.queue[self.index:]
            self.step_rt = {}
            self._start_step()
        elif self.status in (SAFETY, DEAD):
            self.queue = self.queue[:self.index] + steps + self.queue[self.index:]   # after safety
        else:                                         # holding or waiting: do these, then ask again
            self.queue, self.index = steps, 0
            self.status = RUNNING
            self.step_rt = {}
            self._start_step()
        self._event("interject", order_id=order.order_id, steps=[s["do"] for s in steps],
                    reflection=order.reflection[:300])
        self.save(force=True)
        return {"think_request_answered": req_id, "latency_s": latency, "interject": True,
                "running": self.queue[self.index].get("id") if self.status == RUNNING and self.index < len(self.queue) else None}

    # ---------------- listening (people talking to me) ----------------
    def _listen(self, now: float) -> None:
        """Notice lines said to me and ask my mind to think (priority 1). The words are
        quoted to the mind as untrusted speech; the mind decides whether and how to answer."""
        if not hasattr(self.conn, "chat_since"):
            return
        try:
            lines = self.conn.chat_since(self.heard_until)
        except (OSError, RuntimeError, ValueError):
            return
        if not lines:
            return
        self.heard_until = max(float(row[0]) for row in lines)
        me = self.conn.me()
        mine = str(me.name).casefold()
        party = {n.casefold() for n in (self.conn.party_roster() if hasattr(self.conn, "party_roster") else [])}
        step = self.queue[self.index] if self.status == RUNNING and self.index < len(self.queue) else {}
        following = str(step.get("args", {}).get("who", "")).casefold() if step.get("do") == "follow" else ""
        named = re.compile(r"(?<![\w])" + re.escape(mine) + r"(?![\w])")
        new = []
        for row in lines:
            if len(row) < 4:
                continue
            speaker, text = str(row[2])[:40], str(row[3])[:240]
            who = speaker.casefold()
            if who == mine or not text.strip():
                continue
            if (named.search(text.casefold()) or who in party or who == following or who in self.friends
                    or self.talking_with.get(who, -1e9) > now):
                new.append({"speaker": speaker, "text": text, "kind": str(row[1])})
        if not new:
            return
        self.heard = (self.heard + new)[-8:]
        for row in new:
            self.talking_with[row["speaker"].casefold()] = now + CONVERSATION_S
        self._event("heard", speakers=sorted({r["speaker"] for r in new}), lines=len(new))
        self._ask("spoken_to", chat=self.heard[-6:])

    # ---------------- hold ----------------
    def _hold(self, reason: str, **detail) -> None:
        self.status = HOLD if reason not in ("login", "session_start") else NO_ORDER
        self.hold_reason = reason
        self.hold_since = self.conn.now()
        self.hold_alerted = False
        self.step_rt = {}
        try:
            self.conn.stop_action()
        except (AttributeError, OSError, ConnectionError):
            pass
        self._event("hold", reason=reason, **detail)
        self._ask(reason if reason != "safety_hold" else "safety", **detail)
        self.save(force=True)

    def _tick_hold(self, now: float, me) -> None:
        waited = now - self.hold_since
        if waited > HOLD_ALERT and not self.hold_alerted:
            self.hold_alerted = True
            self.alerts("warn", "hold_waiting_for_ai", seconds=round(waited), reason=self.hold_reason)
        if waited > AI_ABSENT and self.hold_alerted != "absent":
            self.hold_alerted = "absent"
            self.alerts("warn", "ai_unavailable", seconds=round(waited), reason=self.hold_reason)
            self._event("struggle", what="ai_slow", seconds=round(waited), reason=self.hold_reason)
        self._when_attacked(now, me)

    # ---------------- rules applied in any state ----------------
    def _attackers(self, me) -> list:
        return self.safety.attackers(me)

    def _when_attacked(self, now: float, me) -> bool:
        attackers = self._attackers(me)
        if not attackers:
            return False
        how = self.rules.get("when_attacked")
        if how not in ("fight_back", "retreat"):
            self._ask("safety", attackers=[e.name for e in attackers[:5]], hp_pct=round(me.hp_pct()))
            return True
        if how == "fight_back":
            self._fight(min(attackers, key=lambda e: _dist(me, e)), now)
        else:
            rt = self.step_rt.setdefault("retreat", {})
            if "travel" not in rt or rt["travel"].done():
                point = self.safety._away_point(me)
                rt["travel"] = Travel(self.conn, point, radius=150, label="when_attacked: retreat",
                                      event=self._event, progress_seconds=5, max_repaths=1, leg_every=1.0)
            rt["travel"].step(now)
        return True

    def _heal_rule(self, now: float, me, fighting: bool) -> bool:
        hp = me.hp_pct()
        bag = getattr(me, "bag_ids", None) or {}
        pending = self.rule_heal_pending
        if pending is not None:
            item = pending["item_id"]
            current_bag = bag.get(item, 0)
            if hp > pending["hp_before"] + 0.5 or current_bag < pending["bag_before"]:
                self.safety.item_used_at[item] = now
                self._event("item_use", item_id=item, result="ok", why="heal rule",
                            hp_before=round(pending["hp_before"]), hp_after=round(hp))
                self.rule_heal_pending = None
                return True
            refusal = self.safety._last_refusal(pending["sent_at"])
            if refusal:
                self._event("item_use", item_id=item, result="refused", server=refusal, why="heal rule")
                self.rule_heal_pending = None
                return False
            if now - pending["sent_at"] > 6:
                self._event("item_use", item_id=item, result="no_answer", why="heal rule")
                self.rule_heal_pending = None
                return False
            return True
        for h in self.rules.get("heal_items", []):
            item = int(h["item_id"])
            if hp >= float(h["at_hp"]) or (fighting and not h.get("in_fight", True)):
                continue
            if bag.get(item, 0) <= 0:
                key = ("skipped", item)
                if key not in self.step_rt:
                    self.step_rt[key] = True
                    self._event("rule_skipped", rule="heal_items", item=item, why="not in the bag")
                continue
            if now - self.safety.item_used_at.get(item, -1e9) < self.safety._cooldown(item):
                continue
            if self.conn.use_item(item):
                self.rule_heal_pending = {"item_id": item, "sent_at": now,
                                          "hp_before": hp, "bag_before": bag.get(item, 0)}
                return True
        return False

    def _invites(self, now: float) -> None:
        if not hasattr(self.conn, "invites"):
            return
        rule = self.rules.get("invites") or {}
        allowed = {n.casefold() for n in rule.get("accept_from", [])}
        for inviter in self.conn.invites():
            who = self.conn.invite_from(inviter) or ""
            step = self.queue[self.index] if self.status == RUNNING and self.index < len(self.queue) else {}
            wanted = step.get("do") == "party" and step.get("args", {}).get("op") == "accept" and \
                str(step["args"].get("who", "")).casefold() == who.casefold()
            if wanted:
                continue                                    # the party step handles it
            if who.casefold() in allowed:
                self.conn.accept_invite(inviter)
                self._event("party", op="accept", who=who, why="invite rule")
            elif rule.get("others", "decline") == "ask":
                if ("asked", inviter) not in self.step_rt:
                    self.step_rt[("asked", inviter)] = True
                    self._ask("invite_ask", who=who)
            elif rule:
                self.conn.refuse_invite(inviter)
                self._event("party", op="decline", who=who, why="invite rule")

    # ---------------- fighting (hands and feet) ----------------
    def _fight(self, target, now: float) -> None:
        rt = self.step_rt
        rt.setdefault("fought", {})[target.id] = now
        combat = self.rules.get("combat") or {}
        for sid in combat.get("skills", []):
            try:
                if self.conn.skill_ready(int(sid)) and self.conn.cast(int(sid), target.id):
                    rt["last_cast"] = now
                    return
            except (AttributeError, ValueError):
                continue
        swinging = getattr(self.conn, "swinging_at", None)
        if swinging is not None and swinging(target.id):
            return
        if now - rt.get("last_attack", -1e9) < 1.5 and rt.get("attacking") == target.id:
            return
        try:
            self.conn.attack(target.id)
            rt["attacking"], rt["last_attack"] = target.id, now
        except (ValueError, RuntimeError):
            pass

    def _support(self, now: float, me) -> bool:
        sup = (self.rules.get("combat") or {}).get("support")
        if not sup or not hasattr(self.conn, "party_members"):
            return False
        low = [m for m in self.conn.party_members() if m.hp > 0 and m.max_hp and m.hp_pct() < sup["mate_hp_below"]]
        if not low:
            return False
        mate = min(low, key=lambda m: m.hp_pct())
        if self.conn.skill_ready(int(sup["heal_skill"])) and self.conn.cast(int(sup["heal_skill"]), mate.id):
            self._event("support", skill=sup["heal_skill"], mate=mate.name, mate_hp=round(mate.hp_pct()))
            return True
        return False

    def _loot(self, now: float, me, rule: str) -> bool:
        if rule == "none":
            return False
        rt = self.step_rt
        fought = rt.get("fought", {})
        tries = rt.setdefault("loot_tries", {})
        drops = [e for e in self.conn.nearby(700) if e.kind == "item" and tries.get(e.id, 0) < 2
                 and (rule == "all" or getattr(e, "source_id", None) in fought)]
        if not drops:
            return False
        item = min(drops, key=lambda e: (_dist(me, e), e.id))
        if now - rt.get("last_pick", -1e9) < 1.0:
            return True
        rt["last_pick"] = now
        if self.conn.pick_up(item.id):
            tries[item.id] = tries.get(item.id, 0) + 1
        else:
            self.conn.move_to(item.x, item.y)
        return True

    # ---------------- steps ----------------
    def _step(self) -> dict:
        return self.queue[self.index]

    def _start_step(self) -> None:
        if self.index >= len(self.queue):
            self._hold("queue_empty")
            return
        step = self._step()
        me = self.conn.me()
        self.step_rt = {"started": self.conn.now(), "xp0": me.xp, "gold0": me.gold, "level0": me.level,
                        "kills": 0, "rest_s": 0.0, "fought": {}, "hp_min_pct": me.hp_pct()}
        self._event("step_start", order_id=self.order.order_id if self.order else None, step=step.get("id"),
                    do=step["do"], args=step.get("args", {}), why=step.get("why"),
                    expect=step.get("expect"))
        if self.index == len(self.queue) - 1 and not self.asked_queue_low:
            self.asked_queue_low = True
            self._ask("queue_low", step=step.get("id"))

    def _end_step(self, result: str, why: str = "") -> None:
        step = self._step()
        me = self.conn.me()
        rt = self.step_rt
        measures = {"kills": rt.get("kills", 0), "xp": me.xp - rt.get("xp0", me.xp),
                    "gold": me.gold - rt.get("gold0", me.gold), "levels": me.level - rt.get("level0", me.level),
                    "rest_s": round(rt.get("rest_s", 0.0)), "deaths": rt.get("deaths", 0)}
        if "first_kill_s" in rt:
            measures["first_kill_s"] = round(float(rt["first_kill_s"]), 1)
        seconds = max(1.0, self.conn.now() - rt.get("started", self.conn.now()))
        expect = step.get("expect") or {}
        observed = {**measures, "hp_min_pct": rt.get("hp_min_pct", me.hp_pct()),
                    "xp_per_min": 60.0 * measures["xp"] / seconds,
                    "arrive_s": rt.get("arrive_s", seconds),
                    "deaths": rt.get("deaths", 0),
                    "rest_share": measures["rest_s"] / seconds}
        checks = {}
        for key, target in expect.items():
            metric, op = {"kills_min": ("kills", ">="), "kills_max": ("kills", "<="),
                          "hp_min_pct": ("hp_min_pct", ">="), "xp_per_min_min": ("xp_per_min", ">="),
                          "gold_min": ("gold", ">="), "arrive_s_max": ("arrive_s", "<="),
                          "deaths_max": ("deaths", "<="), "rest_share_max": ("rest_share", "<=")}[key]
            checks[key] = observed[metric] >= target if op == ">=" else observed[metric] <= target
        self._event("step_end", order_id=self.order.order_id if self.order else None, step=step.get("id"),
                    do=step["do"], result=result, why=why, seconds=round(self.conn.now() - rt.get("started", 0), 1),
                    measures=measures, area=step.get("args", {}).get("area"),
                    expect=expect, expect_met=checks)
        replace = rt.get("replace_with")
        if replace is not None:
            self.queue, self.index = list(replace), 0
            self._start_step()
            return
        if result == "failed":
            self._event("struggle", what="step_failed", step=step.get("id"), do=step["do"], why=why)
            self._hold("step_failed", step=step.get("id"), why=why)
            return
        self.index += 1
        self._start_step()

    def _until_met(self, step: dict, now: float, me) -> str | None:
        until = step.get("until") or {}
        rt = self.step_rt
        if "minutes" in until and now - rt["started"] >= 60 * float(until["minutes"]):
            return "minutes"
        if "level" in until and me.level >= int(until["level"]):
            return "level"
        if "kills" in until and rt.get("kills", 0) >= int(until["kills"]):
            return "kills"
        if "hp_pct" in until and me.hp_pct() >= float(until["hp_pct"]):
            return "hp_pct"
        if "sp_pct" in until and me.max_sp and 100.0 * me.sp / me.max_sp >= float(until["sp_pct"]):
            return "sp_pct"
        if "gold_at_least" in until and me.gold >= int(until["gold_at_least"]):
            return "gold"
        if "bag_free_at_most" in until and getattr(me, "bag_known", False) and \
                me.bag_free() <= int(until["bag_free_at_most"]):
            return "bag"
        ic = until.get("item_count")
        if ic and (getattr(me, "bag_ids", None) or {}).get(int(ic["item_id"]), 0) >= int(ic["at_least"]):
            return "item_count"
        return None

    def _area(self, key):
        return next((a for a in self.areas_fn() if a.get("key") == key), None)

    def _travel_to(self, now: float, point, radius: float, label: str):
        rt = self.step_rt
        tr = rt.get("travel")
        if tr is None or tr.target != (float(point[0]), float(point[1])):
            tr = rt["travel"] = Travel(self.conn, point, radius=radius, label=label, event=self._event)
        return tr.step(now)

    def _do_travel(self, step, now, me) -> None:
        if self.step_rt.get("replace_with") is not None:
            self._end_step("replaced")
            return
        if self._when_attacked(now, me):
            return
        to = step["args"].get("to")
        if to == "town":
            point, radius = self.town_fn(), ARRIVE_AREA
        elif isinstance(to, dict):
            point, radius = (to["x"], to["y"]), 200
        else:
            area = self._area(to)
            point, radius = ((area["x"], area["y"]) if area else None), ARRIVE_AREA
        if point is None:
            self._end_step("failed", f"unknown place {to!r}")
            return
        result = self._travel_to(now, point, radius, f"{step.get('id')}: {step.get('why', '')}")
        if result == ARRIVED:
            self.step_rt["arrive_s"] = max(0.0, now - self.step_rt.get("started", now))
            self._end_step("done")
        elif result == NO_PROGRESS:
            self._event("struggle", what="route_no_progress", step=step.get("id"), to=to)
            self._end_step("failed", "no_progress")

    def _do_hunt(self, step, now, me) -> None:
        args, rt = step["args"], self.step_rt
        area = self._area(args["area"])
        if area is None:
            self._end_step("failed", f"area {args['area']} isn't on this map")
            return
        points = area.get("points") or [(area["x"], area["y"])]
        leash = float(args.get("leash", 900))
        targets = {str(t).casefold() for t in args["targets"]}
        attackers = self._attackers(me)
        stopping = self._until_met(step, now, me) or (rt.get("replace_with") is not None and "replaced")
        # Count kills: a monster I fought that is now gone or dead.
        seen = {e.id: e for e in self.conn.nearby(2000)}
        for mid in list(rt.get("fought", {})):
            e = seen.get(mid)
            if (e is None or e.hp <= 0) and mid not in rt.setdefault("counted", set()):
                rt["counted"].add(mid)
                if rt.get("kills", 0) == 0:
                    rt["first_kill_s"] = max(0.0, now - rt.get("started", now))
                rt["kills"] = rt.get("kills", 0) + 1
        if self._support(now, me):
            return
        if attackers:
            listed = [a for a in attackers if a.name.casefold() in targets]
            if listed or self.rules.get("when_attacked", "fight_back") == "fight_back":
                self._fight(min(listed or attackers, key=lambda e: (_dist(me, e), e.id)), now)
            else:
                self._when_attacked(now, me)
            return
        current = seen.get(rt.get("attacking")) if rt.get("attacking") else None
        if current is not None and current.hp > 0 and not stopping:
            self._fight(current, now)
            return
        if self._loot(now, me, args.get("loot", self.rules.get("loot", "own_kills"))):
            return
        if stopping:
            self._end_step("replaced" if stopping == "replaced" else "done", f"until {stopping}")
            return
        rest = self.rules.get("rest") or {}
        if rt.get("resting") or (rest and me.hp_pct() < float(rest.get("below_hp", 0))):
            if me.hp_pct() >= float(rest.get("until_hp", 100)):
                rt["resting"] = False
                self._event("rest_end", hp=round(me.hp_pct()), seconds=round(now - rt.get("rest_at", now)))
            else:
                if not rt.get("resting"):
                    rt["resting"], rt["rest_at"] = True, now
                    self._event("rest_start", hp=round(me.hp_pct()), rule=rest)
                rt["rest_s"] = rt.get("rest_s", 0.0) + (now - rt.get("last_tick", now))
                return

        def near_ground(x, y) -> bool:
            return any(math.hypot(x - px, y - py) <= leash for px, py in points)

        if not rt.get("arrived"):
            if near_ground(me.x, me.y):
                rt["arrived"] = True
                rt.pop("travel", None)
                self._event("hunt_arrived", step=step.get("id"), area=args["area"], pos=[int(me.x), int(me.y)],
                            seconds=round(now - rt["started"], 1))
            else:
                goal = min(points, key=lambda p: math.hypot(p[0] - me.x, p[1] - me.y))
                result = self._travel_to(now, goal, min(ARRIVE_AREA, leash * 0.8), f"{step.get('id')}: to {args['area']}")
                if result == NO_PROGRESS:
                    self._event("struggle", what="route_no_progress", step=step.get("id"), to=args["area"])
                    self._end_step("failed", "no_progress")
                return
        party = {m.id for m in (self.conn.party_members() if hasattr(self.conn, "party_members") else [])}
        taken = {e.target_id for e in self.conn.nearby(1500)
                 if e.kind == "player" and e.id != me.id and e.id not in party and e.target_id}
        visible = [e for e in self.conn.nearby(leash + 600)
                   if e.kind in ("monster", "unknown") and e.hp > 0
                   and e.name.casefold() in targets and e.id not in taken and near_ground(e.x, e.y)]
        if visible:
            pick = args.get("pick", "nearest")
            if pick == "lowest_hp":
                target = min(visible, key=lambda e: (e.hp_pct(), _dist(me, e), e.id))
            elif pick == "assist_party":
                mates = {m.target_id for m in (self.conn.party_members() if hasattr(self.conn, "party_members") else [])}
                helping = [e for e in visible if e.id in mates]
                target = min(helping or visible, key=lambda e: (_dist(me, e), e.id))
            else:
                target = min(visible, key=lambda e: (_dist(me, e), e.id))
            rt["quiet_since"] = None
            rt.pop("search", None)
            self._fight(target, now)
            return
        if not near_ground(me.x, me.y):
            rt["arrived"] = False                           # drifted off while looting: walk back
            return
        # Nothing in sight: work the ground's spawn points in a fixed order, nearest first,
        # then round and round (mechanical, BUILD-SPEC M2).
        if rt.get("quiet_since") is None:
            rt["quiet_since"] = now
        if now - rt["quiet_since"] > 300:
            self._end_step("failed", "no_targets: none of the listed monsters seen for 5 minutes")
            return
        order = rt.get("search_order")
        if order is None:
            order = rt["search_order"] = sorted(points, key=lambda p: math.hypot(p[0] - me.x, p[1] - me.y))
            rt["search_i"] = 0
        goal = order[rt["search_i"] % len(order)]
        search = rt.get("search")
        if search is None or search.target != (float(goal[0]), float(goal[1])):
            search = rt["search"] = Travel(self.conn, goal, radius=400, label=f"{step.get('id')}: search {args['area']}",
                                           event=self._event)
        result = search.step(now)
        if result in (ARRIVED, NO_PROGRESS):
            if len(order) > 1:
                rt["search_i"] += 1
                rt.pop("search", None)
            elif now - rt.get("search_wait", now) > 8:
                rt.pop("search", None)                   # one point only: wait here for the respawn

    def _do_rest(self, step, now, me) -> None:
        if self.step_rt.get("replace_with") is not None:
            self._end_step("replaced")
            return
        if self._when_attacked(now, me):
            return
        met = self._until_met(step, now, me)
        if met:
            self._end_step("done", f"until {met}")

    def _do_idle(self, step, now, me) -> None:
        rt = self.step_rt
        if not rt.get("emoted") and step["args"].get("emote"):
            rt["emoted"] = True
            try:
                self.conn.emote(int(step["args"]["emote"]))
            except (AttributeError, ValueError):
                pass
        self._do_rest(step, now, me)

    def _do_return_town(self, step, now, me) -> None:
        rt = self.step_rt
        if rt.get("replace_with") is not None:
            self._end_step("replaced")
            return
        via = step["args"].get("via", "walk")
        if via in ("ticket", "ticket_else_walk") and not rt.get("ticket_tried"):
            rt["ticket_tried"] = True
            bag = getattr(me, "bag_ids", None) or {}
            sp_ok = (100.0 * me.sp / me.max_sp >= 50) if me.max_sp else False
            if bag.get(3141, 0) > 0 and me.hp_pct() >= 50 and sp_ok:
                rt["ticket_at"], rt["map0"] = now, str(self.conn.map_name)
                if not self.conn.use_item(3141):
                    self._event("item_use", item_id=3141, result="refused", why="return_town ticket")
                    rt["ticket_at"] = None
                    if via == "ticket":
                        self._end_step("failed", "ticket_use_refused")
                    return
                return
            why = "no Old Ticket" if bag.get(3141, 0) <= 0 else "HP or SP under 50% (server rule, ItemEffect.lua Ticket())"
            if via == "ticket":
                self._end_step("failed", f"ticket_refused: {why}")
                return
            self._event("travel", phase="ticket_skipped", why=why)
        if rt.get("ticket_at") is not None:
            if str(self.conn.map_name) != rt["map0"]:
                self._event("item_use", item_id=3141, result="ok", why="return_town ticket")
                self._end_step("done", "ticket: map changed")
            elif now - rt["ticket_at"] > 10:
                refusal = self.safety._last_refusal(rt["ticket_at"])
                self._event("item_use", item_id=3141, result="refused" if refusal else "no_answer",
                            server=refusal, why="return_town ticket")
                if via == "ticket":
                    self._end_step("failed", f"ticket_refused: {self.safety._last_refusal(rt['ticket_at'])}")
                else:
                    rt["ticket_at"] = None
            return
        if self._when_attacked(now, me):
            return
        point = self.town_fn()
        if point is None:
            self._end_step("failed", "this map's town point is unknown")
            return
        result = self._travel_to(now, point, ARRIVE_AREA, f"{step.get('id')}: to town")
        if result == ARRIVED:
            self._end_step("done", "arrived in town")
        elif result == NO_PROGRESS:
            self._event("struggle", what="route_no_progress", step=step.get("id"), to="town")
            self._end_step("failed", "no_progress")

    def _do_use_item(self, step, now, me) -> None:
        rt = self.step_rt
        item, count = int(step["args"]["item_id"]), int(step["args"].get("count", 1))
        bag = getattr(me, "bag_ids", None) or {}
        skills = set(self.conn.skill_levels()) if hasattr(self.conn, "skill_levels") else set()
        if "sent_at" in rt:
            changed = bag.get(item, 0) < rt["bag_before"] or bool(skills - rt["skills_before"])
            if changed:
                rt["done"] = rt.get("done", 0) + 1
                self._event("item_use", item_id=item, result="ok", n=rt["done"])
                rt.pop("sent_at")
                if rt["done"] >= count:
                    self._end_step("done")
                return
            refusal = self.safety._last_refusal(rt["sent_at"])
            if refusal:
                self._event("item_use", item_id=item, result="refused", server=refusal)
                self._event("struggle", what="item_refused", item=item, why=refusal)
                self._end_step("failed", f"refused: {refusal}")
                return
            if now - rt["sent_at"] > 6:
                self._event("item_use", item_id=item, result="no_answer")
                self._end_step("failed", "no_answer: the bag and skills didn't change in 6 s")
            return
        if self._attackers(me):
            self._when_attacked(now, me)
            return
        if bag.get(item, 0) <= 0:
            self._end_step("failed", "not_in_bag")
            return
        if now < rt.get("next_try", 0):
            return
        rt["bag_before"], rt["skills_before"], rt["sent_at"] = bag.get(item, 0), skills, now
        if not self.conn.use_item(item):
            rt.pop("sent_at")
            self._end_step("failed", "not_in_bag")

    def _do_party(self, step, now, me) -> None:
        rt = self.step_rt
        op, who = step["args"]["op"], str(step["args"].get("who", ""))
        roster = [n.casefold() for n in self.conn.party_roster()]
        if op == "leave":
            if not roster:
                self._end_step("done")
            elif "sent" not in rt:
                rt["sent"] = now
                self.conn.leave_party()
            elif now - rt["sent"] > 10:
                self._end_step("failed", "timeout")
            return
        if who.casefold() in roster:
            self._end_step("done")
            return
        if "sent" in rt:
            if now - rt["sent"] > (60 if op == "invite" else 10):
                self._end_step("failed", "timeout")
            return
        if op == "invite":
            rt["sent"] = now
            if not self.conn.invite_name(who):
                self._end_step("failed", "refused: can't invite (party full or name too long)")
        else:
            inviter = next((i for i in self.conn.invites() if (self.conn.invite_from(i) or "").casefold() == who.casefold()), None)
            if inviter is None:
                if now - rt["started"] > 30:
                    self._end_step("failed", f"no_invite from {who}")
                return
            rt["sent"] = now
            self.conn.accept_invite(inviter)

    def _do_say(self, step, now, me) -> None:
        self.said_at = [t for t in self.said_at if now - t < 60]
        if now - self.last_say < CHAT_EVERY or len(self.said_at) >= CHAT_PER_MINUTE:
            if now - self.step_rt["started"] > 75:      # longer than the per-minute window
                self._end_step("failed", "rate_limited")
            return
        self.conn.say("say", step["args"]["text"])
        self.last_say = now
        self.said_at.append(now)
        self.said_log = (self.said_log + [(now, step["args"]["text"])])[-6:]
        self._event("said", text=step["args"]["text"][:80])
        for name in self.talking_with:                # an answer keeps the conversation open
            self.talking_with[name] = max(self.talking_with[name], now + CONVERSATION_S)
        self._end_step("done")

    def _do_follow(self, step, now, me) -> None:
        """Stay near a named player and (if assist) help fight what they fight."""
        args, rt = step["args"], self.step_rt
        if rt.get("replace_with") is not None:
            self._end_step("replaced")
            return
        met = self._until_met(step, now, me)
        if met:
            self._end_step("done", f"until {met}")
            return
        who = str(args["who"]).casefold()
        seen = {e.id: e for e in self.conn.nearby(3000)}
        for mid in list(rt.get("fought", {})):            # kills, measured as in hunt
            e = seen.get(mid)
            if (e is None or e.hp <= 0) and mid not in rt.setdefault("counted", set()):
                rt["counted"].add(mid)
                rt["kills"] = rt.get("kills", 0) + 1
        leader = next((e for e in seen.values() if e.kind == "player" and str(e.name).casefold() == who), None)
        if leader is None:
            if rt.get("lost_since") is None:
                rt["lost_since"] = now
                self._event("follow_lost", who=args["who"])
            if now - rt["lost_since"] > FOLLOW_LOST_S:
                self._end_step("failed", f"lost_sight of {args['who']}")
            elif rt.get("last_seen"):
                self._travel_to(now, rt["last_seen"], 150, f"{step.get('id')}: to where {args['who']} was")
            return
        if rt.get("lost_since") is not None:
            rt["lost_since"] = None
            rt.pop("travel", None)
        rt["last_seen"] = (leader.x, leader.y)
        if self._support(now, me):
            return
        if self._attackers(me):
            self._when_attacked(now, me)
            return
        if args.get("assist", True):
            current = seen.get(rt.get("attacking")) if rt.get("attacking") else None
            tid = getattr(leader, "target_id", None)
            helping = seen.get(tid) if tid else None
            target = next((t for t in (helping, current)
                           if t is not None and t.kind in ("monster", "unknown") and t.hp > 0
                           and _dist(leader, t) <= 1200), None)
            if target is not None:
                self._fight(target, now)
                return
        stay = float(args.get("distance", 300))
        gap = _dist(me, leader)
        if gap > stay:
            # Walk to a point on my side of them, half the chosen distance away.
            k = (gap - stay * 0.5) / gap
            point = (me.x + (leader.x - me.x) * k, me.y + (leader.y - me.y) * k)
            tr = rt.get("travel")
            if tr is None or math.hypot(tr.target[0] - point[0], tr.target[1] - point[1]) > stay * 0.5:
                rt.pop("travel", None)
            result = self._travel_to(now, point, stay * 0.4, f"{step.get('id')}: follow {args['who']}")
            if result in (ARRIVED, NO_PROGRESS):
                rt.pop("travel", None)
        else:
            rt.pop("travel", None)

    HANDLERS = {"travel": _do_travel, "hunt": _do_hunt, "rest": _do_rest, "idle": _do_idle,
                "return_town": _do_return_town, "use_item": _do_use_item, "party": _do_party, "say": _do_say,
                "follow": _do_follow}

    # ---------------- one tick ----------------
    def tick(self, now: float | None = None) -> None:
        now = self.conn.now() if now is None else now
        me = self.conn.me()
        # Death (on_death: revive in town), then hold for the AI.
        if me.dead:
            if self.dead_since is None:
                self.dead_since = now
                self.status = DEAD
                step = self.queue[self.index].get("id") if self.index < len(self.queue) else None
                self._event("died", step=step, level=me.level, map=str(getattr(self.conn, "map_name", "")))
            elif now - self.dead_since > 3 + jitter(0, 2):
                self.conn.revive()
            return
        if self.dead_since is not None:
            self.dead_since = None
            self._event("revived")
            self._hold("death")
            return
        if me.level > self.level_seen:
            self.level_seen = me.level
            self._event("level_up", level=me.level)
            self._ask("level_up", level=me.level)
        if self.status == RUNNING and self.index < len(self.queue):
            self.step_rt["hp_min_pct"] = min(self.step_rt.get("hp_min_pct", me.hp_pct()), me.hp_pct())
        # The safety reflex comes first, always (BUILD-SPEC 5).
        result = self.safety.step(now, self.rules)
        if result == "active":
            if self.status != SAFETY:
                self.paused_status = self.status
                self.status = SAFETY
                self._event("pause", episode=self.safety.episode["id"] if self.safety.episode else None,
                            reason="safety", step=self.queue[self.index].get("id") if self.index < len(self.queue) else None,
                            pos=[int(me.x), int(me.y)])
            return
        if result == "failed":
            if not self.wants_logout:
                self.wants_logout = True
                self.alerts("stop", "safety_failed", episode=getattr(self.safety, "last_result", (None, None))[1])
                self.save(force=True, offline_reason="safety_failed")
            return
        if result in ("healed", "escaped", "arrived_town", "died") or self.status == SAFETY:
            episode = getattr(self.safety, "last_result", (None, None))[1]
            after = (self.rules.get("safety") or {}).get("after_safety", "hold_and_ask")
            was = getattr(self, "paused_status", RUNNING)
            if getattr(self, "order_during_safety", False):
                self.order_during_safety = False
                self.status = RUNNING
                self._event("resume", episode=episode, how="ai_order")
                self._start_step()
            elif after == "resume_when_hp" and was == RUNNING and self.index < len(self.queue):
                self.status = "WAIT_RESUME"
                self.resume_episode = episode
            elif was in (RUNNING, HOLD, NO_ORDER, "WAIT_RESUME"):
                self._event("resume", episode=episode, how="hold_after_safety")
                self._hold("safety_hold", episode=episode, result=result)
            return
        if self.status == "WAIT_RESUME":
            resume_hp = float((self.rules.get("safety") or {}).get("resume_hp", 80))
            if me.hp_pct() >= resume_hp:
                self.status = RUNNING
                self.step_rt.pop("travel", None)
                self.step_rt["arrived"] = False
                self._event("resume", episode=getattr(self, "resume_episode", None), how="rule_after_safety",
                            hp=round(me.hp_pct()))
            else:
                self._when_attacked(now, me)
            return
        if now < self.next_act:
            return
        self.next_act = now + 0.25
        self._invites(now)
        self._listen(now)
        fighting = bool(self._attackers(me))
        if self._heal_rule(now, me, fighting):
            return
        if self.think is not None:
            self.think.retry_due(now)
            if self.order is not None and not self.asked_think_again and \
                    now - self.order_loaded_at >= 60 * self.order.think_again_minutes:
                self.asked_think_again = True
                self._ask("think_again")
        if self.status in (HOLD, NO_ORDER):
            self._tick_hold(now, me)
        elif self.status == RUNNING:
            if self.index >= len(self.queue):
                self._hold("queue_empty")
            else:
                step = self._step()
                self.HANDLERS[step["do"]](self, step, now, me)
                self.step_rt["last_tick"] = now
        self.save()

    def summary(self) -> dict:
        step = self.queue[self.index] if self.status == RUNNING and self.index < len(self.queue) else None
        return {"status": self.status, "hold_reason": self.hold_reason if self.status in (HOLD, NO_ORDER) else None,
                "order_id": self.order.order_id if self.order else None,
                "step": {"id": step.get("id"), "do": step["do"], "args": step.get("args"),
                         "why": step.get("why")} if step else None,
                "queue_left": max(0, len(self.queue) - self.index - (1 if step else 0)),
                "rules": self.rules, "suspended": bool(self.suspended),
                "safety_episode": self.safety.episode["id"] if self.safety.episode else None,
                "needs_review": self.safety.failed,
                "waiting_for_ai_s": round(self.conn.now() - self.hold_since) if self.status in (HOLD, NO_ORDER) else 0}


def load_town_points(resource_dir) -> dict[str, tuple[float, float]]:
    """Each map's start point from mapinfo.txt (column 4, in tiles; world units are tiles x 100).
    For garner that is Argent City (2202,2782 -> 220200,278200)."""
    out: dict[str, tuple[float, float]] = {}
    if not resource_dir:
        return out
    path = Path(resource_dir) / "mapinfo.txt"
    try:
        text = path.read_text(encoding="cp1252", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("//"):
            continue
        f = line.split("\t")
        if len(f) < 5 or "," not in f[4]:
            continue
        try:
            x, y = (float(v) for v in f[4].split(",")[:2])
        except ValueError:
            continue
        out[f[1].strip().casefold()] = (x * 100.0, y * 100.0)
    return out


