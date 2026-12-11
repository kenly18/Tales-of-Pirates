"""Run a world of characters with their own minds (AGENCY-PLAN.md).

    python run_world.py world.toml --secrets bot-accounts.toml
    python run_world.py world.toml --secrets bot-accounts.toml --minutes 120   # everyone now, 2 h
    python run_world.py world.toml --check

Every [[bot]] in the file is its own character: no leader, no fixed party. Its built-in
rule-based mind makes choices from the character's own state and game knowledge; an
optional AI planner can only add suggestions. live_society coordinates parties.
All characters run in this one process so they can meet each other.

Files (under [world] data_dir, git-ignored):
  minds/    each character's profile and memory, kept between sessions
  state/    what the manager reads: one file per character and world.json
  logs/     one JSON Lines decision log per character per day
  intents/  where the manager (Llama, ChatGPT, the owner) writes suggestions

Without --minutes and with schedule.always_on false, each character logs in and out on
its own daily schedule (daily_life.PlaySchedule, seeded by its name).
"""
from __future__ import annotations

import argparse
import getpass
import sys
import time
import tomllib
from datetime import datetime
from pathlib import Path

from run_party import (LOGIN_SPACING, _reconnect_delay, attempt_reconnect, load_secrets)
from topbots.adapter_top import GATE_PORT, TopConnection, new_character_look
from topbots.brain import Ollama
from topbots.career import LEVEL_GOAL
from topbots.class_guides import build_for_body, check_build
from topbots.daily_life import PlaySchedule
from topbots.knowledge import GameKnowledge
from topbots.live_character import LiveCharacter
from topbots.live_kit import KitSettings
from topbots.live_party import PartySettings
from topbots.live_progress import ProgressSettings
from topbots.live_society import Society
from topbots.terrain import take_search_stats
from topbots.manager import (HEARTBEAT_EVERY, EventLog, IntentBox, LlamaPlanner, ManagerLease, RunnerTiming,
                             StateWriter,
                             beat_supervisor_lease, read_lease, release_supervisor_lease,
                             write_supervisor_lease)

SAVE_EVERY = 300
SAVES_PER_ROUND = 3


def load_world(path: Path) -> dict:
    cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    bots = cfg.get("bot", [])
    if not bots:
        raise SystemExit("the world file needs at least one [[bot]] with account and character")
    names = [b["character"] for b in bots]
    if len({n.casefold() for n in names}) != len(names):
        raise SystemExit("character names must be unique")
    if len({b["account"].casefold() for b in bots}) != len(bots):
        raise SystemExit("each bot needs its own account")
    if any("password" in b for b in bots):
        raise SystemExit("remove passwords from the world file; use --secrets or the prompt")
    if any("leader" in k for k in cfg.get("party", {})):
        raise SystemExit("there are no leaders in a world: parties form by themselves")
    return cfg


def data_dir_for(cfg: dict, world_file: Path) -> Path:
    return (Path(world_file).parent / cfg.get("world", {}).get("data_dir", "bot-data")).resolve()


