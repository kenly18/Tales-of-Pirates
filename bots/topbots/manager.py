"""The manager AI's side: what it reads, what it may write, and the Llama planner.

The manager (Llama on ai01, or ChatGPT/Claude/the owner in a session) never moves,
fights, trades or types for a bot. It reads files and writes suggestions:

  state/<Bot>.json         now: level, HP, map, party, current decision and why, goals,
                           memory highlights, recent events (rewritten every few seconds)
  state/world.json         everyone online, the parties and their plans, the hunting
                           areas (with keys) on each map in use
  logs/<Bot>-YYYYMMDD.jsonl every decision with its reason, invites, party changes,
                           deaths, intents accepted or rejected (L1, one event per line)
  intents/<Bot>.json       the manager's suggestions (see IntentBox for the format)
  intents/<Bot>.ack.json   what happened to each one: accepted, or rejected and why

Every intent is validated against the game data and the bot's situation before the bot's
mind even sees it, and the mind still treats it as a wish (it won't walk into danger).
Nothing here holds or logs a password.
"""
from __future__ import annotations

import json
import os
import random
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .brain import clean_line
from .game_knowledge import planning_guide_context
from .mind import Intent

VERBS = ("set_goal", "prefer_spot", "avoid_spot", "seek_party", "leave_party", "go_to_town",
         "retreat", "say", "take_break", "choose_class")
