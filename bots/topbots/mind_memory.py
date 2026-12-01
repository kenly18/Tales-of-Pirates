"""Per-character identity, episodic memory, lessons and measured performance."""
from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path


def _safe_name(name: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name).strip())
    if not value or value in (".", ".."):
        raise ValueError("character name is not a safe file name")
    return value


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Identity:
    @staticmethod
    def path(directory: Path, name: str) -> Path:
        return Path(directory) / f"{_safe_name(name)}.identity.json"

    @classmethod
    def load(cls, directory: Path, name: str) -> dict | None:
        try:
            data = json.loads(cls.path(directory, name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get("name", "").casefold() == name.casefold() else None

    @classmethod
    def create(cls, directory: Path, name: str, profile=None, persona: str | None = None,
               values: list[str] | None = None, dream: str | None = None,
               play_style: str | None = None, replace: bool = False) -> dict:
        path = cls.path(directory, name)
        if path.exists() and not replace:
            current = cls.load(directory, name)
            if current:
                return current
        raw = vars(profile) if profile is not None and hasattr(profile, "__dict__") else {}
        traits = {key: float(raw.get(key, 0.5)) for key in
                  ("achievement", "social", "immersion", "caution", "aggression", "chattiness", "patience")}
        summary = profile.summary() if profile is not None and hasattr(profile, "summary") else ""
        data = {"name": name, "persona": (persona or
                f"{name} is an individual Tales of Pirates player. Traits: {summary or 'balanced'}."),
                "traits": traits,
                "values": list(values or ["survive", "respect other players", "never steal a kill"]),
                "long_term_dream": dream or "Grow into a capable adventurer and explore the world.",
                "play_style": play_style or summary or "Curious, steady and self-directed.",
                "created_at": _now(), "version": 1}
        _write(path, data)
        return data


class MemoryStore:
    def __init__(self, directory: Path, name: str, limit: int = 2000):
        self.path = Path(directory) / f"{_safe_name(name)}.memory.jsonl"
        self.limit = max(1, int(limit))

    def entries(self) -> list[dict]:
        try:
            rows = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
            return [r for r in rows if isinstance(r, dict)]
        except (OSError, ValueError):
            return []

    def add(self, entry: dict) -> dict:
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str) or not entry["text"].strip():
            raise ValueError("memory entry needs text")
        row = {"ts": entry.get("ts") or _now(), "kind": str(entry.get("kind", "episode"))[:40],
               "text": entry["text"].strip()[:800],
               "tags": list(dict.fromkeys(str(x)[:80] for x in entry.get("tags", []) if str(x).strip()))[:20],
               "importance": max(1, min(5, int(entry.get("importance", 2)))),
               "numbers": entry.get("numbers", {}) if isinstance(entry.get("numbers", {}), dict) else {}}
        rows = self.entries()
        rows.append(row)
        rows = rows[-self.limit:]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        return row

    def recall(self, situation_tags, k: int = 12) -> list[dict]:
        now = datetime.now(timezone.utc)
        tags = {str(t).casefold() for t in situation_tags}
        scored = []
        for i, row in enumerate(self.entries()):
            try:
                ts = datetime.fromisoformat(row.get("ts", "").replace("Z", "+00:00"))
                age_days = max(0.0, (now - ts.astimezone(timezone.utc)).total_seconds() / 86400)
            except (ValueError, TypeError):
                age_days = 30.0
            overlap = sum(str(t).casefold() in tags for t in row.get("tags", []))
            score = int(row.get("importance", 1)) * 2 + 0.5 ** (age_days / 2) + 1.5 * overlap
            scored.append((score, i, row))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        return [dict(row, recall_score=round(score, 3)) for score, _, row in scored[:max(0, int(k))]]


class Lessons:
    def __init__(self, directory: Path, name: str, limit: int = 25):
        self.path = Path(directory) / f"{_safe_name(name)}.lessons.json"
        self.limit = max(1, int(limit))

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        return data if isinstance(data, dict) else {}

    def active(self) -> list[dict]:
        data = self._load()
        rows = [r for r in data.get("active", []) if isinstance(r, dict)
                and float(r.get("confidence", 0)) >= 0.2]
        return sorted(rows, key=lambda r: (-float(r.get("confidence", 0)), r.get("id", "")))[:self.limit]

    def add(self, text: str, evidence=None, confidence: float = 0.5) -> dict:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("lesson text is required")
        data = self._load()
        active = data.setdefault("active", [])
        existing = next((r for r in active if r.get("text", "").casefold() == text.strip().casefold()), None)
        if existing:
            for item in evidence or []:
                if item not in existing.setdefault("evidence", []):
                    existing["evidence"].append(str(item)[:240])
            existing["confidence"] = max(float(existing.get("confidence", 0)), float(confidence))
            _write(self.path, data)
            return existing
        all_rows = active + data.get("retired", [])
        n = max([int(re.sub(r"\D", "", r.get("id", "0")) or 0) for r in all_rows] + [0]) + 1
        row = {"id": f"L{n}", "text": text.strip()[:400],
               "evidence": [str(x)[:240] for x in (evidence or [])][:20],
               "confidence": max(0.2, min(1.0, float(confidence))),
               "made": _now(), "applied": 0, "contradicted": 0}
        active.append(row)
        if len(active) > self.limit:
            active.sort(key=lambda r: (float(r.get("confidence", 0)), r.get("made", "")))
            data.setdefault("retired", []).extend(active[:-self.limit])
            data["active"] = active[-self.limit:]
        _write(self.path, data)
        return row

    def confirm(self, lesson_id: str, evidence: str | None = None) -> bool:
        data = self._load()
        row = next((r for r in data.get("active", []) if r.get("id") == lesson_id), None)
        if row is None:
            return False
        row["confidence"] = min(1.0, float(row.get("confidence", 0.5)) + 0.1)
        row["applied"] = int(row.get("applied", 0)) + 1
        if evidence:
            row.setdefault("evidence", []).append(str(evidence)[:240])
        _write(self.path, data)
        return True

    def contradict(self, lesson_id: str, evidence: str | None = None) -> bool:
        data = self._load()
        active = data.get("active", [])
        row = next((r for r in active if r.get("id") == lesson_id), None)
        if row is None:
            return False
        row["confidence"] = max(0.0, float(row.get("confidence", 0.5)) - 0.2)
        row["contradicted"] = int(row.get("contradicted", 0)) + 1
        if evidence:
            row.setdefault("evidence", []).append(str(evidence)[:240])
        if row["confidence"] < 0.2:
            active.remove(row)
            data.setdefault("retired", []).append({**row, "retired_at": _now()})
        _write(self.path, data)
        return True


class Numbers:
    """Code-derived outcomes, kept separate from the mind's opinions."""
    def __init__(self, directory: Path, name: str):
        self.path = Path(directory) / f"{_safe_name(name)}.numbers.json"

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        return data if isinstance(data, dict) else {}

    def update(self, step_end: dict) -> None:
        measures = step_end.get("measures") if isinstance(step_end.get("measures"), dict) else {}
        seconds = max(1.0, float(step_end.get("seconds", 0) or 0))
        area = str(step_end.get("area") or "unknown")
        hour = datetime.now().astimezone().hour
        rules_hash = str(step_end.get("rules_hash") or "unknown")[:32]
        key = f"{area}|{hour:02d}|{rules_hash}"
        data = self._load()
        groups = data.setdefault("grounds", {})
        row = groups.setdefault(key, {"area": area, "hour": hour, "runs": 0, "seconds": 0.0,
                                     "rules_hash": rules_hash, "xp": 0, "kills": 0, "gold": 0,
                                     "rest_s": 0, "deaths": 0, "first_kill_s": []})
        row["runs"] += 1
        row["seconds"] += seconds
        for name in ("xp", "kills", "gold", "rest_s", "deaths"):
            value = measures.get(name, 0)
            if isinstance(value, (int, float)) and (not isinstance(value, float) or math.isfinite(value)):
                row[name] += value
        first_kill = measures.get("first_kill_s")
        if (isinstance(first_kill, (int, float))
                and (not isinstance(first_kill, float) or math.isfinite(first_kill)) and first_kill >= 0):
            row.setdefault("first_kill_s", []).append(float(first_kill))
            row["first_kill_s"] = row["first_kill_s"][-100:]
        if step_end.get("result") == "death":
            row["deaths"] += 1
        data.setdefault("recent", []).append({"ts": _now(), "area": area,
            "seconds": seconds, **{k: measures.get(k, 0) for k in ("xp", "kills", "gold", "rest_s")}})
        data["recent"] = data["recent"][-100:]
        _write(self.path, data)

    def record_death(self, event: dict) -> None:
        data = self._load()
        area = str(event.get("area") or "unknown")
        hour = datetime.now().astimezone().hour
        rules_hash = str(event.get("rules_hash") or "unknown")[:32]
        key = f"{area}|{hour:02d}|{rules_hash}"
        row = data.setdefault("grounds", {}).setdefault(key, {
            "area": area, "hour": hour, "runs": 0, "seconds": 0.0,
            "rules_hash": rules_hash, "xp": 0, "kills": 0, "gold": 0,
            "rest_s": 0, "deaths": 0, "first_kill_s": []})
        row["deaths"] = int(row.get("deaths", 0)) + 1
        data.setdefault("recent", []).append({"ts": _now(), "area": area, "event": "death"})
        data["recent"] = data["recent"][-100:]
        _write(self.path, data)

    def record_safety(self, event: dict) -> None:
        data = self._load()
        hour = datetime.now().astimezone().hour
        hourly = data.setdefault("safety_by_hour", {})
        key = f"{hour:02d}"
        hourly[key] = int(hourly.get(key, 0)) + 1
        data.setdefault("recent", []).append({"ts": _now(), "area": event.get("area", "unknown"),
                                               "event": "safety", "result": event.get("result")})
        data["recent"] = data["recent"][-100:]
        _write(self.path, data)

    def summary(self, top: int = 5) -> dict:
        data = self._load()
        rows = []
        for row in data.get("grounds", {}).values():
            seconds = max(1.0, float(row.get("seconds", 0)))
            first = sorted(float(v) for v in row.get("first_kill_s", [])
                           if isinstance(v, (int, float)) and math.isfinite(v) and v >= 0)
            median_first = (first[len(first) // 2] if len(first) % 2 else
                            (first[len(first) // 2 - 1] + first[len(first) // 2]) / 2) if first else None
            rows.append({**row, "xp_per_min": round(60 * row.get("xp", 0) / seconds, 1),
                         "kills_per_min": round(60 * row.get("kills", 0) / seconds, 2),
                         "gold_per_min": round(60 * row.get("gold", 0) / seconds, 1),
                         "rest_share": round(row.get("rest_s", 0) / seconds, 3),
                         "median_first_kill_s": median_first,
                         "deaths_per_hour": round(3600 * row.get("deaths", 0) / seconds, 2)})
        rows.sort(key=lambda r: (-r["xp_per_min"], r["area"], r["hour"]))
        return {"top_grounds": rows[:max(0, int(top))], "recent": data.get("recent", [])[-3:],
                "safety_by_hour": data.get("safety_by_hour", {})}

