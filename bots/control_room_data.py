"""Read-only live snapshots and owner feedback for the local control room."""
from __future__ import annotations

import json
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


def recent_events(data_dir: Path, name: str, limit: int = 60) -> list[dict]:
    events: deque[dict] = deque(maxlen=limit)
    for path in sorted((data_dir / "logs").glob(f"{_name(name)}-*.jsonl"))[-3:]:
        try:
            with path.open("rb") as handle:
                size = path.stat().st_size
                start = max(0, size - 262144)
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
