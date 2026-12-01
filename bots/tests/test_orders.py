"""Orders: the character AI's decisions, validated field by field (AI-BOT-BUILD-SPEC 3, WP-2.1)."""
import ast
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from topbots.orders import RULE_KEYS, Context, ThinkQueue, validate  # noqa: E402

AREAS = [{"key": "garner:seasnail:1", "monster": "Sea Snail", "level": 5, "x": 1000, "y": 1000},
         {"key": "garner:oyster:4", "monster": "Oyster", "level": 13, "x": 5000, "y": 5000}]
RULES = {"safety": {"retreat_hp": 40, "after_safety": "hold_and_ask"},
         "heal_items": [{"item_id": 1848, "at_hp": 55, "in_fight": True}],
         "rest": {"below_hp": 45, "until_hp": 85}, "when_attacked": "fight_back",
         "invites": {"accept_from": ["Bot3Leader"], "others": "decline"}, "loot": "own_kills",
         "combat": {"skills": [475]}, "on_death": "revive_town", "gold_reserve": 100}


def ctx(**kw):
    base = dict(name="Bot3Cleric", areas=AREAS, restores={1847: 20, 1848: 80, 1849: 180}, level=8,
                skills={25, 475}, bag={1848: 5, 6050: 1})
    base.update(kw)
    return Context(**base)


def order(**kw):
    o = {"schema": 1, "character": "Bot3Cleric", "by": "chatgpt", "mode": "replace",
         "reflection": "Snails are my level; I heal with Bread.", "think_again": {"after_minutes": 15},
         "rules": dict(RULES),
         "queue": [{"do": "travel", "args": {"to": "garner:seasnail:1"}, "why": "my level"},
                   {"do": "hunt", "args": {"area": "garner:seasnail:1", "targets": ["Sea Snail"]},
                    "until": {"minutes": 20, "kills": 30}, "why": "xp"},
                   {"do": "return_town", "args": {"via": "walk"}, "why": "sell later"}]}
    o.update(kw)
    return o


class OrderValidationTests(unittest.TestCase):
    def test_a_good_order_is_accepted_whole(self):
        o, refused = validate(order(), ctx())
        self.assertEqual(refused, [])
        self.assertEqual([s["id"] for s in o.queue], ["s1", "s2", "s3"])
        self.assertEqual(set(o.rules), set(RULE_KEYS))

    def test_first_order_must_set_every_rule(self):
        rules = dict(RULES)
        del rules["invites"]
        o, refused = validate(order(rules=rules), ctx())
        self.assertIsNone(o)
        self.assertIn("first order", refused[-1]["why"])
        o, refused = validate(order(rules={"loot": "all"}), ctx(has_rules=True))
        self.assertIsNotNone(o)                                  # later orders change what they name

    def test_hunt_targets_must_spawn_in_the_area_and_respect_levels(self):
        bad = order(queue=[{"do": "hunt", "args": {"area": "garner:seasnail:1", "targets": ["Oyster"]},
                            "until": {"minutes": 10}, "why": "x"}])
        o, refused = validate(bad, ctx())
        self.assertIsNone(o)                                     # first step of a replace order
        self.assertTrue(any("don't spawn" in r["why"] for r in refused))
        high = order(queue=[{"do": "hunt", "args": {"area": "garner:oyster:4", "targets": ["Oyster"]},
                             "until": {"minutes": 10}, "why": "x"}])
        o, refused = validate(high, ctx())
        self.assertTrue(any("above the weakest" in r["why"] for r in refused))

    def test_hunt_and_idle_need_a_minutes_cap(self):
        o, refused = validate(order(queue=[{"do": "hunt", "args": {"area": "garner:seasnail:1",
                                            "targets": ["Sea Snail"]}, "until": {"kills": 5}, "why": "x"}]),
                              ctx())
        self.assertIsNone(o)
        self.assertTrue(any("minutes cap" in r["why"] for r in refused))

    def test_use_needs_the_bag_and_counts_down(self):
        q = [{"do": "use_item", "args": {"item_id": 6050}, "why": "learn Newbie Strike"},
             {"do": "use_item", "args": {"item_id": 6050}, "why": "again?"}]
        o, refused = validate(order(queue=q), ctx())
        self.assertEqual(len(o.queue), 1)                        # only one book in the bag
        self.assertIn("not enough", refused[0]["why"])

    def test_heal_item_needs_a_restore_row_cake_is_verified(self):
        rules = dict(RULES, heal_items=[{"item_id": 1849, "at_hp": 50, "in_fight": True}])
        o, refused = validate(order(rules=rules), ctx())
        self.assertEqual(refused, [])                            # Cake: 180 HP (variable.lua 360)
        rules = dict(RULES, heal_items=[{"item_id": 9999, "at_hp": 50}])
        o, refused = validate(order(rules=rules), ctx())
        self.assertIsNone(o)
        self.assertIn("restore table", refused[0]["why"])

    def test_buy_and_sit_are_refused_until_verified(self):
        q = [{"do": "buy", "args": {"npc": "x", "item_id": 1849, "count": 5, "max_gold": 900}, "why": "cakes"}]
        o, refused = validate(order(queue=q), ctx())
        self.assertIsNone(o)
        self.assertIn("not built yet", refused[0]["why"])
        rules = dict(RULES, rest={"below_hp": 40, "until_hp": 90, "sit": True})
        o, refused = validate(order(rules=rules), ctx())
        self.assertTrue(any("unverified: sitting" in r["why"] for r in refused))

    def test_safety_line_bounds(self):
        rules = dict(RULES, safety={"retreat_hp": 10})
        o, refused = validate(order(rules=rules), ctx())
        self.assertIsNone(o)
        self.assertIn("20 and 60", refused[0]["why"])

    def test_non_finite_numbers_are_refused(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                o, refused = validate(order(rules=dict(RULES, gold_reserve=value)), ctx())
                self.assertIsNone(o)
                self.assertTrue(any(r["path"] == "rules.gold_reserve" for r in refused))

    def test_malformed_skill_ids_are_refused_without_raising(self):
        rules = dict(RULES, combat={"skills": ["not-an-id"]})
        o, refused = validate(order(rules=rules), ctx())
        self.assertIsNone(o)
        self.assertTrue(any(r["path"] == "rules.combat.skills" for r in refused))

    def test_coordinate_travel_requires_current_map(self):
        raw = order(queue=[{"do": "travel", "args": {"to": {"map": "dark", "x": 100, "y": 200}},
                            "why": "test map guard"}])
        o, refused = validate(raw, ctx(map_name="garner"))
        self.assertIsNone(o)
        self.assertTrue(any(r["path"] == "queue[0].args.to.map" for r in refused))

    def test_every_step_needs_a_reason(self):
        q = [{"do": "idle", "until": {"minutes": 5}}]
        o, refused = validate(order(queue=q), ctx())
        self.assertIsNone(o)
        self.assertIn("reason", refused[0]["why"])

    def test_resume_needs_a_suspended_order(self):
        o, refused = validate(order(mode="resume", queue=[]), ctx())
        self.assertIsNone(o)
        o, refused = validate(order(mode="resume", queue=[]), ctx(has_suspended=True, has_rules=True))
        self.assertIsNotNone(o)


class ThinkQueueTests(unittest.TestCase):
    def test_one_open_request_per_character_highest_priority(self):
        q = ThinkQueue(None)
        q.request("A", "queue_low", 0.0)
        q.request("A", "death", 1.0)
        self.assertEqual(len(q.open), 1)
        self.assertEqual(q.open["A"]["priority"], 1)
        self.assertEqual(q.open["A"]["reasons"], ["queue_low", "death"])
        rid, latency = q.answered("A", "order-1", 31.0)
        self.assertEqual(latency, 31.0)
        self.assertNotIn("A", q.open)


class NoChoiceRandomnessTests(unittest.TestCase):
    def test_live_path_uses_random_only_for_timing(self):
        root = Path(__file__).resolve().parent.parent / "topbots"
        for name in ("executor.py", "safety.py", "travel.py", "orders.py"):
            tree = ast.parse((root / name).read_text(encoding="utf-8"))
            for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef,))]:
                uses = [n for n in ast.walk(fn) if isinstance(n, ast.Attribute)
                        and isinstance(n.value, ast.Name) and n.value.id == "random"]
                if uses:
                    self.assertEqual(fn.name, "jitter", f"{name}:{fn.name} uses random for something")


