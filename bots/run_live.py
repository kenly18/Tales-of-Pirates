"""Connect to a local Mothanna DX9 server and inspect one character's live view."""
from __future__ import annotations

import argparse
import getpass
import math
import sys

from topbots.adapter_top import GATE_PORT, TopConnection


def show_world(connection: TopConnection, radius: float) -> None:
    me = connection.me()
    actors = connection.nearby(radius)
    print(f"\n{me.name} Lv{me.level}  HP {me.hp}/{me.max_hp}  SP {me.sp}/{me.max_sp}")
    print(f"Map: {connection.map_name}  Position: ({int(me.x)}, {int(me.y)})")
    if not actors:
        print("No other visible actors or items in the selected radius.")
        return
    for entity in sorted(actors, key=lambda e: math.hypot(e.x - me.x, e.y - me.y)):
        distance = math.hypot(entity.x - me.x, entity.y - me.y)
        health = f" HP {entity.hp}/{entity.max_hp}" if entity.max_hp else ""
        quantity = f" x{entity.qty}" if entity.kind == "item" else ""
        print(f"  {entity.kind:7} id={entity.id:<10} {entity.name}{quantity}"
              f"  ({int(entity.x)}, {int(entity.y)})  {distance:.0f} units{health}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="GateServer address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=GATE_PORT, help="GateServer port (default: 1973)")
    parser.add_argument("--account", required=True, help="game account name")
    parser.add_argument("--character", required=True, help="exact character name to select")
    parser.add_argument("--radius", type=float, default=30000,
                        help="world-coordinate radius for the visible-actor list")
    parser.add_argument("--timeout", type=float, default=15,
                        help="seconds to wait for each login step")
    args = parser.parse_args()

    password = getpass.getpass("Game account password: ")
    try:
        connection = TopConnection(args.host, args.port, args.account, password,
                                   args.character, timeout=args.timeout)
    except Exception as exc:
        print(f"Could not enter the game: {exc}", file=sys.stderr)
        return 1
    finally:
        password = ""

    print(f"Connected as {connection.me().name} on {connection.map_name}.")
    print("Commands: list | attack <visible actor id> | move <x> <y> | say <text> | quit")
    print("Attack is one explicit basic-attack request. Nearby non-player actors are labeled unknown until their types are mapped.")
    try:
        while True:
            connection.poll()
            try:
                command = input("live> ").strip()
            except EOFError:
                break
            if not command:
                continue
            parts = command.split(maxsplit=2)
            try:
                if parts[0].casefold() in {"q", "quit", "exit"}:
                    break
                if parts[0].casefold() in {"l", "list"}:
                    show_world(connection, args.radius)
                elif parts[0].casefold() == "attack" and len(parts) == 2:
                    connection.attack(int(parts[1], 0))
                    print("Sent one basic-attack request.")
                elif parts[0].casefold() == "move" and len(parts) >= 3:
                    connection.move_to(float(parts[1]), float(parts[2]))
                    print("Sent a direct move request. Paths around obstacles are not calculated.")
                elif parts[0].casefold() == "say" and len(parts) >= 2:
                    connection.say("say", command[4:])
                else:
                    print("Use: list | attack <id> | move <x> <y> | say <text> | quit")
                if connection.protocol_errors:
                    print("Protocol note: " + connection.protocol_errors[-1], file=sys.stderr)
            except (ValueError, NotImplementedError, ConnectionError, OSError) as exc:
                print(f"Command failed: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nDisconnecting.")
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

