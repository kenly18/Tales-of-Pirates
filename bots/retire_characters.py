"""Delete the old characters on the world's accounts, so each account holds only the character
the world config names (owner 2026-12-10: "delete all the bots and make a new pair for the 50s").

    python retire_characters.py world-50.toml --secrets bot-accounts.toml          # list only
    python retire_characters.py world-50.toml --secrets bot-accounts.toml --yes    # delete

For every [[bot]] in the config it logs in to that account, stays at character selection and
deletes every character whose name is not that bot's `character`. Nothing is deleted without
--yes. The world must be stopped first (the server refuses to delete a character in the game).
The game moves a deleted character to its backup table (GroupServer TP_DELCHA BackupRow), so a
mistake can still be undone from the database. The new characters are made by the world itself
the next time it starts with --create-missing (Start-World-50.bat passes it).
"""
from __future__ import annotations

import argparse
import getpass
import sys
import time
import tomllib
from pathlib import Path

from run_party import LOGIN_SPACING, load_secrets
from topbots.adapter_top import GATE_PORT, RETRYABLE_LOGIN_CODES, LoginRejected, TopConnection

LOGIN_TRIES = 4
RETRY_WAIT = 20.0


def plan(cfg: dict) -> list[tuple[str, str]]:
    """(account, character to keep) for each bot in the config."""
    return [(str(b["account"]), str(b["character"])) for b in cfg.get("bot", [])]


def doomed(slots: list[dict], keep: str) -> list[str]:
    """Names on an account that are not the character to keep."""
    return [s["name"] for s in slots if s["name"].casefold() != keep.casefold()]


def connect(host, port, account, password, pin, out=print):
    for attempt in range(1, LOGIN_TRIES + 1):
        try:
            return TopConnection(host, port, account, password, None, pin=pin)
        except LoginRejected as exc:
            if exc.code not in RETRYABLE_LOGIN_CODES or attempt == LOGIN_TRIES:
                raise
            out(f"  {account}: still online on the server; waiting {RETRY_WAIT:.0f}s "
                f"(is the world stopped?)")
            time.sleep(RETRY_WAIT)
    raise RuntimeError("unreachable")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("config", type=Path)
    ap.add_argument("--secrets", type=Path, required=True)
    ap.add_argument("--yes", action="store_true", help="really delete (otherwise only list)")
    args = ap.parse_args(argv)

    cfg = tomllib.loads(args.config.read_text(encoding="utf-8"))
    server = cfg.get("server", {})
    host, port = server.get("host", "127.0.0.1"), int(server.get("port", GATE_PORT))
    saved, saved_pin = load_secrets(args.secrets)
    pairs = plan(cfg)
    missing = [a for a, _ in pairs if a not in saved]
    if missing:
        raise SystemExit(f"no password in {args.secrets} for: {', '.join(missing)}")
    pin = saved_pin or getpass.getpass("Secondary password (PIN) of the bot accounts: ")

    print(("Deleting" if args.yes else "Would delete (run again with --yes to do it)")
          + f" the old characters on {len(pairs)} accounts.")
    deleted = failed = 0
    for account, keep in pairs:
        try:
            conn = connect(host, port, account, saved[account], pin)
        except Exception as exc:                     # noqa: BLE001 - report and go on
            print(f"  {account}: could not log in: {exc}")
            failed += 1
            continue
        try:
            names = doomed(conn.character_slots, keep)
            have = "has " + keep if len(names) < len(conn.character_slots) else f"{keep} will be created"
            if not names:
                print(f"  {account}: nothing to delete ({have})")
            for name in names:
                if not args.yes:
                    print(f"  {account}: {name}  ({have})")
                    continue
                try:
                    conn.delete_character(name, pin)
                    print(f"  {account}: deleted {name}")
                    deleted += 1
                except Exception as exc:             # noqa: BLE001
                    print(f"  {account}: {exc}")
                    failed += 1
        finally:
            conn.logout()
        time.sleep(LOGIN_SPACING)
    if args.yes:
        print(f"Done: {deleted} deleted, {failed} problems.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
