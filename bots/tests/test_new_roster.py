"""The 50 new characters (owner 2026-12-10): fixed builds from the world config, class names,
and party rules (never two Champions in one party, a party without a healer looks for one)."""
from __future__ import annotations

import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace

from topbots.adapter_top import new_character_look
from topbots.class_guides import BUILD_PLANS, check_build
from topbots.live_progress import LiveProgress
from topbots.live_society import fits_party, healer_bonus

EXAMPLE = Path(__file__).resolve().parent.parent / "world-50.example.toml"


class _Conn:
    def __init__(self, job="Newbie", level=1, name="ChampTank01"):
        self._me = SimpleNamespace(name=name, job=job, level=level, stats={})

    def me(self):
        return self._me


class _Ch:
    def __init__(self, heading):
        self._heading = heading

    def heading_for(self):
        return self._heading


class AssignedBuilds(unittest.TestCase):
    def test_every_build_has_stats_skills_and_bodies(self):
        from topbots.class_guides import BUILD_STATS, SKILL_ORDER
        for build, (first, second, bodies) in BUILD_PLANS.items():
            self.assertIn(build, BUILD_STATS)
            self.assertIn(build, SKILL_ORDER)
            self.assertTrue(bodies)

    def test_bodies_must_suit_the_build(self):
        self.assertIsNone(check_build("Champion (tank)", 2))
        self.assertIn("needs body", check_build("Champion (tank)", 4))
        self.assertIn("needs body", check_build("Champion (damage)", 1))      # owner: never a Lance
        self.assertIn("needs body", check_build("Cleric", 1))
        self.assertIn("unknown build", check_build("Paladin", None))

    def test_a_fixed_build_wins_from_newbie_to_second_class(self):
        conn = _Conn()
        progress = LiveProgress(conn)
        progress.bold = True                       # would pick Champion (damage) on its own
        progress.planned = lambda: ("Swordsman", "Champion")
        self.assertEqual(progress.build_name(), "Champion (damage)")
        progress.fixed_build = "Champion (tank)"
        for job in ("Newbie", "Swordsman", "Champion"):
            conn.me().job = job
            self.assertEqual(progress.build_name(), "Champion (tank)", job)
        conn.me().job = "Hunter"                   # off the path: the guide's own choice again
        progress.planned = lambda: ("Hunter", "Sharpshooter")
        self.assertEqual(progress.build_name(), "Sharpshooter")

    def test_voyager_builds_follow_the_config_not_the_coin(self):
        conn = _Conn(job="Explorer", name="VoyagerCon01")
        progress = LiveProgress(conn)
        progress.bold = True
        progress.fixed_build = "Voyager (CON)"
        self.assertEqual(progress.build(), {"con": 1})


