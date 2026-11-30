"""Create the bot accounts listed in a party file on the local Go-Live SQL Server.

    python make_bot_accounts.py party.toml                    # show what would be created
    python make_bot_accounts.py party.toml --apply            # create them (asks passwords)
    python make_bot_accounts.py party.toml --apply --same-password

Each account is created with GM level 0 (an ordinary player), using
builds/go-live/setup/sql/05-create-bot-account.sql.template through `sqlcmd` with
Windows sign-in (-E). Accounts that already exist are left unchanged. Passwords are
asked with a hidden prompt; only their BLAKE2s hash (what the game client sends) goes to
the database, and nothing is written to disk.

Characters are not made here: the first `run_party.py --create-missing` run creates
them in game, the same way the client does, and sets each account's secondary password.
"""
from __future__ import annotations

import argparse
import getpass
import shutil
import subprocess
import sys
from pathlib import Path

import tomllib

from run_party import load, load_secrets
from topbots.adapter_top import password_digest

_HERE = Path(__file__).resolve().parent
TEMPLATE = next((p for p in (_HERE / "sql" / "05-create-bot-account.sql.template",
                             _HERE.parent / "builds" / "go-live" / "setup" / "sql" / "05-create-bot-account.sql.template")
                 if p.exists()), _HERE / "sql" / "05-create-bot-account.sql.template")


def valid_account(name: str) -> bool:
    return 1 <= len(name) <= 16 and name.isascii() and name.isalnum()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("party_file", type=Path, help="a world.toml or party.toml")
    ap.add_argument("--apply", action="store_true", help="create the accounts (default: only list them)")
    ap.add_argument("--same-password", action="store_true", help="one password for every bot account")
    ap.add_argument("--secrets", type=Path, help="local passwords file (same as run_party.py --secrets)")
    ap.add_argument("--server", default=r".\SQLEXPRESS", help=r"SQL Server instance (default .\SQLEXPRESS)")
    args = ap.parse_args()
    raw = tomllib.loads(args.party_file.read_text(encoding="utf-8"))
    if raw.get("bot"):                          # a world file (run_world.py): [[bot]] entries
        accounts = [b["account"] for b in raw["bot"]]
    else:                                       # a party file (run_party.py): [[member]] entries
        accounts = [m["account"] for m in load(args.party_file)["member"]]
    bad = [a for a in accounts if not valid_account(a)]
    if bad:
        raise SystemExit(f"account names must be 1-16 letters or digits: {', '.join(bad)}")
    if len(set(a.casefold() for a in accounts)) != len(accounts):
        raise SystemExit("each member needs its own account (one login per account)")
    print(f"Bot accounts (GM level 0) on {args.server}: {', '.join(accounts)}")
    if not args.apply:
        print("Nothing changed. Run again with --apply to create them.")
        return 0
    sqlcmd = shutil.which("sqlcmd")
    if sqlcmd is None:
        raise SystemExit("sqlcmd was not found; install the SQL Server command-line tools or run "
                         f"{TEMPLATE.name} from SQL Server Management Studio")
    saved = load_secrets(args.secrets)[0] if args.secrets else {}
    needs_prompt = any(a not in saved for a in accounts)
    shared = getpass.getpass("Password for all bot accounts: ") if args.same_password and needs_prompt else None
    failures = 0
    for account in accounts:
        pw = saved.get(account)
        if pw is None:
            pw = shared if shared is not None else getpass.getpass(f"Password for {account}: ")
        if not pw:
            print(f"{account}: skipped (empty password)")
            continue
        digest = password_digest(pw)
        pw = ""
        result = subprocess.run([sqlcmd, "-S", args.server, "-E", "-b", "-i", str(TEMPLATE),
                                 "-v", f"AccountName={account}", f"PasswordHash={digest}"],
                                capture_output=True, text=True)
        message = (result.stdout + result.stderr).strip().splitlines()
        print(f"{account}: {message[-1] if message else 'done'}")
        failures += result.returncode != 0
    shared = ""
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
