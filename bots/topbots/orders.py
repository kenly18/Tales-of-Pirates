"""Orders: the character AI's decisions, written down (AI-BOT-BUILD-SPEC section 3, WP-2.1).

An order is a queue of steps, each with a reason and its end conditions, plus standing
rules the AI sets. The AI (ChatGPT during tests, later a model per character) writes it
with `manage.py order`; the runner reads it here, validates it field by field against
the live state, and the executor carries it out exactly.

Files under the runner's data folder:
    orders/<Name>.json        the current order (written atomically by manage.py)
    orders/<Name>.ack.json    the answer for each order: accepted / partly / refused, why
    orders/<Name>.state.json  where the executor is, for continuity after a restart
    think/requests.jsonl      every think request and when it was answered
"""
from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
STEP_TYPES = ("travel", "hunt", "rest", "return_town", "use_item", "party", "say", "idle", "follow")
LATER_STEP_TYPES = ("buy", "sell", "talk", "spend_points", "equip")   # BUILD-SPEC 3.3, not built yet
MODES = ("replace", "append", "resume", "interject")   # interject: run these now, then carry on
INTERJECT_MAX_STEPS = 4
UNTIL_KEYS = ("minutes", "level", "kills", "hp_pct", "sp_pct", "bag_free_at_most", "gold_at_least",
              "item_count")
RULE_KEYS = ("safety", "heal_items", "rest", "when_attacked", "invites", "loot", "combat", "on_death",
             "gold_reserve")
PICK_RULES = ("nearest", "lowest_hp", "assist_party")
LOOT_RULES = ("all", "own_kills", "none")
EXPECT_BOUNDS = {"kills_min": (0, 10000), "kills_max": (0, 10000),
                 "hp_min_pct": (0, 100), "xp_per_min_min": (0, 1_000_000),
                 "gold_min": (0, 1_000_000_000), "arrive_s_max": (0, 86400),
                 "deaths_max": (0, 100), "rest_share_max": (0, 1)}
