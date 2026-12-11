"""Owner 2026-12-11: "should start getting Amplifier of strive instead of heavens berry and then
the heavens berry would be trash too".

Addons/amplifiers.lua (the same on the owner's PC): Amplifier of Strive (3094) doubles experience
for 1800 s at any level, Hi-Amplifier of Strive (3095) gives 2.5 times for 1800 s from level 60,
Heaven's Berry (3844) doubles it for 900 s. They share one state, and another is refused while one
lasts. Senna sells all three for 1 gold. Nothing in the bots used any of them before.
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from topbots.live_items import CHEST_LEFTOVERS, ItemTable, LiveAppraiser, LiveItem
from topbots.live_shopper import (AMPLIFIER_OF_STRIVE, AMPLIFIER_SECONDS, HI_AMPLIFIER_OF_STRIVE, SENNA,
                                  LiveBooster, LiveShopper, amplifier_for)

HEAVENS_BERRY = 3844


class _Conn:
    def __init__(self, bag, level=30):
        self.me_ = SimpleNamespace(name="Rin", level=level, bag_ids=dict(bag), bag_known=True, dead=False)
        self.map_name = "garner"
        self.used, self.refuse = [], False
        self.items = SimpleNamespace(name=lambda i: f"item {i}")

    def me(self):
        return self.me_

    def use_item(self, item):
        self.used.append(item)
        if not self.refuse:
            self.me_.bag_ids[item] -= 1                 # the server took it
        return True


def _run(booster, conn, start, seconds, hunting=True):
    for t in range(seconds):
        booster.step(float(start + t), hunting=hunting)


class OneRunningWhileHunting(unittest.TestCase):
    def test_one_at_the_hunting_ground_then_the_next_when_it_runs_out(self):
        conn = _Conn({AMPLIFIER_OF_STRIVE: 5})
        b = LiveBooster(conn, log=lambda *a: None)
        _run(b, conn, 0, 60)
        self.assertEqual(conn.used, [AMPLIFIER_OF_STRIVE])
        _run(b, conn, 60, AMPLIFIER_SECONDS - 60)
        self.assertEqual(len(conn.used), 1)                       # not while it lasts
        _run(b, conn, AMPLIFIER_SECONDS, 60)
        self.assertEqual(len(conn.used), 2)

    def test_none_away_from_the_hunting_ground(self):
        conn = _Conn({AMPLIFIER_OF_STRIVE: 5})
        b = LiveBooster(conn, log=lambda *a: None)
        _run(b, conn, 0, 120, hunting=False)
        self.assertEqual(conn.used, [])

    def test_a_refused_one_is_tried_again_later_not_every_tick(self):
        conn = _Conn({AMPLIFIER_OF_STRIVE: 5})
        conn.refuse = True                                        # one is still running
        b = LiveBooster(conn, log=lambda *a: None)
        _run(b, conn, 0, 200)
        self.assertEqual(len(conn.used), 1)
        _run(b, conn, 200, 200)
        self.assertEqual(len(conn.used), 2)                       # five minutes on

    def test_after_a_relog_or_a_new_map_it_checks_again(self):
        conn = _Conn({AMPLIFIER_OF_STRIVE: 5})
        b = LiveBooster(conn, log=lambda *a: None)
        _run(b, conn, 0, 10)
        b.reset()
        _run(b, conn, 10, 10)
        self.assertEqual(len(conn.used), 2)
        conn.map_name = "darkblue"
        _run(b, conn, 20, 10)
        self.assertEqual(len(conn.used), 3)

    def test_from_level_60_the_hi_amplifier_first(self):
        conn = _Conn({AMPLIFIER_OF_STRIVE: 5, HI_AMPLIFIER_OF_STRIVE: 5}, level=61)
        b = LiveBooster(conn, log=lambda *a: None)
        _run(b, conn, 0, 10)
        self.assertEqual(conn.used, [HI_AMPLIFIER_OF_STRIVE])
        conn = _Conn({AMPLIFIER_OF_STRIVE: 5, HI_AMPLIFIER_OF_STRIVE: 5}, level=59)
        b = LiveBooster(conn, log=lambda *a: None)
        _run(b, conn, 0, 10)
        self.assertEqual(conn.used, [AMPLIFIER_OF_STRIVE])         # the Hi one is refused below 60

    def test_heavens_berry_is_never_used(self):
        conn = _Conn({HEAVENS_BERRY: 3})
        b = LiveBooster(conn, log=lambda *a: None)
        _run(b, conn, 0, 60)
        self.assertEqual(conn.used, [])


class BoughtAtSenna(unittest.TestCase):
    def _shopper(self, me):
        conn = SimpleNamespace(me=lambda: me, equipped=lambda: {}, skill_levels=lambda: {}, job_id=lambda: 13,
                               items=SimpleNamespace(get=lambda i: None, __len__=lambda: 0))
        return LiveShopper(conn, build=lambda: "Cleric", career=SimpleNamespace(fairy_skills=[]))

    def test_twenty_when_fewer_than_two_are_left(self):
        me = SimpleNamespace(level=30, bag_ids={AMPLIFIER_OF_STRIVE: 1}, gold=10_000)
        self.assertEqual(dict(self._shopper(me).wanted(me)[SENNA])[AMPLIFIER_OF_STRIVE], 19)
        me.bag_ids[AMPLIFIER_OF_STRIVE] = 2
        self.assertNotIn(AMPLIFIER_OF_STRIVE, dict(self._shopper(me).wanted(me).get(SENNA, [])))

    def test_the_hi_amplifier_from_level_60(self):
        self.assertEqual(amplifier_for(59), AMPLIFIER_OF_STRIVE)
        self.assertEqual(amplifier_for(60), HI_AMPLIFIER_OF_STRIVE)


class HeavensBerryIsTrash(unittest.TestCase):
    def test_it_is_a_chest_leftover(self):
        self.assertIn(HEAVENS_BERRY, CHEST_LEFTOVERS)
        table = ItemTable({HEAVENS_BERRY: LiveItem(id=HEAVENS_BERRY, name="Heaven's Berry", type=31, price=1,
                                                    stack=99, deletable=True)})
        self.assertTrue(LiveAppraiser(table).safe_to_discard(HEAVENS_BERRY, 5))


if __name__ == "__main__":
    unittest.main()
