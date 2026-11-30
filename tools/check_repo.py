"""Repository checks shared by the owner, Claude and ChatGPT (also run by GitHub Actions).

    python tools/check_repo.py                       # numbering, registry, secrets, local files
    python tools/check_repo.py --source PATH --rev PIN
                                                     # also: patches stack on the pinned source

The patch-stack check applies every patch in order to a temporary index, so it never
touches a working tree. PATH can be a full, sparse, bare or blobless clone of the
Mothanna source; PIN defaults to the submodule commit recorded in this repository.
Exit code 0 means every check passed.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATCH_DIR = ROOT / "builds" / "go-live" / "patches"
REGISTRY = ROOT / "COORDINATION.md"
MOTHANNA = "vendor/candidate-sources/mothannakhzaleh-talesofpirate-dx9"

PATCH_NAME = re.compile(r"^(\d{3})-[a-z0-9][a-z0-9-]*\.patch$")

# Strings that are secrets wherever they appear.
SECRET_PATTERNS = {
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    "GitHub token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{40,}"),
    "AWS key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "API key": re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"),
}
# In config-like files, a password value must be a placeholder.
CONFIG_SUFFIXES = {".cfg", ".ini", ".toml", ".sql", ".template", ".conf", ".txt", ".json", ".yaml", ".yml"}
PASSWORD_LINE = re.compile(r"(?i)\b(?:pass(?:word)?|pwd|db_pass)\b\s*[=:]\s*['\"]?([^'\"\s,;]*)")
PLACEHOLDER = re.compile(r"^(?:|__SET_[A-Z0-9_]+__|\$\([A-Za-z0-9_]+\)|CHANGE_ME|<[^>]*>|\.\.\.)$")
# Files that hold real accounts or runtime settings and must stay local.
LOCAL_ONLY = [re.compile(p) for p in (
    r"^bots/bots\.toml$", r"^bots/party\.toml$", r"^bots/bot-accounts\.toml$", r"^bots/world\.toml$", r"^bots/bot-data/", r"(^|/)\.env$",
    r"^builds/go-live/setup/config/[^/]+\.cfg$",          # real configs; templates end in .template
    r"\.(?:pem|key|pfx|p12)$",
)]


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True)
    return [p for p in out.stdout.decode().split("\0") if p]


def check_patches(errors: list[str]) -> list[Path]:
    patches = sorted(PATCH_DIR.glob("*.patch"))
    seen: dict[str, str] = {}
    for p in patches:
        m = PATCH_NAME.match(p.name)
        if not m:
            errors.append(f"patch name {p.name!r} must look like 004-short-name.patch")
            continue
        if m.group(1) in seen:
            errors.append(f"patch number {m.group(1)} is used twice: {seen[m.group(1)]} and {p.name}")
        seen[m.group(1)] = p.name
    registry = REGISTRY.read_text(encoding="utf-8") if REGISTRY.is_file() else ""
    if not registry:
        errors.append("COORDINATION.md is missing")
    listed = set(re.findall(r"`(\d{3}-[a-z0-9-]+\.patch)`", registry))
    for p in patches:
        if p.name not in listed:
            errors.append(f"{p.name} is not in the patch register in COORDINATION.md")
    for name in sorted(listed - {p.name for p in patches}):
        if f"`{name}` | retired" not in registry and f"`{name}` | reserved" not in registry:
            errors.append(f"COORDINATION.md lists {name}, but the file does not exist "
                          "(mark it reserved or retired)")
    return patches


def check_secrets(files: list[str], errors: list[str]) -> None:
    for rel in files:
        for rule in LOCAL_ONLY:
            if rule.search(rel):
                errors.append(f"{rel} must stay local (it is ignored for a reason); remove it from git")
        path = ROOT / rel
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="strict")
        except (UnicodeDecodeError, OSError):
            continue  # binary or non-UTF-8 data tables
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"{rel}: looks like a {label}")
        if path.suffix.lower() in CONFIG_SUFFIXES or rel.endswith(".template"):
            for n, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith(("#", "--", "//", ";")):
                    continue
                m = PASSWORD_LINE.search(line)
                if m and not PLACEHOLDER.match(m.group(1)):
                    errors.append(f"{rel}:{n}: password value is not a placeholder "
                                  "(use __SET_NAME__ or $(Name))")


def check_stack(source: Path, rev: str | None, patches: list[Path], errors: list[str]) -> None:
    if rev is None:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "HEAD", MOTHANNA],
                             capture_output=True, text=True, check=True).stdout.split()
        rev = out[2] if len(out) >= 3 else None
    if not rev:
        errors.append("could not find the pinned Mothanna commit")
        return
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        git = ["git", "-C", str(source)]
        r = subprocess.run(git + ["read-tree", rev], env=env, capture_output=True, text=True)
        if r.returncode:
            errors.append(f"pinned commit {rev[:12]} is not in {source}: {r.stderr.strip()}")
            return
        for p in patches:
            r = subprocess.run(git + ["apply", "--cached", str(p)], env=env, capture_output=True, text=True)
            if r.returncode:
                errors.append(f"{p.name} does not apply on top of the earlier patches: "
                              f"{r.stderr.strip().splitlines()[0] if r.stderr.strip() else 'failed'}")
                return
            print(f"  applied {p.name}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, help="a clone of the Mothanna source, for the patch-stack check")
    ap.add_argument("--rev", help="commit to apply the patches to (default: this repo's submodule pin)")
    args = ap.parse_args()
    errors: list[str] = []
    patches = check_patches(errors)
    check_secrets(tracked_files(), errors)
    if args.source:
        check_stack(args.source, args.rev, patches, errors)
    for e in errors:
        print(f"FAIL {e}")
    if errors:
        return 1
    print(f"OK: {len(patches)} patches registered and numbered once; no secrets or local-only files"
          + ("; patches stack on the pinned source" if args.source else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
