"""Character-AI actions and the validated intent mailbox.

Each character has one AI player. It receives actions from an optional local model or
from ChatGPT/Claude/Codex through this mailbox. The game controller sends the selected
actions; it never substitutes a rule-selected route when that character has no active plan.
This module reads/writes:

  state/<Bot>.json         now: level, HP, map, party, current decision and why, goals,
                           memory highlights, recent events (rewritten every few seconds)
  state/world.json         everyone online, the parties and their plans
  state/areas.json         the hunting areas (with keys) on each map in use; written when a
                           map first appears (they never change while the runner is up)
  logs/<Bot>-YYYYMMDD.jsonl every decision with its reason, invites, party changes,
                           deaths, intents accepted or rejected (L1, one event per line)
  intents/<Bot>.json       the character AI's selected action (see IntentBox for the format)
  intents/<Bot>.ack.json   what happened to each one: accepted, or rejected and why

Every action is validated against game data and the character's situation before the mind
sees it; its survival safeguards can still refuse an unsafe action.
Nothing here holds or logs a password.
"""
from __future__ import annotations

import hashlib
import json
import secrets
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

CAKE_ID = 10000   # same as live_cake_buyer.CAKE_ID; kept here so this module stays import-light
VERBS = ("set_goal", "prefer_spot", "avoid_spot", "seek_party", "leave_party", "go_to_town",
         "retreat", "say", "take_break", "choose_class", "use_item", "accept_invite")
CHARACTER_AI_ACTIONS = ("prefer_spot", "seek_party", "leave_party", "go_to_town",
                        "take_break", "choose_class", "use_item", "accept_invite")
EXTERNAL_AI_SOURCES = {"chatgpt", "claude", "codex", "external_ai"}
GOAL_KINDS = ("level", "explore", "social", "gold", "rest")
MAX_MINUTES = 6 * 60
SAY_EVERY = 60.0


def _encode_json(data, compact: bool = False) -> str:
    """``compact`` uses the C encoder (json.dump with an indent runs the pure-Python one:
    3 million calls a minute for the live state files, 2026-12-10)."""
    return (json.dumps(data, separators=(",", ":"), default=str) if compact
            else json.dumps(data, indent=1, default=str))


def _write_json(path: Path, data, compact: bool = False) -> None:
    """Write JSON atomically."""
    _write_text(path, _encode_json(data, compact))


