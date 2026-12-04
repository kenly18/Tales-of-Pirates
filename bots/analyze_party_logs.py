"""Turn a run's party logs into the numbers that explain why characters stand still.

    python analyze_party_logs.py path/to/logs            # every *.log in the folder
    python analyze_party_logs.py a.log b.log --json      # machine-readable

Reads the status lines the party runners print every 15 seconds:

    Bot13Leader  Lv7  XP 505 Newbie     HP 6/199 SP 41/41  bag 14/24  gold 23474  party: ...  target: 2952800932  at (193421,298369)

plus "<name>: used Ditto Cake at H/M HP" and "login attempt in progress for N s" lines. It writes
nothing and sends nothing; run it on logs kept on your own PC. Logs are not committed (they can
hold account details); commit only a redacted summary of its output.

What it reports (the 2026-12-04 review, bots/reviews/2026-12-04-claude-why-bots-stall.md):
  * where the time went: moving / fighting / standing (in a party or alone) / hurt standing;
  * characters stuck at low HP with an unchanged status line, and how long;
  * potion loops: the same "used ... at H/M HP" line repeated at one HP;
  * sudden HP drops (85% or more lost in one sample) grouped by place, to find a deadly spot;
  * login waits, and characters that ended at level 1 after very little time online.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
import sys
from pathlib import Path

SAMPLE_SECONDS = 15          # the runners print a status line this often
STATUS = re.compile(
    r"^\s{2}(\S+)\s+Lv(\d+)\s+XP (\d+)\s+(\S+)\s+HP (\d+)/(\d+) SP (\d+)/(\d+)\s+bag (\d+)/(\d+)"
    r"\s+gold (\d+)\s+party: (.*?)\s+target: (\S+)\s+at \((-?\d+),(-?\d+)\)")
POTION = re.compile(r"^(\S+): used (.+?) at (\d+)/(\d+) HP")
LOGIN_WAIT = re.compile(r"^\s{2}(\S+)\s+login attempt in progress for ([\d.]+)s")
HURT_PCT = 0.5
FROZEN_MIN_SAMPLES = 6       # 6 identical samples = 90 s
DROP_FROM, DROP_TO = 0.85, 0.45
CELL = 1500                  # group big HP drops into cells this wide


def read_logs(paths: list[Path]):
    rows = collections.defaultdict(list)       # name -> [(hp_frac, hp, max, target, (x, y), xp, level, party)]
    potions = collections.defaultdict(list)    # name -> [(item, hp, max)]
    waits: dict[str, float] = {}
    for path in paths:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            m = STATUS.match(line)
            if m:
                hp, mx = int(m.group(5)), max(1, int(m.group(6)))
                rows[m.group(1)].append((hp / mx, hp, mx, m.group(13), (int(m.group(14)), int(m.group(15))),
                                         int(m.group(3)), int(m.group(2)), m.group(12)))
                continue
            m = POTION.match(line)
            if m:
                potions[m.group(1)].append((m.group(2), int(m.group(3)), int(m.group(4))))
                continue
            m = LOGIN_WAIT.match(line)
            if m:
                waits[m.group(1)] = max(waits.get(m.group(1), 0.0), float(m.group(2)))
    return rows, potions, waits


def time_shares(rows) -> dict:
    cat = collections.Counter()
    for samples in rows.values():
        for a, b in zip(samples, samples[1:]):
            moved, has_target = a[4] != b[4], b[3] != "None"
            if b[0] < HURT_PCT and not moved:
                cat["hurt standing (<50% HP)"] += 1
            elif moved:
                cat["moving"] += 1
            elif has_target and b[5] > a[5]:
                cat["fighting, gaining XP"] += 1
            elif has_target:
                cat["target set, no XP gain"] += 1
            elif b[7] == "no party":
                cat["standing, no party, no target"] += 1
            else:
                cat["standing in a party, no target"] += 1
    total = sum(cat.values()) or 1
    return {k: {"samples": v, "pct": round(100 * v / total, 1)} for k, v in cat.most_common()}


def frozen_hurt(rows, potions) -> list[dict]:
    """Hurt characters whose HP, target and position did not change for 90 s or more."""
    out = []
    for name, samples in rows.items():
        run = 1
        for i in range(1, len(samples) + 1):
            same = (i < len(samples) and samples[i][1] == samples[i - 1][1]
                    and samples[i][3:5] == samples[i - 1][3:5] and samples[i][0] < HURT_PCT)
            if same:
                run += 1
                continue
            if run >= FROZEN_MIN_SAMPLES:
                last = samples[i - 1]
                same_hp = sum(1 for _item, hp, _mx in potions.get(name, []) if hp == last[1])
                out.append({"character": name, "samples": run, "minutes": round(run * SAMPLE_SECONDS / 60, 1),
                            "hp": f"{last[1]}/{last[2]}", "potion_lines_at_that_hp": same_hp})
            run = 1
    return sorted(out, key=lambda r: -r["samples"])


def potion_loops(potions) -> list[dict]:
    out = []
    for name, uses in potions.items():
        counts = collections.Counter((item, hp) for item, hp, _mx in uses)
        for (item, hp), n in counts.items():
            if n >= 8:
                out.append({"character": name, "item": item, "hp": hp, "repeats": n})
    return sorted(out, key=lambda r: -r["repeats"])


def sudden_drops(rows) -> dict:
    events = []
    for name, samples in rows.items():
        for a, b in zip(samples, samples[1:]):
            if a[0] >= DROP_FROM and b[0] <= DROP_TO and a[2] == b[2]:
                events.append((name, b[4], b[6]))
    cells = collections.Counter((x // CELL, y // CELL) for _n, (x, y), _lv in events)
    top = []
    for (cx, cy), n in cells.most_common(5):
        spot = [pos for _n, pos, _lv in events if (pos[0] // CELL, pos[1] // CELL) == (cx, cy)]
        top.append({"near": spot[0], "drops": n})
    return {"total": len(events), "characters": len({n for n, _p, _l in events}), "hotspots": top}


def level_one_check(rows) -> dict:
    ones = {n: len(s) for n, s in rows.items() if s[-1][6] == 1}
    short = [n for n, k in ones.items() if k < 20]          # under 5 minutes of samples
    return {"ended_at_level_1": len(ones), "of_those_online_under_5_min": len(short),
            "level_1_after_10_min": sorted(n for n, k in ones.items() if k >= 40)}


def analyse(paths: list[Path]) -> dict:
    rows, potions, waits = read_logs(paths)
    out = {
        "files": len(paths),
        "characters": len(rows),
        "samples": sum(len(s) for s in rows.values()),
        "time_shares": time_shares(rows),
        "frozen_hurt": frozen_hurt(rows, potions),
        "potion_loops": potion_loops(potions),
        "sudden_hp_drops": sudden_drops(rows),
        "level_1": level_one_check(rows),
    }
    if waits:
        values = sorted(waits.values())
        out["login_wait_seconds"] = {"characters": len(values), "median": round(statistics.median(values)),
                                     "p90": round(values[int(0.9 * (len(values) - 1))]), "max": round(values[-1])}
    idle = []
    for name, samples in rows.items():
        shares = collections.Counter()
        for a, b in zip(samples, samples[1:]):
            productive = a[4] != b[4] or (b[3] != "None" and b[5] > a[5])
            shares["productive" if productive else "idle"] += 1
        n = sum(shares.values())
        if n >= 8 and shares["idle"] / n > 0.6:
            idle.append(name)
    out["mostly_idle_characters"] = sorted(idle)
    return out


def format_text(r: dict) -> str:
    lines = [f"{r['characters']} characters, {r['samples']} status samples from {r['files']} file(s)", "", "Where the time went:"]
    for k, v in r["time_shares"].items():
        lines.append(f"  {k:34} {v['samples']:6}  {v['pct']:5.1f}%")
    lines += ["", f"Mostly idle (>60% of samples, 8+ samples): {len(r['mostly_idle_characters'])} characters"]
    lines.append("  " + ", ".join(r["mostly_idle_characters"][:15]))
    lines += ["", "Hurt and frozen for 90 s or more (HP, target and position unchanged):"]
    lines += [f"  {f['character']:14} {f['minutes']:5.1f} min at {f['hp']}  (potion lines at that HP: "
              f"{f['potion_lines_at_that_hp']})" for f in r["frozen_hurt"]] or ["  none"]
    lines += ["", "Potion loops (same item at the same HP, 8+ times):"]
    lines += [f"  {p['character']:14} {p['item']} at {p['hp']} HP x{p['repeats']}" for p in r["potion_loops"]] or ["  none"]
    d = r["sudden_hp_drops"]
    lines += ["", f"Sudden HP drops (85%+ lost in one sample): {d['total']} across {d['characters']} characters"]
    lines += [f"  near {h['near']}: {h['drops']} drops" for h in d["hotspots"]]
    lv = r["level_1"]
    lines += ["", f"Ended at level 1: {lv['ended_at_level_1']} (under 5 min of samples: "
              f"{lv['of_those_online_under_5_min']}); still level 1 after 10+ min: {lv['level_1_after_10_min'] or 'none'}"]
    if "login_wait_seconds" in r:
        w = r["login_wait_seconds"]
        lines.append(f"Login waits: {w['characters']} characters, median {w['median']} s, p90 {w['p90']} s, max {w['max']} s")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="+", help="log files or folders of *.log")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = ap.parse_args(argv)
    files: list[Path] = []
    for p in map(Path, args.paths):
        files += sorted(p.glob("*.log")) if p.is_dir() else [p]
    files = [f for f in files if f.is_file()]
    if not files:
        print("no log files found", file=sys.stderr)
        return 2
    result = analyse(files)
    print(json.dumps(result, indent=2) if args.json else format_text(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
