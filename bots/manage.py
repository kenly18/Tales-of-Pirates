"""The AI manager's controls for the world of characters (Rule 0: no AI manager, no bots).

Whoever manages the characters (Claude, ChatGPT, later the Llama on ai01) uses this:

    python manage.py checkin --by ChatGPT --hours 2 --note "watching the new parties"
    python manage.py status                      # who's online, doing what, which parties
    python manage.py status --bot Bot3Cleric     # one character in detail
    python manage.py tell Bot3Cleric prefer_spot spot=garner:bubbleclam:2 --by ChatGPT \\
        --reason "Snails are crowded" --minutes 30
    python manage.py acks Bot3Cleric             # did she take it?
    python manage.py career Bot3Cleric           # her class, plan, focus and struggles
    python manage.py tell Bot3Cleric choose_class class=Herbalist --by ChatGPT --reason "..."
    python manage.py report --hours 2            # does each one play like a person?
    python manage.py checkout --by ChatGPT       # done: everyone logs off

While a check-in is valid (at most 12 hours, renew it any time) the characters play;
when it runs out they say goodbye and log off, and come back at the next check-in. A
check-in is a promise to actually manage: read the status now and then, and steer with
`tell` when a character is stuck, bored, in danger or doing something no player would.

Verbs for `tell` (the character weighs them with its own reasons; survival comes first):
    set_goal kind=level|explore|social|gold|rest value=...
    prefer_spot spot=<area key>     avoid_spot spot=<area key>
    seek_party   leave_party   go_to_town   retreat
    say text="one short line"       take_break minutes=5..30
    choose_class class=<Swordsman|Hunter|Explorer|Herbalist|Crusader|...>  (body type permitting)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from topbots.manager import VERBS, _write_json, read_lease, write_lease  # noqa: E402


def data_dir(world_file: Path) -> Path:
    cfg = {}
    if world_file.is_file():
        with open(world_file, "rb") as fh:
            cfg = tomllib.load(fh)
    return (world_file.parent / cfg.get("world", {}).get("data_dir", "bot-data")).resolve()


def _value(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return text


def cmd_checkin(d: Path, a) -> int:
    lease = write_lease(d / "manager.json", a.by, a.hours, a.note or "")
    print(f"{lease['manager']} is managing the world until {lease['until']}.")
    print("Renew before then (run checkin again), or the characters log off.")
    return 0


def cmd_checkout(d: Path, a) -> int:
    path = d / "manager.json"
    ok, who, _, why = read_lease(path)
    if ok and who and who.casefold() != a.by.casefold():
        print(f"{who} holds the check-in, not {a.by}; pass --force to end it anyway.")
        if not a.force:
            return 1
    path.unlink(missing_ok=True)
    print("Checked out: every character will say goodbye and log off within seconds.")
    return 0


def cmd_status(d: Path, a) -> int:
    ok, who, until, why = read_lease(d / "manager.json")
    print(("MANAGED: " if ok else "NOT MANAGED (nobody plays): ") + why)
    if a.bot:
        path = d / "state" / f"{a.bot}.json"
        if not path.is_file():
            print(f"no state for {a.bot} (offline, or the name is wrong)")
            return 1
        print(path.read_text(encoding="utf-8"))
        return 0
    path = d / "state" / "world.json"
    if not path.is_file():
        print("no world.json yet (is run_world.py running?)")
        return 0
    w = json.loads(path.read_text(encoding="utf-8"))
    age = time.time() - path.stat().st_mtime
    print(f"world.json updated {w.get('updated')} ({age:.0f} s ago{'; the world looks stopped' if age > 60 else ''})")
    for b in w.get("online", []):
        party = ", ".join(b.get("party") or []) or "solo"
        level = b.get("level")
        xp = b.get("xp")
        hp_pct = b.get("hp_pct")
        level_text = "?" if level is None else str(level)
        xp_text = "?" if xp is None else str(xp)
        hp_text = "?" if hp_pct is None else f"{float(hp_pct):3.0f}"
        activity = b.get("activity") or "starting"
        print(f"  {b.get('bot', '?'):12} lv{level_text:<3} XP {xp_text:>8} HP {hp_text:>3}%  "
              f"{activity:9} [{party}]")
        ai = b.get("character_ai") or {}
        if ai.get("enabled"):
            if ai.get("provider") == "external":
                health = "acting on AI choice" if ai.get("active_plan") else "waiting for AI choice"
            elif ai.get("pending"):
                health = "thinking" if ai.get("worker_running") else "queued"
            else:
                health = ai.get("last_result", "waiting")
            engine = ("ChatGPT/Claude" if ai.get("provider") == "external"
                      else ai.get("model", "?"))
            detail = f"AI {engine}: {health}"
            plans = ai.get("last_plan") or []
            if plans:
                last = plans[-1]
                detail += f" — {last.get('verb', 'plan')}: {last.get('reason', '')}"
            if ai.get("error"):
                detail += f" — {ai['error']}"
            print(f"    {detail}")
        else:
            print("    AI plan: not configured")
    for p in w.get("parties", []):
        print(f"  party {', '.join(p['members'])}: {p.get('spot')} for {p.get('minutes')} min")
    return 0


def cmd_tell(d: Path, a) -> int:
    if a.verb not in VERBS:
        print(f"unknown verb {a.verb}; one of: {', '.join(VERBS)}")
        return 1
    ok, who, _, why = read_lease(d / "manager.json")
    if not ok:
        print(f"Not managed ({why}): check in first.")
        return 1
    args = {}
    for kv in a.args:
        if "=" not in kv:
            print(f"arguments are key=value, got {kv!r}")
            return 1
        k, v = kv.split("=", 1)
        args[k] = _value(v)
    path = d / "intents" / f"{a.bot}.json"
    entries = []
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            entries = data.get("intents", []) if isinstance(data, dict) else list(data)
        except ValueError:
            entries = []
    seq = max([int(time.time() * 1000)] + [int(e.get("seq", 0)) + 1 for e in entries if isinstance(e, dict)])
    entry = {"seq": seq, "verb": a.verb, "args": args, "reason": a.reason, "source": a.by,
             "minutes": a.minutes}
    entries = (entries + [entry])[-50:]
    _write_json(path, {"intents": entries})
    print(f"Told {a.bot}: {a.verb} {args} (seq {seq}). Check `manage.py acks {a.bot}` in a few seconds.")
    return 0


def cmd_career(d: Path, a) -> int:
    state = d / "state" / f"{a.bot}.json"
    career = None
    if state.is_file():
        data = json.loads(state.read_text(encoding="utf-8"))
        career, care = data.get("career"), data.get("self_care")
    if career is None:
        saved = d / "minds" / f"{a.bot}.career.json"
        if not saved.is_file():
            print(f"no career for {a.bot} yet (is the world running with game knowledge?)")
            return 1
        sys.path.insert(0, str(HERE))
        from topbots.career import load_career
        career, care = load_career(d / "minds", a.bot).summary(), None
    print(f"{a.bot}: {career['class']} -> {career['then']}   (chosen by {career['chosen_by']})")
    print(f"  why: {career['why']}")
    print(f"  now: {career['focus']}")
    for st in career["steps"]:
        mark = {"done": "x", "now": ">", "blocked": "!", "next": " "}.get(st["status"], "?")
        print(f"  [{mark}] Lv {st['level']:>2}  {st['step']}" + (f"  ({st['why']})" if st["why"] else ""))
    for s in career.get("struggles", []):
        print(f"  STRUGGLE {s['kind']}: {s['detail']}")
    if care:
        for item, why in (care.get("waiting") or {}).items():
            print(f"  bag: {item} - {why}")
        for item, why in (care.get("gave_up") or {}).items():
            print(f"  bag: gave up on {item} - {why}")
    return 0


def cmd_report(d: Path, a) -> int:
    from topbots.report import format_report, world_report
    report = world_report(d / "logs", a.hours)
    print(json.dumps(report, indent=1, default=str) if a.json else format_report(report))
    return 0


def cmd_acks(d: Path, a) -> int:
    path = d / "intents" / f"{a.bot}.ack.json"
    if not path.is_file():
        print("no answers yet")
        return 0
    acks = json.loads(path.read_text(encoding="utf-8"))
    for seq in sorted(acks, key=lambda k: int(k) if k.lstrip("-").isdigit() else 0)[-10:]:
        v = acks[seq]
        print(f"  {seq}: {v.get('status')} - {v.get('why')} ({v.get('at')})")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--world", type=Path, default=HERE / "world.toml", help="world file (default world.toml)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("checkin")
    p.add_argument("--by", required=True, help="who is managing: Claude, ChatGPT, Llama...")
    p.add_argument("--hours", type=float, default=2.0)
    p.add_argument("--note", default="")
    p = sub.add_parser("checkout")
    p.add_argument("--by", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("status")
    p.add_argument("--bot")
    p = sub.add_parser("tell")
    p.add_argument("bot")
    p.add_argument("verb")
    p.add_argument("args", nargs="*", help="key=value arguments")
    p.add_argument("--by", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--minutes", type=float, default=30)
    p = sub.add_parser("acks")
    p.add_argument("bot")
    p = sub.add_parser("career")
    p.add_argument("bot")
    p = sub.add_parser("report")
    p.add_argument("--hours", type=float, default=None, help="only the last N hours")
    p.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    d = data_dir(a.world)
    try:
        return {"checkin": cmd_checkin, "checkout": cmd_checkout, "status": cmd_status,
                "tell": cmd_tell, "acks": cmd_acks, "career": cmd_career,
                "report": cmd_report}[a.cmd](d, a)
    except ValueError as exc:
        print(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

