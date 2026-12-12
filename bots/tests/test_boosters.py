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


# ---------------------------------------------------------------- Fairy Possession
# Owner 2026-12-12: "the pet seller also now sells Standard possesion, can you have them all learn
# it" ... "will use every time it runs out while hunting" ... "possesion is a player skill not
# fairy". Standard Fairy Possession (608) teaches the character Fairy body (280) level 2; the cast
# lasts 170 s as state 174 and cools down 180 s (skilleffect.lua Skill_JLFT_*).
from topbots.live_shopper import (FAIRY_BODY, FAIRY_POSSESSION, MARRIAM, POSSESSION_STATE,  # noqa: E402
                                  LiveFairy)


class _Possessor(_Conn):
    def __init__(self, level=2, fairy=True, states=None, bag=None):
        super().__init__(dict(bag or {}))
        self.me_.id = 1
        self.known = {FAIRY_BODY: level} if level else {}
        self.worn = {16: 683} if fairy else {}
        self.state_map = states
        self.casts, self.ready_at = [], 0.0
        self.t = 0.0

    def skill_levels(self):
        return dict(self.known)

    def equipped(self):
        return dict(self.worn)

    def skill_ready(self, sid):
        return self.t >= self.ready_at

    def cast(self, sid, target=None):
        self.casts.append((self.t, sid))
        self.ready_at = self.t + 180                   # SkillCooldown_JLFT
        if self.state_map is not None:
            self.state_map.add(POSSESSION_STATE)
            self.state_ends = self.t + 170             # 190 - 10 x level 2
        return True


def _hunt(booster, conn, start, seconds, hunting=True):
    for t in range(start, start + seconds):
        conn.t = float(t)
        if conn.state_map is not None and POSSESSION_STATE in conn.state_map and t >= conn.state_ends:
            conn.state_map.discard(POSSESSION_STATE)
        booster.step(float(t), hunting=hunting)


class FairyPossessionWhileHunting(unittest.TestCase):
    def test_cast_again_each_time_it_runs_out(self):
        conn = _Possessor(states=set())
        conn.states = lambda _id: frozenset(conn.state_map)
        b = LiveBooster(conn, log=lambda *a: None)
        _hunt(b, conn, 0, 600)
        self.assertEqual([t for t, _ in conn.casts], [0.0, 180.0, 360.0, 540.0])

    def test_without_a_view_of_my_states_it_waits_out_its_time(self):
        conn = _Possessor(states=None)
        b = LiveBooster(conn, log=lambda *a: None)
        _hunt(b, conn, 0, 400)
        self.assertEqual([t for t, _ in conn.casts], [0.0, 180.0, 360.0])

    def test_not_away_from_hunting_without_a_fairy_or_without_the_skill(self):
        for conn, hunting in ((_Possessor(), False), (_Possessor(fairy=False), True), (_Possessor(level=0), True)):
            b = LiveBooster(conn, log=lambda *a: None)
            _hunt(b, conn, 0, 60, hunting=hunting)
            self.assertEqual(conn.casts, [])

    def test_the_amplifier_still_goes_on_too(self):
        conn = _Possessor(bag={AMPLIFIER_OF_STRIVE: 2})
        b = LiveBooster(conn, log=lambda *a: None)
        _hunt(b, conn, 0, 30)
        self.assertEqual(len(conn.casts), 1)
        self.assertEqual(conn.used, [AMPLIFIER_OF_STRIVE])


class LearningIt(unittest.TestCase):
    def test_bought_from_the_pet_seller_until_learned(self):
        me = SimpleNamespace(name="Rin", level=20, bag_ids={}, bag_known=True, dead=False, gold=50_000,
                             x=0, y=0, bag_free=lambda: 10)
        stock = {MARRIAM: (253, 260, 250, 247, FAIRY_POSSESSION)}         # NpcScript01.lua r_talk09
        conn = SimpleNamespace(me=lambda: me, skill_levels=lambda: {}, equipped=lambda: {16: 683},
                               items=None, world_catalog=SimpleNamespace(shop_stock=lambda s: stock.get(s, ())))
        shopper = LiveShopper(conn, build=lambda: "Crusader", knowledge=None, career=None, log=lambda *a: None)
        self.assertIn((FAIRY_POSSESSION, 1), shopper.wanted(me).get(MARRIAM, []))
        conn.skill_levels = lambda: {FAIRY_BODY: 2}
        self.assertNotIn((FAIRY_POSSESSION, 1), shopper.wanted(me).get(MARRIAM, []))

    def test_not_asked_for_where_the_shop_does_not_list_it(self):
        me = SimpleNamespace(name="Rin", level=20, bag_ids={}, bag_known=True, dead=False, gold=50_000,
                             x=0, y=0, bag_free=lambda: 10)
        conn = SimpleNamespace(me=lambda: me, skill_levels=lambda: {}, equipped=lambda: {16: 683}, items=None,
                               world_catalog=SimpleNamespace(shop_stock=lambda s: (253, 260)))
        shopper = LiveShopper(conn, build=lambda: "Crusader", knowledge=None, career=None, log=lambda *a: None)
        self.assertNotIn((FAIRY_POSSESSION, 1), shopper.wanted(me).get(MARRIAM, []))

    def test_the_character_reads_it(self):
        me = SimpleNamespace(name="Rin", level=20, bag_ids={FAIRY_POSSESSION: 1}, bag_known=True, dead=False)
        used = []

        def use_item(item):
            used.append(item)
            me.bag_ids[item] -= 1
            return True
        items = SimpleNamespace(get=lambda i: SimpleNamespace(type=59) if i == 683 else None)
        conn = SimpleNamespace(me=lambda: me, items=items, equipped=lambda: {16: 683}, use_item=use_item,
                               skill_levels=lambda: {})
        fairy = LiveFairy(conn, build=lambda: "Crusader", career=SimpleNamespace(fairy_skills=[]),
                          log=lambda *a: None)
        fairy.step(0.0)
        self.assertEqual(used, [FAIRY_POSSESSION])
