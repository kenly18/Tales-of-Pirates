"""Reads bots.toml and checks it against the game's rules before anything starts."""
from __future__ import annotations

import tomllib
from collections import Counter
from pathlib import Path

from .catalog import check_character

TRAITS = ("caution", "aggression", "sociability", "greed", "loyalty")


class ConfigError(ValueError):
    pass


def load(path: Path) -> dict:
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    problems = []
    people = [cfg.get("you", {})] + cfg.get("bot", [])
    names = Counter(p.get("name") for p in people)
    for p in people:
        who = p.get("name", "?")
        if names[who] > 1:
            problems.append(f"{who}: the name is used twice")
        path = p.get("path", [])
        if not isinstance(path, list) or not 1 <= len(path) <= 2:
            problems.append(f"{who}: path must list one or two classes, like [\"Herbalist\", \"Cleric\"]")
            continue
        issue = check_character(p.get("model", ""), path)
        if issue:
            problems.append(f"{who}: {issue}")
        for trait in TRAITS:
            v = p.get(trait, 0.5)
            if not isinstance(v, (int, float)) or not 0 <= v <= 1:
                problems.append(f"{who}: {trait} must be between 0 and 1")
    if cfg.get("brain", {}).get("kind", "rules") not in ("rules", "ollama"):
        problems.append("brain kind must be rules or ollama")
    if not 2 <= cfg.get("game", {}).get("max_party_size", 5) <= 20:
        problems.append("max_party_size must be between 2 and 20")
    if problems:
        raise ConfigError("bots.toml has problems:\n  - " + "\n  - ".join(problems))
    return cfg
