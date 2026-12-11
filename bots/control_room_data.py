"""Read-only live snapshots and owner feedback for the local control room."""
from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path

SAFE_NAME = re.compile(r"^[A-Za-z0-9_-]+$")


def _name(name: str) -> str:
    if not SAFE_NAME.fullmatch(name):
        raise ValueError("invalid character name")
    return name


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def world_state(data_dir: Path) -> tuple[dict, float]:
    """world.json plus any shard files (world-<n>.json) from a runner split over several
    processes, with the hunting areas from areas.json / areas-<n>.json merged back in."""
    state = data_dir / "state"
    paths = [p for p in [state / "world.json", *sorted(state.glob("world-*.json"))] if p.is_file()]
    if not paths:
        return {}, float("inf")
    newest = max(p.stat().st_mtime for p in paths)
    world: dict = {"online": [], "parties": [], "areas": {}}
    for path in paths:
        if newest - path.stat().st_mtime > 120:
            continue                      # a shard file left over from an earlier run
        part = read_json(path)
        world["online"] += part.get("online") or []
        world["parties"] += part.get("parties") or []
        world["areas"].update(part.get("areas") or {})
        if part.get("updated") and part["updated"] > world.get("updated", ""):
            world["updated"] = part["updated"]
    for path in [state / "areas.json", *sorted(state.glob("areas-*.json"))]:
        if path.is_file():
            for map_name, rows in read_json(path).items():
                world["areas"].setdefault(map_name, rows)
    return world, max(0.0, datetime.now(timezone.utc).timestamp() - newest)


def character_state(data_dir: Path, name: str) -> dict:
    return read_json(data_dir / "state" / f"{_name(name)}.json")


def recent_events(data_dir: Path, name: str, limit: int = 60, tail_bytes: int = 262144) -> list[dict]:
    events: deque[dict] = deque(maxlen=limit)
    for path in sorted((data_dir / "logs").glob(f"{_name(name)}-*.jsonl"))[-3:]:
        try:
            with path.open("rb") as handle:
                size = path.stat().st_size
                start = max(0, size - tail_bytes)
                handle.seek(start)
                if start:
                    handle.readline()  # discard an incomplete first line
                for line in handle:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if row.get("bot") == name:
                        events.append(row)
        except OSError:
            continue
    return list(events)


def recent_trace(data_dir: Path, name: str, limit: int = 300) -> list[dict]:
    path = data_dir / "rl-traces" / f"{_name(name)}.jsonl"
    rows: deque[dict] = deque(maxlen=limit)
    try:
        with path.open("rb") as handle:
            size = path.stat().st_size
            start = max(0, size - 524288)
            handle.seek(start)
            if start:
                handle.readline()
            for line in handle:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return list(rows)


def recent_feedback(data_dir: Path, name: str, limit: int = 20) -> list[dict]:
    path = data_dir / "owner-feedback" / f"{_name(name)}.jsonl"
    rows: deque[dict] = deque(maxlen=limit)
    try:
        with path.open("rb") as handle:
            size = path.stat().st_size
            start = max(0, size - 262144)
            handle.seek(start)
            if start:
                handle.readline()
            for line in handle:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return list(rows)


def record_feedback(data_dir: Path, name: str, label: str, note: str, state: dict,
                    events: list[dict], command: dict | None = None,
                    anchor_event: dict | None = None) -> dict:
    _name(name)
    if label not in {"stuck", "wrong_target", "unsafe_route", "inventory", "good_decision", "other"}:
        raise ValueError("unknown feedback label")
    row = {"id": uuid.uuid4().hex[:12], "status": "new",
           "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "bot": name, "label": label, "note": note.strip()[:1000],
           "state": state, "anchor_event": anchor_event,
           "recent_events": events[-10:], "command": command}
    folder = data_dir / "owner-feedback"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f"{name}.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


