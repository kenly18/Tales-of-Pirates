"""Small managed-runner services used by the model-owned live path only."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
MAX_LEASE_HOURS = 12.0


def write_json_atomic(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1, default=str)
        for _ in range(4):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.05)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class EventLog:
    """JSON Lines per bot per day; listeners cannot break the game loop."""
    def __init__(self, directory: Path | None):
        self.dir = Path(directory) if directory else None
        self.lock = threading.Lock()
        self.errors = 0
        self.listeners = []

    def subscribe(self, callback) -> None:
        if callable(callback):
            self.listeners.append(callback)

    def log(self, bot: str, kind: str, **fields) -> None:
        now = datetime.now(timezone.utc)
        row = {"schema": SCHEMA, "ts": now.isoformat(timespec="seconds"), "bot": bot, "type": kind}
        row.update(fields)
        if self.dir is not None:
            try:
                with self.lock:
                    self.dir.mkdir(parents=True, exist_ok=True)
                    with open(self.dir / f"{bot}-{now:%Y%m%d}.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            except OSError:
                self.errors += 1
        for callback in tuple(self.listeners):
            try:
                callback(dict(row))
            except Exception:
                continue


def character_state(ch, now: float) -> dict:
    """Serialize only the order-executor character shape used by run_world."""
    conn, me = ch.conn, ch.conn.me()
    profile = getattr(ch, "profile", None)
    traits = ({key: getattr(profile, key) for key in
               ("achievement", "social", "immersion", "caution", "aggression", "chattiness", "patience")}
              if profile is not None else {})
    nearby = []
    for entity in sorted(conn.nearby(1500), key=lambda e: (e.x - me.x) ** 2 + (e.y - me.y) ** 2)[:15]:
        nearby.append({"name": entity.name, "kind": entity.kind, "level": entity.level,
                       "hp_pct": round(entity.hp_pct()) if entity.max_hp else None,
                       "dist": int(((entity.x - me.x) ** 2 + (entity.y - me.y) ** 2) ** 0.5),
                       "attacking_me": entity.target_id == me.id})
    bag_known = bool(getattr(me, "bag_known", False))
    bag_items = ({str(i): {"name": conn.items.name(i) if hasattr(conn, "items") else str(i), "n": n}
                  for i, n in (getattr(me, "bag_ids", None) or {}).items()} if bag_known else None)
    executor = getattr(ch, "executor", None)
    return {"bot": ch.name, "profile": profile.summary() if profile else "individual character",
            "traits": traits, "level": me.level, "job": me.job, "map": str(conn.map_name),
            "position": [int(me.x), int(me.y)], "hp_pct": round(me.hp_pct()),
            "sp_pct": round(100 * me.sp / me.max_sp) if me.max_sp else None, "gold": me.gold,
            "bag": (f"{me.slots_used()}/{me.bag_size}" if bag_known else "unknown"),
            "dead": me.dead, "party": conn.party_roster(), "xp": me.xp, "sp": me.sp,
            "max_sp": me.max_sp, "hp": me.hp, "max_hp": me.max_hp, "bag_items": bag_items,
            "skills": sorted(conn.skill_levels()) if hasattr(conn, "skill_levels") else None,
            "nearby": nearby, "pending_party_invites": [], "decision": None, "target": None,
            "goals": {}, "intents": [],
            "session_minutes": round((now - getattr(ch, "session_started", now)) / 60, 1),
            "best_spots": [], "friends": [], "recent": [], "career": None, "self_care": None,
            "character_ai": getattr(ch, "character_ai_status", {"enabled": False}),
            "executor": executor.summary() if executor is not None else None}


class StateWriter:
    def __init__(self, directory: Path, every: float = 5.0):
        self.dir = Path(directory)
        self.every = every
        self.next_write = 0.0
        self.errors = 0
        self.last_error = ""

    def write(self, now: float, characters: list, society=None) -> None:
        if now < self.next_write:
            return
        self.next_write = now + self.every
        world = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "online": [], "parties": [], "areas": {}}
        for ch in characters:
            try:
                state = character_state(ch, now)
            except Exception as exc:
                self.errors += 1
                self.last_error = f"{ch.name}: {exc}"
                continue
            ai = state.get("character_ai") or {}
            ai_summary = {k: ai[k] for k in ("enabled", "provider", "model", "pending", "last_result",
                                               "last_result_at", "trigger", "error", "last_plan",
                                               "active_plan", "plan_expires_in_seconds", "worker_running",
                                               "queued", "request_age_seconds", "request_seconds") if k in ai}
            world["online"].append({k: state[k] for k in ("bot", "level", "job", "map", "hp_pct", "party")}
                                   | {"activity": ((state["executor"] or {}).get("status")
                                                   if state.get("executor") else None),
                                      "character_ai": ai_summary})
            world["areas"].setdefault(state["map"], [
                {k: a[k] for k in ("key", "monster", "level", "x", "y", "spawns")}
                | ({"points": len(a["points"]), "level_min": a.get("level_min"),
                    "monsters": [(m["name"], m["level"], m["spawns"]) for m in a.get("monsters", [])]}
                   if "points" in a else {}) for a in ch.areas()])
            try:
                write_json_atomic(self.dir / f"{ch.name}.json", state)
            except OSError as exc:
                self.errors += 1
                self.last_error = str(exc)
        try:
            write_json_atomic(self.dir / "world.json", world)
        except OSError as exc:
            self.errors += 1
            self.last_error = str(exc)


class ManagerLease:
    """Rule 0 gate for the live runner."""
    def __init__(self, path: Path, every: float = 5.0):
        self.path = Path(path)
        self.every = every
        self.next_read = 0.0
        self.ok = False
        self.manager = None
        self.until = None
        self.why = "no AI manager has checked in"

    def check(self, now: float, wall: datetime | None = None) -> bool:
        if now < self.next_read:
            return self.ok
        self.next_read = now + self.every
        self.ok, self.manager, self.until, self.why = read_lease(self.path, wall)
        return self.ok

    def describe(self) -> dict:
        return {"ok": self.ok, "manager": self.manager,
                "until": self.until.isoformat(timespec="seconds") if self.until else None,
                "why": self.why}


def read_lease(path: Path, wall: datetime | None = None):
    wall = wall or datetime.now(timezone.utc).astimezone()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False, None, None, "no AI manager has checked in"
    except (OSError, ValueError) as exc:
        return False, None, None, f"manager.json unreadable: {exc}"
    if not isinstance(data, dict):
        return False, None, None, "manager.json is not an object"
    who = str(data.get("manager") or "").strip()
    if not who:
        return False, None, None, "manager.json names no manager"
    try:
        since = datetime.fromisoformat(str(data["since"]))
        until = datetime.fromisoformat(str(data["until"]))
        if since.tzinfo is None or until.tzinfo is None:
            raise ValueError("times need a UTC offset")
    except (KeyError, ValueError) as exc:
        return False, who, None, f"manager.json times: {exc}"
    if (until - since).total_seconds() > MAX_LEASE_HOURS * 3600 + 60:
        return False, who, until, f"a check-in lasts at most {MAX_LEASE_HOURS:.0f} hours"
    if until <= wall:
        return False, who, until, f"{who}'s check-in ran out at {until.isoformat(timespec='minutes')}"
    return True, who, until, f"managed by {who} until {until.isoformat(timespec='minutes')}"

