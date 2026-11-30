"""Connect to a local Mothanna DX9 server and inspect one character's live view."""
from __future__ import annotations

import argparse
import getpass
import math
import sys
import time
from pathlib import Path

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


def auto_hunt(connection: TopConnection, radius: float) -> None:
    """Repeat basic attacks against nearby actors identified by the server tables."""
    print(f"Auto-hunt is active within {radius:.0f} world units. Press Ctrl+C to stop.")
    next_attack = 0.0
    last_status = 0.0
    while True:
        connection.poll(timeout=1.0)
        me = connection.me()
        now = time.monotonic()
        if me.dead:
            if now - last_status >= 10:
                print(f"{me.name} is dead; auto-hunt is paused. Press Ctrl+C to disconnect.")
                last_status = now
            continue
        if me.hp_pct() <= 35:
            if now - last_status >= 10:
                print(f"HP is at {me.hp_pct():.0f}%; auto-hunt is paused. Use a potion or stop the run.")
                last_status = now
            continue
        targets = [entity for entity in connection.nearby(radius)
                   if entity.kind == "monster" and entity.hp > 0 and entity.max_hp > 0
                   and entity.level <= me.level + 5]
        if targets and now >= next_attack:
            target = min(targets, key=lambda e: math.hypot(e.x - me.x, e.y - me.y))
            connection.attack(target.id)
            print(f"Attacking {target.name} (ID {target.id}, Lv{target.level}).")
            next_attack = now + 3.0
        if now - last_status >= 15:
            print(f"{me.name} HP {me.hp}/{me.max_hp}; {len(targets)} eligible monsters visible.")
            last_status = now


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
    parser.add_argument("--resource-dir", type=Path,
                        help="server GameServer/resource folder for real item and monster names")
    parser.add_argument("--auto-hunt", action="store_true",
                        help="repeat basic attacks against nearby known monsters; requires --resource-dir")
    parser.add_argument("--hunt-radius", type=float, default=900,
                        help="maximum hunt distance in world units (default: 900)")
    args = parser.parse_args()
    if args.auto_hunt and args.resource_dir is None:
        parser.error("--auto-hunt requires --resource-dir so NPCs are not mistaken for monsters")
    if args.resource_dir is not None and not args.resource_dir.is_dir():
        parser.error(f"resource directory does not exist: {args.resource_dir}")

    password = getpass.getpass("Game account password: ")
    try:
        connection = TopConnection(args.host, args.port, args.account, password,
                                   args.character, timeout=args.timeout,
                                   resource_dir=args.resource_dir)
    except Exception as exc:
        print(f"Could not enter the game: {exc}", file=sys.stderr)
        return 1
    finally:
        password = ""

    print(f"Connected as {connection.me().name} on {connection.map_name}.")
    if args.auto_hunt:
        try:
            auto_hunt(connection, args.hunt_radius)
        except KeyboardInterrupt:
            print("\nStopping auto-hunt.")
        except Exception as exc:
            print(f"Auto-hunt stopped: {exc}", file=sys.stderr)
            return 1
        finally:
            connection.close()
        return 0

    print("Commands: list | attack <id> | move <x> <y> | pick <id> | bag | skills | cast <skill> [id]"
          " | use <item> | invite <name> | accept | party | leave | say <text> | quit")
    print("Use --resource-dir to classify actors from this server's tables. Attack only a confirmed monster ID.")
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
                    if connection.move_to(float(parts[1]), float(parts[2])):
                        print("Sent the move request.")
                    else:
                        print("Move not sent: terrain is unavailable or no safe route exists.")
                elif parts[0].casefold() == "invite" and len(parts) >= 2:
                    ok = connection.invite_name(command.split(maxsplit=1)[1])
                    print("Invite sent." if ok else "Name is too long or the party is full.")
                elif parts[0].casefold() == "accept":
                    pending = connection.invites()
                    if not pending:
                        print("No open party invites.")
                    for inviter in pending:
                        name = connection.invite_from(inviter) or str(inviter)
                        connection.accept_invite(inviter)
                        print(f"Accepted {name}.")
                        break
                elif parts[0].casefold() == "bag":
                    me = connection.me()
                    if not me.bag_known:
                        print("Bag unknown: start with --resource-dir so ItemInfo.txt can be read.")
                    else:
                        print(f"Bag {me.slots_used()}/{me.bag_size} slots, {me.gold} gold")
                        for name, qty in sorted(me.bag.items()):
                            print(f"  {qty:>4} x {name}")
                    for when, item, reason in connection.item_failures[-3:]:
                        print(f"  refused: {reason} (ground item {item})")
                elif parts[0].casefold() == "pick" and len(parts) == 2:
                    ok = connection.pick_up(int(parts[1], 0))
                    print("Pick-up requested." if ok else "Too far: move next to it first (700 units).")
                elif parts[0].casefold() == "skills":
                    levels = connection.skill_levels()
                    if not levels:
                        print("No skills known yet.")
                    for sid, lv in sorted(levels.items()):
                        k = connection.skills.get(sid)
                        kind = f"{k.kind}{'' if k.usable else ', not used by bots'}" if k else "not in skillinfo.txt"
                        ready = "ready" if connection.skill_ready(sid) else "not ready"
                        print(f"  {sid:>4} {k.name if k else '?':24} Lv{lv}  {connection.skill_cost(sid)} SP  {kind}  {ready}")
                elif parts[0].casefold() == "cast" and len(parts) >= 2:
                    target = int(parts[2], 0) if len(parts) == 3 else None
                    ok = connection.cast(parts[1], target)
                    print("Cast sent." if ok else "Not ready: unknown skill, not enough SP, or cooling down.")
                elif parts[0].casefold() == "use" and len(parts) >= 2:
                    ok = connection.use_item(command.split(maxsplit=1)[1])
                    print("Used." if ok else "That item is not in the bag.")
                elif parts[0].casefold() == "party":
                    print(", ".join(connection.party_roster()) or "Not in a party.")
                    for line in connection.team_events[-5:]:
                        print("  " + line)
                elif parts[0].casefold() == "leave":
                    connection.leave_party()
                elif parts[0].casefold() == "say" and len(parts) >= 2:
                    connection.say("say", command[4:])
                else:
                    print("Use: list | attack <id> | move <x> <y> | pick <id> | bag | skills | cast <skill> [id]"
                          " | use <item> | invite <name> | accept | party | leave | say <text> | quit")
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

