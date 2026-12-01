"""Supervise the live AI-bot world under Rule 0.

The manager checks in, observes state/logs, and may leave advice. Each character's own mind
chooses its actions; the manager must not puppeteer it with hand-written gameplay orders.
Order commands remain for body-only diagnostics and are not AI-bot results. See MANAGING.md.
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
        print(f"  {b['bot']:12} lv{b.get('level', '?'):<3} HP {b.get('hp_pct', '?'):>3}%  "
              f"{b.get('activity', '?'):9} [{party}]")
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



# ---------------- orders: the character AI's way to play (AI-BOT-BUILD-SPEC section 3) ----------------
def _state(d: Path, bot: str) -> dict:
    try:
        return json.loads((d / "state" / f"{bot}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _context(d: Path, bot: str):
    from topbots.orders import Context
    st = _state(d, bot)
    world = {}
    try:
        world = json.loads((d / "state" / "world.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    ex_state = {}
    try:
        ex_state = json.loads((d / "orders" / f"{bot}.state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    areas = (world.get("areas") or {}).get(st.get("map"), []) if st else []
    rules = ex_state.get("rules") or {}
    bag = st.get("bag_items")
    return Context(
        name=bot, areas=areas, level=st.get("level"),
        skills=set(st["skills"]) if st.get("skills") is not None else None,
        bag={int(k): v["n"] for k, v in bag.items()} if isinstance(bag, dict) else None,
        has_rules=bool(rules) and all(k in rules for k in ("safety", "rest")),
        has_suspended=bool(ex_state.get("queue")) and ex_state.get("offline_reason") not in (None, "disconnect", "server_down"),
    )


def _load_draft(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"can't read {path}: {exc}")
        return None


def cmd_check_order(d: Path, a) -> int:
    from topbots.orders import validate
    raw = _load_draft(a.file)
    if raw is None:
        return 1
    raw["character"] = a.bot
    raw.setdefault("schema", 1)
    raw.setdefault("by", "check")
    order, refusals = validate(raw, _context(d, a.bot))
    for r in refusals:
        print(f"  REFUSED {r['path']}: {r['why']}")
    if order is None:
        print("The whole order would be refused.")
        return 1
    print(f"OK: {len(order.queue)} step(s) would be accepted"
          + (f", {len(refusals)} field(s) refused" if refusals else "") + ".")
    print("(The runner checks again against the live state when it arrives.)")
    return 0


def cmd_order(d: Path, a) -> int:
    from topbots.orders import new_order_id, validate, write_json_atomic
    ok, who, _, why = read_lease(d / "manager.json")
    if not ok:
        print(f"Not managed ({why}): Rule 0, a manager must be checked in first.")
        return 1
    raw = _load_draft(a.file)
    if raw is None:
        return 1
    raw["character"] = a.bot
    raw["by"] = a.by
    raw.setdefault("schema", 1)
    path = d / "orders" / f"{a.bot}.json"
    prev = None
    try:
        prev = json.loads(path.read_text(encoding="utf-8")).get("order_id")
    except (OSError, ValueError, AttributeError):
        pass
    raw["order_id"] = new_order_id(a.bot, prev)
    from topbots.orders import utc_now
    raw["written_at"] = utc_now()
    order, refusals = validate(raw, _context(d, a.bot))
    for r in refusals:
        print(f"  REFUSED {r['path']}: {r['why']}")
    if order is None and not a.force:
        print("Not sent: the whole order would be refused. Fix it (or --force to let the runner say so).")
        return 1
    write_json_atomic(path, raw)
    print(f"Sent {raw['order_id']} to {a.bot}. Check `manage.py order-show {a.bot}` in a few seconds.")
    return 0


def cmd_order_show(d: Path, a) -> int:
    for name in (f"{a.bot}.json", f"{a.bot}.ack.json", f"{a.bot}.state.json"):
        p = d / "orders" / name
        print(f"--- {name}")
        print(p.read_text(encoding="utf-8") if p.is_file() else "(none)")
    ex = _state(d, a.bot).get("executor")
    print("--- now")
    print(json.dumps(ex, indent=2) if ex else "(not online, or not in orders mode)")
    return 0


def cmd_think_queue(d: Path, a) -> int:
    try:
        rows = json.loads((d / "think" / "queue.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    if not rows:
        print("Nobody is waiting for its AI.")
        return 0
    for r in rows:
        print(f"P{r['priority']}  {r['character']:12} {', '.join(r['reasons']):40} since {r['opened_at']}  "
              f"{json.dumps(r.get('detail') or {})[:120]}")
    return 0


def cmd_think_stats(d: Path, a) -> int:
    p = d / "think" / "requests.jsonl"
    rows = []
    try:
        rows = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError):
        pass
    answered = [r for r in rows if r.get("event") == "answered" and isinstance(r.get("latency_s"), (int, float))]
    waits = {}
    for row in rows:
        if row.get("event") == "open":
            waits[row.get("id")] = row
        elif row.get("event") == "answered":
            waits.pop(row.get("id"), None)
    latencies = sorted(float(r["latency_s"]) for r in answered)
    def percentile(values, p):
        return values[min(len(values) - 1, max(0, int((len(values) - 1) * p)))] if values else None
    print(json.dumps({"open_requests": len(waits), "completed": len(answered),
                      "latency_p50_s": percentile(latencies, 0.5),
                      "latency_p95_s": percentile(latencies, 0.95),
                      "recent": rows[-20:]}, indent=2, ensure_ascii=False))
    return 0


def cmd_mind(d: Path, a) -> int:
    from topbots.mind_memory import Identity, Lessons, MemoryStore, Numbers
    if a.mind_cmd == "identity":
        from topbots.personality import Profile
        identity = Identity.create(d / "minds", a.bot, Profile.for_name(a.bot))
        print(json.dumps(identity, indent=2, ensure_ascii=False))
        print(f"Identity saved for review at {Identity.path(d / 'minds', a.bot)}")
        return 0
    root = d / "minds"
    identity = Identity.load(root, a.bot)
    result = {"identity": identity, "goals": _read_json_file(root / f"{a.bot}.goals.json"),
              "lessons": Lessons(root, a.bot).active(),
              "numbers": Numbers(root, a.bot).summary(),
              "memories": MemoryStore(root, a.bot).entries()[-12:]}
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _read_json_file(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _recent_events(d: Path, bot: str, n: int = 25) -> list[dict]:
    files = sorted((d / "logs").glob(f"{bot}-*.jsonl"))
    rows = []
    for f in files[-2:]:
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
        except OSError:
            continue
    keep = {"order", "step_start", "step_end", "hold", "pause", "resume", "safety_start", "safety_outcome",
            "safety_phase", "item_use", "struggle", "died", "revived", "level_up", "travel", "party",
            "rule_skipped", "rest_start", "rest_end", "login", "logout", "think_request"}
    rows = [r for r in rows if r.get("type") in keep and not (r.get("type") == "travel" and r.get("phase") == "leg")]
    return rows[-n:]


def cmd_brief(d: Path, a) -> int:
    """Everything one character's AI needs to think (WP-2.4, first version)."""
    st = _state(d, a.bot)
    if not st:
        print(f"No state for {a.bot}: is it online and is the runner writing bot-data/state?")
        return 1
    world = {}
    try:
        world = json.loads((d / "state" / "world.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    req = None
    try:
        req = next((r for r in json.loads((d / "think" / "queue.json").read_text(encoding="utf-8"))
                    if r["character"] == a.bot), None)
    except (OSError, ValueError):
        pass
    inbox = []
    try:
        inbox = [json.loads(x) for x in (d / "inbox" / f"{a.bot}.jsonl").read_text(encoding="utf-8").splitlines()][-10:]
    except (OSError, ValueError):
        pass
    me = {k: st.get(k) for k in ("bot", "profile", "level", "job", "map", "position", "hp", "max_hp", "hp_pct",
                                  "sp", "max_sp", "xp", "gold", "bag", "dead", "party", "session_minutes")}
    pos = st.get("position") or [0, 0]
    lvl = st.get("level") or 0
    areas = [dict(x, distance=int(((x["x"] - pos[0]) ** 2 + (x["y"] - pos[1]) ** 2) ** 0.5))
             for x in (world.get("areas") or {}).get(st.get("map"), [])
             if x.get("level_min", x.get("level", 0)) <= lvl + 3 and x.get("level", 0) >= lvl - 4]
    areas = sorted(areas, key=lambda x: x["distance"])[:20]
    brief = {
        "you": me, "personality": st.get("traits"),
        "now": st.get("executor"), "open_think_request": req,
        "bag": st.get("bag_items"), "skills": st.get("skills"),
        "nearby": st.get("nearby"),
        "career": st.get("career"), "self_care": st.get("self_care"),
        "best_spots": st.get("best_spots"), "friends": st.get("friends"),
        "hunting_grounds_near_your_level_nearest_first": areas,
        "recent_events": _recent_events(d, a.bot),
        "inbox": inbox,
        "server_facts": {
            "old_ticket": "refused below 50% HP or SP (ItemEffect.lua Ticket()) - verified",
            "food": {"1847 Apple": "20 HP, 15 s cooldown, base price 10",
                     "1848 Bread": "80 HP, 1 s cooldown, base price 55",
                     "1849 Cake": "180 HP, 1 s cooldown, base price 180; vendor and trade price unverified"},
            "food_refused": "at 0 SP, in a stall or on a boat (ItemMedKit) - verified",
            "sitting": "skill 202 claims 3x HP recovery - unverified; `sit` refused for now",
        },
        "how_to_answer": "write an order (BUILD-SPEC 3.2) and send it: manage.py check-order / order",
    }
    text = json.dumps(brief, indent=1, ensure_ascii=False)
    if len(text) > 24000:
        brief["recent_events"] = brief["recent_events"][-10:]
        text = json.dumps(brief, indent=1, ensure_ascii=False)
    print(text)
    return 0


def cmd_advise(d: Path, a) -> int:
    from topbots.orders import utc_now
    ok, who, _, why = read_lease(d / "manager.json")
    if not ok:
        print(f"Not managed ({why}).")
        return 1
    p = d / "inbox" / f"{a.bot}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": utc_now(), "by": a.by, "text": a.text}, ensure_ascii=False) + "\n")
    print(f"Advice left in {a.bot}'s inbox; its AI reads it in the brief and decides.")
    return 0


