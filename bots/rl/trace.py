"""Record observed live transitions during normal supervised play.

The trace is local-only. It describes what the server reported; intent_activity is
the bot's high-level choice, not proof that a movement or attack packet succeeded.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime
from pathlib import Path

from .bridge import FEATURES, observe


class LiveTrace:
    def __init__(self, root, knowledge=None, every_seconds=1, max_bytes=2_000_000,
                 max_archives=3):
        if every_seconds < 1:
            raise ValueError("trace interval must be at least one second")
        if max_bytes < 1 or max_archives < 0:
            raise ValueError("trace retention limits must be positive")
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.knowledge = knowledge
        self.every_seconds = float(every_seconds)
        self.max_bytes = int(max_bytes)
        self.max_archives = int(max_archives)
        self.last = {}
        self.previous = {}

    def _append(self, safe: str, line: str) -> None:
        """Keep the current file readable by the Control Room and bound retained history.

        Rotate at local midnight or before the current file exceeds max_bytes. Old
        files are kept as complete JSONL rows; at most max_archives are retained.
        """
        path = self.root / f"{safe}.jsonl"
        today = datetime.fromtimestamp(time.time()).strftime("%Y%m%d")
        encoded = line.encode("utf-8")
        if path.exists() and path.stat().st_size:
            stat = path.stat()
            day = datetime.fromtimestamp(stat.st_mtime).strftime("%Y%m%d")
            if day != today or stat.st_size + len(encoded) > self.max_bytes:
                # Earlier versions could leave an unbounded active trace. Preserve
                # only its last complete rows before archiving it.
                if stat.st_size > self.max_bytes:
                    with path.open("rb") as handle:
                        handle.seek(-self.max_bytes, 2)
                        chunk = handle.read()
                        tail = chunk.split(b"\n", 1)[1] if b"\n" in chunk else b""
                    path.write_bytes(tail)
                if self.max_archives:
                    archive = self.root / f"{safe}-{day}-{time.time_ns()}.jsonl"
                    path.replace(archive)
                else:
                    path.unlink()
                archives = sorted(self.root.glob(f"{safe}-????????-*.jsonl"))
                for old in archives[:-self.max_archives] if self.max_archives else archives:
                    old.unlink()
        with path.open("ab") as handle:
            handle.write(encoded)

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
        self._append(safe, json.dumps(row, ensure_ascii=False) + "\n")
        self.last[name] = now
        self.previous[name] = (current, activity)