def check_world(cfg: dict, host: str, port: int, resource_dir: str, world_file: Path) -> int:
    import socket
    ok = True
    try:
        level_phase = int(cfg.get("world", {}).get("level_phase", LEVEL_GOAL))
    except (TypeError, ValueError):
        level_phase = 0
    if level_phase != LEVEL_GOAL:
        print(f"  FAIL world.level_phase must be {LEVEL_GOAL} for the current progression plan")
        ok = False
    else:
        print(f"  ok  progression goal: level {LEVEL_GOAL}, then safe Forsaken City farming")
    res = Path(resource_dir)
    for name in ("ItemInfo.txt", "skillinfo.txt", "monsterlist.txt"):
        found = res.is_dir() and any(p.name.casefold() == name.casefold() for p in res.iterdir())
        print(f"  {'ok ' if found else 'MISSING'} {name}")
        ok &= found
    bots = cfg["bot"]
    print(f"  ok  {len(bots)} characters: {', '.join(b['character'] for b in bots)}")
    for b in bots:
        try:
            look = new_character_look(b["character"], b.get("body"), b.get("birth"))
        except ValueError as exc:
            print(f"  BAD {b['character']}: {exc}")
            ok = False
            continue
        if b.get("build"):
            problem = check_build(b["build"], look["type"] if b.get("body") is not None else None)
            if problem:
                print(f"  BAD {b['character']}: {problem}")
                ok = False
    groups: dict[str, list] = {}
    for b in bots:
        if b.get("party") is not None:
            groups.setdefault(str(b["party"]), []).append(b)
    for party, members in groups.items():
        leaders = [b["character"] for b in members if b.get("leader")]
        champs = [b for b in members if str(b.get("build", "")).startswith("Champion")]
        problems = []
        if len(members) > 5:
            problems.append(f"{len(members)} members (a party holds 5)")
        if len(leaders) != 1:
            problems.append(f"{len(leaders)} leaders (needs exactly 1)")
        if len(champs) > 1:
            problems.append("two Champions (owner: never two in one party)")
        print(f"  {'BAD' if problems else 'ok '} party {party}: {', '.join(b['character'] for b in members)}"
              + (f" ({'; '.join(problems)})" if problems else f" (leader {leaders[0]})"))
        ok &= not problems
    builds = [b["build"] for b in bots if b.get("build")]
    if builds:
        counts = {name: builds.count(name) for name in dict.fromkeys(builds)}
        print("  ok  builds: " + ", ".join(f"{n} {name}" for name, n in counts.items()))
    mgr = cfg.get("manager", {})
    ai_url = mgr.get("ollama_url", "").strip()
    ai_required = bool(mgr.get("require_character_ai", False))
    ai_provider = str(mgr.get("character_ai_provider", "none")).strip().casefold()
    if ai_provider == "none":
        print("  ok  no AI: characters play on their own rule-based minds")
    elif ai_provider in ("external", "chatgpt", "claude"):
        print("  ok  external AI suggestions enabled; rule-based minds continue playing without them.")
    elif ai_provider != "ollama":
        print(f"  FAIL unknown manager.character_ai_provider: {ai_provider!r}")
        ok = False
    elif not ai_url:
        if ai_required:
            print("  FAIL per-character AI is required, but manager.ollama_url is empty")
            ok = False
        else:
            print("  ok  no AI suggestions configured; rule-based minds play independently")
    else:
        try:
            names = Ollama(ai_url, mgr.get("model", "llama3.2:3b"),
                           timeout=float(mgr.get("timeout", 45))).require_model()
            print(f"  ok  character AI model {mgr.get('model', 'llama3.2:3b')} is ready "
                  f"({len(names)} local model(s) available)")
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"  FAIL character AI model is not ready: {exc}")
            if ai_required:
                ok = False
    try:
        with socket.create_connection((host, port), timeout=5):
            print(f"  ok  GateServer answers at {host}:{port}")
    except OSError as exc:
        print(f"  FAIL GateServer at {host}:{port}: {exc}")
        ok = False
    data_dir = data_dir_for(cfg, world_file)
    managed, _, _, why = read_lease(data_dir / "manager.json")
    if managed:
        print(f"  ok  {why}")
    else:
        print(f"  WAIT {why}. Rule 0: no supervisor, no bots. The world will wait, with nobody")
        print("       logged in, until one checks in:  python manage.py checkin --by ChatGPT --hours 2")
        print("       or the owner starts it with Start-World.bat (run_world.py --supervisor Owner).")
    print("Ready." if ok else "Fix the items above first.")
    return 0 if ok else 1


