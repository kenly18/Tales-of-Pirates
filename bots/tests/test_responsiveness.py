"""Live run 2026-12-10 (50 bots, 77 minutes): what kept bots from moving and fighting.

* 1,278 "stuck" walks: a short search walks toward the straight-line goal and stops behind the
  first wall; parties kept voting the same unreachable spot (about 22% of all play time).
* Traces: 62% of the time bots stood still with monsters in reach. Attacks were sent as a
  straight line through rock and refused; the refusals were never read.
* A "retreat" that lasted 37 minutes at full HP.
* A finished sale read as a failure.
"""
from __future__ import annotations

import math
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from topbots.terrain import AREA_LAND, TerrainMap


def _maze(root: Path, gap: bool = True) -> TerrainMap:
    """256x256 cells, a wall at x 128-135 from y 8 down; open at the top only if ``gap``."""
    size = 256
    block = bytearray(8 + size // 8 * size)
    struct.pack_into("<ii", block, 0, size, size)
    for y in range(0 if not gap else 8, size):
        block[8 + y * (size // 8) + 16] = 0xFF
    area = bytearray(8 + (size // 2) ** 2 * 3)
    struct.pack_into("<II", area, 0, size // 2, size // 2)
    for i in range((size // 2) ** 2):
        struct.pack_into("<HB", area, 8 + i * 3, AREA_LAND, 1)
    d = root / ("maze" if gap else "walled")
    d.mkdir()
    (d / f"{d.name}.blk").write_bytes(block)
    (d / f"{d.name}.atr").write_bytes(area)
    return TerrainMap.load(root, d.name)


START = (60 * 50 + 25, 200 * 50 + 25)
GOAL = (200 * 50 + 25, 200 * 50 + 25)


class WholeTripRoutes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_short_legs_dead_end_but_the_whole_route_gets_there(self):
        t = _maze(self.root)
        # The old way: walk the best short leg, search again from there. It ends at the wall.
        x, y = START
        for _ in range(30):
            leg = t.find_path(x, y, *GOAL, max_expansions=300, partial=True)
            if leg is None or (int(leg[-1][0]) // 50, int(leg[-1][1]) // 50) == (int(x) // 50, int(y) // 50):
                break
            x, y = leg[-1]
        self.assertGreater(math.hypot(GOAL[0] - x, GOAL[1] - y), 1000, "the short legs should dead-end")
        route = t.long_route(*START, *GOAL)
        self.assertIsNotNone(route)
        self.assertEqual(route[0], START)
        self.assertEqual(route[-1], GOAL)
        for a, b in zip(route, route[1:]):
            self.assertTrue(t._segment_walkable(a, b), f"leg {a} -> {b} crosses a block")
        self.assertTrue(any(p[1] < 8 * 50 for p in route), "the route should go round through the gap")

    def test_the_same_trip_from_nearby_reuses_the_route(self):
        t = _maze(self.root)
        first = t.long_route(*START, *GOAL)
        again = t.long_route(START[0] + 60, START[1] - 40, *GOAL)
        self.assertEqual(again[-1], GOAL)
        self.assertEqual(again[0], (START[0] + 60, START[1] - 40))
        self.assertEqual(again[-3:], first[-3:])
        for a, b in zip(again, again[1:]):
            self.assertTrue(t._segment_walkable(a, b))

    def test_no_way_there_is_none(self):
        t = _maze(self.root, gap=False)
        self.assertIsNone(t.long_route(*START, *GOAL))

    def test_attacks_walk_round_the_wall_or_report_no_way(self):
        from topbots.adapter_top import TopConnection
        open_map, walled = _maze(self.root), _maze(self.root, gap=False)
        me = SimpleNamespace(x=START[0], y=START[1])
        monster = SimpleNamespace(x=START[0] + 4000, y=START[1])        # behind the wall
        fake = SimpleNamespace(terrain=walled, _attack_reach=lambda skill_id=None: 0)
        self.assertIsNone(TopConnection._approach(fake, me, monster))
        fake.terrain = open_map
        near = SimpleNamespace(x=START[0] + 300, y=START[1])
        path = TopConnection._approach(fake, me, near)
        self.assertEqual(len(path), 16)                                 # open ground: two points


class _Conn:
    def __init__(self, me, route=None):
        self._me = me
        self.route = route
        self.walks, self.moves, self.stops = [], [], 0
        self.party = []

    def me(self):
        return self._me

    def long_route(self, x, y):
        return self.route

    def move_along(self, points):
        self.walks.append(list(points))
        return True

    def move_to(self, x, y):
        self.moves.append((x, y))
        return True

    def stop_action(self):
        self.stops += 1

    def party_roster(self):
        return self.party


def _walker(me, route, society=None):
    from topbots import live_character as lc
    from topbots.live_party import PartySettings
    ch = lc.LiveCharacter.__new__(lc.LiveCharacter)
    ch.conn = _Conn(me, route)
    ch.s = PartySettings()
    ch.state = SimpleNamespace(travel_position=None, last_travel_order=-1e9, move_retry_after=-1e9,
                               busy_until=0.0, target=None, gone={})
    ch.trip, ch.route = None, None
    ch.society = society
    ch.mind = SimpleNamespace(unreachable={})
    ch.events_seen = []
    ch._event = lambda kind, **f: ch.events_seen.append((kind, f))
    ch.log = lambda *a: None
    ch.name = "Walker"
    ch.next_think = 99.0
    lc._PLAN_GATE[0] = 0.0
    return ch


class FollowingRoutes(unittest.TestCase):
    def test_a_far_spot_is_walked_along_the_route(self):
        me = SimpleNamespace(x=0.0, y=0.0)
        route = [(0, 0)] + [(0, 1000 * k) for k in range(1, 31)]          # 30 turning points
        goal = route[-1]
        ch = _walker(me, route)
        self.assertTrue(ch._travel(goal, 1.0, "hunt x"))
        self.assertEqual(ch.conn.walks, [route[1:13]])                      # 12 points per order
        self.assertEqual(ch.conn.moves, [])
        # Walking along: no new order while moving, but one as soon as the sent stretch nearly ends.
        me.y = 5000
        ch._travel(goal, 2.0, "hunt x")
        self.assertEqual(len(ch.conn.walks), 1)
        me.y = 11500
        ch._travel(goal, 2.5, "hunt x")
        self.assertEqual(len(ch.conn.walks), 2)
        self.assertEqual(ch.conn.walks[1][0], (0, 12000))
        # Near the goal the ordinary short walk takes over.
        me.y = 29000
        ch.state.last_travel_order = -1e9
        ch.state.travel_position = None
        ch._travel(goal, 9.0, "hunt x")
        self.assertEqual(ch.conn.moves, [goal])

    def test_one_off_walks_use_the_route_when_far(self):
        me = SimpleNamespace(x=0.0, y=0.0)
        route = [(0, 0)] + [(0, 1000 * k) for k in range(1, 31)]
        ch = _walker(me, route)
        self.assertTrue(ch._walk_toward(route[-1]))            # the Forsaken City portal walk
        self.assertEqual(ch.conn.walks, [route[1:13]])
        self.assertTrue(ch._walk_toward((0, 1500)))
        self.assertEqual(ch.conn.moves, [(0, 1500)])

    def test_a_route_round_a_lake_is_not_cut_across_the_water(self):
        me = SimpleNamespace(x=0.0, y=0.0)
        # Down one bank of a lake (x 300-700 is water), across the far end, back up the other.
        route = [(0, 0), (0, 8000), (1000, 8000), (1000, 0), (1000, -5000)]
        ch = _walker(me, route)
        ch.conn.walkable = lambda x, y: not (300 < x < 700 and y < 7900)
        ch._travel(route[-1], 1.0, "hunt x")
        me.x, me.y = 0.0, 100.0                 # still at the start; (1000, 0) is 1000 away, over water
        ch._route_left(me)
        self.assertEqual(ch.route["i"], 1)

    def test_progress_counts_along_the_route_not_in_a_straight_line(self):
        me = SimpleNamespace(x=0.0, y=0.0)
        route = [(0, 0), (0, 3000), (6000, 3000), (6000, 0)]
        ch = _walker(me, route)
        ch._travel((6000, 0), 1.0, "hunt x")
        start_left = ch.trip[1]
        me.x, me.y = 0, 2900            # further from the goal in a straight line, closer by road
        ch._travel((6000, 0), 4.0, "hunt x")
        self.assertLess(ch.trip[1], start_left - 1000)
        self.assertEqual(ch.trip[2], 4.0)

    def test_no_way_there_gives_up_at_once_and_tells_the_party(self):
        told = []
        society = SimpleNamespace(spot_unreachable=lambda ch, spot, now: told.append(spot))
        me = SimpleNamespace(x=0.0, y=0.0)
        ch = _walker(me, None, society)
        self.assertTrue(ch._travel((40000, 0), 1.0, "hunt far"))
        ch._give_up_if_stuck(1.0, "garner:far:1")
        self.assertIn("garner:far:1", ch.mind.unreachable)
        self.assertGreater(ch.mind.unreachable["garner:far:1"], 1000)
        self.assertEqual(told, ["garner:far:1"])
        self.assertEqual([k for k, _ in ch.events_seen], ["no_route", "stuck"])

    def test_a_route_that_stalls_is_planned_once_more_before_giving_up(self):
        me = SimpleNamespace(x=0.0, y=0.0)
        route = [(0, 0), (0, 3000), (6000, 3000), (6000, 0)]
        ch = _walker(me, route)
        ch._travel((6000, 0), 1.0, "hunt x")
        ch._give_up_if_stuck(40.0, "garner:x:1")
        self.assertNotIn("garner:x:1", ch.mind.unreachable)   # first: plan again
        ch._travel((6000, 0), 41.0, "hunt x")
        self.assertTrue(ch.route["retried"])
        ch._give_up_if_stuck(80.0, "garner:x:1")
        self.assertIn("garner:x:1", ch.mind.unreachable)      # then: give up


class StallWatchdog(unittest.TestCase):
    def _hunter(self, me, spot_point):
        from topbots import live_character as lc
        ch = _walker(me, None)
        ch.decision = SimpleNamespace(activity="hunt", spot="garner:panda:30", point=spot_point)
        ch._progress_mark, ch._progress_at = None, 0.0
        ch.acting_by = "hunt"
        ch._nearby = lambda r: [SimpleNamespace(id=7, name="Panda", x=me.x + 600, y=me.y)]
        ch.state.target = 7
        ch.s = SimpleNamespace(hunt_radius=2000)
        return ch, lc

    def test_a_hunter_that_stands_still_drops_its_target_and_thinks_again(self):
        me = SimpleNamespace(x=100.0, y=100.0, xp=5, level=20, hp=600, dead=False, bag_known=False,
                             bag_free=lambda: 3)
        ch, lc = self._hunter(me, (30000.0, 100.0))
        ch._watch_for_stall(0.0)
        ch._watch_for_stall(lc.STALL_AFTER - 1)
        self.assertEqual(ch.events_seen, [])
        ch._watch_for_stall(lc.STALL_AFTER + 1)
        kind, fields = ch.events_seen[-1]
        self.assertEqual(kind, "stalled")
        self.assertEqual(fields["target"], "Panda")
        self.assertEqual(fields["target_distance"], 600)
        self.assertIsNone(ch.state.target)
        self.assertIn(7, ch.state.gone)
        self.assertEqual(ch.conn.stops, 1)
        self.assertIn("garner:panda:30", ch.mind.unreachable)     # far from a spot it never reached
        self.assertEqual(ch.next_think, lc.STALL_AFTER + 1)

    def test_any_change_counts_as_progress(self):
        me = SimpleNamespace(x=100.0, y=100.0, xp=5, level=20, hp=600, dead=False, bag_known=False)
        ch, lc = self._hunter(me, (100.0, 100.0))
        for t in range(0, 120, 10):
            me.hp = 600 - t                       # taking or dealing a fight's damage
            ch._watch_for_stall(float(t))
        self.assertEqual(ch.events_seen, [])

    def test_resting_is_not_a_stall(self):
        me = SimpleNamespace(x=100.0, y=100.0, xp=5, level=20, hp=600, dead=False, bag_known=False)
        ch, lc = self._hunter(me, None)
        ch.decision.activity = "rest"
        for t in range(0, 200, 10):
            ch._watch_for_stall(float(t))
        self.assertEqual(ch.events_seen, [])


class PartiesDropSpotsNobodyCanReach(unittest.TestCase):
    def test_the_vote_skips_a_spot_a_member_cannot_reach(self):
        from topbots.live_society import PartyPlan, Society
        import random as _r
        soc = Society.__new__(Society)
        soc.plans, soc.events, soc.log, soc.rng = {}, None, lambda *a: None, _r.Random(1)
        soc.next_step = 50.0
        key = frozenset({"a", "b"})
        blocked_at = {"a": {}, "b": {}}

        def member(name):
            ch = SimpleNamespace(name=name, area_key=None, area_quiet_since=None, next_think=0.0,
                                 profile=SimpleNamespace(chattiness=0.5), areas=lambda: [], _line=lambda *a, **k: None)
            ch.conn = SimpleNamespace(party_roster=lambda: ["a", "b"])
            ch.situation = lambda now: SimpleNamespace(party_spot=None)
            ch.mind = SimpleNamespace(vote=lambda sit: {"far": 5.0, "near": 1.0},
                                      unreachable=blocked_at[name])
            return ch
        a, b = member("a"), member("b")
        soc._plan_parties(0.0, [a, b])
        self.assertEqual(soc.plans[key].spot, "far")
        blocked_at["b"]["far"] = 10_000.0
        soc.spot_unreachable(b, "far", 20.0)
        self.assertEqual(soc.next_step, 20.0)
        soc._plan_parties(20.0, [a, b])                   # within the settle time, yet it moves
        self.assertEqual(soc.plans[key].spot, "near")
        self.assertLessEqual(len(soc.plans[key].votes), 10)


class RetreatEnds(unittest.TestCase):
    def test_a_chased_character_with_its_hp_back_turns_to_fight(self):
        from topbots.mind import RETREAT_MAX, Decision, Mind, Profile, Situation
        m = Mind(Profile.for_name("Rin"))
        sit = Situation(now=100.0, wall=1_000_000.0, name="Rin", level=19, job="Herbalist",
                        map_name="garner", hp_pct=95, sp_pct=90, potions=5, bag_free=5, spots=[],
                        threats=1)
        m.current, m.since = Decision("retreat", "HP low"), 99.0
        self.assertNotEqual(m.decide(sit).reason, "still being chased")
        sit.hp_pct = m.retreat_line(sit) + 5
        m.current, m.since = Decision("retreat", "HP low"), 99.0
        self.assertEqual(m.decide(sit).reason, "still being chased")
        m.current, m.since = Decision("retreat", "HP low"), 100.0 - RETREAT_MAX - 1
        self.assertNotEqual(m.decide(sit).reason, "still being chased")


class RefusedAttacks(unittest.TestCase):
    def test_a_refused_attack_leaves_that_monster(self):
        from topbots.adapter_top import ACTION_SKILL
        from topbots.live_party import PartyMember
        pm = PartyMember.__new__(PartyMember)
        seen = []
        pm._attack_refused = lambda now, reason: seen.append(reason)
        pm.conn = SimpleNamespace(item_failures=[], action_failures=[(1.0, ACTION_SKILL, "bad path")],
                                  bag_events=[], me=lambda: SimpleNamespace(name="X"))
        pm.state = SimpleNamespace(seen_failures=0, seen_action_failures=0, seen_bag_events=0,
                                   target=42, gone={}, attack_refusals=0, move_refusals=0,
                                   loot_skip=set())
        pm.log = lambda *a: None
        PartyMember._read_item_news(pm, 5.0)
        self.assertIsNone(pm.state.target)
        self.assertEqual(pm.state.gone, {42: 5.0})
        self.assertEqual(seen, ["bad path"])

    def test_an_attack_with_no_way_in_picks_another_monster(self):
        from topbots.live_party import PartyMember
        pm = PartyMember.__new__(PartyMember)
        seen = []
        pm._attack_refused = lambda now, reason: seen.append(reason)
        pm.fighter = None
        pm.conn = SimpleNamespace(attack=lambda tid: False)
        pm.s = SimpleNamespace(attack_every=3.0)
        pm.state = SimpleNamespace(fought={}, last_fight_at=0, last_target_type=None, last_target_level=0,
                                   seen_monster_types=set(), target=None, last_attack=-1e9,
                                   timer_intervals={}, gone={}, busy_until=0.0)
        pm.log = lambda *a: None
        PartyMember._attack(pm, SimpleNamespace(id=9, name="Panda", level=17), 3.0)
        self.assertEqual(pm.state.gone, {9: 3.0})
        self.assertIsNone(pm.state.target)
        self.assertEqual(seen, ["no way to reach it"])


class ShopNotices(unittest.TestCase):
    def test_the_servers_sold_notice_completes_a_sale(self):
        from topbots.live_cake_buyer import LiveCakeBuyer
        me = SimpleNamespace(bag_known=True, bag_ids={10000: 50}, gold=100, bag_free=lambda: 5, name="X",
                             x=0.0, y=0.0)
        conn = SimpleNamespace(map_name="garner", me=lambda: me, bag_slots=lambda: {23: (1000, 21)},
                               sysinfo=[(10.5, "Sold 6 [Blurry Blueprint] item, received 30 gold, total: 201218")])
        buyer = LiveCakeBuyer(conn, log=lambda *a: None)
        buyer.vendor = SimpleNamespace(x=0.0, y=0.0)
        buyer.phase, buyer.selling, buyer.sale_sent_at = "selling", (23, 1000, 21, "Blurry Blueprint"), 10.0
        buyer.next_action_at, buyer.wait_until = 0.0, 99.0
        self.assertTrue(buyer.step(11.0, in_fight=False))
        self.assertEqual(buyer.phase, "trade")
        self.assertEqual(buyer.sold_names, ["Blurry Blueprint"])
        # Without the notice (and the stack untouched) it keeps waiting, as before.
        conn.sysinfo = []
        buyer.phase, buyer.selling, buyer.sale_sent_at = "selling", (23, 1000, 21, "Blurry Blueprint"), 20.0
        self.assertTrue(buyer.step(21.0, in_fight=False))
        self.assertEqual(buyer.phase, "selling")


if __name__ == "__main__":
    unittest.main()
