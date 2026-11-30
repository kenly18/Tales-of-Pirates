"""Shared login helpers for the bot runners (secrets, reconnect timing, schedules).

The leader/follow party runner that used to live here no longer runs: Rule 0 (owner,
2026-11-30) says a bot not managed by an AI does not run. `python run_party.py` only prints
that. Use run_world.py, which plays only while an AI manager has checked in.
"""
from __future__ import annotations

import sys
import tomllib
from pathlib import Path

from topbots.adapter_top import (RETRYABLE_LOGIN_CODES, LoginRejected)

MAX_IP_LOGIN = 100  # GateServer.cfg MaxIpLogin in the go-live setup (owner: raised from 5)
# The GateServer's DoS check (ToClient::OnConnect, DDoSProtection = 1) counts connections
# from one IP that arrive less than 1000 ms after the previous one; a few in a row put the
# IP on a blacklist until the GateServer restarts, which would lock out the owner's client
# too. Logins are therefore spaced well apart.
LOGIN_SPACING = 2.0
MAX_RECONNECT_ATTEMPTS = 5
RECONNECT_DELAYS = (5, 10, 20, 40, 60)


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


RULE_0 = """run_party.py no longer runs bots.

Rule 0 (owner, 2026-11-30): a bot that is not managed by an AI is not a bot here, and does
not run. This runner was the leader/follow party: scripted followers, no AI managing them.

Use the world of characters instead, which only plays while an AI manager has checked in:
    Start-World.bat                      (or: python run_world.py world.toml ...)
    python manage.py checkin --by ChatGPT --hours 2
See AGENCY-PLAN.md and COORDINATION.md."""


def main() -> int:
    print(RULE_0, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