class GroundTests(unittest.TestCase):
    def test_spawn_points_chain_into_mixed_regions_within_a_level_band(self):
        from types import SimpleNamespace
        from topbots.grounds import distance_to, hunting_grounds
        # Live Sea Snail spots from 2026-11-30 (single spawns along the coast), the Bubble Clams
        # beside them, and level-3 Little Squirts that must not join a level 8-9 region.
        snails = [(172310, 306820), (172428, 295979), (177720, 298777), (187260, 299964), (198473, 290338),
                  (198636, 296405), (198970, 283800), (25742, 252266), (27000, 259463)]
        clams = [(180143, 298850), (188117, 298891)]
        squirts = [(173021, 313140), (176739, 297157)]
        spots = ([SimpleNamespace(monster_name="Sea Snail", level=8, x=x, y=y, spawn_count=1) for x, y in snails]
                 + [SimpleNamespace(monster_name="Bubble Clam", level=9, x=x, y=y, spawn_count=1) for x, y in clams]
                 + [SimpleNamespace(monster_name="Little Squirt", level=3, x=x, y=y, spawn_count=1) for x, y in squirts])
        grounds = hunting_grounds(SimpleNamespace(spots_for_map=lambda m: spots), "garner")
        east = next(g for g in grounds if (198970.0, 283800.0) in g["points"])
        names = {m["name"] for m in east["monsters"]}
        self.assertEqual(names, {"Sea Snail", "Bubble Clam"})           # mixed, like a player's region
        self.assertEqual((east["level_min"], east["level"]), (8, 9))
        self.assertEqual(east["spawns"], 9)
        self.assertTrue(all(m["name"] != "Little Squirt" for g in grounds if g is east for m in g["monsters"]))
        self.assertEqual(distance_to(east, 198970, 283800), 0)
        self.assertTrue(east["key"].startswith("garner:seasnail:g"))
        squirt = next(g for g in grounds if g["monster"] == "Little Squirt")
        self.assertEqual(squirt["level"], 3)

    def test_hunt_targets_may_be_any_monster_of_the_ground_at_a_safe_level(self):
        ground = {"key": "garner:seasnail:g1", "monster": "Sea Snail", "level": 13, "x": 0, "y": 0,
                  "monsters": [{"name": "Sea Snail", "level": 8, "spawns": 5}, {"name": "Oyster", "level": 13, "spawns": 2}]}
        q = [{"do": "hunt", "args": {"area": "garner:seasnail:g1", "targets": ["Sea Snail"]}, "until": {"minutes": 9}, "why": "x"}]
        o, refused = validate(order(queue=q), ctx(areas=[ground]))
        self.assertEqual(refused, [])                                   # Oysters there, but not chosen
        q[0]["args"]["targets"] = ["Sea Snail", "Oyster"]
        o, refused = validate(order(queue=q), ctx(areas=[ground]))
        self.assertIsNone(o)
        self.assertIn("above the weakest", refused[0]["why"])


if __name__ == "__main__":
    unittest.main()