GOAL_KINDS = ("level", "explore", "social", "gold", "rest")
MAX_MINUTES = 6 * 60
SAY_EVERY = 60.0


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, default=str)
        for _ in range(4):                      # Windows: a reader may hold the file briefly
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.05)
        os.replace(tmp, path)                   # last try; let the error reach the caller
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class EventLog:
    """JSON Lines per bot per day. Never raises into the game loop."""

    SCHEMA = 1

    def __init__(self, directory: Path | None):
        self.dir = Path(directory) if directory else None
        self.lock = threading.Lock()
        self.errors = 0

    def log(self, bot: str, kind: str, **fields) -> None:
        if self.dir is None:
            return
        now = datetime.now(timezone.utc)
        row = {"schema": self.SCHEMA, "ts": now.isoformat(timespec="seconds"), "bot": bot, "type": kind}
        row.update(fields)
        try:
            with self.lock:
                self.dir.mkdir(parents=True, exist_ok=True)
                with open(self.dir / f"{bot}-{now:%Y%m%d}.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, default=str) + "\n")
        except OSError:
            self.errors += 1


class IntentBox:
    """Reads and validates suggestions for one bot.

    File `intents/<Bot>.json`:
        {"intents": [{"seq": 3, "verb": "prefer_spot", "args": {"spot": "garner:bubbleclam:2"},
                      "reason": "quest drop", "source": "llama", "minutes": 30}]}

    `seq` must grow; an entry is applied once. Verbs and arguments:
        set_goal     {"kind": level|explore|social|gold|rest, "value": number or text}
        prefer_spot  {"spot": area key from state/world.json}   (safe for the weakest member)
        avoid_spot   {"spot": area key}
        seek_party   {}            leave_party {}            go_to_town {}
        retreat      {}            (applied at once, even mid-fight)
        say          {"text": one short line}                (local chat, at most once a minute)
        take_break   {"minutes": 5-30}
    """

    def __init__(self, directory: Path, character, log=print, events: EventLog | None = None):
        self.dir = Path(directory)
        self.ch = character
        self.log = log
        self.events = events
        self.path = self.dir / f"{character.name}.json"
        self.ack_path = self.dir / f"{character.name}.ack.json"
        self.mtime = None
        self.last_seq = -1
        self.acks: dict[str, dict] = {}
        # Remember what was already applied, so a restart doesn't apply it again.
        try:
            old = json.loads(self.ack_path.read_text(encoding="utf-8"))
            if isinstance(old, dict):
                self.acks = {k: v for k, v in old.items() if isinstance(v, dict)}
                self.last_seq = max((int(k) for k in self.acks if k.lstrip("-").isdigit()), default=-1)
        except (OSError, ValueError):
            pass
        self.last_say = -1e9
        self.next_poll = 0.0

    def poll(self, now: float) -> None:
        if now < self.next_poll:
            return
        self.next_poll = now + 2.0
        try:
            stat = self.path.stat()
        except OSError:
            return
        if stat.st_mtime_ns == self.mtime:
            return
        self.mtime = stat.st_mtime_ns
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            entries = data.get("intents", []) if isinstance(data, dict) else data
            if not isinstance(entries, list):
                raise ValueError("intents must be a list")
        except (OSError, ValueError) as exc:
            self._ack(-1, "rejected", f"unreadable file: {exc}")
            return
        for raw in sorted((e for e in entries if isinstance(e, dict)), key=lambda e: e.get("seq", -1)):
            try:
                seq = int(raw.get("seq"))
            except (TypeError, ValueError):
                self._ack(-1, "rejected", "missing seq")
                continue
            if seq <= self.last_seq:
                continue
            self.last_seq = seq
            ok, why, intent = self.validate(raw, now)
            self._ack(seq, "accepted" if ok else "rejected", why)
            if ok:
                self.apply(intent, now)

    def validate(self, raw: dict, now: float) -> tuple[bool, str, Intent | None]:
        verb = raw.get("verb")
        args = raw.get("args") or {}
        source = clean_line(raw.get("source", "manager"), 20) or "manager"
        reason = clean_line(raw.get("reason", ""), 120) or "no reason given"
        if verb not in VERBS:
            return False, f"unknown verb {verb!r}", None
        if not isinstance(args, dict):
            return False, "args must be an object", None
        try:
            minutes = float(raw.get("minutes", 30))
        except (TypeError, ValueError):
            return False, "minutes must be a number", None
        if not 0 < minutes <= MAX_MINUTES:
            return False, f"minutes must be between 0 and {MAX_MINUTES}", None
        seq = int(raw["seq"])
        expires = now + 60 * minutes
        ch = self.ch
        if verb == "set_goal":
            if args.get("kind") not in GOAL_KINDS:
                return False, f"goal kind must be one of {', '.join(GOAL_KINDS)}", None
            args = {"kind": args["kind"], "value": clean_line(args.get("value", ""), 40)}
        elif verb in ("prefer_spot", "avoid_spot"):
            areas = {a["key"]: a for a in ch.areas()}
            spot = args.get("spot")
            if spot not in areas:
                return False, f"{spot!r} is not a hunting area on {ch.conn.map_name}", None
            if verb == "prefer_spot":
                sit = ch.situation(now)
                weakest = ch.mind.safe_level(sit)
                if areas[spot]["level"] > weakest + 3:
                    return False, (f"{spot} is level {areas[spot]['level']}, too strong for the weakest "
                                   f"member (level {weakest})"), None
            args = {"spot": spot}
        elif verb == "say":
            text = clean_line(args.get("text", ""), 80)
            if not text:
                return False, "empty line", None
            if now - self.last_say < SAY_EVERY:
                return False, "said something less than a minute ago", None
            args = {"text": text}
        elif verb == "choose_class":
            k = getattr(ch, "knowledge", None)
            if k is None:
                return False, "this world runs without game knowledge", None
            from .knowledge import JOB_IDS, JOBS
            job = JOB_IDS.get(str(args.get("class", "")).strip().casefold())
            if job is None or job not in k.promotions:
                return False, f"{args.get('class')!r} is not a class this server promotes to", None
            body = ch._body()
            p = k.promotions[job]
            if p.bodies and body not in p.bodies:
                return False, f"a {JOBS[job]} can't be a body type {body} here (allowed: {p.bodies})", None
            current = ch.conn.job_id() if hasattr(ch.conn, "job_id") else 0
            if p.from_job not in (None, current) and p.from_job not in (ch.career.first_class,):
                return False, f"{JOBS[job]} comes after {JOBS.get(p.from_job)}, not {JOBS.get(current)}", None
            args = {"class": JOBS[job], "job": job}
        elif verb == "take_break":
            try:
                m = float(args.get("minutes", 10))
            except (TypeError, ValueError):
                return False, "break minutes must be a number", None
            if not 5 <= m <= 30:
                return False, "a break is 5 to 30 minutes", None
            if ch._in_fight():
                return False, "in a fight; try again after it", None
            args = {"minutes": m}
        else:
            args = {}
        return True, "ok", Intent(seq, verb, args, reason, source, expires)

    def apply(self, intent: Intent, now: float) -> None:
        ch = self.ch
        if intent.verb == "say":
            self.last_say = now
            ch.conn.say("say", intent.args["text"])
        elif intent.verb == "take_break":
            ch.state.afk_until = now + 60 * intent.args["minutes"]
            ch.state.afk_hp = ch.conn.me().hp
        elif intent.verb == "choose_class":
            ch.career.set_class(intent.args["job"], intent.source, intent.reason)
            ch.career.choose(ch.knowledge, ch.profile, ch._body(), random.Random(f"career:{ch.name}"))
            ch.next_career = now
        else:
            ch.mind.add_intent(intent)
        ch.next_think = now                         # reconsider straight away
        ch.mind.memory.note("intent", f"{intent.source} suggested {intent.verb}: {intent.reason}")
        self.log(f"{ch.name}: {intent.source} suggests {intent.verb} {intent.args or ''} ({intent.reason})")

    def _ack(self, seq, status: str, why: str) -> None:
        self.acks[str(seq)] = {"status": status, "why": why,
                               "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if self.events is not None:
            self.events.log(self.ch.name, "intent", seq=seq, status=status, why=why)
        try:
            _write_json(self.ack_path, self.acks)
        except OSError:
            pass


def character_state(ch, now: float) -> dict:
    me = ch.conn.me()
    d = ch.decision
    mem = ch.mind.memory
    best = sorted(((k, v.xp_per_min(), v.visits, len(v.deaths)) for k, v in mem.spots.items()),
                  key=lambda r: -r[1])[:5]
    friends = sorted(((n, round(p.liking(), 2)) for n, p in mem.people.items()), key=lambda r: -r[1])[:5]
    return {
        "bot": ch.name, "profile": ch.profile.summary(), "traits": ch._traits(),
        "level": me.level, "job": me.job, "map": str(ch.conn.map_name),
        "position": [int(me.x), int(me.y)], "hp_pct": round(me.hp_pct()),
        "sp_pct": round(100 * me.sp / me.max_sp) if me.max_sp else None, "gold": me.gold,
        "bag": f"{me.slots_used()}/{me.bag_size}" if getattr(me, "bag_known", False) else "unknown",
        "dead": me.dead, "party": ch.conn.party_roster(),
        "decision": {"activity": d.activity, "spot": d.spot, "reason": d.reason, "scores": d.scores,
                     "wants_party": d.wants_party} if d else None,
        "target": ch.state.target, "goals": ch.mind.goals(now),
        "intents": [{"seq": i.seq, "verb": i.verb, "args": i.args, "source": i.source}
                    for i in ch.mind.active_intents(now)],
        "session_minutes": round((now - ch.session_start) / 60, 1),
        "best_spots": [{"spot": k, "xp_per_min": round(r), "visits": v, "deaths": dth} for k, r, v, dth in best],
        "friends": [{"name": n, "liking": lk} for n, lk in friends],
        "recent": mem.events[-10:],
        "career": ch.career.summary() if getattr(ch, "knowledge", None) is not None else None,
        "self_care": ch.selfcare.summary() if getattr(ch, "selfcare", None) is not None else None,
    }


class StateWriter:
    def __init__(self, directory: Path, every: float = 5.0):
        self.dir = Path(directory)
        self.every = every
        self.next_write = 0.0
        self.errors = 0
        self.last_error = ""

    def write(self, now: float, characters: list, society) -> None:
        if now < self.next_write:
            return
        self.next_write = now + self.every
        world = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "online": [], "parties": [], "areas": {}}
        for ch in characters:
            try:
                state = character_state(ch, now)
            except Exception as exc:             # a half-logged-in bot must not stop the others
                self.errors += 1
                self.last_error = f"{ch.name}: {exc}"
                continue
            world["online"].append({k: state[k] for k in ("bot", "level", "job", "map", "hp_pct", "party")}
                                   | {"activity": (state["decision"] or {}).get("activity")})
            world["areas"].setdefault(state["map"], [
                {k: a[k] for k in ("key", "monster", "level", "x", "y", "spawns")} for a in ch.areas()])
            try:
                _write_json(self.dir / f"{ch.name}.json", state)
            except OSError as exc:
                self.errors += 1
                self.last_error = str(exc)
        if society is not None:
            for key, plan in society.plans.items():
                world["parties"].append({"members": sorted(key), "spot": plan.spot,
                                         "minutes": round((now - plan.formed_at) / 60, 1), "votes": plan.votes})
        try:
            _write_json(self.dir / "world.json", world)
        except OSError as exc:
            self.errors += 1
            self.last_error = str(exc)


PLANNER_SYSTEM = """You are the manager of characters in the online game Tales of Pirates.
Each character is a bot with its own personality that plays like a person. You see one
character's state and a supplemental game_guide. Suggest at most two changes that a real
player in its position might make next: a goal, a hunting area, looking for a party, leaving
a party, going to town, a break, or one short chat line in its voice. Only use hunting area
keys listed in areas_here. Prefer areas at or below the level of the weakest party member.
The live server state and current area list are authoritative; game_guide describes other
server versions and is qualitative context. Never invent coordinates, map areas, drops,
portal schedules, or stat ratios. Never recommend ACC/dexterity allocation for Cleric.
The owner's phase plan is guidance, not proof a level cap is enforced; an open test portal
does not mean progression is approved. If things are fine, suggest nothing. Reply with JSON
only: {"intents": [{"verb": ..., "args": {...}, "reason": "...", "minutes": 30}]}"""


class LlamaPlanner:
    """Every so often, ask the model for a character's next goals; feed the answer through
    the same IntentBox validation as anyone else. Runs off the game loop; never raises."""

    def __init__(self, ollama, every_minutes: float = 20.0, log=print, events: EventLog | None = None):
        self.ai = ollama
        self.every = 60 * every_minutes
        self.log = log
        self.events = events
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pending: dict[str, object] = {}
        self.next_at: dict[str, float] = {}
        self.count: dict[str, int] = {}

    def step(self, now: float, ch, box: IntentBox, areas: list) -> None:
        name = ch.name
        fut = self.pending.get(name)
        if fut is not None:
            if not fut.done():
                return
            del self.pending[name]
            try:
                answer = fut.result()
                entries = json.loads(answer).get("intents", [])[:2]
            except Exception as exc:
                self.log(f"{name}: manager AI gave no usable plan ({exc})")
                return
            for raw in entries:
                if not isinstance(raw, dict):
                    continue
                # The model's suggestions are numbered on their own, so they never use up the
                # sequence numbers that the intents file (ChatGPT, the owner) relies on.
                n = self.count[name] = self.count.get(name, 0) + 1
                ok, why, intent = box.validate(dict(raw, seq=-n, source="llama"), now)
                box._ack(f"llama-{n}", "accepted" if ok else "rejected", why)
                if ok:
                    box.apply(intent, now)
            return
        if now < self.next_at.setdefault(name, now + random.uniform(30, 120)):
            return
        self.next_at[name] = now + self.every * random.uniform(0.8, 1.2)
        state = character_state(ch, now)
        guide = planning_guide_context(state["job"], state["map"], state["level"])
        # Keep the guide at the front of the payload so optional telemetry trimming can
        # never silently cut off the class/map rules. The list still contains live area keys.
        state = {"game_guide": guide, **state}
        state["areas_here"] = [{k: a[k] for k in ("key", "monster", "level")} for a in areas]
        user = json.dumps(state, default=str, separators=(",", ":"))
        if len(user) > 6000:
            state["recent"] = state.get("recent", [])[-3:]
            state["friends"] = state.get("friends", [])[:3]
            state["best_spots"] = state.get("best_spots", [])[:3]
            user = json.dumps(state, default=str, separators=(",", ":"))
        if len(user) > 6000:
            # Preserve current state, guide, and area keys; history is optional.
            for key in ("recent", "friends", "best_spots", "intents"):
                state.pop(key, None)
                user = json.dumps(state, default=str, separators=(",", ":"))
                if len(user) <= 6000:
                    break
        self.pending[name] = self.pool.submit(self.ai.chat, PLANNER_SYSTEM, user, "json", 300, 0.4)


# ---------------------------------------------------------------- the manager rule
MAX_LEASE_HOURS = 12.0


class ManagerLease:
    """Rule 0 (owner, 2026-11-30): a bot that is not managed by an AI does not run.

    An AI manager (Claude, ChatGPT, later the Llama on ai01) checks in by writing
    `<data_dir>/manager.json` with `manage.py checkin`:

        {"manager": "ChatGPT", "since": "2026-11-30T02:45:00-05:00",
         "until": "2026-11-30T04:45:00-05:00", "note": "watching parties form"}

    While `until` is in the future (and the lease is at most 12 hours long) characters may
    play; when it runs out, or the file is removed or broken, they all log off until a
    manager checks in again. The file is re-read every few seconds.
    """

    def __init__(self, path: Path, every: float = 5.0):
        self.path = Path(path)
        self.every = every
        self.next_read = 0.0
        self.ok = False
        self.manager: str | None = None
        self.until: datetime | None = None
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
    """(ok, manager, until, why) for a manager.json file."""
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


def write_lease(path: Path, manager: str, hours: float, note: str = "",
                wall: datetime | None = None) -> dict:
    if not manager.strip():
        raise ValueError("say who is managing")
    if not 0 < hours <= MAX_LEASE_HOURS:
        raise ValueError(f"hours must be between 0 and {MAX_LEASE_HOURS:.0f}")
    from datetime import timedelta
    wall = wall or datetime.now(timezone.utc).astimezone()
    data = {"manager": manager.strip(), "since": wall.isoformat(timespec="seconds"),
            "until": (wall + timedelta(hours=hours)).isoformat(timespec="seconds"),
            "note": clean_line(note, 200) if note else ""}
    _write_json(Path(path), data)
    return data

