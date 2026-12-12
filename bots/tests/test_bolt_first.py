"""Owner 2026-12-11: "some herbalist are still doing melee and not using bolt ... same for
explorers ... Cleric03 is doing this in particular".

Cleric03's log: promoted to Herbalist at 01:06, read a Vigor book with the class-change point,
bought the Spiritual Bolt book at 01:10, read Heal with the level-11 point (Heal's book has the
lower item number) and only learned the bolt at level 12, about an hour later. Until then it hit
monsters with its staff. Explorers read Diligence, Current and Conch Armor before Lightning Bolt.

Now the guide's bolt and what it needs first come before any other book, and a point is kept
for a bolt book that is still to be bought. The fixture rows are exact lines from the Go-Live
server files (skillinfo.txt, ItemInfo.txt, variable.lua).
"""
import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from topbots.class_guides import SKILL_ORDER  # noqa: E402
from topbots.knowledge import GameKnowledge  # noqa: E402
from topbots.selfcare import BOLT_HOLD_MAX, SelfCare  # noqa: E402

K = GameKnowledge.load(HERE / "fixtures" / "knowledge")
VIGOR_BOOK, HEAL_BOOK, SPIRITUAL_BOLT_BOOK = 3205, 3206, 3208
DILIGENCE_BOOK, CURRENT_BOOK, LIGHTNING_BOLT_BOOK = 3227, 3228, 3231
SPIRITUAL_BOLT, LIGHTNING_BOLT, DILIGENCE = 99, 214, 210
HERBALIST, EXPLORER = 5, 4


class Server:
    def __init__(self, job, bag, points=1, known=None, level=10):
        self.job, self.level, self.points = job, level, points
        self.bag = dict(bag)
        self.skills = dict(known or {})
        self.used = []
        self.reserved_skill_points = 0

    def me(self):
        return SimpleNamespace(level=self.level, bag_ids=dict(self.bag), bag_known=True, bag_size=24,
                               slots_used=lambda: len(self.bag))

    def job_id(self):
        return self.job

    def skill_levels(self):
        return dict(self.skills)

    def skill_points(self):
        return self.points

    def use_item(self, item):
        self.used.append(item)
        self.bag[item] -= 1
        if not self.bag[item]:
            del self.bag[item]
        self.skills[K.books[item].skill_id] = 1
        self.points -= 1
        return True


def care_for(server, build):
    care = SelfCare(server, K, rng=random.Random(3))
    names = [n.casefold() for n, _t, _f in SKILL_ORDER[build]]
    care.guide_skills = lambda: set(names)
    care.guide_order = lambda: list(names)
    return care


def run(care, start=0.0, seconds=60.0):
    t = start
    while t < start + seconds:
        care.step(t, busy=False)
        t += 0.5
    return t