# ---------------------------------------------------------------- stable event keys
def event_key(event: dict) -> str:
    """A key that names one event for good, whatever else arrives in the log meanwhile.

    The correction form used to pick an event by its position in a list that was rebuilt on
    every refresh, so a new event could shift the owner's choice onto a different one.
    """
    digest = hashlib.sha1(json.dumps(event, sort_keys=True, default=str).encode()).hexdigest()[:10]
    return f"{event.get('ts', '')}|{event.get('type', '')}|{digest}"


def event_label(event: dict) -> str:
    t = local_time(event.get("ts"))
    return f"{t.strftime('%H:%M:%S') if t else ''} · {event.get('type', '')} · {describe_event(event)}"[:140]


# ---------------------------------------------------------------- red flags
IDLE_SECONDS = 60          # standing still with nothing to hit and not resting
MOVED_UNITS = 60           # less than this counts as standing still
SWITCH_WINDOW = 600        # back and forth: the same two grounds, 3+ switches in 10 minutes
HURT_WINDOW = 120          # potion_stalled / hurt_* events this recent
DEATH_WINDOW, DEATHS_MANY = 1800, 2
STUCK_WINDOW, STUCKS_MANY = 600, 2
POINTS_SECONDS = 600       # unspent stat or skill points this long
ORDER_WINDOW = 600         # an order rejected this recently


def parse_ts(value) -> float | None:
    try:
        return datetime.fromisoformat(str(value)).timestamp()
    except (TypeError, ValueError):
        return None


def _since(events: list[dict], now: float, seconds: float, test) -> list[dict]:
    out = []
    for e in events:
        t = parse_ts(e.get("ts"))
        if t is not None and now - t <= seconds and test(e):
            out.append(e)
    return out


def alerts(name: str, state: dict, events: list[dict], acks: dict, watch: dict, now: float) -> list[str]:
    """Red flags for one character, most urgent first.

    `watch` is the control room's own memory between refreshes (Streamlit session state):
    where each character stood and since when, and since when it has had unspent points.
    """
    out: list[str] = []
    w = watch.setdefault(name, {})
    decision = state.get("decision") or {}
    activity = decision.get("activity")
    if state.get("dead"):
        out.append("DEAD")
    hp = state.get("hp_pct")
    if isinstance(hp, (int, float)) and hp < 30 and not state.get("dead"):
        out.append("LOW HP")
    if state.get("default_skill") == 0 and not state.get("dead"):
        out.append("NO ATTACK (weapon)")

    # Standing still with nothing to hit, not resting and not dead.
    pos = state.get("position")
    busy = bool(state.get("target")) or activity in ("rest", "socialize") or state.get("dead")
    last = w.get("pos")
    moved = (not isinstance(pos, list) or len(pos) != 2 or last is None
             or math.dist(pos, last) >= MOVED_UNITS)
    if moved or busy:
        w["pos"], w["still_since"] = pos, now
    still = now - w.get("still_since", now)
    if still >= IDLE_SECONDS:
        out.append(f"IDLE {int(still)}s")

    # Back and forth between the same two grounds.
    spots = [e.get("spot") for e in _since(events, now, SWITCH_WINDOW,
                                          lambda e: e.get("type") == "decision" and e.get("activity") == "hunt"
                                          and e.get("spot"))]
    changes = [b for a, b in zip(spots, spots[1:]) if a != b]
    if len(changes) >= 3 and len(set(changes[-4:])) <= 2:
        pair = sorted(set(changes[-4:]))
        out.append("BACK AND FORTH " + " / ".join(pair))

    if _since(events, now, HURT_WINDOW, lambda e: e.get("type") == "potion_stalled"
              or str(e.get("type", "")).startswith("hurt_")):
        out.append("HP NOT RECOVERING")
    deaths = _since(events, now, DEATH_WINDOW, lambda e: e.get("type") == "death")
    if len(deaths) >= DEATHS_MANY:
        out.append(f"DIED {len(deaths)}x IN 30 MIN")
    stuck = _since(events, now, STUCK_WINDOW, lambda e: e.get("type") == "stuck")
    if len(stuck) >= STUCKS_MANY:
        out.append(f"STUCK {len(stuck)}x IN 10 MIN")

    bag = str(state.get("bag") or "")
    if "/" in bag:
        used, capacity = bag.split("/", 1)
        if used.isdigit() and capacity.isdigit() and int(used) >= int(capacity):
            out.append("FULL BAG")

    stat_points = state.get("stat_points") or 0
    skill_free = (state.get("skill_points") or 0) - (state.get("reserved_skill_points") or 0)
    if stat_points > 0 or skill_free > 0:
        w.setdefault("points_since", now)
        if now - w["points_since"] >= POINTS_SECONDS:
            out.append("UNSPENT POINTS")
    else:
        w.pop("points_since", None)

    for seq, ack in sorted((acks or {}).items(), key=lambda kv: str(kv[1].get("at", "")), reverse=True):
        t = parse_ts(ack.get("at")) if isinstance(ack, dict) else None
        if t is not None and now - t <= ORDER_WINDOW and ack.get("status") == "rejected":
            out.append(f"ORDER REJECTED: {str(ack.get('why', ''))[:60]}")
            break
    return out


