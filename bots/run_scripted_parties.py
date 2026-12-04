"""Start the configured scripted parties with one shared login rate limiter."""
from __future__ import annotations

import argparse
import os
import re
import socket
import subprocess
import sys
import time
import tomllib
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import run_scripted_party as party_runner

MAX_IP_LOGIN = 500


def profiles_in(root: Path) -> list[Path]:
    return sorted(
        (p for p in root.glob("party*.toml")
         if re.fullmatch(r"party(?:\d+)?\.toml", p.name, flags=re.IGNORECASE)),
        key=lambda p: (0 if p.stem.casefold() == "party" else int(p.stem[5:])),
    )


def preflight(root: Path, profiles: list[Path], secrets_path: Path) -> list[tuple[Path, dict]]:
    if not secrets_path.is_file():
        raise SystemExit(f"Missing local credentials file: {secrets_path}")
    credentials, _pin = party_runner.load_secrets(secrets_path)
    loaded: list[tuple[Path, dict]] = []
    accounts: set[str] = set()
    characters: set[str] = set()
    endpoints: set[tuple[str, int]] = set()
    total = 0
    for path in profiles:
        cfg = party_runner.load(path)
        server = cfg.get("server", {})
        resource_dir = Path(server.get("resource_dir", ""))
        if not resource_dir.is_dir():
            raise SystemExit(f"{path.name}: resource_dir does not exist: {resource_dir}")
        expected = {"iteminfo.txt", "skillinfo.txt", "monsterlist.txt"}
        present = {p.name.casefold() for p in resource_dir.iterdir()}
        missing = sorted(expected - present)
        if missing:
            raise SystemExit(f"{path.name}: missing resource tables: {', '.join(missing)}")
        host, port = str(server.get("host", "127.0.0.1")), int(server.get("port", party_runner.GATE_PORT))
        endpoints.add((host, port))
        for member in cfg["member"]:
            account = str(member["account"])
            character = str(member["character"])
            if account not in credentials:
                raise SystemExit(f"{path.name}: no local password is configured for {account}")
            if account.casefold() in accounts:
                raise SystemExit(f"Account {account} appears in more than one party profile")
            if character.casefold() in characters:
                raise SystemExit(f"Character {character} appears in more than one party profile")
            try:
                party_runner.new_character_look(character, member.get("body"), member.get("birth"))
            except ValueError as exc:
                raise SystemExit(f"{path.name}: {exc}") from exc
            accounts.add(account.casefold())
            characters.add(character.casefold())
            total += 1
        loaded.append((path, cfg))
    if total > MAX_IP_LOGIN:
        raise SystemExit(f"Configured {total} characters but the current per-IP cap is {MAX_IP_LOGIN}")
    if total == MAX_IP_LOGIN:
        print("Note: 500 bots fill the configured per-IP login limit; keep the player client logged out during this run.")
    # Open each configured GateServer at most once during preflight, with spacing.
    for index, (host, port) in enumerate(sorted(endpoints)):
        try:
            with socket.create_connection((host, port), timeout=5):
                print(f"GateServer answers at {host}:{port}")
        except OSError as exc:
            raise SystemExit(f"GateServer at {host}:{port} is not reachable: {exc}") from exc
        if index + 1 < len(endpoints):
            time.sleep(party_runner.LOGIN_SPACING)
    print(f"Ready: {total} characters across {len(profiles)} scripted parties.")
    return loaded


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--minutes", type=float, default=0,
                    help="run duration in minutes; 0 keeps parties online until stopped (default)")
    ap.add_argument("--root", type=Path, default=ROOT,
                    help="directory containing party*.toml profiles")
    ap.add_argument("--secrets", type=Path, default=ROOT / "bot-accounts.toml",
                    help="local credentials file (git-ignored)")
    ap.add_argument("--stop", action="store_true", help="ask all parties in this profile directory to log out")
    args = ap.parse_args()
    stop_path = args.root.resolve() / "bot-data" / "STOP-SCRIPTED"
    if args.stop:
        stop_path.parent.mkdir(parents=True, exist_ok=True)
        stop_path.write_text("stop", encoding="utf-8")
        print("All parties using these profiles have been asked to log out.")
        return 0
    if args.minutes < 0:
        ap.error("--minutes cannot be negative")
    root = args.root.resolve()
    profiles = profiles_in(root)
    if not profiles:
        raise SystemExit("No party profiles found; expected party.toml, party2.toml, and so on")
    secrets_path = args.secrets.resolve()
    runner_path = ROOT / "run_scripted_party.py"
    stop_path = root / "bot-data" / "STOP-SCRIPTED"
    # The OS releases the lock if the supervisor exits unexpectedly.
    import socket as local_socket
    import zlib
    port = 51000 + zlib.crc32(str(root).casefold().encode()) % 10000
    guard = local_socket.socket()
    try:
        guard.bind(("127.0.0.1", port))
    except OSError as exc:
        guard.close()
        raise SystemExit(f"Fleet already active or local control port {port} unavailable: {exc}")
    stop_path.unlink(missing_ok=True)
    loaded = preflight(root, profiles, secrets_path)

    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    logs_dir = root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    summary_path = logs_dir / f"scripted-{stamp}-summary.txt"
    records: list[tuple[Path, Path, subprocess.Popen]] = []
    log_streams = []
    try:
        with summary_path.open("w", encoding="utf-8", newline="\n") as summary:
            summary.write(f"Started: {datetime.now().astimezone().isoformat(timespec='seconds')}\n")
            summary.write(f"Profiles: {len(loaded)}\nCharacters: {sum(len(cfg['member']) for _, cfg in loaded)}\n")
            duration = f"{args.minutes:g} minutes" if args.minutes else "until manually stopped"
            summary.write(f"Duration per party: {duration}\n\n")
            for profile, cfg in loaded:
                if stop_path.exists():
                    break
                log_path = logs_dir / f"scripted-{stamp}-{profile.stem}.log"
                log_stream = log_path.open("w", encoding="utf-8", newline="\n")
                log_stream.write(
                    f"Launcher opened this log for {profile.name} at "
                    f"{datetime.now().astimezone().isoformat(timespec='seconds')}; "
                    "waiting for child login/activity lines.\n"
                )
                log_stream.flush()
                log_streams.append(log_stream)
                profile_arg = str(profile.resolve())
                args_list = [str(runner_path), profile_arg, "--secrets", str(secrets_path),
                             "--minutes", str(args.minutes), "--create-missing",
                             "--stop-file", str(stop_path)]
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                process = subprocess.Popen(
                    [sys.executable, "-u", *args_list], cwd=root, stdout=log_stream,
                    stderr=subprocess.STDOUT, creationflags=flags,
                )
                records.append((profile, log_path, process))
                summary.write(f"{profile.name}: pid={process.pid}; log={log_path.name}; "
                              f"characters={len(cfg['member'])}\n")
                summary.flush()
                print(f"Started {profile.name}: {len(cfg['member'])} characters; log {log_path.name}")
            duration_note = f"for {args.minutes:g} minutes" if args.minutes else "until stopped"
            print(f"Running {sum(len(cfg['member']) for _, cfg in loaded)} scripted characters "
                  f"{duration_note}. Review {summary_path.name} and the per-party logs.")
            while any(process.poll() is None for _profile, _log, process in records):
                time.sleep(1)
            summary.write("\nExit codes:\n")
            failed = False
            for profile, log_path, process in records:
                code = process.returncode
                summary.write(f"{profile.name}: {code}; log={log_path.name}\n")
                print(f"{profile.name} finished with exit code {code}.")
                failed |= code != 0
            summary.write(f"Finished: {datetime.now().astimezone().isoformat(timespec='seconds')}\n")
        return 1 if failed else 0
    except (KeyboardInterrupt, OSError):
        print("Stop requested; asking all parties to log out cleanly.")
        stop_path.parent.mkdir(parents=True, exist_ok=True)
        stop_path.write_text("stop\n", encoding="utf-8")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and any(p.poll() is None for _, _, p in records):
            time.sleep(0.5)
        for _profile, _log, process in records:
            if process.poll() is None:
                process.terminate()
        return 130
    finally:
        guard.close()
        for stream in log_streams:
            stream.close()
        if stop_path.exists():
            stop_path.unlink()


if __name__ == "__main__":
    raise SystemExit(main())
