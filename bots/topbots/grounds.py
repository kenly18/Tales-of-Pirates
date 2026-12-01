"""Hunting grounds: the places a player would name ("the Sea Snails west of Argent").

Live finding, 2026-11-30 (Claude's orders-mode test with Bot4Leader): the catalog's hunting
spots are mostly single spawn points (`spawns: 1`), ~5,000-12,000 units apart along a coast.
A hunt pinned to one point found nothing to fight for 3 minutes at a time (0 kills at three
points in a row). Players don't camp one spawn point; they work a stretch of them.

A ground joins the spawn points of one monster type that are within `join` units of each
other (single linkage: a chain along a coast stays one ground). The hunt step works the
ground's points in a fixed order (mechanical, BUILD-SPEC M2). Which ground and which monster
is the character AI's choice.
"""
from __future__ import annotations

import math

GROUND_JOIN = 12000.0     # world units (tiles x 100), about 30 s on foot; spawn points this close chain together


def hunting_grounds(catalog, map_name: str, walkable=None, join: float = GROUND_JOIN) -> list[dict]:
    if catalog is None:
        return []
    spots = []
    for spot in catalog.spots_for_map(map_name):
        if getattr(spot, "spawn_count", 1) < 1:
            continue
        if walkable is not None:
            try:
                if not walkable(spot.x, spot.y):
                    continue
            except (TypeError, ValueError):
                continue
        spots.append(spot)
    groups: list[dict] = []
    for spot in sorted(spots, key=lambda s: (s.monster_name, s.x, s.y)):
        near = [g for g in groups if g["monster"] == spot.monster_name and any(
            math.hypot(px - spot.x, py - spot.y) <= join for px, py in g["points"])]
        if not near:
            groups.append({"monster": spot.monster_name, "level": spot.level, "points": [(spot.x, spot.y)],
                           "spawns": getattr(spot, "spawn_count", 1)})
            continue
        g = near[0]
        for other in near[1:]:                      # this point links two chains: merge them
            g["points"] += other["points"]
            g["spawns"] += other["spawns"]
            groups.remove(other)
        g["points"].append((spot.x, spot.y))
        g["spawns"] += getattr(spot, "spawn_count", 1)
    out = []
    counts: dict[str, int] = {}
    for g in sorted(groups, key=lambda g: (g["monster"], min(g["points"]))):
        slug = "".join(ch for ch in g["monster"].lower() if ch.isalnum()) or "monster"
        counts[slug] = counts.get(slug, 0) + 1
        cx = sum(p[0] for p in g["points"]) / len(g["points"])
        cy = sum(p[1] for p in g["points"]) / len(g["points"])
        px, py = min(g["points"], key=lambda p: math.hypot(p[0] - cx, p[1] - cy))
        out.append({"key": f"{map_name}:{slug}:g{counts[slug]}", "monster": g["monster"], "level": g["level"],
                    "x": float(px), "y": float(py), "spawns": g["spawns"],
                    "points": [(float(x), float(y)) for x, y in g["points"]]})
    return out


def nearest_point(area: dict, x: float, y: float) -> tuple[float, float]:
    pts = area.get("points") or [(area["x"], area["y"])]
    return min(pts, key=lambda p: math.hypot(p[0] - x, p[1] - y))


def distance_to(area: dict, x: float, y: float) -> float:
    px, py = nearest_point(area, x, y)
    return math.hypot(px - x, py - y)
