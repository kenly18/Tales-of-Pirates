"""Does it play like a person? A report from the characters' own logs (bot-data/logs).

For each character over a time window:

* **time**: minutes online, and the share spent hunting, resting, retreating, in town,
  exploring and socialising (from its decisions);
* **standing around**: share of time resting or waiting at a spot with nothing to hit,
  plus "stuck" walks;
* **variety**: how many different activities and hunting spots;
* **danger**: deaths and retreats per hour;
* **company**: share of time in a party;
* **progress**: levels gained, skills learned, chests opened, career steps done;
* **struggles**: what its career logged as holding it back.

Nothing here is a verdict on its own; it is what to look at after every change, so "better
than a bot" is something the logs can show (owner, 2026-11-30).
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ACTIVITIES = ("hunt", "rest", "retreat", "town", "explore", "socialize")


def _ts(row: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(row["ts"])
    except (KeyError, ValueError):
        return None


def read_events(logs: Path, since: datetime | None = None) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for f in sorted(Path(logs).glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            t = _ts(row)
            if t is None or (since is not None and t < since):
                continue
            row["_t"] = t
            out[row.get("bot", "?")].append(row)
    for rows in out.values():
        rows.sort(key=lambda r: r["_t"])
    out.pop("world", None)
    return dict(out)


def character_report(rows: list[dict], end: datetime | None = None) -> dict:
    """Numbers for one character's events (sorted by time)."""
    if not rows:
        return {}
    end = end or rows[-1]["_t"]
    # Online stretches: login .. logout (or the last event).
    # A run that was killed leaves no logout: such a session ends at its last event.
    online = 0.0
    start = last = None
    for r in rows:
        if r["type"] == "login":
            if start is not None:
                online += (last - start).total_seconds()
            start = r["_t"]
        elif r["type"] == "logout" and start is not None:
            online += (r["_t"] - start).total_seconds()
            start = None
        last = r["_t"]
    if start is not None:
        online += (end - start).total_seconds()
    # Time per activity, from one decision to the next (or a logout).
    per = Counter()
    party_secs = 0.0
    spots, activities = set(), set()
    # Decisions are intentionally sparse. Prefer periodic progress samples so
    # XP/hour stays accurate when a character keeps the same activity.
    progress_rows = [r for r in rows if r["type"] == "progress"]
    samples = progress_rows or [r for r in rows if r["type"] == "decision"]
    levels = [r["level"] for r in samples if isinstance(r.get("level"), int)]
    xp_values = [r["xp"] for r in samples if isinstance(r.get("xp"), int)]
    current = None
    last_seen = rows[0]["_t"]
    for r in rows:
        if current is not None and r["type"] in ("decision", "logout", "login"):
            stop = r["_t"] if r["type"] != "login" else last_seen
            secs = (stop - current["_t"]).total_seconds()
            per[current.get("activity", "?")] += secs
            if current.get("party"):
                party_secs += secs
            current = None
        if r["type"] == "decision":
            current = r
            activities.add(r.get("activity"))
            if r.get("activity") == "hunt" and r.get("spot"):
                spots.add(r["spot"])
        last_seen = r["_t"]
    if current is not None:
        secs = (end - current["_t"]).total_seconds()
        per[current.get("activity", "?")] += secs
        if current.get("party"):
            party_secs += secs
    total = sum(per.values()) or 1.0
    hours = max(online / 3600, 1e-9)
    kinds = Counter(r["type"] for r in rows)
    quiet = sum(1 for r in rows if r["type"] == "decision" and "nothing free" in str(r.get("reason", "")))
    career_done = [r["step"] for r in rows if r["type"] == "career" and r.get("status") == "done"]
    struggles = []
    for r in rows:
        if r["type"] == "struggle":
            text = r.get("detail") or f"{r.get('what')}: {r.get('name', '')} {r.get('why', '')}".strip()
            if text not in struggles:
                struggles.append(text)
    return {
        "online_minutes": round(online / 60, 1),
        "share": {a: round(100 * per.get(a, 0) / total) for a in ACTIVITIES if per.get(a)},
        "standing_around_pct": round(100 * (per.get("rest", 0)) / total),
        "nothing_to_hit": quiet,
        "stuck": kinds.get("stuck", 0),
        "activities": len(activities - {None}),
        "spots": len(spots),
        "deaths_per_hour": round(kinds.get("death", 0) / hours, 1),
        "retreats_per_hour": round(sum(1 for r in rows if r["type"] == "decision"
                                       and r.get("activity") == "retreat") / hours, 1),
        "party_pct": round(100 * party_secs / total),
        "levels": f"{levels[0]} -> {levels[-1]}" if levels else "?",
        "xp_gain": max(0, xp_values[-1] - xp_values[0]) if len(xp_values) >= 2 else None,
        "xp_per_hour": round(max(0, xp_values[-1] - xp_values[0]) / hours, 1)
        if len(xp_values) >= 2 else None,
        "learned": [r.get("book") for r in rows if r["type"] == "learned"],
        "opened": [r.get("chest") for r in rows if r["type"] == "opened"],
        "career_done": career_done,
        "struggles": struggles,
    }


def world_report(logs: Path, hours: float | None = None) -> dict[str, dict]:
    since = datetime.now(timezone.utc) - timedelta(hours=hours) if hours else None
    events = read_events(logs, since)
    return {bot: character_report(rows) for bot, rows in sorted(events.items())}


def format_report(report: dict[str, dict]) -> str:
    if not report:
        return "no events in that window"
    lines = [f"{'character':12} {'online':>6} {'hunt':>4} {'rest':>4} {'party':>5} {'spots':>5} "
             f"{'deaths/h':>8} {'levels':>9} {'XP/h':>8}  learned / struggles"]
    for bot, r in report.items():
        if not r:
            continue
        share = r["share"]
        extra = ", ".join(filter(None, [", ".join(f"learned {x}" for x in r["learned"]),
                                        "; ".join(r["struggles"][:2])]))
        xp_rate = "?" if r.get("xp_per_hour") is None else f"{r['xp_per_hour']:,.0f}"
        lines.append(f"{bot:12} {r['online_minutes']:>5.0f}m {share.get('hunt', 0):>3}% {share.get('rest', 0):>3}% "
                     f"{r['party_pct']:>4}% {r['spots']:>5} {r['deaths_per_hour']:>8} {r['levels']:>9} "
                     f"{xp_rate:>8}  {extra}")
    return "\n".join(lines)