HARD_FLOOR_PCT = 15.0          # code's safety floor, not an AI rule (BUILD-SPEC 5.2)
MAX_STEPS = 12
VERIFIED_SIT = False           # WP-3.3 verifies sitting; until then `sit` is refused


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json_atomic(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


# ---------------- what the validator needs to know ----------------
@dataclass
class Context:
    """The facts an order is checked against. Anything left as None is not checked
    (manage.py checks what it can from world.json; the runner checks the live state)."""
    name: str
    areas: list[dict] = field(default_factory=list)       # {"key", "monster", "level", "x", "y"}
    restores: dict[int, float] | None = None              # item ID -> HP it heals (source table)
    level: int | None = None
    party_levels: list[int] = field(default_factory=list)
    max_level_gap: int = 3
    skills: set[int] | None = None                        # learned skill IDs
    bag: dict[int, int] | None = None                     # item ID -> count
    usable: callable = None                               # (item_id) -> (ok, why) for books/chests
    invites_from: set[str] | None = None                  # names with an open invite
    party: list[str] | None = None
    has_rules: bool = False                               # an earlier order already set every rule
    has_suspended: bool = False
    town_known: bool = True
    map_name: str | None = None


@dataclass
class Order:
    raw: dict
    order_id: str
    mode: str
    queue: list[dict]
    rules: dict
    think_again_minutes: float
    reflection: str
    answers: str | None
    by: str
    memory: list[str]
    career: dict | None
    experiment: dict | None


def _num(v, lo=None, hi=None) -> bool:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    if isinstance(v, float) and not math.isfinite(v):
        return False
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def _area(ctx: Context, key):
    return next((a for a in ctx.areas if a.get("key") == key), None)


def _check_rules(rules: dict, ctx: Context, refuse) -> dict:
    """Validate the rules block key by key; returns the accepted keys."""
    ok = {}
    for key, value in rules.items():
        path = f"rules.{key}"
        if key not in RULE_KEYS:
            refuse(path, "unknown rule")
            continue
        if key == "safety":
            if not isinstance(value, dict) or not _num(value.get("retreat_hp"), 20, 60):
                refuse(path, "needs retreat_hp between 20 and 60")
                continue
            after = value.get("after_safety", "hold_and_ask")
            if after not in ("hold_and_ask", "resume_when_hp"):
                refuse(path, "after_safety is hold_and_ask or resume_when_hp")
                continue
            if after == "resume_when_hp" and not _num(value.get("resume_hp"), 50, 100):
                refuse(path, "resume_when_hp needs resume_hp between 50 and 100")
                continue
        elif key == "heal_items":
            if not isinstance(value, list):
                refuse(path, "a list of {item_id, at_hp, in_fight}")
                continue
            bad = False
            for i, h in enumerate(value):
                if not isinstance(h, dict) or not _num(h.get("item_id")) or not _num(h.get("at_hp"), 10, 90):
                    refuse(f"{path}[{i}]", "needs item_id and at_hp between 10 and 90")
                    bad = True
                elif ctx.restores is not None and int(h["item_id"]) not in ctx.restores:
                    refuse(f"{path}[{i}]", f"item {h['item_id']} has no HP row in the server's restore table")
                    bad = True
            if bad:
                continue
        elif key == "rest":
            if (not isinstance(value, dict) or not _num(value.get("below_hp"), 10, 90)
                    or not _num(value.get("until_hp"), 20, 100) or value["until_hp"] <= value["below_hp"]):
                refuse(path, "needs below_hp (10-90) and until_hp (20-100) above it")
                continue
            if value.get("sit") and not VERIFIED_SIT:
                refuse(path + ".sit", "unverified: sitting (WP-3.3)")
                continue
        elif key == "when_attacked":
            if value not in ("fight_back", "retreat"):
                refuse(path, "fight_back or retreat")
                continue
        elif key == "invites":
            if (not isinstance(value, dict) or not isinstance(value.get("accept_from", []), list)
                    or value.get("others", "decline") not in ("decline", "ask")):
                refuse(path, "{accept_from: [names], others: decline|ask}")
                continue
        elif key == "loot":
            if value not in LOOT_RULES:
                refuse(path, "all, own_kills or none")
                continue
        elif key == "combat":
            if not isinstance(value, dict) or not isinstance(value.get("skills", []), list):
                refuse(path, "{skills: [skill IDs], support: null|{heal_skill, mate_hp_below}}")
                continue
            skills = value.get("skills", [])
            invalid = [s for s in skills if not _num(s, 1) or (isinstance(s, float) and not s.is_integer())]
            if invalid:
                refuse(path + ".skills", f"skill IDs must be positive integers: {invalid}")
                continue
            missing = [s for s in skills if ctx.skills is not None and int(s) not in ctx.skills]
            if missing:
                refuse(path + ".skills", f"not learned: {missing}")
                continue
            sup = value.get("support")
            if sup is not None and (not isinstance(sup, dict) or not _num(sup.get("heal_skill"))
                                    or not _num(sup.get("mate_hp_below"), 10, 95)):
                refuse(path + ".support", "{heal_skill, mate_hp_below 10-95}")
                continue
        elif key == "on_death":
            if value != "revive_town":
                refuse(path, "revive_town (the only option in v1)")
                continue
        elif key == "gold_reserve":
            if not _num(value, 0):
                refuse(path, "a number, 0 or more")
                continue
        ok[key] = value
    return ok


def _check_until(step: dict, path: str, refuse, required: bool, cap_minutes: bool) -> bool:
    until = step.get("until")
    if until is None:
        if required:
            refuse(path + ".until", "this step needs an end condition")
            return False
        return True
    if not isinstance(until, dict) or not until:
        refuse(path + ".until", "an object of end conditions")
        return False
    for k, v in until.items():
        if k not in UNTIL_KEYS:
            refuse(f"{path}.until.{k}", "unknown end condition")
            return False
        if k == "item_count":
            if not isinstance(v, dict) or not _num(v.get("item_id")) or not _num(v.get("at_least"), 1):
                refuse(f"{path}.until.item_count", "{item_id, at_least}")
                return False
        elif k == "minutes" and not _num(v, 1, 120):
            refuse(f"{path}.until.minutes", "1-120")
            return False
        elif k != "minutes" and not _num(v, 0):
            refuse(f"{path}.until.{k}", "a number")
            return False
    if cap_minutes and "minutes" not in until:
        refuse(path + ".until.minutes", "hunt and idle must have a minutes cap (at most 120)")
        return False
    return True


def _check_step(step, i: int, ctx: Context, refuse, bag_after: dict | None) -> bool:
    path = f"queue[{i}]"
    if not isinstance(step, dict):
        refuse(path, "a step is an object")
        return False
    do, args = step.get("do"), step.get("args", {})
    if do in LATER_STEP_TYPES:
        refuse(path + ".do", f"{do} is not built yet (BUILD-SPEC 3.3)")
        return False
    if do not in STEP_TYPES:
        refuse(path + ".do", f"one of {', '.join(STEP_TYPES)}")
        return False
    if not isinstance(args, dict):
        refuse(path + ".args", "an object")
        return False
    expect = step.get("expect")
    if expect is not None:
        if not isinstance(expect, dict):
            refuse(path + ".expect", "an object of measurable expectations")
            return False
        for key, value in expect.items():
            if key not in EXPECT_BOUNDS:
                refuse(f"{path}.expect.{key}", "unknown measurable expectation")
                return False
            lo, hi = EXPECT_BOUNDS[key]
            if not _num(value, lo, hi):
                refuse(f"{path}.expect.{key}", f"must be between {lo} and {hi}")
                return False
        if "kills_min" in expect and "kills_max" in expect and expect["kills_min"] > expect["kills_max"]:
            refuse(path + ".expect", "kills_min cannot exceed kills_max")
            return False
    why = step.get("why")
    if not isinstance(why, str) or not 1 <= len(why.strip()) <= 200:
        refuse(path + ".why", "every step needs a reason (1-200 characters)")
        return False
    if do == "travel":
        to = args.get("to")
        if isinstance(to, dict):
            map_name = to.get("map")
            if (not isinstance(map_name, str) or not map_name.strip()
                    or not _num(to.get("x"), 0, 5_000_000)
                    or not _num(to.get("y"), 0, 5_000_000)):
                refuse(path + ".args.to", "{map, x, y}")
                return False
            if ctx.map_name and map_name.casefold() != ctx.map_name.casefold():
                refuse(path + ".args.to.map", f"must be the current map {ctx.map_name!r}")
                return False
        elif to == "town":
            if not ctx.town_known:
                refuse(path + ".args.to", "this map's town point is unknown")
                return False
        elif not isinstance(to, str) or (ctx.areas and _area(ctx, to) is None):
            refuse(path + ".args.to", f"unknown area {to!r}")
            return False
        return _check_until(step, path, refuse, False, False)
    if do == "hunt":
        area = _area(ctx, args.get("area"))
        if area is None and ctx.areas:
            refuse(path + ".args.area", f"unknown area {args.get('area')!r}")
            return False
        targets = args.get("targets")
        if not isinstance(targets, list) or not 1 <= len(targets) <= 6:
            refuse(path + ".args.targets", "1-6 monster names from the area")
            return False
        if area is not None:
            levels = {str(m["name"]).casefold(): m.get("level", 0) for m in area.get("monsters", [])} or \
                {str(area.get("monster", "")).casefold(): area.get("level", 0)}
            wrong = [t for t in targets if str(t).casefold() not in levels]
            if wrong:
                refuse(path + ".args.targets", f"don't spawn in {area['key']}: {wrong}")
                return False
            if ctx.level is not None:
                weakest = min([ctx.level] + list(ctx.party_levels))
                top = max(levels[str(t).casefold()] for t in targets)
                if top > weakest + ctx.max_level_gap:
                    refuse(path + ".args.targets", f"level {top} is above the weakest member's "
                                                   f"{weakest} + {ctx.max_level_gap}")
                    return False
        if args.get("pick", "nearest") not in PICK_RULES:
            refuse(path + ".args.pick", f"one of {', '.join(PICK_RULES)}")
            return False
        if "leash" in args and not _num(args["leash"], 300, 1500):
            refuse(path + ".args.leash", "300-1500")
            return False
        if "loot" in args and args["loot"] not in LOOT_RULES:
            refuse(path + ".args.loot", "all, own_kills or none")
            return False
        return _check_until(step, path, refuse, True, True)
    if do == "rest":
        if args.get("sit") and not VERIFIED_SIT:
            refuse(path + ".args.sit", "unverified: sitting (WP-3.3)")
            return False
        return _check_until(step, path, refuse, True, False)
    if do == "return_town":
        if args.get("via", "walk") not in ("walk", "ticket", "ticket_else_walk"):
            refuse(path + ".args.via", "walk, ticket or ticket_else_walk")
            return False
        if args.get("via", "walk") != "ticket" and not ctx.town_known:
            refuse(path + ".args.via", "this map's town point is unknown")
            return False
        return True
    if do == "use_item":
        item = args.get("item_id")
        count = args.get("count", 1)
        if not _num(item) or not _num(count, 1, 20):
            refuse(path + ".args", "{item_id, count 1-20}")
            return False
        item = int(item)
        if bag_after is not None and bag_after.get(item, 0) < count:
            refuse(path + ".args.item_id", f"not enough in the bag ({bag_after.get(item, 0)})")
            return False
        if ctx.usable is not None:
            ok, why = ctx.usable(item)
            if not ok:
                refuse(path + ".args.item_id", why)
                return False
        if bag_after is not None:
            bag_after[item] = bag_after.get(item, 0) - count
        return True
    if do == "party":
        op, who = args.get("op"), args.get("who")
        if op not in ("invite", "accept", "leave"):
            refuse(path + ".args.op", "invite, accept or leave")
            return False
        if op in ("invite", "accept") and not isinstance(who, str):
            refuse(path + ".args.who", "a character name")
            return False
        return True
    if do == "say":
        text = args.get("text")
        if args.get("channel", "local") not in ("local",):
            refuse(path + ".args.channel", "local (party chat isn't wired in the adapter yet)")
            return False
        if not isinstance(text, str) or not 1 <= len(text) <= 80 or "://" in text:
            refuse(path + ".args.text", "1-80 characters, no links")
            return False
        return True
    if do == "follow":
        who, distance, assist = args.get("who"), args.get("distance", 300), args.get("assist", True)
        if not isinstance(who, str) or not 1 <= len(who.strip()) <= 40:
            refuse(path + ".args.who", "the name of the player to follow")
            return False
        if who.strip().casefold() == ctx.name.casefold():
            refuse(path + ".args.who", "you can't follow yourself")
            return False
        if not _num(distance, 150, 1500):
            refuse(path + ".args.distance", "150-1500 (how close to stay, in world units)")
            return False
        if not isinstance(assist, bool):
            refuse(path + ".args.assist", "true (help fight what they fight) or false")
            return False
        return _check_until(step, path, refuse, True, True)
    if do == "idle":
        if "emote" in args and args["emote"] not in (18, 19, 20, 21, 22):
            refuse(path + ".args.emote", "a pose 18-22")
            return False
        return _check_until(step, path, refuse, True, True)
    return False


def validate(raw, ctx: Context) -> tuple[Order | None, list[dict]]:
    """Check an order field by field. Returns the order (with refused steps and rule keys
    left out) or None when the whole order is refused, plus the list of refusals."""
    refusals: list[dict] = []

    def refuse(path, why):
        refusals.append({"path": path, "why": why})

    if not isinstance(raw, dict):
        refuse("", "an order is a JSON object")
        return None, refusals
    if raw.get("schema") != SCHEMA:
        refuse("schema", f"must be {SCHEMA}")
        return None, refusals
    if str(raw.get("character", "")).casefold() != ctx.name.casefold():
        refuse("character", f"must be {ctx.name}")
        return None, refusals
    mode = raw.get("mode")
    if mode not in MODES:
        refuse("mode", "replace, append, resume or interject")
        return None, refusals
    if mode == "resume" and not ctx.has_suspended:
        refuse("mode", "there is no suspended order to resume")
        return None, refusals
    reflection = raw.get("reflection")
    if not isinstance(reflection, str) or not 1 <= len(reflection.strip()) <= 600:
        refuse("reflection", "1-600 characters of first-person reasoning")
        return None, refusals
    interject = mode == "interject"
    if interject and not ctx.has_rules:
        refuse("mode", "interject needs a running character; its first order sets every rule")
        return None, refusals
    by = raw.get("by")
    if (not isinstance(by, str) or not by.strip()
            or not (by.casefold() in ("chatgpt", "claude", "test")
                    or any(by.casefold().startswith(prefix) and len(by) > len(prefix)
                           for prefix in ("mind:", "ollama:", "api:")))):
        refuse("by", "who thought it: chatgpt, claude, ollama:<model>, api:<model>")
        return None, refusals
    think = raw.get("think_again")
    if interject and think is None:
        think = {"after_minutes": 60}            # an interjection keeps the running order's timer
    if not isinstance(think, dict) or not _num(think.get("after_minutes"), 5, 60):
        refuse("think_again", "{after_minutes: 5-60}")
        return None, refusals
    rules = raw.get("rules") or {}
    if not isinstance(rules, dict):
        refuse("rules", "an object")
        return None, refusals
    accepted_rules = _check_rules(rules, ctx, refuse)
    if not ctx.has_rules:
        missing = [k for k in RULE_KEYS if k not in accepted_rules]
        if missing:
            refuse("rules", f"a character's first order sets every rule; missing or refused: {missing}")
            return None, refusals
    queue = raw.get("queue", [])
    if mode != "resume":
        most = INTERJECT_MAX_STEPS if interject else MAX_STEPS
        if not isinstance(queue, list) or not 1 <= len(queue) <= most:
            refuse("queue", f"1-{most} steps")
            return None, refusals
    bag_after = dict(ctx.bag) if ctx.bag is not None else None
    # An interjection (a reply in conversation) has nothing measurable to expect;
    # every planned activity still states its expectation.
    if by.casefold().startswith("mind:") and isinstance(queue, list) and not interject:
        for i, step in enumerate(queue):
            if not isinstance(step, dict) or not isinstance(step.get("expect"), dict) or not step["expect"]:
                refuse(f"queue[{i}].expect", "a character mind's every step must state a measurable expectation")
                return None, refusals
    steps = []
    for i, step in enumerate(queue if isinstance(queue, list) else []):
        if _check_step(step, i, ctx, refuse, bag_after):
            s = dict(step)
            s.setdefault("args", {})
            s["id"] = f"s{i + 1}"
            steps.append(s)
        elif i == 0 and mode in ("replace", "interject"):
            refuse("queue[0]", "the first step of a replace order was refused, so the whole order is "
                               "refused (the character would otherwise start on step 2)")
            return None, refusals
    if mode != "resume" and not steps:
        refuse("queue", "no step was accepted")
        return None, refusals
    memory = raw.get("memory") or []
    if not isinstance(memory, list) or len(memory) > 5 or any(
            not isinstance(m, str) or len(m) > 200 for m in memory):
        refuse("memory", "up to 5 notes of at most 200 characters")
        memory = []
    order = Order(raw=raw, order_id=str(raw.get("order_id") or f"{ctx.name}-{int(time.time())}"),
                  mode=mode, queue=steps, rules=accepted_rules,
                  think_again_minutes=float(think["after_minutes"]), reflection=reflection.strip(),
                  answers=raw.get("answers"), by=by.strip(), memory=memory,
                  career=raw.get("career") if isinstance(raw.get("career"), dict) else None,
                  experiment=raw.get("experiment") if isinstance(raw.get("experiment"), dict) else None)
    return order, refusals


def new_order_id(name: str, existing: str | None = None) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    n = 1
    if existing and existing.startswith(f"{name}-{stamp}-"):
        try:
            n = int(existing.rsplit("-", 1)[1]) + 1
        except ValueError:
            pass
    return f"{name}-{stamp}-{n}"


# ---------------- the runner's mailbox for orders ----------------
class OrderBox:
    """Reads orders/<Name>.json when it changes and hands a validated order to the executor."""

    def __init__(self, directory: Path, name: str, events=None):
        self.dir = Path(directory)
        self.name = name
        self.path = self.dir / f"{name}.json"
        self.ack_path = self.dir / f"{name}.ack.json"
        self.events = events
        self.mtime = None
        self.next_poll = 0.0
        self.last_id: str | None = None
        try:
            old = json.loads(self.ack_path.read_text(encoding="utf-8"))
            self.last_id = old.get("order_id")
        except (OSError, ValueError, AttributeError):
            pass

    def poll(self, now: float, ctx_fn, deliver) -> None:
        """ctx_fn() -> Context for the live state; deliver(order, refusals) applies it and
        returns extra ack fields (the step running, the request answered)."""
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
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self._ack({"order_id": None, "status": "refused",
                       "refused": [{"path": "", "why": f"unreadable file: {exc}"}]})
            return
        oid = raw.get("order_id") if isinstance(raw, dict) else None
        if oid is not None and oid == self.last_id:
            return                                   # already answered (e.g. after a restart)
        self.last_id = oid
        order, refusals = validate(raw, ctx_fn())
        status = "refused" if order is None else ("partly_accepted" if refusals else "accepted")
        extra = deliver(order, refusals, raw) or {}
        self._ack({"order_id": oid, "status": status, "refused": refusals, **extra})

    def _ack(self, ack: dict) -> None:
        ack = {**ack, "at": utc_now()}
        try:
            write_json_atomic(self.ack_path, ack)
        except OSError:
            pass


# ---------------- think requests (BUILD-SPEC 3.8) ----------------
PRIORITY = {"safety": 1, "death": 1, "step_failed": 1, "invite_ask": 1, "safety_failed": 1, "spoken_to": 1,
            "login": 2, "session_start": 2, "queue_empty": 2, "order_refused": 2,
            "queue_low": 3, "think_again": 3, "level_up": 3, "experiment_end": 3, "advice": 3}
RETRY_AFTER = (60, 120, 240, 300)


class ThinkQueue:
    """At most one open request per character; new reasons join it at the highest priority."""

    def __init__(self, directory: Path | None, events=None):
        self.dir = Path(directory) if directory is not None else None
        self.events = events
        self.open: dict[str, dict] = {}
        self.counter: dict[str, int] = {}
        if self.dir is not None:
            self.dir.mkdir(parents=True, exist_ok=True)

    def _write(self, row: dict) -> None:
        if self.dir is None:
            return
        try:
            with open(self.dir / "requests.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            write_json_atomic(self.dir / "queue.json", sorted(
                self.open.values(), key=lambda r: (r["priority"], r["opened_at"])))
        except OSError:
            pass

    def request(self, name: str, reason: str, now: float, **detail) -> dict:
        req = self.open.get(name)
        prio = PRIORITY.get(reason, 3)
        if req is None:
            self.counter[name] = self.counter.get(name, 0) + 1
            req = {"id": f"{name}-req-{int(time.time())}-{self.counter[name]}", "character": name,
                   "reasons": [], "priority": prio, "opened_at": utc_now(), "opened_mono": now,
                   "attempt": 0, "next_retry": now + RETRY_AFTER[0], "detail": {}}
            self.open[name] = req
            fresh = True
        else:
            fresh = False
        if reason not in req["reasons"]:
            req["reasons"].append(reason)
        req["priority"] = min(req["priority"], prio)
        req["detail"].update(detail)
        if self.events is not None:
            self.events.log(name, "think_request", id=req["id"], reasons=req["reasons"],
                            priority=req["priority"], new=fresh)
        self._write({k: v for k, v in req.items() if k != "opened_mono"} | {"event": "open"})
        return req

    def answered(self, name: str, order_id: str | None, now: float) -> tuple[str | None, float | None]:
        req = self.open.pop(name, None)
        if req is None:
            return None, None
        latency = round(now - req["opened_mono"], 1)
        self._write({"event": "answered", "id": req["id"], "character": name, "answered_by": order_id,
                     "answered_at": utc_now(), "latency_s": latency, "priority": req["priority"]})
        return req["id"], latency

    def retry_due(self, now: float) -> None:
        for name, req in self.open.items():
            if now >= req["next_retry"]:
                req["attempt"] += 1
                req["next_retry"] = now + RETRY_AFTER[min(req["attempt"], len(RETRY_AFTER) - 1)]
                if self.events is not None:
                    self.events.log(name, "think_request_retry", id=req["id"], reasons=req["reasons"],
                                    priority=req["priority"], attempt=req["attempt"],
                                    waiting_s=round(now - req["opened_mono"]))


