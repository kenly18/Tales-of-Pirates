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
from pathlib import Path

from topbots.adapter_top import GATE_PORT, TopConnection
from topbots.live_kit import KitSettings
from topbots.live_party import PartyMember, PartySettings

MAX_IP_LOGIN = 5   # GateServer.cfg MaxIpLogin in the go-live setup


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

    shared = getpass.getpass("Password for all accounts: ") if args.same_password else None
    bots: list[PartyMember] = []
    try:
        for m in members:
            pw = shared or getpass.getpass(f"Password for {m['account']}: ")
            try:
                conn = TopConnection(host, port, m["account"], pw, m["character"], resource_dir=resource_dir)
            except Exception as exc:
                print(f"{m['character']}: could not log in: {exc}", file=sys.stderr)
                return 1
            finally:
                pw = ""
            others = [x["character"] for x in members]
            bots.append(PartyMember(conn, leader=leader, members=others, settings=settings, kit=kit))
            print(f"{m['character']} is in {conn.map_name} at ({int(conn.me().x)}, {int(conn.me().y)})")
            time.sleep(1.0)          # keep logins apart; the GateServer counts commands per second
        shared = None

        stop_at = time.monotonic() + args.minutes * 60 if args.minutes else None
        last_report = 0.0
        while stop_at is None or time.monotonic() < stop_at:
            for b in bots:
                try:
                    b.tick()
                except (ValueError, RuntimeError) as exc:
                    print(f"{b.conn.me().name}: {exc}", file=sys.stderr)
            if time.monotonic() - last_report >= 15:
                last_report = time.monotonic()
                for b in bots:
                    me = b.conn.me()
                    roster = ", ".join(b.conn.party_roster()) or "no party"
                    bag = f"bag {me.slots_used()}/{me.bag_size}" if me.bag_known else "bag unknown"
                    print(f"  {me.name:12} {me.job:10} HP {me.hp}/{me.max_hp} SP {me.sp}/{me.max_sp}  {bag}"
                          f"  gold {me.gold}  party: {roster}  target: {b.state.target}")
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
        for b in bots:
            b.conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