def _write_text(path: Path, text: str) -> None:
    """Write a file atomically (a temporary file, then a rename)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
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
        prefer_spot  {"spot": area key from state/areas.json}   (safe for the weakest member)
        avoid_spot   {"spot": area key}
        seek_party   {}            leave_party {}            go_to_town {}
        retreat      {}            (applied at once, even mid-fight)
        say          {"text": one short line}                (local chat, at most once a minute)
        take_break   {"minutes": 5-30}
        use_item     {"item_id": server ID} (known, usable skill book or Newbie chest)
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
            if ok:
                if not self.apply(intent, now):
                    ok, why = False, "the action became unavailable before it ran"
            self._ack(seq, "accepted" if ok else "rejected", why)
            if ok and intent.source.casefold() in EXTERNAL_AI_SOURCES:
                row = {"verb": intent.verb, "args": intent.args, "reason": intent.reason,
                       "source": intent.source, "status": "accepted"}
                self.ch.character_ai_status = {
                    **getattr(self.ch, "character_ai_status", {}),
                    "enabled": True, "provider": "external", "pending": False,
                    "last_result": "applied", "last_result_at": datetime.now(timezone.utc).isoformat(
                        timespec="seconds"), "last_plan": [row],
                }

    def has_character_ai_action(self, now: float) -> bool:
        """For ChatGPT/Claude control, don't fall back to a rule-selected activity."""
        ch = self.ch
        if ch.selfcare.pending is not None:
            return True                         # wait for the server's item-use result
        if now < getattr(ch.state, "afk_until", 0.0):
            return True                         # the character chose a break
        roster = ch.conn.party_roster()
        for intent in ch.mind.active_intents(now):
            if intent.source.casefold() not in EXTERNAL_AI_SOURCES:
                continue
            if intent.verb == "prefer_spot":
                spot = intent.args.get("spot")
                if spot and ch.mind.unreachable.get(spot, 0.0) <= now:
                    return True
            elif intent.verb == "go_to_town":
                return True
            elif intent.verb == "seek_party" and not roster:
                return True
            elif intent.verb == "leave_party" and roster:
                return True
        return False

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
            from .class_guides import class_fits_body
            if not class_fits_body(JOBS[job], body):
                # Owner 2026-12-11: a Lance is never a Champion (no greatswords for it past Lv25).
                return False, f"a body type {body} can't wear {JOBS[job]} gear (owner rule)", None
            current = ch.conn.job_id() if hasattr(ch.conn, "job_id") else 0
            if p.from_job not in (None, current) and p.from_job not in (ch.career.first_class,):
                return False, f"{JOBS[job]} comes after {JOBS.get(p.from_job)}, not {JOBS.get(current)}", None
            args = {"class": JOBS[job], "job": job}
        elif verb == "use_item":
            k = getattr(ch, "knowledge", None)
            if k is None:
                return False, "this world runs without item knowledge", None
            try:
                item = int(args.get("item_id"))
            except (TypeError, ValueError):
                return False, "item_id must be a server item ID", None
            bag = {int(item_id): int(count) for item_id, count in
                   (getattr(ch.conn.me(), "bag_ids", None) or {}).items()}
            if bag.get(item, 0) <= 0:
                return False, f"item {item} is not in the character's inventory", None
            if ch._in_fight():
                return False, "in a fight; use the item after combat", None
            if ch.selfcare.pending is not None:
                return False, "waiting for the previous item-use result", None
            if now < ch.selfcare.next_at:
                return False, f"wait {ch.selfcare.next_at - now:.1f}s before another item use", None
            me = ch.conn.me()
            job = ch.conn.job_id() if hasattr(ch.conn, "job_id") else 0
            if item in k.chests:
                free = max(0, int(getattr(me, "bag_size", 0)) - int(me.slots_used()))
                allowed, why = k.chest_openable(item, job, me.level, free)
            elif item in k.books:
                allowed, why = k.book_usable(item, job, me.level, ch.conn.skill_levels())
            else:
                return False, f"item {item} is not a known skill book or Newbie chest", None
            if not allowed:
                return False, why, None
            args = {"item_id": item}
        elif verb == "accept_invite":
            if ch.conn.party_roster():
                return False, "already in a party", None
            if ch._in_fight():
                return False, "in a fight; decide after combat", None
            name = clean_line(args.get("name", ""), 32)
            invite = next((invite_id for invite_id in ch.conn.invites()
                           if (ch.conn.invite_from(invite_id) or "").casefold() == name.casefold()), None)
            if invite is None or not name:
                return False, f"no current invite from {name!r}", None
            info = ch.society.member_info(name) if ch.society is not None else None
            inviter_level = info.get("level") if info else None
            if inviter_level is not None and abs(int(inviter_level) - int(ch.conn.me().level)) > 6:
                return False, f"{name} is too far away in level", None
            args = {"name": name, "invite_id": invite}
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

    def apply(self, intent: Intent, now: float) -> bool:
        ch = self.ch
        if intent.verb == "say":
            self.last_say = now
            ch.conn.say("say", intent.args["text"])
        elif intent.verb == "take_break":
            ch.state.afk_until = now + 60 * intent.args["minutes"]
            ch.state.afk_hp = ch.conn.me().hp
        elif intent.verb == "use_item":
            busy = ch._in_fight() or (ch.decision is not None and ch.decision.activity == "retreat")
            if ch.selfcare.choose_item(intent.args["item_id"], now, busy) is None:
                return False
        elif intent.verb == "accept_invite":
            ch.conn.accept_invite(intent.args["invite_id"])
        elif intent.verb == "choose_class":
            ch.career.set_class(intent.args["job"], intent.source, intent.reason)
            ch.next_career = now
        else:
            ch.mind.add_intent(intent)
        ch.next_think = now                         # reconsider straight away
        ch.mind.memory.note("intent", f"{intent.source} suggested {intent.verb}: {intent.reason}")
        self.log(f"{ch.name}: {intent.source} suggests {intent.verb} {intent.args or ''} ({intent.reason})")
        return True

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
    conn = ch.conn
    d = ch.decision
    mem = ch.mind.memory
    invitations = []
    for invite_id in (ch.conn.invites() if hasattr(ch.conn, "invites") else []):
        name = ch.conn.invite_from(invite_id) or "" if hasattr(ch.conn, "invite_from") else ""
        if not name:
            continue
        info = ch.society.member_info(name) if ch.society is not None else None
        invitations.append({"name": name, "level": info.get("level") if info else None,
                            "job": info.get("job") if info else None})
    best = sorted(((k, v.xp_per_min(), v.visits, len(v.deaths)) for k, v in mem.spots.items()),
                  key=lambda r: -r[1])[:5]
    friends = sorted(((n, round(p.liking(), 2)) for n, p in mem.people.items()), key=lambda r: -r[1])[:5]
    knowledge = getattr(ch, "knowledge", None)
    item_table = getattr(conn, "items", None)
    item_policy = getattr(conn, "item_policy", None)
    slots = conn.bag_slots() if callable(getattr(conn, "bag_slots", None)) else {}
    bag_items = []
    for grid, (item_id, count) in sorted(slots.items()):
        tag = ("chest" if knowledge is not None and item_id in knowledge.chests else
               "book" if knowledge is not None and item_id in knowledge.books else
               "safe junk" if item_policy is not None and item_policy.safe_to_discard(item_id) else "other")
        bag_items.append({"slot": grid, "id": item_id, "name": item_table.name(item_id) if item_table else str(item_id),
                          "count": count, "tag": tag})
    levels = conn.skill_levels() if callable(getattr(conn, "skill_levels", None)) else {}
    skill_table = getattr(conn, "skills", None)
    skills = []
    job_id = conn.job_id() if callable(getattr(conn, "job_id", None)) else None
    for skill_id, level in sorted(levels.items()):
        info = skill_table.get(skill_id) if skill_table else None
        # The highest level this class can raise it to, for the control room. The game-knowledge
        # tables hold it (SkillInfo.jobs: (job, max) pairs); the live skill table does not.
        known = getattr(knowledge, "skills", {}).get(skill_id) if knowledge is not None else None
        top = next((t for j, t in getattr(known, "jobs", ()) if j in (-1, job_id)), None)
        skills.append({"id": skill_id, "name": info.name if info else str(skill_id), "level": level,
                       "max": top})
    equipped = conn.equipped() if callable(getattr(conn, "equipped", None)) else {}
    equipment = [{"slot": slot, "id": item_id,
                  "name": item_table.name(item_id) if item_table else str(item_id)}
                 for slot, item_id in sorted(equipped.items()) if item_id]
    return {
        "bot": ch.name, "profile": ch.profile.summary(), "traits": ch._traits(),
        "level": me.level, "job": me.job, "map": str(ch.conn.map_name),
        "position": [int(me.x), int(me.y)], "hp_pct": round(me.hp_pct()),
        "sp_pct": round(100 * me.sp / me.max_sp) if me.max_sp else None, "gold": me.gold,
        "xp": me.xp, "xp_next": me.xp_next,
        "stats": dict(getattr(me, "stats", {}) or {}),
        "build": (ch.progress.build_name() if getattr(ch, "progress", None) is not None
                  and hasattr(ch.progress, "build_name") else None),
        "stat_points": conn.stat_points() if callable(getattr(conn, "stat_points", None)) else None,
        "skill_points": conn.skill_points() if callable(getattr(conn, "skill_points", None)) else None,
        "reserved_skill_points": getattr(conn, "reserved_skill_points", 0),
        "skills": skills, "equipment": equipment, "bag_items": bag_items,
        # Count by item id: the cake the bots eat is id 10000 (live_cake_buyer.CAKE_ID), and
        # other items with "cake" in the name must not count.
        "cake_count": sum(row["count"] for row in bag_items if row["id"] == CAKE_ID),
        "default_skill": conn.default_skill() if callable(getattr(conn, "default_skill", None)) else None,
        "bag": f"{me.slots_used()}/{me.bag_size}" if getattr(me, "bag_known", False) else "unknown",
        "dead": me.dead, "party": ch.conn.party_roster(),
        "pending_party_invites": invitations,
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
        "character_ai": getattr(ch, "character_ai_status", {"enabled": False}),
    }