# ================================================================ the full character view
# Everything below is for reading and showing; it never changes a character.

TRAIT_WORDS = {
    # trait: (low words, high words)
    "achievement": ("doesn't care much about levelling fast", "wants to level fast and hunt efficiently"),
    "social": ("likes playing alone", "likes company and parties"),
    "immersion": ("sticks to grounds it knows", "likes exploring new grounds"),
    "caution": ("takes risks", "plays it safe and backs off early"),
    "aggression": ("prefers easy monsters", "picks fights with strong monsters"),
    "chattiness": ("rarely talks", "talks a lot"),
    "patience": ("gets bored of a spot quickly", "stays at a spot a long time"),
}


def personality_words(traits: dict | None) -> list[str]:
    """The traits as sentences a person reads, strongest first ("very" from 0.8 / 0.2)."""
    out = []
    for trait, value in sorted((traits or {}).items(), key=lambda kv: -abs(kv[1] - 0.5) if isinstance(kv[1], (int, float)) else 0):
        words = TRAIT_WORDS.get(trait)
        if words is None or not isinstance(value, (int, float)):
            continue
        if 0.4 <= value <= 0.6:
            continue                                    # middling: nothing to say
        text = words[1] if value > 0.5 else words[0]
        strong = value >= 0.8 or value <= 0.2
        out.append(("Strongly: " if strong else "") + text + f" ({value:.2f})")
    return out


# Equipment slots as the game numbers them (live_progress.GEAR_SLOTS and the client's slot list).
SLOT_NAMES = {0: "Head", 1: "Face", 2: "Body", 3: "Gloves", 4: "Shoes", 5: "Necklace",
              6: "Left hand", 7: "Ring 1", 8: "Ring 2", 9: "Right hand"}


def slot_name(slot) -> str:
    try:
        return SLOT_NAMES.get(int(slot), f"Slot {slot}")
    except (TypeError, ValueError):
        return str(slot)


# The five stats the game client shows, in its order. The runner reports them under the
# protocol's old names: Accuracy travels as "dex" and Spirit as "sta"; "luk" has no button in
# this game and is left out (owner 2026-12-10).
STAT_LABELS = (("str", "Str"), ("agi", "Agi"), ("con", "Con"), ("sta", "Spr"), ("dex", "Acc"))
_BUILD_KEY = {"str": "str", "agi": "agi", "con": "con", "spr": "sta", "acc": "dex"}


def stat_rows(state: dict) -> list[tuple[str, object]]:
    stats = state.get("stats") or {}
    return [(label, stats[key]) for key, label in STAT_LABELS if key in stats]


