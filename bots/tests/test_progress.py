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

    def test_a_stat_reset_book_is_read_when_points_are_misplaced(self):
        c = FakeConn(job="Swordsman", level=16)
        c._me.stats = {"str": 5, "dex": 18, "agi": 6, "con": 8, "sta": 5}
        c._me.bag_ids = {997: 1}
        used = []
        c.use_item = lambda item: used.append(item) or True
        p = LiveProgress(c, fast())
        self.assertIn("Book of Stat Reset", p.act(0, busy=False))
        self.assertEqual(used, [997])
        self.assertIsNone(p._respec(5))                            # not twice in a row
        c._me.stats = {"str": 20, "dex": 5, "agi": 6, "con": 9, "sta": 5}
        self.assertIsNone(p._respec(500))                          # nothing to fix: the book is kept

    def test_nothing_happens_in_a_fight(self):
        c = FakeConn(ap=5, tp=2)
        p = LiveProgress(c, fast())
        for t in range(0, 30):
            self.assertIsNone(p.act(t, busy=True))
        self.assertEqual(c.sent, [])

    def test_wears_a_better_item_it_can_use_and_ignores_the_rest(self):
        c = FakeConn(job="Swordsman", job_id=1, level=22)
        c._me.bag_ids = {2: 1, 3: 1, 4: 1}                       # Long Sword, a Herbalist staff, a ring
        p = LiveProgress(c, fast())
        for t in range(0, 10):
            p.act(t, busy=False)
        # 2026-12-12 (PR #38): rings and necklaces are worn too, so the ring goes on an empty ring
        # slot; the staff (another class) is still left alone.
        self.assertEqual(sorted(e for e in c.sent if e[0] == "equip"), [("equip", 2), ("equip", 4)])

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


def named_skills(c, names):
    """Give the fake connection a skill table: {id: name}."""
    c.skills = SimpleNamespace(get=lambda sid: SimpleNamespace(name=names[sid]) if sid in names else None)


class OwnerGuides(unittest.TestCase):
    """The owner's class guides (2026-12-10): topbots/class_guides.py."""

    def test_stat_points_follow_the_guide_for_each_class(self):
        cases = [("Sharpshooter", {}, 30, {"dex"}), ("Cleric", {}, 30, {"sta"}),
                 ("Crusader", {}, 30, {"agi", "str"}), ("Seal Master", {}, 30, {"sta", "con"})]
        for job, stats, level, expect in cases:
            c = FakeConn(job=job, level=level, ap=5)
            c._me.stats = {"str": 5, "dex": 5, "agi": 5, "con": 5, "sta": 5, **stats}
            self.assertEqual(set(LiveProgress(c, fast()).plan_points(5)), expect, job)

    def test_champions_are_full_str_or_tank_by_personality(self):
        c = FakeConn(job="Champion", level=42, ap=4)
        c._me.stats = {"str": 5, "dex": 5, "agi": 5, "con": 5, "sta": 5}
        p = LiveProgress(c, fast())
        p.bold = True
        self.assertEqual(p.plan_points(4), {"str": 4})
        p.bold = False
        self.assertEqual(p.plan_points(4), {"con": 4})              # tank: all CON from 40
        c._me.level = 30
        self.assertEqual(p.plan_points(4), {"con": 3, "str": 1})    # 3 CON : 1 STR before 40

    def test_voyagers_are_full_spr_or_full_con_by_personality(self):
        c = FakeConn(job="Explorer", level=20, ap=5)
        c._me.stats = {"str": 5, "dex": 5, "agi": 5, "con": 5, "sta": 5}
        p = LiveProgress(c, fast())
        p.bold = True
        self.assertEqual(p.plan_points(5), {"sta": 5})
        p.bold = False
        self.assertEqual(p.plan_points(5), {"con": 5})

    def test_a_newbie_spends_on_the_class_it_is_heading_for(self):
        c = FakeConn(job="Newbie", job_id=0, level=8, ap=6)
        c._me.stats = {"str": 5, "dex": 5, "agi": 5, "con": 5, "sta": 5}
        p = LiveProgress(c, fast())
        p.planned = lambda: ("Hunter", "Sharpshooter")
        self.assertEqual(p.plan_points(6), {"dex": 6})
        p.planned = lambda: ("Swordsman", "Crusader")
        self.assertEqual(p.plan_points(10), {"str": 8, "agi": 2})   # 4 STR : 1 AGI (owner 2026-12-11)

    def test_misplaced_points_count_stats_the_build_never_uses(self):
        # Live 2026-12-10: Bot7Scout, a level-16 Swordsman, had ACC 18 and STR 5.
        c = FakeConn(job="Swordsman", level=16)
        c._me.stats = {"str": 5, "dex": 18, "agi": 6, "con": 8, "sta": 5}
        p = LiveProgress(c, fast())
        p.planned = lambda: ("Swordsman", "Crusader")
        self.assertEqual(p.misplaced(), 13 + 3)                    # ACC and CON: a Crusader uses neither

    def test_skill_points_follow_the_guide_order_and_skip_unlearned_skills(self):
        c = FakeConn(job="Swordsman", level=15, tp=3)
        c.levels = {1: 1, 66: 2, 62: 1, 81: 1, 900: 1}
        named_skills(c, {1: "Sword", 66: "Concentration", 62: "Sword Mastery", 81: "Illusion Slash",
                         900: "Gold Pouch"})
        p = LiveProgress(c, fast())
        p.planned = lambda: ("Swordsman", "Crusader")
        # Crusader: Concentration 2 (done), Sword Mastery 3 -> next
        self.assertEqual(p.next_skill(c.levels), (62, "Sword Mastery"))
        c.levels[62] = 3
        self.assertEqual(p.next_skill(c.levels), (81, "Illusion Slash"))   # Berserk not learned: skipped
        c.levels[81] = 10
        self.assertEqual(p.next_skill(c.levels), (None, ""))       # nothing else learned: keep points

    def test_weapon_attacks_never_get_skill_points(self):
        c = FakeConn(job="Herbalist", level=15, tp=5)
        c.levels = {100: 1, 200: 1, 97: 1}
        named_skills(c, {100: "Gold Pouch", 200: "Boxing Gloves", 97: "Heal"})
        p = LiveProgress(c, fast(), rng=random.Random(3))
        p.planned = lambda: ("Herbalist", "Cleric")
        for t in range(0, 40):
            p.act(t, busy=False)
        tried = {sid for kind, sid in c.sent if kind == "skill"}
        self.assertEqual(tried, {97})                               # Heal (the guide's Heal 3), never a weapon