def live_game_knowledge(ch, now: float, areas: list) -> dict:
    """Give the character's advisor compact, current-server facts for this decision."""
    conn, me = ch.conn, ch.conn.me()
    catalog = getattr(conn, "world_catalog", None)
    knowledge = getattr(ch, "knowledge", None)
    job_id = conn.job_id() if hasattr(conn, "job_id") else None
    if job_id is None and knowledge is not None:
        from .knowledge import JOB_IDS
        job_id = JOB_IDS.get(str(me.job or "").casefold(), 0)
    try:
        job_id = int(job_id or 0)
    except (TypeError, ValueError):
        job_id = 0
    skills = conn.skill_levels() if hasattr(conn, "skill_levels") else {}
    inventory = []
    readable_books = []
    blocked_books = []
    openable_chests = []
    free_slots = me.bag_free() if getattr(me, "bag_known", False) else 0
    for raw_id, count in (getattr(me, "bag_ids", None) or {}).items():
        try:
            item_id, quantity = int(raw_id), int(count)
        except (TypeError, ValueError):
            continue
        item_name = knowledge.item_names.get(item_id) if knowledge is not None else None
        if item_name:
            inventory.append({"item": item_name, "count": quantity})
        if knowledge is None:
            continue
        book = knowledge.books.get(item_id)
        if book is not None:
            allowed, why = knowledge.book_usable(item_id, job_id, me.level, skills)
            skill = knowledge.skills.get(book.skill_id)
            row = {"item": book.name, "skill": skill.name if skill else str(book.skill_id),
                   "count": quantity}
            (readable_books if allowed else blocked_books).append(row if allowed else row | {"why": why})
        chest = knowledge.chests.get(item_id)
        if chest is not None:
            allowed, _ = knowledge.chest_openable(item_id, job_id, me.level, free_slots)
            if allowed:
                openable_chests.append(chest.name)

    class_options = []
    skill_book_roadmap = []
    if knowledge is not None:
        from .knowledge import JOBS
        body = ch._body() if hasattr(ch, "_body") else 0
        class_options = [{"class": JOBS.get(p.job, p.job), "job_id": p.job,
                          "from_job": p.from_job, "minimum_level": p.min_level,
                          "steps": list(p.steps)}
                         for p in knowledge.classes_for(body, job_id)]
        career = getattr(ch, "career", None)
        future_jobs = {job_id}
        if career is not None:
            future_jobs.update(j for j in (career.first_class, career.second_class) if j is not None)
            if career.first_class is None:
                first_jobs = [p.job for p in knowledge.classes_for(body, job_id)]
                future_jobs.update(first_jobs)
                for first_job in first_jobs:
                    future_jobs.update(p.job for p in knowledge.classes_for(body, first_job))
            elif career.second_class is None:
                future_jobs.update(p.job for p in knowledge.classes_for(body, career.first_class))
        for future_job in sorted(future_jobs):
            for book in knowledge.books_for(future_job):
                skill = knowledge.skills.get(book.skill_id)
                if skill is None or skills.get(skill.id, 0) > 0:
                    continue
                allowed, why = knowledge.book_usable(book.item_id, future_job, me.level, skills)
                skill_book_roadmap.append({
                    "class": JOBS.get(future_job, str(future_job)), "book": book.name,
                    "skill": skill.name, "required_level": book.advised_level,
                    "book_minimum": book.min_level, "book_maximum": book.max_level,
                    "currently_readable": allowed, "why_not": "" if allowed else why,
                    "skill_level_requirement": skill.level_demand,
                    "prerequisites": list(skill.prereqs),
                })

    try:
        sit = ch.situation(now)
        perceived = {s.key: s for s in sit.spots}
        safe_level = ch.mind.safe_level(sit)
    except Exception:
        perceived, safe_level = {}, me.level
    memories = ch.mind.memory.spots
    detailed_areas = []
    compact_areas = []
    for area in areas:
        key = str(area.get("key", ""))
        monster_name = str(area.get("monster", ""))
        compact_areas.append({"key": key, "monster": monster_name, "level": area.get("level")})
        view = perceived.get(key)
        memory = memories.get(key)
        monster = catalog.monsters.get(monster_name) if catalog is not None else None
        drops = ([{"item": name, "chance_percent": round(chance * 100, 1)}
                  for name, chance in monster.drops] if monster is not None else [])
        level = area.get("level")
        detailed_areas.append({
            "key": key, "monster": monster_name, "level": level,
            "spawn_count": area.get("spawns"),
            "distance": round(view.distance) if view is not None else None,
            "players_nearby": view.others_there if view is not None else None,
            "xp_per_minute_observed": round(memory.xp_per_min()) if memory else None,
            "recent_deaths": ch.mind.memory.recent_deaths(key, time.time()),
            "live_table_drops": drops,
        })
    detailed_areas.sort(key=lambda a: (
        a["level"] > safe_level + 4 if isinstance(a.get("level"), (int, float)) else True,
        abs(float(a.get("level") or safe_level) - safe_level),
        a.get("distance") if a.get("distance") is not None else float("inf"),
        -(a.get("xp_per_minute_observed") or 0),
    ))
    world_index = []
    if catalog is not None:
        cached = getattr(catalog, "_character_ai_world_index", None)
        if cached is None:
            monsters_by_map: dict[str, set[str]] = {}
            map_levels: dict[str, list[int]] = {}
            for map_key, spots in getattr(catalog, "spots_by_map", {}).items():
                names = set()
                levels = []
                for spot in spots:
                    names.add(str(spot.monster_name))
                    levels.append(int(spot.level))
                monsters_by_map[str(map_key)] = names
                map_levels[str(map_key)] = levels
            cached = [
                {"map_key": map_key, "map_name": catalog.maps.get(map_key, map_key),
                 "minimum_monster_level": min(map_levels[map_key]),
                 "maximum_monster_level": max(map_levels[map_key]),
                 "monster_types": len(monsters_by_map[map_key]),
                 "monster_names": sorted(monsters_by_map[map_key])}
                for map_key in sorted(map_levels) if map_levels[map_key]
            ]
            catalog._character_ai_world_index = cached
        world_index = cached
    return {
        "authority": "live Go-Live server tables and this character's observations; guide notes are advisory",
        "whole_server_world_index": world_index,
        "current_level": me.level,
        "current_job": me.job,
        "legal_next_classes": class_options,
        "known_skills": sorted(knowledge.skills[sid].name if sid in knowledge.skills else str(sid)
                                for sid, level in skills.items() if level > 0) if knowledge else [],
        "skill_book_roadmap_from_server_tables": skill_book_roadmap,
        "inventory": inventory[:28],
        "books_ready_to_read": readable_books[:12],
        "books_blocked_by_server_rules": blocked_books[:12],
        "chests_ready_to_open": sorted(set(openable_chests)),
        "current_map_areas": compact_areas,
        "area_details_from_live_tables": detailed_areas[:20],
    }


