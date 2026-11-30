import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.live_items import ItemTable, LiveItem  # noqa: E402
from topbots.live_progress import LiveProgress, ProgressSettings  # noqa: E402

SWORD_10 = LiveItem(1, "Short Sword", 1, level=10, bodies=(1, 2, 3), jobs=(1, 8, 9, 10), slots=(9, 6))
SWORD_20 = LiveItem(2, "Long Sword", 1, level=20, bodies=(1, 2, 3), jobs=(1, 8, 9, 10), slots=(9, 6))
STAFF_20 = LiveItem(3, "Staff", 4, level=20, bodies=(1, 2, 3, 4), jobs=(5, 13, 14), slots=(9,))
RING = LiveItem(4, "Ring", 26, level=5, jobs=(-1,), slots=(7, 8))


class FakeConn:
    def __init__(self, job="Swordsman", job_id=1, level=22, ap=0, tp=0):
        self._me = SimpleNamespace(name="Brin", job=job, level=level, bag_ids={})
        self.job, self.ap, self.tp = job_id, ap, tp
        self.items = ItemTable({i.id: i for i in (SWORD_10, SWORD_20, STAFF_20, RING)})
        self.skills = None
        self.levels = {100: 1, 200: 3, 1: 1}
        self.worn = {9: 1}
        self.sent = []

    def me(self): return self._me
    def stat_points(self): return self.ap
    def skill_points(self): return self.tp
    def skill_levels(self): return dict(self.levels)
    def default_skill(self): return 1
    def equipped(self): return dict(self.worn)

    def can_wear(self, item_id):
        rec = self.items.get(item_id)
        return rec.wearable_by(self.job, 1, self._me.level)

    def add_stat_points(self, plan):
        if sum(plan.values()) > self.ap:
            return False
        self.sent.append(("stats", dict(plan)))
        self.ap -= sum(plan.values())
        return True

    def upgrade_skill(self, sid):
        self.sent.append(("skill", sid))
        return True

    def equip(self, item_id):
        self.sent.append(("equip", item_id))
        return True


def fast():
    return ProgressSettings(spend_delay_min=1, spend_delay_max=2, gear_delay_min=1, gear_delay_max=2, save_chance=0)


class ProgressTests(unittest.TestCase):
    def test_points_wait_a_moment_then_follow_the_class_build(self):
        c = FakeConn(ap=12)
        p = LiveProgress(c, fast(), rng=random.Random(1))
        self.assertIsNone(p.act(0, busy=False))                   # noticed, not spent yet
        self.assertIsNone(p.act(0.5, busy=False))
        for t in range(3, 40):
            p.act(t, busy=False)
        spent = {}
        for kind, plan in c.sent:
            for k, v in plan.items():
                spent[k] = spent.get(k, 0) + v
        self.assertEqual(sum(spent.values()), 12)
        self.assertTrue(set(spent) <= {"str", "con", "agi", "luk"})   # a Swordsman build
        self.assertEqual(c.ap, 0)

    def test_builds_differ_between_bots_but_not_between_sessions(self):
        builds = set()
        for name in ("Ayla", "Brin", "Cato", "Dax", "Eve", "Finn", "Gus", "Hal"):
            c = FakeConn()
            c._me.name = name
            builds.add(tuple(sorted(LiveProgress(c).build().items())))
            again = FakeConn()
            again._me.name = name
            self.assertEqual(LiveProgress(c).build(), LiveProgress(again).build())
        self.assertGreater(len(builds), 1)

    def test_nothing_happens_in_a_fight(self):
        c = FakeConn(ap=5, tp=2)
        p = LiveProgress(c, fast())
        for t in range(0, 30):
            self.assertIsNone(p.act(t, busy=True))
        self.assertEqual(c.sent, [])

    def test_skill_points_skip_the_basic_attack_and_maxed_skills(self):
        c = FakeConn(tp=3)
        p = LiveProgress(c, fast(), rng=random.Random(2))
        for t in range(0, 20):
            p.act(t, busy=False)                                  # the fake never raises a level
        tried = [sid for kind, sid in c.sent if kind == "skill"]
        self.assertTrue(tried)
        self.assertNotIn(1, tried)                                # default attack skill
        self.assertEqual(len(tried), len(set(tried)))             # a refused skill is not retried
        self.assertTrue(set(tried) <= {100, 200})

    def test_wears_a_better_item_it_can_use_and_ignores_the_rest(self):
        c = FakeConn(job="Swordsman", job_id=1, level=22)
        c._me.bag_ids = {2: 1, 3: 1, 4: 1}                       # Long Sword, a Herbalist staff, a ring
        p = LiveProgress(c, fast())
        for t in range(0, 10):
            p.act(t, busy=False)
        self.assertEqual([e for e in c.sent if e[0] == "equip"], [("equip", 2)])

    def test_gear_above_the_characters_level_is_not_tried(self):
        c = FakeConn(level=15)
        c._me.bag_ids = {2: 1}
        p = LiveProgress(c, fast())
        for t in range(0, 10):
            p.act(t, busy=False)
        self.assertEqual(c.sent, [])


class WearableTests(unittest.TestCase):
    def test_wearable_mirrors_can_equip_item(self):
        self.assertTrue(SWORD_10.wearable_by(job=1, body=1, level=10))
        self.assertFalse(SWORD_10.wearable_by(job=1, body=4, level=10))   # body type
        self.assertFalse(SWORD_10.wearable_by(job=1, body=1, level=9))    # level
        self.assertFalse(SWORD_10.wearable_by(job=5, body=1, level=30))   # job
        self.assertTrue(RING.wearable_by(job=5, body=4, level=5))         # -1: any job, any body


if __name__ == "__main__":
    unittest.main()
