"""Run one script-driven party, kept separate from the AI-mind runner.

    python run_scripted_party.py party.toml            # asks for each account's password
    python run_scripted_party.py party.toml --same-password
    python run_scripted_party.py party.toml --minutes 30   # owner test: everyone now, for 30 minutes

Without --minutes the runner keeps going and follows the [schedule]: the leader logs in
for each session, the others join a little later and may leave early.

Passwords are read with a hidden prompt and never written anywhere. Close the normal game
client for these accounts first: an account can only be logged in once.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import getpass
import json
import os
import sys
import tempfile
import time
import tomllib
from datetime import datetime
from pathlib import Path

from topbots.adapter_top import (GATE_PORT, RETRYABLE_LOGIN_CODES, LoginRejected, TopConnection,
                                 new_character_look)
from topbots.daily_life import PlaySchedule, party_plan
from topbots.live_kit import KitSettings
from topbots.live_party import PartyHuntRoute, PartyMember, PartySettings
from topbots.live_progress import ProgressSettings

MAX_IP_LOGIN = 500  # GateServer.cfg MaxIpLogin in the go-live setup (owner: raised from 5)
# The GateServer's DoS check (ToClient::OnConnect, DDoSProtection = 1) counts connections
# from one IP that arrive less than 1000 ms after the previous one; a few in a row put the
# IP on a blacklist until the GateServer restarts, which would lock out the owner's client
# too. Logins are therefore spaced well apart.
LOGIN_SPACING = 2.0
MAX_RECONNECT_ATTEMPTS = 5
RECONNECT_DELAYS = (5, 10, 20, 40, 60)


@contextmanager
def _scripted_login_slot(path: Path):
    """Serialize login attempts from separate party processes on this PC.

    The GateServer rate limit is per source IP, so spacing inside one party process is
    not enough when several parties start together. A shared OS file lock keeps the
    account logins at least LOGIN_SPACING apart across all scripted party processes.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("a+b")
    stream.seek(0, os.SEEK_END)
    if stream.tell() == 0:
        stream.write(b"\0")
        stream.flush()
    acquired = False
    if os.name == "nt":
        import msvcrt
        while not acquired:
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                acquired = True
            except OSError:
                time.sleep(0.05)
    else:
        import fcntl
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        acquired = True
    try:
        yield
    finally:
        time.sleep(LOGIN_SPACING)
        if acquired:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        stream.close()


def attempt_reconnect(connect, attempts_so_far: int):
    """Try one re-login. Returns ("ok", connection), ("retry", delay seconds, reason)
    or ("give_up", reason).

    Network errors and the server's "account still online / still saving / logged in
    again" refusals (ERR_AP_ONLINE, ERR_AP_SAVING, ERR_AP_LOGINTWICE) clear on their own
    after a drop, so they are retried. Any other refusal (a wrong password, a banned
    account) is not.
    """
    try:
        return ("ok", connect())
    except LoginRejected as exc:
        if exc.code not in RETRYABLE_LOGIN_CODES:
            return ("give_up", str(exc))
        reason = str(exc)
    except (ConnectionError, OSError, TimeoutError) as exc:
        reason = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
    attempts = attempts_so_far + 1
    if attempts >= MAX_RECONNECT_ATTEMPTS:
        return ("give_up", f"reconnect limit reached ({reason})")
    return ("retry", _reconnect_delay(attempts + 1), reason)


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