class RunnerTiming:
    """How long the runner's rounds take, and where the time goes, once a minute.

    Each character only gets to think, move and attack once per round, so the round time is
    the reaction time of every bot. Live run 2026-12-10 (from the rl-trace timestamps): rounds
    of 2.5-13 s, when they should take a fraction of a second.
    """

    def __init__(self, every: float = 60.0):
        self.every = every
        self.started = None
        self.rounds: list[float] = []
        self.phases: dict[str, float] = {}
        self.packets = 0
        self.packet_seconds = 0.0
        self._seen: dict[int, tuple[int, float]] = {}
        self.bots: dict[str, float] = {}                 # character -> seconds of its ticks
        self.worst: tuple[float, str, str] | None = None  # (seconds, character, what it was doing)

    def add(self, phase: str, seconds: float) -> None:
        self.phases[phase] = self.phases.get(phase, 0.0) + seconds

    def add_bot(self, name: str, seconds: float, doing: str = "") -> None:
        """One character's tick: who takes the runner's time, and the slowest single tick."""
        self.bots[name] = self.bots.get(name, 0.0) + seconds
        if self.worst is None or seconds > self.worst[0]:
            self.worst = (seconds, name, doing)

    def count_packets(self, conn) -> None:
        handled = int(getattr(conn, "packets_handled", 0) or 0)
        spent = float(getattr(conn, "packet_seconds", 0.0) or 0.0)
        before = self._seen.get(id(conn))
        self._seen[id(conn)] = (handled, spent)
        if before is not None and handled >= before[0]:
            self.packets += handled - before[0]
            self.packet_seconds += spent - before[1]

    def round_done(self, now: float, seconds: float, online: int) -> dict | None:
        if self.started is None:
            self.started = now
        self.rounds.append(seconds)
        if now - self.started < self.every or not self.rounds:
            return None
        rounds = sorted(self.rounds)
        n = len(rounds)
        window = max(1e-9, now - self.started)
        report = {
            "online": online, "rounds": n,
            "round_p50": round(rounds[n // 2], 3), "round_p95": round(rounds[min(n - 1, int(n * 0.95))], 3),
            "round_max": round(rounds[-1], 3),
            "phases_ms": {k: round(1000 * v / n, 1) for k, v in sorted(self.phases.items())},
            "packets_per_s": round(self.packets / window, 1),
            "packet_ms_per_round": round(1000 * self.packet_seconds / n, 1),
        }
        if self.bots:
            top = sorted(self.bots.items(), key=lambda kv: -kv[1])[:3]
            report["slowest_bots_ms"] = {name: round(1000 * s) for name, s in top}
        if self.worst is not None:
            seconds, name, doing = self.worst
            report["slowest_tick"] = {"bot": name, "ms": round(1000 * seconds), "doing": doing}
        self.started, self.rounds, self.phases = now, [], {}
        self.packets, self.packet_seconds = 0, 0.0
        self.bots, self.worst = {}, None
        return report


class StateWriter:
    """state/<bot>.json for each character and state/world.json for everyone.

    The hunting areas of each map (thousands of rows that never change) go to
    state/areas.json, written only when a new map appears; the Control Room merges them back
    (control_room_data.world_state). A runner that holds only part of the world (``shard``)
    writes world-<shard>.json and areas-<shard>.json instead, and the Control Room adds them up.
    """

    def __init__(self, directory: Path, every: float = 5.0, shard: str = "", background: bool = False):
        self.dir = Path(directory)
        self.every = every
        self.next_write = 0.0
        self.errors = 0
        self.last_error = ""
        self.suffix = f"-{shard}" if shard else ""
        self.area_maps: frozenset = frozenset()
        # With ``background`` the files are written by a thread of their own: the runner only
        # builds the snapshot (live run 2026-12-11: about 300 ms of every 5 s went to writing
        # 51 files while every bot waited). A snapshot still waiting when the next is ready is
        # replaced by it, so a slow disk never builds a backlog.
        self._pending: list | None = None
        self._wake = threading.Condition()
        self.background = background
        if background:
            threading.Thread(target=self._writer, name="state-files", daemon=True).start()

    def _save(self, files: list) -> None:
        for path, text in files:
            try:
                _write_text(path, text)
            except OSError as exc:
                self.errors += 1
                self.last_error = str(exc)

    def _writer(self) -> None:
        while True:
            with self._wake:
                while self._pending is None:
                    self._wake.wait()
                files, self._pending = self._pending, None
            self._save(files)

    def _hand_over(self, files: list) -> None:
        if not self.background:
            self._save(files)
            return
        with self._wake:
            self._pending = files              # a snapshot not yet written gives way to this one
            self._wake.notify()

    def write(self, now: float, characters: list, society) -> None:
        if now < self.next_write:
            return
        self.next_write = now + self.every
        world = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "online": [], "parties": []}
        areas: dict[str, list] = {}
        files: list[tuple[Path, str]] = []
        for ch in characters:
            try:
                state = character_state(ch, now)
            except Exception as exc:             # a half-logged-in bot must not stop the others
                self.errors += 1
                self.last_error = f"{ch.name}: {exc}"
                continue
            ai = state.get("character_ai") or {}
            ai_summary = {k: ai[k] for k in ("enabled", "provider", "model", "pending", "last_result",
                                               "last_result_at", "trigger", "error", "last_plan",
                                               "active_plan", "plan_expires_in_seconds",
                                               "worker_running", "queued", "request_age_seconds",
                                               "request_seconds")
                          if k in ai}
            world["online"].append({k: state[k] for k in ("bot", "level", "job", "map", "hp_pct", "party")}
                                   | {"activity": (state["decision"] or {}).get("activity"),
                                      "character_ai": ai_summary})
            if state["map"] not in areas and state["map"] not in self.area_maps:
                areas[state["map"]] = [{k: a[k] for k in ("key", "monster", "level", "x", "y", "spawns")}
                                       for a in ch.areas()]
            files.append((self.dir / f"{ch.name}.json", _encode_json(state, compact=True)))
        if society is not None:
            for key, plan in society.plans.items():
                world["parties"].append({"members": sorted(key), "spot": plan.spot,
                                         "minutes": round((now - plan.formed_at) / 60, 1), "votes": plan.votes})
        if areas:
            # Written here and now: it is rare (a new map), and it reads the file it extends.
            try:
                path = self.dir / f"areas{self.suffix}.json"
                known = {} if not self.area_maps else _read_json_file(path)
                known.update(areas)
                _write_json(path, known, compact=True)
                self.area_maps = frozenset(known)
            except OSError as exc:
                self.errors += 1
                self.last_error = str(exc)
        files.append((self.dir / f"world{self.suffix}.json", _encode_json(world, compact=True)))
        self._hand_over(files)


def _read_json_file(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


PLANNER_SYSTEM = """You are the player of this Tales of Pirates character. You independently choose
what this character does. Do not wait for ChatGPT, Claude, a human, or a fixed route script to
choose your goals. Use the character's personality, complete game reference, live server
tables, personal history, inventory, party and observed results. Learn from XP, deaths, crowding,
failed travel and previous choices; keep an effective plan when it is working, and change it
when the evidence says it is not.

The game controller translates your chosen action into movement and combat inputs and applies
immediate survival safeguards. It does not choose a replacement hunting route for you. Every
response must choose exactly one direct action from: prefer_spot, seek_party, leave_party,
accept_invite, go_to_town, take_break, choose_class, use_item. Immediate recovery and retreat are safety
responses handled by the body. Do not return an empty action or extra actions. Use only live
keys from gameplay_knowledge.current_map_areas and only item IDs listed as usable in the
character's current inventory/knowledge. Prefer an action that changes what the character
will do, based on its own situation and knowledge.

Treat live server tables and observations as facts; game_guide and external guides are advice
from other server versions. Never invent maps, areas, items, drops, coordinates, portal access,
or class rules. Respect the weakest party member's level and HP. Never recommend ACC/dexterity
allocation for a Cleric. Respect the owner's level-45 launch phase; an open test portal does not
authorize advancing. If no single action can be justified, choose a safe actionable decision
such as continuing at a known suitable area or going to town; never output a blank plan.

Return JSON only in this exact shape:
{"action": {"verb": "prefer_spot", "args": {"spot": "live-area-key"},
 "reason": "brief evidence-based reason", "minutes": 10}}"""


class LlamaPlanner:
    """Independent asynchronous character-AI planning, with validated game intents."""

    def __init__(self, ollama, every_seconds: float = 60.0, max_workers: int = 4,
                 log=print, events: EventLog | None = None, character_names=()):
        if every_seconds <= 0:
            raise ValueError("character AI reasoning interval must be positive")
        if max_workers < 1:
            raise ValueError("character AI worker count must be positive")
        self.ai = ollama
        self.every = every_seconds
        self.log = log
        self.events = events
        self.pool = ThreadPoolExecutor(max_workers=max_workers)
        self.max_workers = max_workers
        self.character_names = tuple(character_names)
        self.pending: dict[str, object] = {}
        self.pending_since: dict[str, float] = {}
        self.next_at: dict[str, float] = {}
        self.last_request_at: dict[str, float] = {}
        self.session_started_at: dict[str, float] = {}
        self.last_success_by_character: dict[str, float] = {}
        self.plan_expires: dict[str, float] = {}
        self.last_signature: dict[str, tuple] = {}
        self.count: dict[str, int] = {}
        self.last_success_at = time.monotonic()
        self.last_error = ""

    @staticmethod
    def _signature(ch) -> tuple:
        """Meaningful changes that should prompt fresh strategy, not every combat tick."""
        conn, me = ch.conn, ch.conn.me()
        skills = conn.skill_levels() if hasattr(conn, "skill_levels") else {}
        party = tuple(sorted(n.casefold() for n in conn.party_roster()))
        invites = tuple(sorted((conn.invite_from(i) or "").casefold()
                               for i in conn.invites())) if hasattr(conn, "invites") else ()
        knowledge = getattr(ch, "knowledge", None)
        useful = []
        for item, count in (getattr(me, "bag_ids", None) or {}).items():
            try:
                item, count = int(item), int(count)
            except (TypeError, ValueError):
                continue
            if knowledge is not None and (item in knowledge.books or item in knowledge.chests):
                useful.append((item, count))
        job = conn.job_id() if hasattr(conn, "job_id") else me.job
        return (str(conn.map_name), int(me.level), str(job), party, invites,
                tuple(sorted((int(k), int(v)) for k, v in skills.items())), tuple(sorted(useful)))

    def stale_characters(self, names, now: float, started_at: float) -> list[str]:
        """Identify agents whose own model has never answered or has gone quiet."""
        initial_grace = max(300.0, 4 * self.every)
        stale_after = max(180.0, 3 * self.every)
        stale = []
        for name in names:
            success = self.last_success_by_character.get(name)
            if success is None:
                session_started = self.session_started_at.get(name, started_at)
                if now - session_started > initial_grace:
                    stale.append(name)
            elif now - success > stale_after:
                stale.append(name)
        return stale

    def mark_online(self, name: str, now: float) -> None:
        """Require a fresh plan for a new login session."""
        future = self.pending.pop(name, None)
        if future is not None:
            future.cancel()
        self.pending_since.pop(name, None)
        self.session_started_at[name] = now
        self.last_success_by_character.pop(name, None)
        self.plan_expires.pop(name, None)
        self.last_request_at.pop(name, None)
        self.last_signature.pop(name, None)
        self.next_at.pop(name, None)

    def mark_offline(self, name: str) -> None:
        future = self.pending.pop(name, None)
        if future is not None:
            future.cancel()
        self.pending_since.pop(name, None)
        self.session_started_at.pop(name, None)
        self.last_success_by_character.pop(name, None)
        self.plan_expires.pop(name, None)
        self.last_request_at.pop(name, None)
        self.last_signature.pop(name, None)
        self.next_at.pop(name, None)

    def has_plan(self, name: str, now: float) -> bool:
        """Only let an agent act while its own latest validated plan is alive."""
        return now < self.plan_expires.get(name, 0.0)

    def _first_delay(self, name: str) -> float:
        """Spread first plans across one interval so a full roster doesn't burst Ollama."""
        names = self.character_names
        if name in names:
            return self.every * names.index(name) / len(names) if len(names) > 1 else 0.0
        digest = hashlib.sha256(name.encode("utf-8")).digest()
        return self.every * int.from_bytes(digest[:4], "big") / 0xFFFFFFFF

    def step(self, now: float, ch, box: IntentBox, areas: list) -> None:
        name = ch.name
        self.session_started_at.setdefault(name, now)
        signature = self._signature(ch)
        fut = self.pending.get(name)
        if fut is not None:
            if not fut.done():
                ch.character_ai_status = {
                    **getattr(ch, "character_ai_status", {}),
                    "enabled": True, "provider": "ollama", "model": self.ai.model,
                    "interval_seconds": self.every, "pending": True,
                    "request_age_seconds": round(now - self.pending_since.get(name, now), 1),
                    "worker_running": fut.running(),
                }
                return
            del self.pending[name]
            self.pending_since.pop(name, None)
            self.next_at[name] = now + self.every * random.uniform(0.9, 1.1)
            try:
                answer = fut.result()
                payload = json.loads(answer)
                if not isinstance(payload, dict) or not isinstance(payload.get("action"), dict):
                    raise ValueError("the character AI must return one action object")
                entries = [payload["action"]]
            except Exception as exc:
                self.last_error = str(exc)[:200]
                ch.character_ai_status = {"enabled": True, "provider": "ollama", "model": self.ai.model,
                                          "interval_seconds": self.every, "pending": False,
                                          "last_result": "error", "error": self.last_error,
                                          "last_plan": [],
                                          "request_seconds": round(now - self.last_request_at.get(name, now), 1)}
                if self.events is not None:
                    self.events.log(name, "character_ai_error", model=self.ai.model,
                                    error=self.last_error)
                self.log(f"{name}: character AI plan failed ({exc})")
                return
            self.last_error = ""
            accepted = 0
            outcomes = []
            for raw in entries:
                if not isinstance(raw, dict):
                    continue
                if raw.get("verb") not in CHARACTER_AI_ACTIONS:
                    outcomes.append({"verb": str(raw.get("verb", ""))[:32],
                                     "status": "rejected",
                                     "why": "not a direct character action"})
                    continue
                # The model's suggestions are numbered on their own, so they never use up the
                # sequence numbers that the intents file (ChatGPT, the owner) relies on.
                n = self.count[name] = self.count.get(name, 0) + 1
                ok, why, intent = box.validate(dict(raw, seq=-n, source="character_ai"), now)
                outcome = {"verb": str(raw.get("verb", ""))[:32],
                           "reason": clean_line(raw.get("reason", ""), 120),
                           "status": "accepted" if ok else "rejected", "why": why}
                if isinstance(raw.get("args"), dict):
                    outcome["args"] = raw["args"]
                outcomes.append(outcome)
                if ok:
                    if not box.apply(intent, now):
                        ok, why = False, "the action became unavailable before it ran"
                    else:
                        # The character AI replaces only its own last action. Owner and
                        # supervisor mailbox intents remain separate and are never erased.
                        ch.mind.intents = [i for i in ch.mind.intents
                                           if i.source != "character_ai" or i.seq == intent.seq]
                        if raw["verb"] in ("use_item", "choose_class", "accept_invite"):
                            # One-shot actions need a fresh character decision before play resumes.
                            self.plan_expires[name] = now
                            self.next_at[name] = now + 1.0
                        else:
                            self.plan_expires[name] = intent.expires
                        accepted += 1
                box._ack(f"llama-{n}", "accepted" if ok else "rejected", why)
                outcome["status"] = "accepted" if ok else "rejected"
                outcome["why"] = why
            if accepted:
                self.last_success_at = now
                self.last_success_by_character[name] = now
                self.last_error = ""
            if self.events is not None:
                self.events.log(name, "character_ai_plan", model=self.ai.model,
                                returned=len(entries), accepted=accepted, outcomes=outcomes,
                                request_seconds=round(now - self.last_request_at.get(name, now), 1))
            result = "applied" if accepted else "rejected"
            ch.character_ai_status = {"enabled": True, "provider": "ollama", "model": self.ai.model,
                                      "interval_seconds": self.every, "pending": False,
                                      "last_result": result,
                                      "active_plan": self.has_plan(name, now),
                                      "plan_expires_in_seconds": max(0, round(self.plan_expires.get(name, 0) - now)),
                                      "last_result_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                      "intents_returned": len(entries), "intents_accepted": accepted,
                                      "last_plan": outcomes,
                                      "request_seconds": round(now - self.last_request_at.get(name, now), 1)}
            return
        if name not in self.next_at:
            self.next_at[name] = now + self._first_delay(name)
            return
        changed = signature != self.last_signature.get(name)
        cooldown = min(15.0, max(5.0, self.every / 4))
        urgent_change = (name in self.last_request_at and changed
                         and now - self.last_request_at[name] >= cooldown)
        if now < self.next_at[name] and not urgent_change:
            return
        if len(self.pending) >= self.max_workers * 2:
            ch.character_ai_status = {
                **getattr(ch, "character_ai_status", {}),
                "enabled": True, "provider": "ollama", "model": self.ai.model,
                "interval_seconds": self.every, "pending": True, "queued": True,
                "worker_running": False,
                "trigger": "world_change" if urgent_change else "scheduled",
            }
            return
        state = character_state(ch, now)
        guide = planning_guide_context(state["job"], state["map"], state["level"])
        # Keep the guide at the front of the payload so optional telemetry trimming can
        # never silently cut off the class/map rules. The list still contains live area keys.
        state = {"game_guide": guide, "gameplay_knowledge": live_game_knowledge(ch, now, areas), **state}
        state["areas_here"] = [{k: a[k] for k in ("key", "monster", "level")} for a in areas]
        user = json.dumps(state, default=str, separators=(",", ":"))
        # Preserve the full class/map reference and the server's world index. Large prompt
        # sizes are intentional: each character should start with the game's knowledge.
        if len(user) > 24000:
            state["recent"] = state.get("recent", [])[-3:]
            state["friends"] = state.get("friends", [])[:3]
            state["best_spots"] = state.get("best_spots", [])[:3]
            user = json.dumps(state, default=str, separators=(",", ":"))
        if len(user) > 24000:
            # Keep global game knowledge and current live facts; trim only personal history.
            for key in ("recent", "friends", "best_spots", "intents"):
                state.pop(key, None)
                user = json.dumps(state, default=str, separators=(",", ":"))
                if len(user) <= 24000:
                    break
        ch.character_ai_status = {"enabled": True, "provider": "ollama", "model": self.ai.model,
                                  "interval_seconds": self.every, "pending": True,
                                  "last_request_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                  "last_result": getattr(ch, "character_ai_status", {}).get("last_result", "waiting"),
                                  "last_plan": getattr(ch, "character_ai_status", {}).get("last_plan", []),
                                  "trigger": "world_change" if urgent_change else "scheduled",
                                  "worker_running": False, "queued": False}
        self.last_request_at[name] = now
        self.last_signature[name] = signature
        self.pending_since[name] = now
        self.pending[name] = self.pool.submit(self.ai.chat, PLANNER_SYSTEM, user, "json", 240, 0.3)

    def close(self) -> None:
        """Cancel requests that have not started when the world shuts down."""
        self.pool.shutdown(wait=False, cancel_futures=True)


# ---------------------------------------------------------------- the manager rule
MAX_LEASE_HOURS = 12.0
HEARTBEAT_EVERY = 10.0       # seconds between beats of an until-stopped lease
HEARTBEAT_MAX_AGE = 180.0    # an until-stopped lease whose last beat is older than this is dead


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
        self.why = "no supervisor has checked in"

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
        return False, None, None, "no supervisor has checked in"
    except (OSError, ValueError) as exc:
        return False, None, None, f"manager.json unreadable: {exc}"
    if not isinstance(data, dict):
        return False, None, None, "manager.json is not an object"
    who = str(data.get("manager") or "").strip()
    if not who:
        return False, None, None, "manager.json names no manager"
    if data.get("mode") == "until_stopped":
        # Rule 0 (amended 2026-12-04): the supervisor holds the lease until the world is stopped.
        # The runner beats every few seconds; no beat for three minutes means it is gone (a slow login can hold the loop for a while).
        try:
            beat = datetime.fromisoformat(str(data["beat"]))
            if beat.tzinfo is None:
                raise ValueError("times need a UTC offset")
        except (KeyError, ValueError) as exc:
            return False, who, None, f"manager.json beat: {exc}"
        if (wall - beat).total_seconds() > HEARTBEAT_MAX_AGE:
            return False, who, None, f"{who}'s world stopped answering at {beat.isoformat(timespec='seconds')}"
        return True, who, None, f"supervised by {who} until the world is stopped"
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


def write_supervisor_lease(path: Path, manager: str, note: str = "", wall: datetime | None = None) -> dict:
    """An until-stopped lease: valid while its owner keeps beating (see beat_supervisor_lease)."""
    if not manager.strip():
        raise ValueError("say who is supervising")
    wall = wall or datetime.now(timezone.utc).astimezone()
    stamp = wall.isoformat(timespec="seconds")
    data = {"manager": manager.strip(), "mode": "until_stopped", "since": stamp, "beat": stamp,
            "token": secrets.token_hex(8),
            "note": clean_line(note, 200) if note else ""}
    _write_json(Path(path), data)
    return data


def _same_holder(path: Path, held: dict) -> bool:
    """True while manager.json is still the very lease this process wrote (same token)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (isinstance(data, dict) and data.get("mode") == "until_stopped"
            and bool(held.get("token")) and data.get("token") == held.get("token"))


def beat_supervisor_lease(path: Path, held: dict, wall: datetime | None = None) -> bool:
    """Renew only our own lease. False means it was checked out or replaced: stop renewing."""
    if not _same_holder(path, held):
        return False
    wall = wall or datetime.now(timezone.utc).astimezone()
    held["beat"] = wall.isoformat(timespec="seconds")
    _write_json(Path(path), held)
    return True


def release_supervisor_lease(path: Path, held: dict) -> bool:
    """Remove the lease, but only if it is still the one this process wrote."""
    if not _same_holder(path, held):
        return False
    Path(path).unlink(missing_ok=True)
    return True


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