def cmd_alerts(d: Path, a) -> int:
    p = d / "alerts.jsonl"
    seen = 0
    while True:
        lines = p.read_text(encoding="utf-8").splitlines() if p.is_file() else []
        for line in lines[seen:] if a.follow else lines[-a.last:]:
            print(line)
        if not a.follow:
            return 0
        seen = len(lines)
        time.sleep(2)


def cmd_clear(d: Path, a) -> int:
    p = d / "orders" / f"{a.bot}.clear"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"by": a.by, "reason": a.reason}), encoding="utf-8")
    print(f"{a.bot} may log in again at the runner's next schedule pass (within 20 s).")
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
    p = sub.add_parser("career")
    p.add_argument("bot")
    p = sub.add_parser("report")
    p.add_argument("--hours", type=float, default=None, help="only the last N hours")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("order", help="send a character's AI order (BUILD-SPEC 3.2)")
    p.add_argument("bot")
    p.add_argument("--file", type=Path, required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("check-order", help="validate an order without sending it")
    p.add_argument("bot")
    p.add_argument("--file", type=Path, required=True)
    p = sub.add_parser("order-show")
    p.add_argument("bot")
    p = sub.add_parser("think-queue")
    p = sub.add_parser("think-stats")
    p = sub.add_parser("brief")
    p.add_argument("bot")
    p = sub.add_parser("advise")
    p.add_argument("bot")
    p.add_argument("--by", required=True)
    p.add_argument("--text", required=True)
    p = sub.add_parser("alerts")
    p.add_argument("--follow", action="store_true")
    p.add_argument("--last", type=int, default=20)
    p = sub.add_parser("clear")
    p.add_argument("bot")
    p.add_argument("--by", required=True)
    p.add_argument("--reason", required=True)
    p = sub.add_parser("mind")
    mind_sub = p.add_subparsers(dest="mind_cmd", required=True)
    q = mind_sub.add_parser("identity", help="create the character's editable identity seed")
    q.add_argument("bot")
    q = mind_sub.add_parser("show", help="show identity, goals, lessons, numbers and memories")
    q.add_argument("bot")
    a = ap.parse_args(argv)
    d = data_dir(a.world)
    try:
        return {"checkin": cmd_checkin, "checkout": cmd_checkout, "status": cmd_status,
                "career": cmd_career,
                "report": cmd_report, "order": cmd_order, "check-order": cmd_check_order,
                "order-show": cmd_order_show, "think-queue": cmd_think_queue, "think-stats": cmd_think_stats,
                "mind": cmd_mind, "brief": cmd_brief,
                "advise": cmd_advise, "alerts": cmd_alerts, "clear": cmd_clear}[a.cmd](d, a)
    except ValueError as exc:
        print(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

