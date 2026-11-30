"""Log several bot characters in and run them as one party (leader + followers).

    python run_party.py party.toml            # asks for each account's password
    python run_party.py party.toml --same-password

Passwords are read with a hidden prompt and never written anywhere. Close the normal game
client for these accounts first: an account can only be logged in once.
"""
from __future__ import annotations

import argparse
import getpass
import sys
import time
import tomllib
from datetime import datetime
from pathlib import Path

from topbots.adapter_top import GATE_PORT, TopConnection
from topbots.daily_life import PlaySchedule
from topbots.live_kit import KitSettings
from topbots.live_party import PartyMember, PartySettings
from topbots.monitoring import StructuredLogger
from topbots.safety import kill_switch_active

MAX_IP_LOGIN = 5   # GateServer.cfg MaxIpLogin in the go-live setup
MAX_RECONNECT_ATTEMPTS = 5
RECONNECT_DELAYS = (5, 10, 20, 40, 60)


def _reconnect_delay(attempt: int) -> float:
    if attempt < 1:
        raise ValueError("reconnect attempt numbers start at 1")
    return RECONNECT_DELAYS[min(attempt - 1, len(RECONNECT_DELAYS) - 1)]


def load(path: Path) -> dict:
    cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    members = cfg.get("member", [])
    if not members:
        raise SystemExit("party file needs at least one [[member]] with account and character")
    names = [m["character"] for m in members]
    leader = cfg.get("party", {}).get("leader", names[0])
    if leader not in names:
        raise SystemExit(f"leader {leader!r} is not one of the members: {', '.join(names)}")
    if len(members) > 5:
        raise SystemExit("a party holds at most 5 characters")
    if any("password" in m for m in members):
        raise SystemExit("remove passwords from the party file; they are asked for at start-up")
    return cfg


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("party_file", type=Path)
    ap.add_argument("--same-password", action="store_true", help="ask once and use it for every account")
    ap.add_argument("--minutes", type=float, default=0, help="stop after this long (0 = until Ctrl+C)")
    ap.add_argument("--log-dir", type=Path, default=Path("logs"), help="structured JSONL log directory")
    ap.add_argument("--kill-switch", type=Path, default=Path("STOP_BOTS"),
                    help="stop immediately if this file exists")
    args = ap.parse_args()
    cfg = load(args.party_file)
    server = cfg.get("server", {})
    host, port = server.get("host", "127.0.0.1"), int(server.get("port", GATE_PORT))
    resource_dir = server.get("resource_dir")
    if not resource_dir or not Path(resource_dir).is_dir():
        raise SystemExit("set [server] resource_dir to the GameServer resource folder; "
                         "the leader only attacks actors that monsterlist.txt confirms are monsters")
    members = cfg["member"]
    leader = cfg.get("party", {}).get("leader", members[0]["character"])
    if len(members) > MAX_IP_LOGIN:
        print(f"Note: the GateServer allows {MAX_IP_LOGIN} logins per IP address.", file=sys.stderr)
    settings = PartySettings(**cfg.get("settings", {}))
    kit = KitSettings(**cfg.get("kit", {}))
    schedule_cfg = cfg.get("schedule", {})
    schedule = PlaySchedule(
        profile=schedule_cfg.get("profile", "evening"),
        always_on=bool(schedule_cfg.get("always_on", False)),
        seed=schedule_cfg.get("seed", leader),
    )
    now_local = datetime.now().astimezone()
    if not args.minutes and not schedule.active_at(now_local):
        print(f"No scheduled play window for {schedule.profile}; use --minutes for an owner-pinned test session.",
              file=sys.stderr)
        return 0
    _session_start, scheduled_end = schedule.session_bounds(now_local)
    session_end = scheduled_end
    if schedule.always_on:
        session_end = None

    shared = getpass.getpass("Password for all accounts: ") if args.same_password else None
    bots: list[PartyMember] = []
    credentials: dict[str, tuple[str, str]] = {}
    by_character: dict[str, PartyMember] = {}
    reconnect_due: dict[str, float] = {}
    reconnect_attempts: dict[str, int] = {}
    next_login_at = 0.0
    loggers: dict[str, StructuredLogger] = {}

    def schedule_disconnect(character: str, now: float) -> None:
        bot = by_character[character]
        bot.conn.close()
        reconnect_due[character] = now + _reconnect_delay(reconnect_attempts.get(character, 0) + 1)
        if character in loggers:
            loggers[character].emit("logout", "connection lost")
        print(f"{character}: connection lost; reconnect scheduled", file=sys.stderr)

    try:
        for m in members:
            pw = shared if shared is not None else getpass.getpass(f"Password for {m['account']}: ")
            credentials[m["character"]] = (m["account"], pw)
            try:
                conn = TopConnection(host, port, m["account"], pw, m["character"], resource_dir=resource_dir)
            except Exception as exc:
                print(f"{m['character']}: could not log in: {exc}", file=sys.stderr)
                return 1
            finally:
                pw = ""
            others = [x["character"] for x in members]
            bot = PartyMember(conn, leader=leader, members=others, settings=settings, kit=kit)
            bots.append(bot)
            by_character[m["character"]] = bot
            loggers[m["character"]] = StructuredLogger(
                m["character"], args.log_dir / f"{m['character']}.jsonl",
                session=f"{host}:{port}")
            loggers[m["character"]].emit("login", "scheduled login completed",
                                         map=conn.map_name)
            print(f"{m['character']} is in {conn.map_name} at ({int(conn.me().x)}, {int(conn.me().y)})")
            time.sleep(1.0)          # keep logins apart; the GateServer counts commands per second
        shared = ""

        stop_at = time.monotonic() + args.minutes * 60 if args.minutes else None
        if not args.minutes and session_end is not None:
            stop_at = time.monotonic() + max(0.0, (session_end - datetime.now().astimezone()).total_seconds())
        last_report = 0.0
        while stop_at is None or time.monotonic() < stop_at:
            now = time.monotonic()
            if not args.minutes and not schedule.always_on and not schedule.active_at(datetime.now().astimezone()):
                print(f"Scheduled play window ended: {schedule.profile}", file=sys.stderr)
                for character, bot in by_character.items():
                    if character in loggers:
                        loggers[character].emit("logout", "scheduled play window ended")
                    bot.conn.close()
                return 0
            if kill_switch_active(args.kill_switch):
                print(f"Kill switch active: {args.kill_switch}", file=sys.stderr)
                for character, bot in by_character.items():
                    loggers[character].emit("logout", "owner kill switch")
                    bot.conn.close()
                return 0
            fatal = False
            for character, bot in by_character.items():
                due = reconnect_due.get(character)
                if due is None or now < due or now < next_login_at:
                    continue
                account, password = credentials[character]
                try:
                    conn = TopConnection(host, port, account, password, character,
                                         resource_dir=resource_dir)
                except (ConnectionError, OSError) as exc:
                    attempts = reconnect_attempts.get(character, 0) + 1
                    reconnect_attempts[character] = attempts
                    if attempts >= MAX_RECONNECT_ATTEMPTS:
                        print(f"{character}: reconnect limit reached ({type(exc).__name__})",
                              file=sys.stderr)
                        fatal = True
                        break
                    delay = _reconnect_delay(attempts + 1)
                    reconnect_due[character] = now + delay
                    next_login_at = now + 1.0
                    print(f"{character}: reconnect failed ({type(exc).__name__}); retry in {delay}s",
                          file=sys.stderr)
                except Exception as exc:
                    print(f"{character}: reconnect stopped ({type(exc).__name__}): {exc}",
                          file=sys.stderr)
                    fatal = True
                    break
                else:
                    bot.replace_connection(conn)
                    reconnect_due.pop(character, None)
                    reconnect_attempts.pop(character, None)
                    next_login_at = now + 1.0
                    print(f"{character} reconnected in {conn.map_name}")
                break
            if fatal:
                return 1

            for character, b in by_character.items():
                if character in reconnect_due:
                    continue
                try:
                    b.tick()
                except (ConnectionError, OSError):
                    if character not in reconnect_due:
                        schedule_disconnect(character, now)
                except (ValueError, RuntimeError) as exc:
                    print(f"{character}: {exc}", file=sys.stderr)
            if time.monotonic() - last_report >= 15:
                last_report = time.monotonic()
                for character, b in by_character.items():
                    if character in reconnect_due:
                        print(f"  {character:12} reconnecting in "
                              f"{max(0.0, reconnect_due[character] - time.monotonic()):.1f}s")
                        continue
                    try:
                        me = b.conn.me()
                        roster = ", ".join(b.conn.party_roster()) or "no party"
                    except (ConnectionError, OSError):
                        schedule_disconnect(character, time.monotonic())
                        continue
                    bag = f"bag {me.slots_used()}/{me.bag_size}" if me.bag_known else "bag unknown"
                    print(f"  {me.name:12} {me.job:10} HP {me.hp}/{me.max_hp} SP {me.sp}/{me.max_sp}  {bag}"
                          f"  gold {me.gold}  party: {roster}  target: {b.state.target}")
                    for line in b.conn.team_events[-3:]:
                        print(f"      {line}")
                    b.conn.team_events.clear()
                    if b.conn.protocol_errors:
                        print(f"      protocol: {b.conn.protocol_errors[-1]}")
                        loggers[character].emit("protocol_error",
                                                "server or adapter protocol error",
                                                error=b.conn.protocol_errors[-1])
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("\nStopping the party.")
    except ConnectionError as exc:
        print(f"Connection lost: {exc}", file=sys.stderr)
        return 1
    finally:
        for b in bots:
            b.conn.close()
        credentials.clear()
        shared = ""
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
