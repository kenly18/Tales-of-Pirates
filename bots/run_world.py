"""Run a world of characters with their own minds (AGENCY-PLAN.md).

    python run_world.py world.toml --secrets bot-accounts.toml
    python run_world.py world.toml --secrets bot-accounts.toml --minutes 120   # everyone now, 2 h
    python run_world.py world.toml --check

Every [[bot]] in the file is its own character: no leader, no fixed party. Its local AI
planner makes strategic choices from that character's own state and game knowledge;
live_character + mind handle immediate reactions, and live_society coordinates parties.
The supervisor can suggest a change only through the same validated intent mailbox.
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
import json
import getpass
import sys
import time
import tomllib
from datetime import datetime
from pathlib import Path

from run_party import (LOGIN_SPACING, _reconnect_delay, attempt_reconnect, load_secrets)
from topbots.adapter_top import GATE_PORT, TopConnection, new_character_look
from topbots.brain import Ollama
from topbots.daily_life import PlaySchedule
from topbots.knowledge import GameKnowledge
from topbots.live_character import LiveCharacter
from topbots.live_kit import KitSettings
from topbots.live_party import PartySettings
from topbots.live_progress import ProgressSettings
from topbots.live_society import Society
from topbots.executor import Executor, load_town_points
from topbots.grounds import hunting_grounds
from topbots.manager import EventLog, IntentBox, LlamaPlanner, ManagerLease, StateWriter, read_lease
from topbots.orders import OrderBox, ThinkQueue

SAVE_EVERY = 300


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
    res = Path(resource_dir)
    for name in ("ItemInfo.txt", "skillinfo.txt", "monsterlist.txt"):
        found = res.is_dir() and any(p.name.casefold() == name.casefold() for p in res.iterdir())
        print(f"  {'ok ' if found else 'MISSING'} {name}")
        ok &= found
    bots = cfg["bot"]
    print(f"  ok  {len(bots)} characters: {', '.join(b['character'] for b in bots)}")
    for b in bots:
        try:
            new_character_look(b["character"], b.get("body"), b.get("birth"))
        except ValueError as exc:
            print(f"  BAD {b['character']}: {exc}")
            ok = False
    mgr = cfg.get("manager", {})
    ai_url = mgr.get("ollama_url", "").strip()
    ai_required = bool(mgr.get("require_character_ai", True))
    ai_provider = str(mgr.get("character_ai_provider", "ollama")).strip().casefold()
    if ai_provider in ("external", "chatgpt", "claude"):
        print("  ok  external character AI selected; no Ollama is required. Characters wait for "
              "their own validated action from the active AI manager.")
    elif ai_provider != "ollama":
        print(f"  FAIL unknown manager.character_ai_provider: {ai_provider!r}")
        ok = False
    elif not ai_url:
        if ai_required:
            print("  FAIL per-character AI is required, but manager.ollama_url is empty")
            ok = False
        else:
            print("  WARN no character AI provider is configured; characters will stay stopped")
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
        print(f"  WAIT {why}. Rule 0: no AI manager, no bots. The world will wait, with nobody")
        print("       logged in, until one checks in:  python manage.py checkin --by ChatGPT --hours 2")
    print("Ready." if ok else "Fix the items above first.")
    return 0 if ok else 1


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
    lease = ManagerLease(data_dir / "manager.json")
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
    states = StateWriter(data_dir / "state", every=float(world.get("state_every", 1)))
    society_every = float(world.get("society_every_seconds", 1))
    if society_every <= 0:
        raise SystemExit("world.society_every_seconds must be positive")
    society = Society(log=print, events=events, every=(society_every, society_every))
    settings = PartySettings(**cfg.get("settings", {}))
    kit = KitSettings(**cfg.get("kit", {}))
    progress = ProgressSettings(**cfg.get("progress", {}))
    mgr = cfg.get("manager", {})
    planner = None
    ai_url = mgr.get("ollama_url", "").strip()
    ai_required = bool(mgr.get("require_character_ai", True))
    ai_provider = str(mgr.get("character_ai_provider", "ollama")).strip().casefold()
    external_ai = ai_provider in ("external", "chatgpt", "claude")
    think_every = float(world.get("think_every_seconds", 1))
    if think_every <= 0:
        raise SystemExit("world.think_every_seconds must be positive")
    if external_ai:
        print("Character AI: external assistant; characters wait for their own validated action. "
              f"Fast safety/body loop {think_every:.0f}s, manager review {society_every:.0f}s.")
    elif ai_provider != "ollama":
        raise SystemExit(f"unknown manager.character_ai_provider: {ai_provider!r}")
    elif not ai_url:
        if ai_required:
            raise SystemExit("per-character AI is required; set [manager] ollama_url and install the configured model")
        print("WARNING: no character AI provider is configured; characters will stay stopped.")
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
    # control = "orders": each character's AI plays through orders (AI-BOT-BUILD-SPEC); the
    # executor carries them out exactly and the safety reflex always runs. No coded mind.
    control = str(mgr.get("control", "actions")).strip().casefold()
    orders_mode = control == "orders"
    if control not in ("actions", "orders"):
        raise SystemExit(f"unknown manager.control: {control!r} (actions or orders)")
    if orders_mode:
        print("Control: orders. Each character runs only its own AI's order; it holds safely and asks "
              "when it has none (manage.py think-queue / brief / order).")
    think = ThinkQueue(data_dir / "think", events=events) if orders_mode else None
    towns = load_town_points(resource_dir)
    execs: dict = {}
    grounds_by_map: dict = {}
    order_boxes: dict = {}
    offline_reason: dict[str, str] = {}
    alerts_path = data_dir / "alerts.jsonl"

    def alert(name: str, level: str, what: str, **detail) -> None:
        row = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "level": level,
               "bot": name, "what": what, **detail}
        print(f"ALERT [{level}] {name}: {what} {detail}", file=sys.stderr)
        try:
            alerts_path.parent.mkdir(parents=True, exist_ok=True)
            with open(alerts_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def why_code(why: str) -> str:
        w = why.casefold()
        if w.startswith("connection lost"):
            return "disconnect"
        if w.startswith("no ai manager"):
            return "lease_expired"
        if "stop file" in w or w == "owner stop":
            return "owner_stop"
        if w.startswith("safety"):
            return "safety_failed"
        if w.startswith("session over"):
            return "session_over"
        return "runner_exit"

    sched_cfg = cfg.get("schedule", {})
    always_on = bool(sched_cfg.get("always_on", False)) or bool(args.minutes)
    bots_cfg = cfg["bot"]
    names = [b["character"] for b in bots_cfg]
    schedules = {b["character"]: PlaySchedule(profile=b.get("schedule", sched_cfg.get("profile", "evening")),
                                              always_on=always_on, seed=b["character"]) for b in bots_cfg}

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

    def bring_online(name: str, conn) -> None:
        ch = chars.get(name)
        if ch is None:
            ch = chars[name] = LiveCharacter(conn, settings=settings, kit=kit, progress=progress,
                                             data_dir=data_dir / "minds", society=society, events=events,
                                             think_every=(think_every, think_every), knowledge=knowledge)
            boxes[name] = IntentBox(data_dir / "intents", ch, events=events)
        else:
            ch.replace_connection(conn)
        ch.character_ai_managed = ai_required and (planner is not None or external_ai)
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
        if orders_mode:
            def town(conn=conn):
                return towns.get(str(conn.map_name).casefold())

            def grounds(conn=conn):
                key = str(conn.map_name)
                if key not in grounds_by_map:
                    grounds_by_map[key] = hunting_grounds(getattr(conn, "world_catalog", None), key,
                                                          getattr(conn, "walkable", None))
                return grounds_by_map[key]
            ch.areas = grounds          # orders mode: the AI picks among hunting grounds (grounds.py)
            ex = Executor(conn, name, events, think, state_dir=data_dir / "orders",
                          areas_fn=grounds, town_fn=town,
                          alerts=lambda level, what, _n=name, **d: alert(_n, level, what, **d))
            ex.restore(offline_reason.get(name))
            execs[name] = ch.executor = ex
            order_boxes.setdefault(name, OrderBox(data_dir / "orders", name, events=events))
        ch.offline = False
        online.add(name)
        print(f"{name} ({ch.profile.summary()}) is in {conn.map_name}, level {conn.me().level}")

    def go_offline(name: str, why: str, say_bye: bool = False) -> None:
        ch = chars.get(name)
        if orders_mode and name in execs:
            code = why_code(why)
            offline_reason[name] = code
            try:
                execs[name].pause_for(code)
            except Exception as exc:          # going offline must not fail on bookkeeping
                print(f"{name}: could not save its order state: {exc}", file=sys.stderr)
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
    stop_reason = "runner stopped"
    try:
        while stop_at is None or time.monotonic() < stop_at:
            now = time.monotonic()
            # Rule 0: nobody plays unless an AI manager has checked in (manage.py checkin).
            managed = lease.check(now)
            if managed != was_managed:
                was_managed, last_sched = managed, -1e9
                print(f"\n=== {lease.why} ===")
                events.log("world", "manager", **lease.describe())
            if not managed:
                for name in sorted(online):
                    go_offline(name, f"no AI manager ({lease.why})", say_bye=True)
                    print(f"{name} logged off: no AI manager")
                due.clear()
                if now - last_wait_note >= 300:
                    last_wait_note = now
                    print(f"Waiting for an AI manager to check in ({lease.why}).")
            if now - last_stop_check >= 2:
                last_stop_check = now
                if stop_file.exists():
                    print("\nSTOP file found: logging everyone out.")
                    stop_file.unlink(missing_ok=True)
                    stop_reason = "owner stop"
                    break
            if now - last_sched >= 20 or not (online or due):
                last_sched = now
                local = datetime.now().astimezone()
                for name in names:
                    clear_file = data_dir / "orders" / f"{name}.clear"
                    if name in retired and clear_file.exists():
                        clear_file.unlink(missing_ok=True)
                        retired.discard(name)
                        events.log(name, "cleared", why="manage.py clear")
                        print(f"{name}: cleared for login again")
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

            for name in sorted(online):
                ch = chars[name]
                try:
                    if orders_mode:
                        ex = execs[name]
                        order_boxes[name].poll(now, ex.context, ex.load)
                        ex.tick(now)
                        if ex.wants_logout:
                            go_offline(name, "safety failed", say_bye=True)
                            retired.add(name)
                            print(f"{name}: safety failed; logged out for review "
                                  f"(manage.py clear {name} to allow it back)", file=sys.stderr)
                        continue
                    boxes[name].poll(now)
                    if planner is not None:
                        planner.step(now, ch, boxes[name], ch.areas())
                        # A live character does not move under a fallback strategy while its
                        # own AI is thinking, has failed, or has let its plan expire.
                        if planner.has_plan(name, now):
                            ch.tick()
                    elif external_ai:
                        # ChatGPT/Claude can operate the same characters through the validated
                        # mailbox. A character waits in place until its own action arrives.
                        active = boxes[name].has_character_ai_action(now)
                        ch.character_ai_status = {
                            **getattr(ch, "character_ai_status", {}),
                            "enabled": True, "provider": "external", "active_plan": active,
                            "last_result": (getattr(ch, "character_ai_status", {}).get("last_result")
                                            if active else "waiting for character action"),
                        }
                        if active:
                            ch.tick()
                    else:
                        # No player logic is permitted when no character-AI provider exists.
                        pass
                except (ConnectionError, OSError) as exc:
                    go_offline(name, f"connection lost: {exc}")
                    due[name] = now + _reconnect_delay(attempts.get(name, 0) + 1)
                    print(f"{name}: connection lost; reconnecting", file=sys.stderr)
                except (ValueError, RuntimeError) as exc:
                    print(f"{name}: {exc}", file=sys.stderr)
            stale_ai = (planner.stale_characters(sorted(online), now, world_started_at)
                        if planner is not None and ai_required else [])
            if stale_ai:
                why = planner.last_error or "these characters have no recent individual AI plan"
                names_text = ", ".join(stale_ai)
                print(f"Character AI is stale for {names_text} ({why}); logging the world out for safety.",
                      file=sys.stderr)
                events.log("world", "character_ai_unavailable", characters=stale_ai, error=why)
                break
            if not orders_mode:
                society.step(now)
            states.write(now, [chars[n] for n in sorted(online)], society)
            if now - last_save >= SAVE_EVERY:
                last_save = now
                for name in online:
                    chars[name].save()
            if online and now - last_report >= 30:
                last_report = now
                for name in sorted(online):
                    ch = chars[name]
                    try:
                        me = ch.conn.me()
                    except Exception:
                        continue
                    if orders_mode and name in execs:
                        x = execs[name].summary()
                        d = (f"{x['status']} {x['step']['do']} ({x['step']['id']})" if x["step"]
                             else f"{x['status']} {x['hold_reason'] or ''} waiting {x['waiting_for_ai_s']}s")
                    else:
                        d = ch.decision.summary() if ch.decision else "starting"
                    party = ", ".join(ch.conn.party_roster()) or "solo"
                    print(f"  {name:12} lv{me.level:<3} HP {me.hp_pct():3.0f}%  [{party}]  {d}")
                if states.errors:
                    print(f"  (state files: {states.errors} write errors, last: {states.last_error})")
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\nLogging everyone out.")
    finally:
        for name in list(online):
            go_offline(name, stop_reason, say_bye=True)
        credentials.clear()
        if planner is not None:
            planner.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
