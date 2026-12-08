"""Record observed live transitions during normal supervised play.

The trace is local-only. It describes what the server reported; intent_activity is
the bot's high-level choice, not proof that a movement or attack packet succeeded.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .bridge import FEATURES, observe


class LiveTrace:
    def __init__(self, root, knowledge=None, every_seconds=1):
        if every_seconds < 1:
            raise ValueError("trace interval must be at least one second")
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.knowledge = knowledge
        self.every_seconds = float(every_seconds)
        self.last = {}
        self.previous = {}

    def record(self, name, character, now):
        if now - self.last.get(name, float("-inf")) < self.every_seconds:
            return
        conn = character.conn
        me = conn.me()
        features, target, drop = observe(conn, self.knowledge, radius=2000.0)
        current = {"level": int(me.level), "xp": int(me.xp), "hp": int(me.hp),
                   "x": float(me.x), "y": float(me.y),
                   "gold": int(me.gold), "dead": bool(me.dead),
                   "map": str(getattr(conn, "map_name", ""))}
        prior_sample = self.previous.get(name)
        prior = prior_sample[0] if prior_sample is not None else None
        outcome = None if prior is None else {
            "level_delta": current["level"] - prior["level"],
            # XP counters reset on level-up; keep the raw delta and level change separate.
            "xp_counter_delta": current["xp"] - prior["xp"],
            "hp_delta": current["hp"] - prior["hp"],
            "gold_delta": current["gold"] - prior["gold"],
            "died": current["dead"] and not prior["dead"],
            "map_changed": current["map"] != prior["map"],
            "preceding_intent_activity": prior_sample[1],
        }
        decision = getattr(character, "decision", None)
        activity = str(getattr(decision, "activity", ""))
        row = {"schema": 1, "source": "live_server_observation", "wall_time": time.time(),
               "character": name, "state": current, "features": dict(zip(FEATURES, map(float, features))),
               "intent_activity": activity,
               "target_id": target.id if target else None,
               "loot_id": drop.id if drop else None, "outcome_since_previous": outcome}
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", name)[:64] or "character"
        with (self.root / f"{safe}.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.last[name] = now
        self.previous[name] = (current, activity)