def set_parties(bots_cfg: list[dict]) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Owner 2026-12-10: set parties. Members in config order with the leader first; a party
    shares one schedule so its members are online together. Live run 2026-12-11: this loop
    used to reuse the world's `names` list, which then held only the last party, so only
    party 10 of the 50-character world was ever logged in."""
    parties: dict[str, list[str]] = {}
    for b in bots_cfg:
        if b.get("party") is not None:
            parties.setdefault(str(b["party"]), []).append(b["character"])
    for party, members in parties.items():
        leaders = [b["character"] for b in bots_cfg if str(b.get("party")) == party and b.get("leader")]
        parties[party] = leaders[:1] + [n for n in members if n not in leaders[:1]]
    party_of = {b["character"]: str(b["party"]) for b in bots_cfg if b.get("party") is not None}
    return parties, party_of


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("world_file", type=Path)
    ap.add_argument("--secrets", type=Path, help="local passwords file (git-ignored)")
    ap.add_argument("--same-password", action="store_true")
    ap.add_argument("--create-missing", action="store_true",
                    help="create characters that don't exist yet and set a PIN where missing")
    ap.add_argument("--minutes", type=float, default=0,
                    help="everyone logs in now and stops after this long (0 = follow schedules)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--supervisor", metavar="NAME",
                    help="Rule 0: NAME supervises this world until it is stopped (the owner, via "
                         "Start-World.bat); the lease is released when the runner exits")
    args = ap.parse_args()

    cfg = load_world(args.world_file)
    server = cfg.get("server", {})
    host, port = server.get("host", "127.0.0.1"), int(server.get("port", GATE_PORT))
    resource_dir = server.get("resource_dir")
    if not resource_dir or not Path(resource_dir).is_dir():
        raise SystemExit("set [server] resource_dir to the GameServer resource folder")
    if args.check:
        return check_world(cfg, host, port, resource_dir, args.world_file)

    world = cfg.get("world", {})
    data_dir = data_dir_for(cfg, args.world_file)
    lease_path = data_dir / "manager.json"
    lease = ManagerLease(lease_path)
    supervisor = (args.supervisor or "").strip()
    # What the characters can know about the game: this server's skills, skill books, newbie
    # chests and class quests (topbots/knowledge.py). Without it they still play, unknowing.
    try:
        knowledge = GameKnowledge.load(resource_dir)
        print(f"Game knowledge: {len(knowledge.skills)} skills, {len(knowledge.books)} skill books, "
              f"{len(knowledge.chests)} newbie chests, {len(knowledge.promotions)} class quests")
    except (OSError, ValueError) as exc:
        knowledge = None
        print(f"Game knowledge not loaded ({exc}); characters won't read books or follow a career")
    events = EventLog(data_dir / "logs")
    states = StateWriter(data_dir / "state", every=float(world.get("state_every", 3)), background=True)
    society_every = float(world.get("society_every_seconds", 1))
    if society_every <= 0:
        raise SystemExit("world.society_every_seconds must be positive")
    society = Society(log=print, events=events, every=(society_every, society_every))
    settings_cfg = dict(cfg.get("settings", {}))
    for gone in ("tilt_break_min", "tilt_break_max"):      # removed 2026-12-10: no sulking after deaths
        if settings_cfg.pop(gone, None) is not None:
            print(f"Note: [settings] {gone} is no longer used and was ignored.")
    settings = PartySettings(**settings_cfg)
    kit = KitSettings(**cfg.get("kit", {}))
    progress = ProgressSettings(**cfg.get("progress", {}))
    mgr = cfg.get("manager", {})
    shadow = None
    shadow_path = str(mgr.get("rl_shadow_model", "")).strip()
    if shadow_path:
        from rl.shadow import ShadowPolicy
        shadow = ShadowPolicy(shadow_path, knowledge,
                              every_seconds=float(mgr.get("rl_shadow_seconds", 30)))
        print("Offline RL policy is observing live state only; it cannot send actions.")
    trace = None
    if bool(mgr.get("rl_trace", False)):
        from rl.trace import LiveTrace
        trace = LiveTrace(data_dir / "rl-traces", knowledge,
                          every_seconds=float(mgr.get("rl_trace_seconds", 5)))
        print("Live observations and outcomes will be recorded locally; no learned actions are sent.")
    planner = None
    ai_url = mgr.get("ollama_url", "").strip()
    ai_required = bool(mgr.get("require_character_ai", False))
    ai_provider = str(mgr.get("character_ai_provider", "none")).strip().casefold()
    external_ai = ai_provider in ("external", "chatgpt", "claude")
    level_phase = int(world.get("level_phase", LEVEL_GOAL))
    if level_phase != LEVEL_GOAL:
        raise SystemExit(f"world.level_phase must be {LEVEL_GOAL} for the current progression plan")
    think_every = float(world.get("think_every_seconds", 1))
    if think_every <= 0:
        raise SystemExit("world.think_every_seconds must be positive")
    if ai_provider == "none":
        print(f"Character AI: none; rule-based minds play independently. "
              f"Safety/body loop {think_every:.0f}s, party review {society_every:.0f}s.")
    elif external_ai:
        print("Character AI: external suggestions optional; rule-based minds continue playing. "
              f"Safety/body loop {think_every:.0f}s, party review {society_every:.0f}s.")
    elif ai_provider != "ollama":
        raise SystemExit(f"unknown manager.character_ai_provider: {ai_provider!r}")
    elif not ai_url:
        if ai_required:
            raise SystemExit("per-character AI is required; set [manager] ollama_url and install the configured model")
        print("No AI suggestions configured; rule-based minds play independently.")
    else:
        ollama = Ollama(ai_url, mgr.get("model", "llama3.2:3b"),
                        timeout=float(mgr.get("timeout", 45)))
        if ai_required:
            try:
                ollama.require_model()
            except (OSError, ValueError, RuntimeError) as exc:
                raise SystemExit(f"per-character AI is required but not ready: {exc}") from exc
        plan_seconds = float(mgr.get("plan_seconds", float(mgr.get("plan_minutes", 1)) * 60))
        planner = LlamaPlanner(ollama, every_seconds=plan_seconds,
                               max_workers=int(mgr.get("planner_workers", 4)), events=events,
                               character_names=[b["character"] for b in cfg["bot"]])
        print(f"Character AI: {ollama.model}, each character plans about every {plan_seconds:.0f}s; "
              f"fast mind/society review every {think_every:.0f}/{society_every:.0f}s.")
    sched_cfg = cfg.get("schedule", {})
    always_on = bool(sched_cfg.get("always_on", False)) or bool(args.minutes)
    bots_cfg = cfg["bot"]
    names = [b["character"] for b in bots_cfg]
    parties, party_of = set_parties(bots_cfg)
    schedules = {b["character"]: PlaySchedule(profile=b.get("schedule", sched_cfg.get("profile", "evening")),
                                              always_on=always_on,
                                              seed=f"party:{party_of[b['character']]}" if b["character"] in party_of
                                              else b["character"]) for b in bots_cfg}

    saved, saved_pin = load_secrets(args.secrets) if args.secrets else ({}, None)
    needs_prompt = any(b["account"] not in saved for b in bots_cfg)
    shared = getpass.getpass("Password for all accounts: ") if args.same_password and needs_prompt else None
    credentials = {}
    for b in bots_cfg:
        pw = saved.get(b["account"])
        if pw is None:
            pw = shared if shared is not None else getpass.getpass(f"Password for {b['account']}: ")
        credentials[b["character"]] = (b["account"], pw)
    shared = ""
    looks = ({b["character"]: new_character_look(b["character"], b.get("body"), b.get("birth"))
              for b in bots_cfg} if args.create_missing else {})
    asked: list[str] = []

    def pin():
        if saved_pin:
            return saved_pin
        if not asked:
            first = getpass.getpass("Secondary password (PIN) for accounts that have none: ")
            if getpass.getpass("Same PIN again: ") != first:
                raise SystemExit("the PINs didn't match")
            asked.append(first)
        return asked[0]

    chars: dict[str, LiveCharacter] = {}
    boxes: dict[str, IntentBox] = {}
    online: set[str] = set()
    due: dict[str, float] = {}
    attempts: dict[str, int] = {}
    retired: set[str] = set()
    next_login_at = 0.0

    def connect(name: str):
        account, password = credentials[name]
        return TopConnection(host, port, account, password, name, resource_dir=resource_dir,
                             create=looks.get(name), pin=pin if args.create_missing else None)

    builds = {b["character"]: b.get("build") for b in bots_cfg}

    def bring_online(name: str, conn) -> None:
        ch = chars.get(name)
        if ch is None:
            build = builds.get(name)
            body = conn.body() if hasattr(conn, "body") else 0
            suited = build_for_body(build, body)
            if suited != build:
                # Owner 2026-12-11: a Lance is never a Champion. A character the server already
                # holds with the wrong body keeps its first class and takes a path it can gear.
                print(f"{name}: {check_build(build, body)}; following {suited} instead. "
                      f"Change its body or build in the world file.", file=sys.stderr)
                events.log(name, "build_changed", build=build, body=body, now=suited)
            ch = chars[name] = LiveCharacter(conn, settings=settings, kit=kit, progress=progress,
                                             data_dir=data_dir / "minds", society=society, events=events,
                                             think_every=(think_every, think_every), knowledge=knowledge,
                                             level_phase=level_phase, build=suited,
                                             party=party_of.get(name),
                                             party_members=parties.get(party_of.get(name), ()))
            boxes[name] = IntentBox(data_dir / "intents", ch, events=events)
        else:
            ch.replace_connection(conn)
        ch.character_ai_managed = planner is not None or external_ai
        if planner is not None:
            ch.character_ai_status = {
                "enabled": True, "provider": "ollama", "model": planner.ai.model,
                "interval_seconds": planner.every, "pending": False,
                "last_result": "waiting", "last_plan": [],
            }
            planner.mark_online(name, time.monotonic())
        elif external_ai:
            ch.character_ai_status = {
                "enabled": True, "provider": "external", "model": None,
                "pending": False, "last_result": "waiting for character action",
                "active_plan": False, "last_plan": [],
            }
        ch.offline = False
        online.add(name)
        print(f"{name} ({ch.profile.summary()}) is in {conn.map_name}, level {conn.me().level}")

    def go_offline(name: str, why: str, say_bye: bool = False) -> None:
        ch = chars.get(name)
        if planner is not None:
            planner.mark_offline(name)
        if ch is not None:
            if say_bye:
                ch.say_goodbye()
            ch.save()
            ch.offline = True
            events.log(name, "logout", reason=why)
            if say_bye:                     # a planned logout: the client's way, then a pause
                ch.conn.logout()
                time.sleep(1.0)             # one at a time, like players leaving (see logout())
            else:
                ch.conn.close()
        online.discard(name)

    print(f"World of {len(names)} characters; files in {data_dir}")
    last_save = last_sched = last_report = time.monotonic()
    world_started_at = last_save
    stop_at = time.monotonic() + 60 * args.minutes if args.minutes else None
    # Stop-World.bat (or anyone) drops this file to log everyone out cleanly; handy when
    # the console can't be given Ctrl+C. A leftover one from last time is cleared first.
    stop_file = data_dir / "STOP"
    stop_file.unlink(missing_ok=True)
    last_stop_check = 0.0
    was_managed: bool | None = None
    last_wait_note = -1e9
    ai_unavailable: set[str] = set()
    # Rule 0: take the owner's lease only now, after every check that can stop the start, so a
    # failed start never leaves a lease behind. From here the finally below releases it.
    held = write_supervisor_lease(lease_path, supervisor, "until the world is stopped") if supervisor else None
    next_beat = time.monotonic() + HEARTBEAT_EVERY
    timing = RunnerTiming()
    round_no = 0
    to_save: list[str] = []
    errors_logged: dict[str, int] = {}
    try:
        while stop_at is None or time.monotonic() < stop_at:
            now = time.monotonic()
            # Rule 0: nobody plays without a supervisor: the owner (--supervisor) or a manager
            # who checked in (manage.py checkin).
            if held is not None and now >= next_beat:
                next_beat = now + HEARTBEAT_EVERY
                if not beat_supervisor_lease(lease_path, held):
                    # Checked out (manage.py checkout) or taken over by another supervisor:
                    # this runner no longer holds the lease and must not bring it back.
                    print(f"\n=== {supervisor}'s lease was ended or replaced; no longer renewing it ===")
                    events.log("world", "supervisor_lost", supervisor=supervisor)
                    held = None
                lease.next_read = 0.0
            managed = lease.check(now)
            if managed != was_managed:
                was_managed, last_sched = managed, -1e9
                print(f"\n=== {lease.why} ===")
                events.log("world", "manager", **lease.describe())
            if not managed:
                for name in sorted(online):
                    go_offline(name, f"no supervisor ({lease.why})", say_bye=True)
                    print(f"{name} logged off: no supervisor")
                due.clear()
                if now - last_wait_note >= 300:
                    last_wait_note = now
                    print(f"Waiting for a supervisor to check in ({lease.why}).")
            if now - last_stop_check >= 2:
                last_stop_check = now
                if stop_file.exists():
                    print("\nSTOP file found: logging everyone out.")
                    events.log("world", "runner_exit", reason="STOP file (Stop-World.bat)")
                    stop_file.unlink(missing_ok=True)
                    break
            if now - last_sched >= 20 or not (online or due):
                last_sched = now
                local = datetime.now().astimezone()
                for name in names:
                    if name in retired:
                        continue
                    wanted = managed and schedules[name].active_at(local)
                    if wanted and name not in online and name not in due:
                        due[name] = now + len(due) * LOGIN_SPACING
                    elif not wanted and name in online:
                        go_offline(name, "session over", say_bye=True)
                        print(f"{name} logged off (session over)")
            for name in sorted(due, key=due.get):
                if now < due[name] or now < next_login_at:
                    break
                try:
                    result = attempt_reconnect(lambda: connect(name), attempts.get(name, 0))
                except (ValueError, RuntimeError) as exc:
                    result = ("give_up", str(exc))
                next_login_at = time.monotonic() + LOGIN_SPACING
                if result[0] == "ok":
                    due.pop(name)
                    attempts.pop(name, None)
                    bring_online(name, result[1])
                elif result[0] == "retry":
                    attempts[name] = attempts.get(name, 0) + 1
                    due[name] = now + result[1]
                    print(f"{name}: login failed ({result[2]}); retry in {result[1]}s", file=sys.stderr)
                else:
                    due.pop(name, None)
                    retired.add(name)
                    print(f"{name}: stopped: {result[1]}", file=sys.stderr)
                break
            if retired and len(retired) == len(names):
                print("Every character has stopped.", file=sys.stderr)
                return 1

            round_started = time.perf_counter()
            # Each round starts one character further on: whoever comes first gets the round's
            # turn at a long route search (live_character._PLAN_GATE), and with a fixed order
            # the bots late in the alphabet waited for it the longest (live run 2026-12-11).
            order = sorted(online)
            if order:
                turn = round_no % len(order)
                order = order[turn:] + order[:turn]
            round_no += 1
            for name in order:
                ch = chars[name]
                try:
                    started = time.perf_counter()
                    boxes[name].poll(now)
                    if planner is not None:
                        planner.step(now, ch, boxes[name], ch.areas())
                    elif external_ai:
                        active = boxes[name].has_character_ai_action(now)
                        ch.character_ai_status = {
                            **getattr(ch, "character_ai_status", {}),
                            "enabled": True, "provider": "external", "active_plan": active,
                            "last_result": (getattr(ch, "character_ai_status", {}).get("last_result")
                                            if active else "waiting for character action"),
                        }
                    ticked = time.perf_counter()
                    timing.add("intents_ai", ticked - started)
                    ch.tick()
                    took = time.perf_counter() - ticked
                    timing.add("tick", took)
                    timing.add_bot(name, took, str(getattr(ch, "acting_by", "") or ""))
                    timing.count_packets(ch.conn)
                    if trace is not None:
                        traced = time.perf_counter()
                        try:
                            trace.record(name, ch, now)
                        except (AttributeError, ValueError, RuntimeError, OSError) as exc:
                            events.log(name, "rl_trace_error", error=str(exc))
                        timing.add("trace", time.perf_counter() - traced)
                    if shadow is not None:
                        try:
                            shadow.observe(name, ch.conn, now, events)
                        except (AttributeError, ValueError, RuntimeError) as exc:
                            events.log(name, "rl_shadow_error", error=str(exc))
                except (ConnectionError, OSError) as exc:
                    go_offline(name, f"connection lost: {exc}")
                    due[name] = now + _reconnect_delay(attempts.get(name, 0) + 1)
                    print(f"{name}: connection lost; reconnecting", file=sys.stderr)
                except (ValueError, RuntimeError) as exc:
                    print(f"{name}: {exc}", file=sys.stderr)
                except Exception as exc:  # noqa: BLE001 - one character's bug must not stop the world
                    # 2026-12-10 09:24: one bot's AttributeError in the shop code ended the runner
                    # and logged all 50 out. Now that character skips the round and it is written down.
                    import traceback
                    if errors_logged.get(name, 0) < 5:
                        errors_logged[name] = errors_logged.get(name, 0) + 1
                        events.log(name, "tick_error", error=f"{type(exc).__name__}: {exc}",
                                   trace=traceback.format_exc()[-2000:])
                        print(f"{name}: {type(exc).__name__}: {exc} (logged; carrying on)", file=sys.stderr)
            stale_ai = set(planner.stale_characters(sorted(online), now, world_started_at)
                           if planner is not None else [])
            for name in sorted(stale_ai - ai_unavailable):
                events.log(name, "ai_unavailable", error=planner.last_error or "no recent character AI plan")
                ai_unavailable.add(name)
            for name in sorted((ai_unavailable - stale_ai) & online):
                events.log(name, "ai_back")
                ai_unavailable.remove(name)
            started = time.perf_counter()
            society.step(now)
            timing.add("society", time.perf_counter() - started)
            started = time.perf_counter()
            states.write(now, [chars[n] for n in sorted(online)], society)
            timing.add("state_files", time.perf_counter() - started)
            report = timing.round_done(now, time.perf_counter() - round_started, len(online))
            if report is not None:
                report["routes"] = take_search_stats()
                events.log("world", "runner_timing", **report)
                if report["round_p50"] > 1.0:
                    print(f"  runner is slow: a round takes {report['round_p50']:.1f}s "
                          f"(p95 {report['round_p95']:.1f}s); {report['phases_ms']}, "
                          f"{report['packets_per_s']:.0f} packets/s")
            # Minds are saved a few a round, not all at once (50 files took ~0.4 s on the PC,
            # every bot waiting meanwhile).
            if not to_save and now - last_save >= SAVE_EVERY:
                last_save = now
                to_save = sorted(online)
            for name in to_save[:SAVES_PER_ROUND]:
                if name in online:
                    chars[name].save()
            del to_save[:SAVES_PER_ROUND]
            if online and now - last_report >= 30:
                last_report = now
                for name in sorted(online):
                    ch = chars[name]
                    try:
                        me = ch.conn.me()
                    except Exception:
                        continue
                    d = ch.decision.summary() if ch.decision else "starting"
                    party = ", ".join(ch.conn.party_roster()) or "solo"
                    print(f"  {name:12} lv{me.level:<3} HP {me.hp_pct():3.0f}%  [{party}]  {d}")
                if states.errors:
                    print(f"  (state files: {states.errors} write errors, last: {states.last_error})")
            # A short pause between rounds, not on top of a slow one.
            time.sleep(max(0.02, 0.2 - (time.perf_counter() - round_started)))
    except KeyboardInterrupt:
        print("\nLogging everyone out.")
        events.log("world", "runner_exit", reason="Ctrl+C or the window was closed")
    except BaseException as exc:
        # Write down why the runner stopped, so a window that "closed by itself" can be read
        # back from the log (2026-12-10: two runs ended after 6 and 10 minutes with no record).
        import traceback
        events.log("world", "runner_crash", error=f"{type(exc).__name__}: {exc}",
                   trace=traceback.format_exc()[-4000:])
        raise
    finally:
        for name in list(online):
            go_offline(name, "runner stopped", say_bye=True)
        if held is not None:
            release_supervisor_lease(lease_path, held)
        credentials.clear()
        if planner is not None:
            planner.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