def stat_build(state: dict) -> tuple[str | None, str]:
    """The owner's guide build this character follows (topbots/class_guides.py) and, in a few
    words, where its stat points go. Champions are full STR or tank depending on the bot; the
    runner reports which (state "build"), otherwise both are possible."""
    try:
        from topbots.class_guides import SECOND_CLASSES, STAT_SUMMARY, build_for
    except ImportError:
        return None, ""
    career = state.get("career") or {}
    name = state.get("build") or build_for(str(state.get("job") or ""), career.get("class"),
                                           career.get("then"), True)
    if name == "Champion (damage)" and not state.get("build"):
        return "Champion", "full STR or the CON tank build, depending on the bot"
    if name == "Voyager (SPR)" and not state.get("build"):
        return "Voyager", "full SPR or full CON, depending on the bot"
    return name, STAT_SUMMARY.get(name or "", "")


def skill_rows(state: dict) -> list[dict]:
    rows = []
    for s in state.get("skills") or []:
        top = s.get("max")
        rows.append({"Skill": s.get("name", s.get("id")),
                     "Level": f"{s.get('level')} / {top}" if top else s.get("level"),
                     "Maxed": bool(top) and s.get("level") == top, "ID": s.get("id")})
    return rows


def equipment_rows(state: dict) -> list[dict]:
    return [{"Slot": slot_name(e.get("slot")), "Item": e.get("name"), "ID": e.get("id")}
            for e in state.get("equipment") or []]


BAG_TAG_WORDS = {"chest": "chest (to open)", "book": "skill book", "safe junk": "junk (sells)",
                 "cake": "cake (food)", "other": "keep"}


def bag_rows(state: dict, cake_id: int = 10000, rules: dict | None = None) -> list[dict]:
    rows = []
    for b in state.get("bag_items") or []:
        tag = "cake" if b.get("id") == cake_id else b.get("tag", "other")
        rule = (rules or {}).get(b.get("id"), {}).get("rule")
        rows.append({"Slot": b.get("slot"), "Item": b.get("name"), "Count": b.get("count"),
                     "What it is": BAG_TAG_WORDS.get(tag, tag),
                     "Your rule": {"junk": "Junk", "keep": "Keep"}.get(rule, ""), "ID": b.get("id")})
    return rows


# ---------------------------------------------------------------- the timeline
EVENT_GROUPS = {
    "Decisions": {"decision", "move", "intent", "character_ai_plan", "career"},
    "Fights and danger": {"death", "potion_stalled", "hurt_revive_attempt", "hurt_step_away",
                          "hurt_walk_to_town", "stuck_hurt", "emergency_town", "emergency_town_arrived",
                          "emergency_town_retry", "emergency_town_no_progress"},
    "Stuck and problems": {"stuck", "town_return_failed", "struggle", "cake_restock_failed",
                           "character_ai_error", "ai_unavailable", "rl_trace_error", "rl_shadow_error",
                           "forsaken_entry_path_failed", "forsaken_entry_unseen", "invite_skipped_offline"},
    "Town and items": {"town", "cake_restocked", "sold_junk", "bag_cleanup", "learned", "opened"},
    "Party": {"party_plan", "party_join", "party_leave", "party_end", "invite", "invite_sent"},
    "Session": {"login", "logout", "manager", "supervisor_lost", "ai_back", "forsaken_entry_wait",
                "forsaken_entry_move"},
}
_GROUP_OF = {t: g for g, types in EVENT_GROUPS.items() for t in types}
_SKIP_FIELDS = {"ts", "type", "bot", "_t", "schema", "votes"}


def local_time(ts) -> datetime | None:
    """A log time (UTC) as this PC's local time."""
    try:
        t = datetime.fromisoformat(str(ts))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone()


def event_group(kind: str) -> str:
    if kind in _GROUP_OF:
        return _GROUP_OF[kind]
    return "Fights and danger" if kind.startswith("hurt_") else "Other"


