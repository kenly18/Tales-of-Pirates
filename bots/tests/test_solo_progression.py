import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from topbots.game import Entity
from topbots.live_party import PartyHuntRoute, PartyMember, PartySettings
from topbots.live_shopping import HEAVENS_BERRY_ID, LiveSupplyBuyer


class SoloProgressionTests(unittest.TestCase):
    def test_party_spawn_does_not_follow_a_distant_configured_hunt_point(self):
        me = SimpleNamespace(name="Leader", level=1, x=220_000, y=278_000)
        spots = [SimpleNamespace(x=223_000, y=278_000, level=3,
                                 monster_name="Little Squirt", spawn_count=8)]
        conn = SimpleNamespace(me=lambda: me, map_name="garner", walkable=lambda *_: True,
                               world_catalog=SimpleNamespace(spots_for_map=lambda _: spots))
        route = PartyHuntRoute()
        route.configure(conn, PartySettings(hunt_map="garner", hunt_x=25_825,
                                            hunt_y=275_645), lambda *_: None)
        self.assertEqual(route.current(), (220_000.0, 278_000.0))
        self.assertIn((223_000.0, 278_000.0), route.points)

    def test_route_rebuilds_across_argent_level_gaps(self):
        # Representative levels from the installed walkable spawn table.
        levels = (3, 5, 8, 9, 13, 15, 22, 31, 35, 36, 38, 49)
        spots = [SimpleNamespace(x=level * 5_000, y=100, level=level,
                                 monster_name=str(level), spawn_count=8) for level in levels]
        me = SimpleNamespace(name="Solo", level=1, x=0, y=100)
        conn = SimpleNamespace(me=lambda: me, map_name="garner", walkable=lambda *_: True,
                               now=lambda: 1, world_catalog=SimpleNamespace(spots_for_map=lambda _: spots))
        route = PartyHuntRoute()
        settings = PartySettings(solo_progression=True, roam_radius=5_000)
        for level in range(1, 45):
            me.level = level
            route.configure(conn, settings, lambda *_: None)
            self.assertTrue(route.points, f"no camp at level {level}")
            self.assertTrue(all(1 <= x // 5_000 <= level + 3 for x, _ in route.points))
            me.x, me.y = route.current()
        self.assertEqual(me.x, 38 * 5_000)

    def test_persistent_target_that_takes_no_damage_is_abandoned(self):
        target = Entity(20, "monster", "Little Squirt", 1_000, 100, level=3, hp=100, max_hp=100)
        me = SimpleNamespace(name="Solo", level=1, x=0, y=100)
        conn = SimpleNamespace(me=lambda: me, map_name="garner", now=lambda: 1, attack=Mock(), stop_action=Mock())
        bot = PartyMember(conn, leader="Solo", settings=PartySettings(solo_progression=True),
                          log=lambda *_: None)
        bot._attack(target, 1)
        bot._attack(target, 22)
        self.assertIn(target.id, bot.state.gone)
        self.assertIsNone(bot.state.target)
        conn.stop_action.assert_called_once()

    def test_travel_interrupts_when_a_higher_level_monster_attacks(self):
        me = SimpleNamespace(id=1, name="Newbie", level=1, x=220_000, y=278_000,
                             hp=40, max_hp=100, hp_pct=lambda: 40)
        threat = Entity(20, "monster", "Strong Monster", 220_200, 278_000,
                        level=20, hp=100, max_hp=100)
        threat.target_id = me.id
        conn = SimpleNamespace(me=lambda: me, map_name="garner", stop_action=Mock(),
                               return_to_spawn=Mock(return_value=True))
        bot = PartyMember(conn, leader="Newbie", settings=PartySettings(), log=lambda *_: None)
        bot._nearby = lambda _: [threat]
        bot.state.under_attack_until = 10
        self.assertTrue(bot._defend_during_travel(1))
        conn.stop_action.assert_called_once()
        conn.return_to_spawn.assert_called_once()

    def test_xp_boost_repeats_after_server_confirms_consumption_and_duration(self):
        me = SimpleNamespace(name="Solo", level=1, x=200_000, y=280_000, bag_ids={HEAVENS_BERRY_ID: 2})
        conn = SimpleNamespace(me=lambda: me, map_name="garner", now=lambda: 1, party_roster=lambda: [],
                               nearby=lambda _: [], use_item=Mock(return_value=True))
        bot = PartyMember(conn, leader="Solo", settings=PartySettings(solo_progression=True),
                          log=lambda *_: None)
        self.assertTrue(bot._use_xp_boosts(1))
        me.bag_ids[HEAVENS_BERRY_ID] = 1
        self.assertFalse(bot._use_xp_boosts(2))
        self.assertFalse(bot._use_xp_boosts(901))
        self.assertTrue(bot._use_xp_boosts(902))
        self.assertEqual(conn.use_item.call_count, 2)

    def test_solo_shops_only_for_personal_xp_boost(self):
        me = SimpleNamespace(name="Solo", gold=100, level=1, bag_ids={})
        buyer = LiveSupplyBuyer(SimpleNamespace(), solo=True)
        goals = buyer._goals(me, is_leader=True, now=0, has_party=False)
        self.assertEqual([g.label for g in goals], ["Cake", "Heaven's Berry"])