class NoLanceChampions(unittest.TestCase):
    """Owner 2026-12-11: "never allow a lance to be a champ". Every greatsword from Lv35 to Lv80
    in ItemInfo is Carsise-only, and the Champion's main skills need one."""
    LANCE, CARSISE = 1, 2

    def test_a_lance_swordsman_heads_for_crusader(self):
        from topbots.class_guides import build_for
        self.assertEqual(build_for("Swordsman", None, None, True, body=self.LANCE), "Crusader")
        self.assertEqual(build_for("Swordsman", None, "Champion", False, body=self.LANCE), "Crusader")
        self.assertEqual(build_for("Swordsman", None, None, True, body=self.CARSISE), "Champion (damage)")
        self.assertEqual(build_for("Swordsman", None, None, False), "Champion (tank)")   # body unknown

    def test_a_character_already_made_as_a_lance_is_kept_off_the_champion_path(self):
        from topbots.class_guides import build_for_body
        self.assertEqual(build_for_body("Champion (tank)", self.LANCE), "Crusader")
        self.assertEqual(build_for_body("Champion (damage)", self.LANCE), "Crusader")
        self.assertEqual(build_for_body("Champion (tank)", self.CARSISE), "Champion (tank)")
        self.assertEqual(build_for_body("Cleric", 3), "Cleric")
        self.assertIsNone(build_for_body(None, self.LANCE))

    def test_the_progress_guide_uses_the_real_body(self):
        conn = _Conn(job="Swordsman")
        conn.body = lambda: self.LANCE
        progress = LiveProgress(conn)
        progress.bold = True
        progress.planned = lambda: ("Swordsman", "Champion")
        self.assertEqual(progress.build_name(), "Crusader")
        conn.body = lambda: self.CARSISE
        self.assertEqual(progress.build_name(), "Champion (damage)")

    def test_a_free_character_never_chooses_champion_as_a_lance(self):
        import random
        from topbots.career import Career
        from topbots.knowledge import Promotion
        k = SimpleNamespace(promotions={8: Promotion(8, "Champion", 40, 1, (), ()),
                                        9: Promotion(9, "Crusader", 40, 1, (), ())},
                            classes_for=lambda body, job: [])
        careful = SimpleNamespace(aggression=0.0, caution=1.0, patience=1.0, achievement=0.0,
                                  immersion=0.0, social=0.0, summary=lambda: "careful")
        for body, expected in ((self.LANCE, 9), (self.CARSISE, 8)):            # Champion fits careful ones
            c = Career(name="Rin", first_class=1)
            c.choose(k, careful, body, random.Random(1))
            self.assertEqual(c.second_class, expected, body)


class PartyRules(unittest.TestCase):
    def test_never_two_champions(self):
        party = [_Ch("Champion"), _Ch("Cleric")]
        self.assertFalse(fits_party(party, _Ch("Champion")))
        self.assertTrue(fits_party(party, _Ch("Crusader")))
        self.assertTrue(fits_party([_Ch("Crusader")], _Ch("Champion")))

    def test_a_party_without_a_healer_prefers_one(self):
        self.assertGreater(healer_bonus([_Ch("Champion")], _Ch("Seal Master")), 0)
        self.assertEqual(healer_bonus([_Ch("Cleric")], _Ch("Seal Master")), 0)
        self.assertEqual(healer_bonus([_Ch("Champion")], _Ch("Voyager")), 0)

    def test_characters_without_a_plan_fit_anywhere(self):
        self.assertTrue(fits_party([SimpleNamespace()], SimpleNamespace()))


class Roster(unittest.TestCase):
    def setUp(self):
        self.bots = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))["bot"]

    def test_fifty_named_by_class_on_valid_bodies(self):
        self.assertEqual(len(self.bots), 50)
        self.assertEqual(len({b["character"] for b in self.bots}), 50)
        self.assertEqual([b["account"] for b in self.bots], [f"bot{n:02d}" for n in range(1, 51)])
        prefix = {"Champion (tank)": "ChampTank", "Champion (damage)": "ChampStr",
                  "Crusader": "Crusader", "Sharpshooter": "Sharpshooter", "Cleric": "Cleric",
                  "Seal Master": "SealMaster", "Voyager (SPR)": "VoyagerSpr",
                  "Voyager (CON)": "VoyagerCon"}
        for b in self.bots:
            name = b["character"]
            self.assertTrue(name.startswith(prefix[b["build"]]), name)
            self.assertTrue(len(name) <= 16 and name.isalnum(), name)
            look = new_character_look(name, b["body"])
            self.assertIsNone(check_build(b["build"], look["type"]), name)

    def test_each_login_group_has_one_champion_at_most_and_a_healer(self):
        for start in range(0, 50, 5):
            group = [b["build"] for b in self.bots[start:start + 5]]
            self.assertLessEqual(sum(g.startswith("Champion") for g in group), 1, group)
            self.assertTrue(any(g in ("Cleric", "Seal Master") for g in group), group)

    def test_enough_healers_and_few_enough_champions_for_ten_parties(self):
        builds = [b["build"] for b in self.bots]
        self.assertGreaterEqual(sum(b in ("Cleric", "Seal Master") for b in builds), 10)
        self.assertLessEqual(sum(b.startswith("Champion") for b in builds), 10)


if __name__ == "__main__":
    unittest.main()