def describe_event(e: dict) -> str:
    """One readable line for any event, with its most useful fields first."""
    kind = e.get("type", "")
    if kind == "decision":
        where = f" at {e['spot']}" if e.get("spot") else ""
        return f"{e.get('activity', '?')}{where}: {e.get('reason', '')}"
    if kind == "move":
        return f"walking to {e.get('to')} ({e.get('why', '')})"
    if kind == "death":
        return f"died at {e.get('area')} (level {e.get('level')})"
    if kind == "intent":
        return f"order #{e.get('seq')} {e.get('status')}: {e.get('why', '')}"
    if kind == "sold_junk":
        return f"sold {e.get('stacks')} stacks: {', '.join(e.get('items') or [])}"
    if kind == "cake_restocked":
        return f"bought {e.get('count')} cakes"
    if kind == "learned":
        return f"learned from {e.get('book')}"
    if kind == "opened":
        return f"opened {e.get('chest')}"
    if kind == "career":
        return f"{e.get('step')}: {e.get('status')} {e.get('why') or ''}".strip()
    if kind == "party_plan":
        was = f" (was {e['previous']})" if e.get("previous") else ""
        return f"party will hunt {e.get('spot')}{was}: {e.get('reason', '')}"
    if kind == "invite_sent":
        return f"invited {e.get('guest')} to the party"
    if kind == "party_join":
        return "joined a party: " + ", ".join(e.get("members") or [])
    if kind == "party_leave":
        return f"left the party: {e.get('reason', '')}"
    if kind == "town":
        return f"heading to town: {e.get('reason', '')}" + ("" if e.get("return_started", True) else " (no way back found)")
    if kind == "stuck":
        return f"stuck on the way to {e.get('spot')} ({e.get('distance')} away)"
    if kind == "struggle":
        return e.get("detail") or f"{e.get('what')}: {e.get('name', '')} {e.get('why', '')}".strip()
    rest = [f"{k}={v}" for k, v in e.items() if k not in _SKIP_FIELDS and v not in (None, "", [], {})]
    return ", ".join(rest)[:300]


def timeline(data_dir: Path, name: str, limit: int = 1000) -> list[dict]:
    """The character's events, newest first, ready for a table (looks back about 2 MB of log)."""
    rows = []
    for e in reversed(recent_events(data_dir, name, limit, tail_bytes=2_097_152)):
        kind = e.get("type", "")
        t = local_time(e.get("ts"))
        rows.append({"Time": t.strftime("%H:%M:%S") if t else "", "Date": t.strftime("%a %b %d") if t else "",
                     "Kind": event_group(kind), "Event": kind, "What happened": describe_event(e),
                     "_key": event_key(e)})
    return rows


def raw_log_lines(data_dir: Path, name: str, lines: int = 200) -> list[str]:
    """The last log lines exactly as written, for when the summary isn't enough."""
    out: deque[str] = deque(maxlen=lines)
    for path in sorted((data_dir / "logs").glob(f"{_name(name)}-*.jsonl"))[-2:]:
        try:
            with path.open("rb") as handle:
                start = max(0, path.stat().st_size - 1_048_576)
                handle.seek(start)
                if start:
                    handle.readline()
                for line in handle:
                    text = line.decode("utf-8", errors="replace").rstrip()
                    if f'"bot": "{name}"' in text or f'"bot":"{name}"' in text:
                        out.append(text)
        except OSError:
            continue
    return list(out)


