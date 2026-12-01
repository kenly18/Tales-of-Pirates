"""Hunting grounds: the places a player would name ("the Sea Snails west of Argent").

Live finding, 2026-11-30 (Claude's orders-mode test with Bot4Leader): the catalog's hunting
spots are mostly single spawn points (`spawns: 1`), ~5,000-12,000 units apart along a coast.
A hunt pinned to one point found nothing to fight for 3 minutes at a time (0 kills at three
points in a row). Players don't camp one spawn point; they work a stretch of them.

The owner's own play (maniak, watched 2026-11-30 22:46) showed the rest: a player works a
*region* (Balcent Plains: Little Squidy on the beach, Bubble Clams and Grass Tortoises inland),
fights whatever of the right level is in reach, and keeps moving. So a ground joins spawn
points of any monster types within a level band of 3, within `join` units of each other
(single linkage: a chain along a coast stays one ground). The hunt step works the ground's
points in a fixed order (mechanical, BUILD-SPEC M2). Which ground, and which of its monsters
to fight, is the character AI's choice.
"""
from __future__ import annotations

import math

GROUND_JOIN = 12000.0     # world units (tiles x 100), about 30 s on foot; spawn points this close chain together
LEVEL_BAND = 3            # a region holds monsters within 3 levels of each other


def hunting_grounds(catalog, map_name: str, walkable=None, join: float = GROUND_JOIN,
                    band: int = LEVEL_BAND) -> list[dict]:
    """Regions of spawn points, mixed monster types within a level band, chained by distance."""
    if catalog is None:
        return []
    spots = []
    for spot in catalog.spots_for_map(map_name):
        if getattr(spot, "spawn_count", 1) < 1 or getattr(spot, "level", 0) <= 0:
            continue
        if walkable is not None:
            try:
                if not walkable(spot.x, spot.y):
                    continue
            except (TypeError, ValueError):
                continue
        spots.append(spot)
    groups: list[dict] = []
    for spot in sorted(spots, key=lambda s: (s.level, s.x, s.y)):
        def fits(g):
            lo, hi = min(g["lo"], spot.level), max(g["hi"], spot.level)
            return hi - lo <= band and any(math.hypot(px - spot.x, py - spot.y) <= join for px, py in g["points"])
        near = [g for g in groups if fits(g)]
        if not near:
            g = {"lo": spot.level, "hi": spot.level, "points": [], "monsters": {}}
            groups.append(g)
        else:
            g = near[0]
            for other in near[1:]:                  # this point links two regions: merge if the band allows
                if max(g["hi"], other["hi"]) - min(g["lo"], other["lo"]) <= band:
                    g["points"] += other["points"]
                    for k, v in other["monsters"].items():
                        m = g["monsters"].setdefault(k, {"name": k, "level": v["level"], "spawns": 0})
                        m["spawns"] += v["spawns"]
                    g["lo"], g["hi"] = min(g["lo"], other["lo"]), max(g["hi"], other["hi"])
                    groups.remove(other)
        g["points"].append((spot.x, spot.y))
        g["lo"], g["hi"] = min(g["lo"], spot.level), max(g["hi"], spot.level)
        m = g["monsters"].setdefault(spot.monster_name, {"name": spot.monster_name, "level": spot.level, "spawns": 0})
        m["spawns"] += getattr(spot, "spawn_count", 1)
    out = []
    counts: dict[str, int] = {}
    for g in sorted(groups, key=lambda g: (g["lo"], min(g["points"]))):
        monsters = sorted(g["monsters"].values(), key=lambda m: (-m["spawns"], m["name"]))
        main = monsters[0]["name"]
        slug = "".join(ch for ch in main.lower() if ch.isalnum()) or "monster"
        counts[slug] = counts.get(slug, 0) + 1
        cx = sum(p[0] for p in g["points"]) / len(g["points"])
        cy = sum(p[1] for p in g["points"]) / len(g["points"])
        px, py = min(g["points"], key=lambda p: math.hypot(p[0] - cx, p[1] - cy))
        out.append({"key": f"{map_name}:{slug}:g{counts[slug]}", "monster": main,
                    "monsters": monsters, "level": g["hi"], "level_min": g["lo"],
                    "x": float(px), "y": float(py), "spawns": sum(m["spawns"] for m in monsters),
                    "points": [(float(x), float(y)) for x, y in g["points"]]})
    return out


def nearest_point(area: dict, x: float, y: float) -> tuple[float, float]:
    pts = area.get("points") or [(area["x"], area["y"])]
    return min(pts, key=lambda p: math.hypot(p[0] - x, p[1] - y))


def distance_to(area: dict, x: float, y: float) -> float:
    px, py = nearest_point(area, x, y)
    return math.hypot(px - x, py - y)