def load_secrets(path: Path) -> tuple[dict[str, str], str | None]:
    """A local passwords file, for logging in without prompts:

        pin = "..."                 # optional: secondary password for accounts without one
        [accounts]
        bot01 = "password"

    It must stay on the machine (bots/bot-accounts.toml is git-ignored)."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    accounts = {str(k): str(v) for k, v in data.get("accounts", {}).items()}
    pin = data.get("pin")
    return accounts, (str(pin) if pin else None)


def check_setup(cfg: dict, host: str, port: int, resource_dir: str) -> int:
    """--check: everything that can be checked without logging in."""
    import socket
    ok = True
    res = Path(resource_dir)
    for name in ("ItemInfo.txt", "skillinfo.txt", "monsterlist.txt"):
        found = any(p.name.casefold() == name.casefold() for p in res.iterdir()) if res.is_dir() else False
        print(f"  {'ok ' if found else 'MISSING'} {name}")
        ok &= found
    members = cfg["member"]
    print(f"  ok  {len(members)} members: {', '.join(m['character'] for m in members)}")
    for m in members:
        try:
            new_character_look(m["character"], m.get("body"), m.get("birth"))
        except ValueError as exc:
            print(f"  BAD {m['character']}: {exc}")
            ok = False
        if not (m["character"].isascii() and m["character"].isalnum() and len(m["character"]) <= 16):
            print(f"  BAD {m['character']}: names are 1-16 letters or digits")
            ok = False
    if len(members) >= MAX_IP_LOGIN:
        print(f"  note: GateServer.cfg is expected to allow {MAX_IP_LOGIN} logins per IP address")
    try:
        with socket.create_connection((host, port), timeout=5):
            print(f"  ok  GateServer answers at {host}:{port}")
    except OSError as exc:
        print(f"  FAIL GateServer at {host}:{port}: {exc}")
        ok = False
    print("Ready." if ok else "Fix the items above first.")
    return 0 if ok else 1


def schedule_changes(plan: dict, online: set[str], busy: set[str], leader: str) -> tuple[list[str], list[str]]:
    """From a party plan ({character: session or None}), who to log in and who to log out.

    ``busy`` holds characters that are retired or waiting on a reconnect. The leader logs
    in first, so the party can form when the others arrive."""
    logins = [n for n, sess in plan.items() if sess is not None and n not in online and n not in busy]
    logins.sort(key=lambda n: n.casefold() != leader.casefold())
    logouts = [n for n in online if plan.get(n) is None]
    return logins, logouts


class OperatorControl:
    """A narrow, file-based steering channel for a human/ChatGPT operator.

    Orders can select only a waypoint already generated from this server's walkable,
    level-appropriate monster spawn catalog. The bots still handle pathfinding, combat,
    healing, looting, and party behavior themselves.
    """

    def __init__(self, path: Path):
        self.path = path
        self.status_path = path.with_name(path.stem + ".status.json")
        self.mtime_ns = -1
        self.last_seq = -1
        self.pending: dict | None = None
        self.pending_logged = False
        self.last_status = 0.0
        self.last_status_error_at = 0.0
        self.last_poll = 0.0

    def poll(self, now: float, log=print) -> None:
        if now < self.last_poll:
            return
        self.last_poll = now + 1.0
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            return
        if stat.st_mtime_ns == self.mtime_ns:
            return
        self.mtime_ns = stat.st_mtime_ns
        try:
            order = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(order, dict):
                raise ValueError("order must be a JSON object")
            seq = int(order["seq"])
            route_index = int(order["route_index"])
            reason = str(order.get("reason", "operator direction"))[:160]
            if seq <= self.last_seq:
                return
            self.last_seq = seq
            self.pending = {"seq": seq, "route_index": route_index, "reason": reason,
                            "map": str(order.get("map", ""))}
            self.pending_logged = False
            log(f"Operator order {seq} received: route spot {route_index + 1} ({reason})")
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            log(f"Operator order ignored: {exc}")

    def apply(self, bots: dict, online: set[str], leader: str, route: PartyHuntRoute,
              settings: PartySettings, log=print) -> None:
        order = self.pending
        if order is None or leader not in bots or leader not in online:
            return
        bot = bots[leader]
        me = bot.conn.me()
        current_map = str(bot.conn.map_name)
        if route.map_name.casefold() != current_map.casefold():
            self._reject("party changed maps; a fresh status is required", log)
            return
        if order["map"] and order["map"].casefold() != current_map.casefold():
            self._reject("orders cannot move a party between maps", log)
            return
        index = order["route_index"]
        if not 0 <= index < len(route.points):
            self._reject(f"route spot must be between 1 and {len(route.points)}", log)
            return
        point = route.points[index]
        if not bot.conn.walkable(*point):
            self._reject("the selected route spot is no longer walkable", log)
            return
        catalog = getattr(bot.conn, "world_catalog", None)
        spots = catalog.spots_for_map(current_map) if catalog is not None else ()
        nearby = sorted(spots, key=lambda spot: ((spot.x - point[0]) ** 2 + (spot.y - point[1]) ** 2))
        if index > 0 and (not nearby or ((nearby[0].x - point[0]) ** 2 + (nearby[0].y - point[1]) ** 2) > 1):
            self._reject("route spot no longer matches the server's spawn catalog", log)
            return
        if index > 0 and nearby[0].level > me.level + settings.max_level_gap:
            self._reject("the selected spawn is too high level for the party leader", log)
            return

        # Never pull members out of an active fight. Keep one safe order queued until
        # the current enemies are gone, then revalidate and apply it.
        if not self.pending_logged:
            log(f"Operator order {order['seq']} queued until the party is out of combat")
            self.pending_logged = True
        if any(bots[name]._in_fight() for name in online if name in bots):
            return

        route.index = index
        route.spot_started_at = bot.conn.now()
        route.quiet_since = None
        for name in online:
            member = bots.get(name)
            if member is None:
                continue
            member.state.target = None
            member.state.last_travel_order = -1e9
            member.state.travel_position = None
        log(f"Operator order {order['seq']} applied: {me.name} leads party to spot "
            f"{index + 1}/{len(route.points)} at ({int(point[0])},{int(point[1])})")
        self.pending = None
        self.pending_logged = False

    def publish(self, now: float, bots: dict, online: set[str], leader: str,
                route: PartyHuntRoute, settings: PartySettings) -> None:
        if now - self.last_status < 5 or leader not in bots or leader not in online:
            return
        self.last_status = now
        leader_bot = bots[leader]
        conn = leader_bot.conn
        current_map = str(conn.map_name)
        catalog = getattr(conn, "world_catalog", None)
        spots = catalog.spots_for_map(current_map) if catalog is not None else ()
        routes = []
        for index, point in enumerate(route.points):
            candidate = min(spots, key=lambda spot: ((spot.x - point[0]) ** 2 + (spot.y - point[1]) ** 2),
                            default=None)
            routes.append({
                "index": index,
                "x": int(point[0]),
                "y": int(point[1]),
                "monster": candidate.monster_name if candidate else "configured start",
                "level": candidate.level if candidate else None,
                "spawn_count": candidate.spawn_count if candidate else None,
            })
        members = []
        for name in sorted(online):
            member = bots.get(name)
            if member is None:
                continue
            try:
                me = member.conn.me()
                members.append({
                    "name": me.name,
                    "job": me.job,
                    "level": me.level,
                    "hp": me.hp,
                    "max_hp": me.max_hp,
                    "sp": me.sp,
                    "max_sp": me.max_sp,
                    "x": int(me.x),
                    "y": int(me.y),
                    "bag_used": me.slots_used(),
                    "bag_size": me.bag_size,
                    "gold": me.gold,
                    "target": member.state.target,
                    "dead": bool(me.dead),
                })
            except (ConnectionError, OSError, ValueError):
                continue
        document = {
            "leader": leader,
            "map": current_map,
            "current_route_index": route.index,
            "current_spot_started_seconds_ago": (
                max(0, int(conn.now() - route.spot_started_at)) if route.spot_started_at is not None else 0
            ),
            "route": routes,
            "members": members,
            "pending_order_seq": self.pending["seq"] if self.pending else None,
            "order_file": str(self.path),
            "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        temp_name = None
        try:
            self.status_path.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(prefix=self.status_path.name + ".", suffix=".tmp",
                                             dir=self.status_path.parent)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(document, stream, indent=2)
                stream.write("\n")
            os.replace(temp_name, self.status_path)
        except OSError as exc:
            # A reader, sync client, or scanner can briefly hold the destination on
            # Windows. Status is telemetry; a failed write must never stop the bots.
            if now - self.last_status_error_at >= 60:
                print(f"Operator status write failed; control loop continues: {exc}", file=sys.stderr)
                self.last_status_error_at = now
        finally:
            if temp_name and os.path.exists(temp_name):
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass

    def _reject(self, reason: str, log=print) -> None:
        seq = self.pending["seq"] if self.pending else "?"
        log(f"Operator order {seq} rejected: {reason}")
        self.pending = None
        self.pending_logged = False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("party_file", type=Path)
    ap.add_argument("--same-password", action="store_true", help="ask once and use it for every account")
    ap.add_argument("--create-missing", action="store_true",
                    help="first run on fresh accounts: set a secondary password (asked once) and "
                         "create any character that doesn't exist yet")
    ap.add_argument("--secrets", type=Path,
                    help="local passwords file (see load_secrets) so bots log in without prompts")
    ap.add_argument("--check", action="store_true",
                    help="check the party file, game files and that the GateServer answers, then stop")
    ap.add_argument("--minutes", type=float, default=0,
                    help="owner test session: everyone logs in now and stops after this long "
                         "(0 = follow the play schedule)")
    ap.add_argument("--operator-file", type=Path,
                    help="optional ChatGPT/human steering file; may select only a published "
                         "same-map, walkable, level-appropriate spawn waypoint")
    ap.add_argument("--stop-file", type=Path,
                    help="optional shared stop marker; the party logs out cleanly when it appears")
    args = ap.parse_args()
    cfg = load(args.party_file)
    server = cfg.get("server", {})
    host, port = server.get("host", "127.0.0.1"), int(server.get("port", GATE_PORT))
    resource_dir = server.get("resource_dir")
    if not resource_dir or not Path(resource_dir).is_dir():
        raise SystemExit("set [server] resource_dir to the GameServer resource folder; "
                         "the leader only attacks actors that monsterlist.txt confirms are monsters")
    members = cfg["member"]
    names = [m["character"] for m in members]
    leader = cfg.get("party", {}).get("leader", names[0])
    if len(members) > MAX_IP_LOGIN:
        print(f"Note: the GateServer allows {MAX_IP_LOGIN} logins per IP address.", file=sys.stderr)
    party_settings = dict(cfg.get("settings", {}))
    # This is a continuous scripted stress run: by default, characters keep
    # hunting, following, recovering, or moving instead of taking long AFK breaks.
    party_settings.setdefault("allow_afk", False)
    party_settings["solo_progression"] = len(members) == 1
    settings = PartySettings(**party_settings)
    kit = KitSettings(**cfg.get("kit", {}))
    progress_options = dict(cfg.get("progress", {}))
    if settings.solo_progression:
        for name, default in (("spend_delay_min", 1), ("spend_delay_max", 8),
                              ("gear_delay_min", 1), ("gear_delay_max", 5), ("save_chance", 0)):
            progress_options.setdefault(name, default)
    progress = ProgressSettings(**progress_options)
    hunt_route = PartyHuntRoute()
    operator = OperatorControl(args.operator_file) if args.operator_file else None
    schedule_cfg = cfg.get("schedule", {})
    schedule = PlaySchedule(
        profile=schedule_cfg.get("profile", "evening"),
        always_on=bool(schedule_cfg.get("always_on", settings.solo_progression)),
        seed=schedule_cfg.get("seed", leader),
    )
    # C1: with no --minutes, the runner keeps running and logs each bot in and out on its
    # own schedule (members join a little after the leader and may leave early).
    scheduled = not args.minutes and not schedule.always_on

    if args.check:
        return check_setup(cfg, host, port, resource_dir)

    saved, saved_pin = load_secrets(args.secrets) if args.secrets else ({}, None)
    needs_prompt = any(m["account"] not in saved for m in members)
    shared = getpass.getpass("Password for all accounts: ") if args.same_password and needs_prompt else None
    credentials: dict[str, tuple[str, str]] = {}
    for m in members:
        pw = saved.get(m["account"])
        if pw is None:
            pw = shared if shared is not None else getpass.getpass(f"Password for {m['account']}: ")
        credentials[m["character"]] = (m["account"], pw)
        pw = ""
    shared = ""
    pin = None
    looks: dict[str, dict] = {}
    if args.create_missing:
        asked: list[str] = []

        def pin():
            # Asked once, and only if an account turns out to have no secondary password.
            if saved_pin:
                return saved_pin
            if not asked:
                first = getpass.getpass("This account needs a secondary password (PIN, letters or "
                                        "digits); it will be used for every bot account that has none: ")
                if getpass.getpass("Same PIN again: ") != first:
                    raise SystemExit("the PINs didn't match")
                asked.append(first)
            return asked[0]
        for m in members:
            looks[m["character"]] = new_character_look(m["character"], m.get("body"), m.get("birth"))

    bots: dict[str, PartyMember] = {}          # every bot created so far, online or not
    online: set[str] = set()
    reconnect_due: dict[str, float] = {}
    reconnect_attempts: dict[str, int] = {}
    retired: set[str] = set()
    next_login_at = 0.0
    active_leader = leader
    login_lock_path = Path(__file__).resolve().parent / "bot-data" / "scripted-login.lock"

    def connect(character: str):
        account, password = credentials[character]
        queued_at = time.monotonic()
        print(f"{character}: queued for the shared GateServer login slot")
        with _scripted_login_slot(login_lock_path):
            slot_wait = time.monotonic() - queued_at
            if slot_wait >= 1.0:
                print(f"{character}: acquired the login slot after {slot_wait:.1f}s")
            if args.stop_file and args.stop_file.exists():
                raise RuntimeError("fleet stopped")
            conn = TopConnection(host, port, account, password, character, resource_dir=resource_dir,
                                 create=looks.get(character), pin=pin)
        total_wait = time.monotonic() - queued_at
        print(f"{character}: connected and entered the world after {total_wait:.1f}s")
        if conn.created_pin:
            print(f"{character}: set the secondary password on account {account}")
        if conn.created_character:
            look = looks[character]
            print(f"{character}: created in {look['birth']} (body type {look['type']})")
        return conn

    def bring_online(character: str, conn) -> None:
        bot = bots.get(character)
        if bot is None:
            bots[character] = PartyMember(conn, leader=active_leader, members=names, settings=settings, kit=kit,
                                          progress=progress, hunt_route=hunt_route)
        else:
            bot.replace_connection(conn)
        online.add(character)
        print(f"{character} is in {conn.map_name} at ({int(conn.me().x)}, {int(conn.me().y)})")

    def schedule_disconnect(character: str, now: float) -> None:
        bots[character].conn.close()
        online.discard(character)
        reconnect_due[character] = now + _reconnect_delay(reconnect_attempts.get(character, 0) + 1)
        print(f"{character}: connection lost; reconnect scheduled", file=sys.stderr)

    def retire(character: str, why: str) -> None:
        # Only this bot stops; the rest of the party keeps playing.
        print(f"{character}: stopped: {why}", file=sys.stderr)
        retired.add(character)
        online.discard(character)
        reconnect_due.pop(character, None)
        credentials.pop(character, None)

    def log_out(character: str) -> None:
        bot = bots[character]
        bot.say_goodbye()
        bot.conn.logout()
        online.discard(character)
        print(f"{character} logged off (session over)")

    def refresh_leadership() -> None:
        nonlocal active_leader
        if active_leader not in online:
            candidate = next((name for name in names if name in online), None)
            if candidate is not None:
                previous = active_leader
                active_leader = candidate
                print(f"{previous} is unavailable; {active_leader} takes over as scripted party leader")
        if active_leader not in online:
            return
        active_names = [name for name in names if name in online]
        for name in active_names:
            bot = bots.get(name)
            if bot is not None:
                bot.leader = active_leader
                # Do not keep inviting accounts that failed login or are offline.
                bot.members = [member for member in active_names
                               if member.casefold() != active_leader.casefold()]

    # Connecting a fleet can take minutes. Keep ticking online members while
    # the next member waits for the shared login slot and GateServer response.
    login_worker = ThreadPoolExecutor(max_workers=1)
    pending_login = None
    pending_name = ""
    pending_login_started = None
    try:
        if not scheduled:
            for index, character in enumerate(sorted(names, key=lambda n: n.casefold() != leader.casefold())):
                reconnect_due[character] = time.monotonic() + index * LOGIN_SPACING
        stop_at = time.monotonic() + args.minutes * 60 if args.minutes else None
        last_report = last_plan = 0.0
        waiting_note = ""
        while stop_at is None or time.monotonic() < stop_at:
            if args.stop_file is not None and args.stop_file.exists():
                print("Stop marker found; logging out the scripted party.")
                break
            now = time.monotonic()
            if scheduled and now - last_plan >= 20:
                last_plan = now
                local = datetime.now().astimezone()
                plan = party_plan(schedule, leader, [n for n in names if n not in retired], local)
                for character in list(reconnect_due):
                    if plan.get(character) is None:
                        reconnect_due.pop(character)              # its session ended meanwhile
                        reconnect_attempts.pop(character, None)
                logins, logouts = schedule_changes(plan, online, retired | set(reconnect_due), leader)
                for character in logouts:
                    log_out(character)
                for i, character in enumerate(logins):
                    reconnect_due[character] = now + i * LOGIN_SPACING   # through the login queue below
                if not online and not reconnect_due:
                    nxt = schedule.next_session(local)
                    note = f"next session {nxt.start:%a %H:%M}" if nxt else "no session in the next week"
                    if note != waiting_note:
                        waiting_note = note
                        print(f"Nobody is scheduled to play now; {note}.")

            if pending_login is None and reconnect_due:
                character = min(reconnect_due, key=reconnect_due.get)
                if now >= max(next_login_at, reconnect_due[character]):
                    pending_name = character
                    pending_login_started = time.monotonic()
                    pending_login = login_worker.submit(attempt_reconnect,
                        lambda name=character: connect(name), reconnect_attempts.get(character, 0))
            if pending_login is not None and pending_login.done():
                character = pending_name
                try:
                    result = pending_login.result()
                except (ValueError, RuntimeError) as exc:
                    result = ("give_up", str(exc))
                pending_login = None
                pending_login_started = None
                next_login_at = time.monotonic()
                if result[0] == "ok":
                    reconnect_due.pop(character, None)
                    reconnect_attempts.pop(character, None)
                    if scheduled and plan.get(character) is None:
                        result[1].logout()
                    else:
                        bring_online(character, result[1])
                elif result[0] == "retry":
                    reconnect_attempts[character] = reconnect_attempts.get(character, 0) + 1
                    reconnect_due[character] = now + result[1]
                    print(f"{character}: login failed ({result[2]}); retry in {result[1]}s", file=sys.stderr)
                else:
                    retire(character, result[1])
            if len(retired) == len(names):
                print("Every bot has stopped.", file=sys.stderr)
                return 1

            refresh_leadership()

            if operator is not None:
                operator.poll(now)
                operator.apply(bots, online, active_leader, hunt_route, settings)

            for character in sorted(online):
                b = bots[character]
                try:
                    b.tick()
                except (ConnectionError, OSError):
                    schedule_disconnect(character, now)
                except (ValueError, RuntimeError) as exc:
                    print(f"{character}: {exc}", file=sys.stderr)
            if operator is not None:
                operator.publish(time.monotonic(), bots, online, active_leader, hunt_route, settings)
            if time.monotonic() - last_report >= 15:
                last_report = time.monotonic()
                if pending_login is not None and pending_login_started is not None:
                    elapsed = time.monotonic() - pending_login_started
                    print(f"  {pending_name:12} login attempt in progress for {elapsed:.1f}s")
                for character in sorted(reconnect_due):
                    if pending_login is not None and character == pending_name:
                        continue
                    print(f"  {character:12} logging in in "
                          f"{max(0.0, reconnect_due[character] - time.monotonic()):.1f}s")
                for character in sorted(online):
                    b = bots[character]
                    try:
                        me = b.conn.me()
                        roster = ", ".join(b.conn.party_roster()) or "no party"
                    except (ConnectionError, OSError):
                        schedule_disconnect(character, time.monotonic())
                        continue
                    bag = f"bag {me.slots_used()}/{me.bag_size}" if me.bag_known else "bag unknown"
                    print(f"  {me.name:12} Lv{me.level:<2} XP {me.xp} {me.job:10} HP {me.hp}/{me.max_hp} SP {me.sp}/{me.max_sp}  {bag}"
                          f"  gold {me.gold}  party: {roster}  target: {b.state.target}"
                          f"  at ({int(me.x)},{int(me.y)})")
                    for line in b.conn.team_events[-3:]:
                        print(f"      {line}")
                    b.conn.team_events.clear()
                    if b.conn.protocol_errors:
                        print(f"      protocol: {b.conn.protocol_errors[-1]}")
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("\nStopping the party.")
    except ConnectionError as exc:
        print(f"Connection lost: {exc}", file=sys.stderr)
        return 1
    finally:
        for name in list(online):
            bots[name].conn.logout()
        login_worker.shutdown(wait=True, cancel_futures=True)
        if pending_login is not None and not pending_login.cancelled():
            try:
                orphan = pending_login.result()
                if orphan[0] == "ok":
                    orphan[1].logout()
            except (ValueError, RuntimeError, OSError):
                pass
        credentials.clear()
        shared = ""
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
