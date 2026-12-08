"""Shared observations and bounded combat actions for GameConnection implementations.

The same feature encoder accepts SimConnection and the live TopConnection. This
module never logs in or starts a live bot; live actions remain under Rule 0.
"""
from __future__ import annotations

import math

import numpy as np

from topbots.knowledge import BODIES, JOB_IDS

FEATURES = (
    "hp_fraction", "sp_fraction", "level_fraction", "xp_fraction", "bag_free_fraction",
    "health_potions_fraction", "nearest_monster_distance", "nearest_monster_hp",
    "nearest_monster_level_gap", "nearby_monster_count", "threat_count",
    "nearest_loot_distance", "promotion_available", "usable_chest", "usable_book",
)
ACTIONS = ("wait", "attack", "approach", "heal", "loot", "retreat")
VIEW_RADIUS = 100.0  # simulator units; live adapter uses a different scale


def _fraction(value, total):
    return min(1.0, max(0.0, float(value) / max(1.0, float(total))))


def _distance(me, other):
    return math.hypot(float(me.x) - float(other.x), float(me.y) - float(other.y))


def _bag_ids(conn, me):
    ids = getattr(me, "bag_ids", None)
    return ids if isinstance(ids, dict) else {}


def progress_flags(conn, knowledge):
    """Source-backed class/chest/book facts; external guides cannot override these."""
    if knowledge is None:
        return (0.0, 0.0, 0.0)
    me = conn.me()
    job = JOB_IDS.get(str(me.job).casefold())
    body = next((number for number, name in BODIES.items()
                 if name.casefold() == str(me.model).casefold()), None)
    if job is None or body is None:
        return (0.0, 0.0, 0.0)
    bag = _bag_ids(conn, me)
    known_fn = getattr(conn, "skill_levels", None)
    known = known_fn() if callable(known_fn) else {}
    promotion = float(any(p.min_level <= me.level for p in knowledge.classes_for(body, job)))
    chest = float(any(count > 0 and knowledge.chest_openable(item, job, me.level, me.bag_free())[0]
                      for item, count in bag.items() if item in knowledge.chests))
    book = float(any(count > 0 and knowledge.book_usable(item, job, me.level, known)[0]
                     for item, count in bag.items() if item in knowledge.books))
    return promotion, chest, book


def observe(conn, knowledge=None, radius=VIEW_RADIUS):
    me = conn.me()
    nearby = conn.nearby(radius)
    mobs = sorted((e for e in nearby if e.kind == "monster" and e.hp > 0
                   and e.level <= me.level + 3), key=lambda e: (_distance(me, e), e.id))
    loot = sorted((e for e in nearby if e.kind == "item"
                   and e.owner_id in (None, me.id)), key=lambda e: (_distance(me, e), e.id))
    target = mobs[0] if mobs else None
    drop = loot[0] if loot else None
    potions = sum(int(n) for name, n in getattr(me, "bag", {}).items() if "health" in str(name).lower())
    if not potions:
        potions = sum(int(n) for item, n in _bag_ids(conn, me).items() if item in (1847, 10000))
    flags = progress_flags(conn, knowledge)
    values = (
        _fraction(me.hp, me.max_hp), _fraction(me.sp, me.max_sp), _fraction(me.level, 100),
        _fraction(me.xp, me.xp_next), _fraction(me.bag_free(), me.bag_size),
        _fraction(potions, 20), _fraction(_distance(me, target), radius) if target else 1.0,
        _fraction(target.hp, target.max_hp) if target else 0.0,
        min(1.0, max(0.0, (target.level - me.level + 10) / 20)) if target else 0.0,
        _fraction(len(mobs), 10), _fraction(sum(e.target_id == me.id for e in mobs), 5),
        _fraction(_distance(me, drop), radius) if drop else 1.0, *flags,
    )
    return np.asarray(values, dtype=np.float32), target, drop


def apply_action(conn, action, target, drop):
    """One small action; selection uses the observed, level-filtered target only."""
    me = conn.me()
    if me.dead:
        return False
    if action == 0:
        return True
    if action == 1 and target is not None:
        conn.attack(target.id)
        return True
    if action == 2 and target is not None:
        return bool(conn.move_to(target.x, target.y) is not False)
    if action == 3 and me.hp < me.max_hp:
        bag = getattr(me, "bag", {})
        item = "Health Potion" if bag.get("Health Potion", 0) else None
        if item is None:
            ids = _bag_ids(conn, me)
            item = next((i for i in (10000, 1847) if ids.get(i, 0)), None)
        return bool(item is not None and conn.use_item(item))
    if action == 4 and drop is not None:
        conn.pick_up(drop.id)
        return True
    if action == 5:
        conn.go_to_town()
        return True
    return False