# ---------------------------------------------------------------- today
def character_today(data_dir: Path, name: str, day: str | None = None) -> dict:
    """What this character did on one day (default: the newest log day), from its own log.

    Uses topbots.report.character_report, the same numbers as `manage.py report`, plus what it
    sold, bought and learned.
    """
    from topbots.report import character_report
    files = sorted((data_dir / "logs").glob(f"{_name(name)}-*.jsonl"))
    if day is not None:
        files = [f for f in files if f.stem.endswith(day.replace("-", ""))]
    if not files:
        return {}
    rows = []
    for line in files[-1].read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
            row["_t"] = datetime.fromisoformat(row["ts"])
        except (ValueError, KeyError, TypeError):
            continue
        if row.get("bot") == name:
            rows.append(row)
    rows.sort(key=lambda r: r["_t"])
    report = character_report(rows)
    if not report:
        return {}
    stamp = files[-1].stem.rsplit("-", 1)[-1]
    report["day"] = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}" if len(stamp) == 8 else stamp
    report["deaths"] = sum(r["type"] == "death" for r in rows)
    report["cakes_bought"] = sum(int(r.get("count") or 0) for r in rows if r["type"] == "cake_restocked")
    report["stacks_sold"] = sum(int(r.get("stacks") or 0) for r in rows if r["type"] == "sold_junk")
    report["orders"] = Counter(str(r.get("status")) for r in rows if r["type"] == "intent")
    spots = Counter(r.get("spot") for r in rows if r["type"] == "decision" and r.get("activity") == "hunt"
                    and r.get("spot"))
    report["top_spots"] = spots.most_common(5)
    return report


# ---------------------------------------------------------------- the map
def map_points(data_dir: Path, world: dict, map_name: str) -> tuple[list[dict], list[dict]]:
    """(hunting grounds, characters) on one map, in game coordinates."""
    grounds = [{"x": a.get("x"), "y": a.get("y"), "label": f"{a.get('monster')} lv{a.get('level')}",
                "key": a.get("key"), "level": a.get("level"), "spawns": a.get("spawns")}
               for a in (world.get("areas") or {}).get(map_name, []) if a.get("x") is not None]
    people = []
    for b in world.get("online", []):
        if b.get("map") != map_name or not b.get("bot"):
            continue
        st = character_state(data_dir, b["bot"])
        pos = st.get("position")
        if isinstance(pos, list) and len(pos) == 2:
            people.append({"x": pos[0], "y": pos[1], "label": b["bot"], "level": b.get("level"),
                           "activity": b.get("activity"), "spot": (st.get("decision") or {}).get("spot")})
    return grounds, people


# ================================================================ owner item rules
# The owner marks an item Junk or Always keep for every character (topbots/owner_rules.py reads
# the same file while the bots play, so a rule takes effect within a minute, no restart).
ITEM_RULE_WORDS = {"junk": "Junk: sell it (or drop it if it can't be sold)",
                   "keep": "Always keep", None: "No rule (the bots decide)"}


def item_rules_path(data_dir: Path) -> Path:
    return data_dir / "owner-rules" / "items.json"


def read_item_rules(data_dir: Path) -> dict[int, dict]:
    data = read_json(item_rules_path(data_dir))
    out = {}
    for key, entry in (data.get("items") or {}).items():
        if str(key).isdigit() and isinstance(entry, dict) and entry.get("rule") in ("junk", "keep"):
            out[int(key)] = entry
    return out


def set_item_rule(data_dir: Path, item_id: int, item_name: str, rule: str | None,
                  why: str, by: str) -> dict:
    """Save (or with rule None, remove) the owner's rule for one item, and log it as a lesson."""
    if rule not in ("junk", "keep", None):
        raise ValueError("an item rule is junk, keep or none")
    path = item_rules_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = read_json(path)
    items = dict(data.get("items") or {})
    entry = {"rule": rule, "name": str(item_name)[:80], "why": str(why).strip()[:300],
             "by": str(by)[:40], "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if rule is None:
        items.pop(str(int(item_id)), None)
    else:
        items[str(int(item_id))] = entry
    tmp = path.with_suffix(f".{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps({"items": items}, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)                                     # the bots never read a half-written file
    lessons = data_dir / "owner-feedback"
    lessons.mkdir(parents=True, exist_ok=True)
    with (lessons / "_item_rules.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"id": uuid.uuid4().hex[:12], "status": "new", "label": "inventory",
                                 "item": int(item_id), **entry}, ensure_ascii=False) + "\n")
    return entry
