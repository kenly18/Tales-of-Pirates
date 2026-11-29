"""Create a non-default local test account for the Go-Live build.

Requires Python 3 and sqlcmd. Run after the AccountServer and GameDB schemas
and SQL logins have been created. The SQLCMD connection uses the current
Windows identity; run this from an account with insert access to both DBs.
"""

from __future__ import annotations

import getpass
import hashlib
import re
import shutil
import subprocess
from pathlib import Path


ACCOUNT_NAME = re.compile(r"[A-Za-z0-9_]{1,16}\Z")


def main() -> int:
    instance = input("SQL Server instance [localhost]: ").strip() or "localhost"
    account_name = input("New account name (1–16 letters, digits, underscore): ").strip()
    if not ACCOUNT_NAME.fullmatch(account_name):
        raise SystemExit("Use 1–16 ASCII letters, digits, or underscores for the account name.")

    password = getpass.getpass("New account password: ")
    confirmation = getpass.getpass("Confirm password: ")
    if not password:
        raise SystemExit("Password cannot be empty.")
    if password != confirmation:
        raise SystemExit("The passwords did not match.")

    sqlcmd = shutil.which("sqlcmd")
    if not sqlcmd:
        raise SystemExit("sqlcmd was not found. Install the SQL Server command-line tools first.")

    script = Path(__file__).resolve().parent / "sql" / "04-create-account.sql.template"
    password_hash = hashlib.blake2s(password.encode("utf-8")).hexdigest().upper()
    command = [
        sqlcmd,
        "-S",
        instance,
        "-E",
        "-b",
        "-v",
        f"AccountName={account_name}",
        f"PasswordHash={password_hash}",
        "-i",
        str(script),
    ]
    subprocess.run(command, check=True)
    print(f"Created account {account_name!r}. The plaintext password was not written to disk.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