class TheBoltComesFirst(unittest.TestCase):
    def test_a_new_herbalist_reads_the_bolt_before_vigor_and_heal(self):
        server = Server(HERBALIST, {VIGOR_BOOK: 1, HEAL_BOOK: 1, SPIRITUAL_BOLT_BOOK: 1}, points=1)
        run(care_for(server, "Cleric"))
        self.assertEqual(server.used, [SPIRITUAL_BOLT_BOOK])
        self.assertIn(SPIRITUAL_BOLT, server.skills)

    def test_with_the_bolt_known_the_rest_follows_the_guide(self):
        server = Server(HERBALIST, {VIGOR_BOOK: 1, HEAL_BOOK: 1, SPIRITUAL_BOLT_BOOK: 1}, points=3)
        run(care_for(server, "Cleric"))
        self.assertEqual(server.used, [SPIRITUAL_BOLT_BOOK, HEAL_BOOK, VIGOR_BOOK])   # Heal, then Vigor

    def test_the_point_waits_for_a_bolt_book_still_to_be_bought(self):
        """Cleric03 read Vigor at 01:07; the bolt book came from the shop at 01:10."""
        server = Server(HERBALIST, {VIGOR_BOOK: 1}, points=1)
        care = care_for(server, "Cleric")
        run(care)
        self.assertEqual(server.used, [])
        self.assertEqual(server.reserved_skill_points, 1)         # no Vigor level takes it either
        self.assertIn("Spiritual Bolt", care.waiting[VIGOR_BOOK])
        server.bag[SPIRITUAL_BOLT_BOOK] = 1                        # back from the Grocer
        run(care, start=60.0)
        self.assertEqual(server.used, [SPIRITUAL_BOLT_BOOK])

    def test_the_wait_has_an_end(self):
        server = Server(HERBALIST, {VIGOR_BOOK: 1}, points=1)
        care = care_for(server, "Cleric")
        run(care)
        run(care, start=BOLT_HOLD_MAX + 10.0)
        self.assertEqual(server.used, [VIGOR_BOOK])

    def test_an_explorer_reads_diligence_then_lightning_bolt_before_current(self):
        server = Server(EXPLORER, {CURRENT_BOOK: 1, LIGHTNING_BOLT_BOOK: 1, DILIGENCE_BOOK: 1}, points=2)
        run(care_for(server, "Voyager (SPR)"))
        self.assertEqual(server.used, [DILIGENCE_BOOK, LIGHTNING_BOLT_BOOK])
        self.assertIn(LIGHTNING_BOLT, server.skills)

    def test_an_explorer_with_diligence_keeps_its_point_for_lightning_bolt(self):
        server = Server(EXPLORER, {CURRENT_BOOK: 1}, points=1, known={DILIGENCE: 3})
        care = care_for(server, "Voyager (CON)")
        run(care)
        self.assertEqual(server.used, [])
        self.assertEqual(server.reserved_skill_points, 1)

    def test_classes_without_a_bolt_are_not_held(self):
        server = Server(1, {3164: 1}, points=1)                   # Swordsman, Concentration
        run(care_for(server, "Champion (damage)"))
        self.assertEqual(server.used, [3164])

    def test_once_the_bolt_is_known_nothing_is_held(self):
        server = Server(HERBALIST, {VIGOR_BOOK: 1}, points=1, known={SPIRITUAL_BOLT: 2})
        run(care_for(server, "Cleric"))
        self.assertEqual(server.used, [VIGOR_BOOK])

    def test_the_character_ai_cannot_spend_the_bolt_point_either(self):
        server = Server(HERBALIST, {VIGOR_BOOK: 1}, points=1)
        care = care_for(server, "Cleric")
        self.assertIsNone(care.choose_item(VIGOR_BOOK, 0.0))
        server.bag[SPIRITUAL_BOLT_BOOK] = 1
        self.assertIsNotNone(care.choose_item(SPIRITUAL_BOLT_BOOK, 1.0))


class TheGuideRaisesTheBoltFirst(unittest.TestCase):
    """Owner 2026-12-11: "bolt and lightning bolt are the priority skills"."""

    def _first_points(self, build):
        return [n for n, target, _f in SKILL_ORDER[build] if target > 1][:1]

    def test_herbalist_points_go_to_spiritual_bolt_first(self):
        for build in ("Cleric", "Seal Master"):
            self.assertEqual(self._first_points(build), ["Spiritual Bolt"], build)

    def test_explorer_points_go_to_lightning_bolt_after_one_diligence(self):
        for build in ("Voyager (SPR)", "Voyager (CON)"):
            order = SKILL_ORDER[build]
            self.assertEqual(order[0], ("Diligence", 1, 10))
            self.assertEqual(self._first_points(build), ["Lightning Bolt"], build)


class ACastRefusedAsStillBusyIsTriedAgainSoon(unittest.TestCase):
    """CAction::End stops a swing or a walk only at the end of its step, so a cast sent right
    after the end order is refused (enumFACTION_EXISTACT). It never went out."""

    def test_the_bolt_is_ready_again_in_a_moment(self):
        from topbots import adapter_top as a
        conn = a.TopConnection.__new__(a.TopConnection)
        conn._skill_ready_at = {SPIRITUAL_BOLT: 105.7}
        conn._last_cast = (SPIRITUAL_BOLT, 100.0)
        conn._me = SimpleNamespace(id=7)
        conn.action_failures = []
        conn._acting = False
        conn.now = lambda: 100.2
        conn._on_failed_action(a.ACTION_SKILL, 1)
        self.assertAlmostEqual(conn._skill_ready_at[SPIRITUAL_BOLT], 100.8)
        self.assertEqual(conn.casts_refused_busy, 1)
        self.assertTrue(conn._acting)


if __name__ == "__main__":
    unittest.main()
