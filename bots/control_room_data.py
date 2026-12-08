"""Read-only live snapshots and owner feedback for the local control room."""
from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from collections import deque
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
    path = data_dir / "state" / "world.json"
    if not path.is_file():
        return {}, float("inf")
    return read_json(path), max(0.0, datetime.now(timezone.utc).timestamp() - path.stat().st_mtime)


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
    detail = event.get("reason") or event.get("why") or event.get("spot") or event.get("status") or ""
    return f"{event.get('ts', '')[11:19]} · {event.get('type', '')} · {detail}"[:140]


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
