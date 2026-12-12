"""Live run 2026-12-11: the runner froze for 10-70 s at a time and the bots stopped levelling.

* A trip searched cell by cell took 1-4 s on Garner (30 s on the owner's PC); one with no way at
  all (Vicious Baby Squids on a shore no walk reaches) spent its whole budget first. Every bot
  waited each time. Routes are now searched over walkable stretches, and the map's walkable
  regions say at once when there is no way.
* Bots that waited for their turn at a route search were judged stuck, their spot was struck
  off and the party walked elsewhere: 1,274 stalls, 4,339 plan changes in 50 minutes.
* The new characters asked the server 346 times to delete a manual it would not delete.
"""
from __future__ import annotations

import math
import random
import struct
import tempfile
import unittest
from pathlib import Path
from types import MethodType, SimpleNamespace

from topbots import terrain as T
from topbots.terrain import AREA_BRIDGE, AREA_LAND, TerrainMap

SIZE = 128


def _map(root: Path, name: str, blocked=(), water_columns=(), bridge_rows=()) -> TerrainMap:
    """SIZE x SIZE block cells. ``blocked``: block cells with an obstacle. ``water_columns``:
    area columns that are sea (2 block cells wide each); ``bridge_rows``: area rows where those
    columns are a bridge instead."""
    block = bytearray(8 + SIZE // 8 * SIZE)
    struct.pack_into("<ii", block, 0, SIZE, SIZE)
    for x, y in blocked:
        block[8 + y * (SIZE // 8) + x // 8] |= 0x80 >> (x % 8)
    half = SIZE // 2
    area = bytearray(8 + half * half * 3)
    struct.pack_into("<II", area, 0, half, half)
    for ay in range(half):
        for ax in range(half):
            mask = AREA_LAND
            if ax in water_columns:
                mask = AREA_BRIDGE if ay in bridge_rows else 0
            struct.pack_into("<HB", area, 8 + (ay * half + ax) * 3, mask, 1)
    d = root / name
    d.mkdir()
    (d / f"{name}.blk").write_bytes(block)
    (d / f"{name}.atr").write_bytes(area)
    return TerrainMap.load(root, name)


def _world(cell):
    return cell[0] * 50 + 25, cell[1] * 50 + 25


class Regions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_stretches_hold_exactly_the_walkable_cells(self):
        rng = random.Random(4)
        blocked = {(rng.randrange(SIZE), rng.randrange(SIZE)) for _ in range(3000)}
        t = _map(self.root, "speckled", blocked, water_columns=(30, 31))
        for y in range(SIZE):
            for x in range(SIZE):
                self.assertEqual(t._cell_run(x, y) >= 0, t._path_cell_walkable(x, y), (x, y))

    def test_water_splits_the_map_and_a_bridge_joins_it(self):
        sea = tuple(range(29, 36))                       # block columns 58-71
        split = _map(self.root, "split", water_columns=sea)
        west, east = _world((10, 50)), _world((100, 50))
        self.assertTrue(split.same_region(*west, *_world((10, 120))))
        self.assertFalse(split.same_region(*west, *east))
        self.assertIsNone(split.same_region(*west, *_world((65, 50))))      # far out in the water
        self.assertTrue(split.same_region(*west, *_world((59, 50))))       # a step off the shore
        bridged = _map(self.root, "bridged", water_columns=sea, bridge_rows=(20,))
        self.assertTrue(bridged.same_region(*west, *east))

    def test_cells_touching_only_at_a_corner_are_not_joined(self):
        # A wall of obstacles with one diagonal "gap": the cells either side meet only at a
        # corner, which a walk may not squeeze past.
        blocked = {(64, y) for y in range(SIZE) if y != 60} | {(65, y) for y in range(SIZE) if y != 61}
        t = _map(self.root, "corner", blocked)
        self.assertFalse(t.same_region(*_world((20, 20)), *_world((100, 20))))
        self.assertIsNone(t.long_route(*_world((20, 20)), *_world((100, 20))))
        opened = _map(self.root, "opened", blocked - {(65, 60)})
        self.assertTrue(opened.same_region(*_world((20, 20)), *_world((100, 20))))


class FastRoutes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        T.take_search_stats()

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_way_to_another_island_is_known_without_a_search(self):
        t = _map(self.root, "islands", water_columns=(32, 33))
        west, east = _world((10, 50)), _world((100, 50))
        self.assertIsNone(t.long_route(*west, *east))
        self.assertIsNone(t.find_path(*west, *east))
        stats = T.take_search_stats()
        self.assertEqual(stats["short"], 0)               # no cell-by-cell search was run
        self.assertEqual(stats["no_way"], 2)
        leg = t.find_path(*west, *east, max_expansions=300, partial=True)
        self.assertIsNotNone(leg)                         # a partial walk still goes toward it
        self.assertLess(math.hypot(leg[-1][0] - east[0], leg[-1][1] - east[1]),
                        math.hypot(west[0] - east[0], west[1] - east[1]))

    def test_a_route_round_a_wall_through_its_gap(self):
        wall = {(64, y) for y in range(8, SIZE)}             # open at the top only
        t = _map(self.root, "wall", wall)
        start, goal = (60 * 50 + 25, 120 * 50 + 25), (70 * 50 + 25, 120 * 50 + 25)
        route = t.long_route(*start, *goal)
        self.assertEqual(route[0], start)
        self.assertEqual(route[-1], goal)
        self.assertTrue(any(p[1] < 8 * 50 for p in route), "it should go round through the gap")
        for a, b in zip(route, route[1:]):
            self.assertTrue(t._segment_walkable(a, b), f"{a} -> {b} crosses a block")
        stats = T.take_search_stats()
        self.assertEqual((stats["long"], stats["no_way"]), (1, 0))

    def test_every_leg_of_every_route_is_a_straight_walk(self):
        # Off-centre starts and goals next to obstacles: the first and last legs used to clip
        # a blocked corner (10 of ~1,000 legs on the real Garner).
        rng = random.Random(11)
        blocked = {(rng.randrange(SIZE), rng.randrange(SIZE)) for _ in range(2500)}
        blocked |= {(x, 40) for x in range(10, SIZE)} | {(90, y) for y in range(40, SIZE - 12)}
        t = _map(self.root, "maze", blocked)
        checked = 0
        while checked < 150:
            a = (rng.uniform(0, SIZE * 50), rng.uniform(0, SIZE * 50))
            b = (rng.uniform(0, SIZE * 50), rng.uniform(0, SIZE * 50))
            if not t.walkable(*b) or t.same_region(*a, *b) is not True:
                continue
            route = t.long_route(*a, *b)
            self.assertIsNotNone(route, (a, b))
            self.assertEqual(route[0], (int(a[0]), int(a[1])))
            self.assertEqual(route[-1], (int(b[0]), int(b[1])))
            legs = list(zip(route, route[1:]))
            if not t.walkable(*a):
                legs = legs[1:]                          # the step off a blocked cell's edge
            for p, q in legs:
                self.assertTrue(t._segment_walkable(p, q), f"{a} -> {b}: {p} -> {q}")
            checked += 1


class EdgeOfABlockedCell(unittest.TestCase):
    """Live run 2026-12-11: 5 of 50 bots stood exactly on the edge of a blocked cell (where the
    server stops a walk into an obstacle) and every route from there failed: 2,758 times in 80 minutes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        rock = {(x, y) for x in range(40, 60) for y in range(60, 80)}
        self.t = _map(Path(self.tmp.name), "rocky", rock)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_walk_starts_by_stepping_off_onto_open_ground(self):
        edge = (45 * 50 + 20, 60 * 50)                 # on the line, inside the rock's top row
        self.assertFalse(self.t.walkable(*edge))
        goal = (45 * 50 + 25, 100 * 50 + 25)             # straight below, past the rock
        for route in (self.t.long_route(*edge, *goal),
                      self.t.find_path(*edge, *goal, max_expansions=5000)):
            self.assertIsNotNone(route)
            self.assertEqual(route[0], edge)
            self.assertEqual(route[1], (45 * 50 + 25, 59 * 50 + 25))   # the open cell just above
            self.assertEqual(route[-1], goal)
            for a, b in zip(route[1:], route[2:]):
                self.assertTrue(self.t._segment_walkable(a, b), f"{a} -> {b}")
        self.assertTrue(self.t.same_region(*edge, *goal))

    def test_deep_in_rock_there_is_still_no_way(self):
        inside = (50 * 50 + 25, 70 * 50 + 25)            # ten cells from any open ground
        self.assertIsNone(self.t.open_point_near(*inside))
        self.assertIsNone(self.t.long_route(*inside, 100, 100))
        self.assertIsNone(self.t.find_path(*inside, 100, 100))
        self.assertIsNone(self.t.same_region(*inside, 100, 100))


class _SpotConn:
    map_name = "garner"

    def region(self, x, y):
        return 2 if x > 50_000 else 1


class SpotsNoWalkReaches(unittest.TestCase):
    def test_spots_in_another_region_are_left_out_unless_the_owner_named_them(self):
        from topbots.live_character import LiveCharacter
        areas = [{"key": "garner:near:1", "monster": "Near", "level": 10, "x": 1000.0, "y": 0.0},
                 {"key": "garner:squid:1", "monster": "Squid", "level": 10, "x": 90_000.0, "y": 0.0},
                 {"key": "garner:far:1", "monster": "Far", "level": 10, "x": 80_000.0, "y": 0.0}]
        ch = SimpleNamespace(conn=_SpotConn(), areas=lambda: areas)
        me = SimpleNamespace(x=0.0, y=0.0)
        views = LiveCharacter._spot_views(ch, me, 1, 20, set(), [])
        self.assertEqual([v.key for v in views], ["garner:near:1"])
        views = LiveCharacter._spot_views(ch, me, 1, 20, {"garner:far:1"}, [])
        self.assertEqual([v.key for v in views], ["garner:near:1", "garner:far:1"])


def _stalled(reachable):
    from topbots import live_character as lc
    me = SimpleNamespace(x=100.0, y=100.0, xp=5, level=20, hp=600, dead=False, bag_known=False)
    told = []
    conn = SimpleNamespace(me=lambda: me, stops=0, orders_sent=0, last_self_action_at=0.0)
    conn.stop_action = lambda: setattr(conn, "stops", conn.stops + 1)
    if reachable is not None:
        conn.reachable = lambda x, y: reachable
    ch = lc.LiveCharacter.__new__(lc.LiveCharacter)
    ch.conn = conn
    ch.decision = SimpleNamespace(activity="hunt", spot="garner:panda:30", point=(30000.0, 100.0))
    ch._progress_mark, ch._progress_at = None, 0.0
    ch.acting_by = "hunt"
    ch._nearby = lambda r: [SimpleNamespace(id=7, name="Panda", x=me.x + 600, y=me.y)]
    ch.state = SimpleNamespace(target=7, gone={}, travel_position=None, last_travel_order=0.0)
    ch.s = SimpleNamespace(hunt_radius=2000)
    ch.mind = SimpleNamespace(unreachable={})
    ch.society = SimpleNamespace(spot_unreachable=lambda c, spot, now: told.append(spot))
    ch.trip = ch.route = None
    ch.events_seen = []
    ch._event = lambda kind, **f: ch.events_seen.append((kind, f))
    return ch, conn, told, lc


class StallsStrikeOffOnlySpotsWithNoWay(unittest.TestCase):
    def test_a_stall_on_the_way_to_a_spot_the_map_joins_keeps_the_spot(self):
        ch, conn, told, lc = _stalled(reachable=True)
        ch._watch_for_stall(0.0)
        conn.orders_sent = 9                              # orders went out, nothing came back
        ch._watch_for_stall(lc.STALL_AFTER + 1)
        kind, fields = ch.events_seen[-1]
        self.assertEqual(kind, "stalled")
        self.assertEqual(fields["orders"], 9)
        self.assertEqual(fields["server_quiet"], int(lc.STALL_AFTER + 1))
        self.assertIsNone(ch.state.target)                # still drops the target, stops, thinks
        self.assertEqual(conn.stops, 1)
        self.assertNotIn("garner:panda:30", ch.mind.unreachable)
        self.assertEqual(told, [])                        # and the party is not sent elsewhere

    def test_with_no_way_on_the_map_the_spot_is_struck_off(self):
        ch, conn, told, lc = _stalled(reachable=False)
        ch._watch_for_stall(0.0)
        ch._watch_for_stall(lc.STALL_AFTER + 1)
        self.assertIn("garner:panda:30", ch.mind.unreachable)
        self.assertEqual(told, ["garner:panda:30"])


class WaitingIsNotBeingStuck(unittest.TestCase):
    def test_waiting_for_a_turn_at_the_route_search_never_gives_the_spot_up(self):
        from tests.test_responsiveness import _walker
        from topbots import live_character as lc
        me = SimpleNamespace(x=0.0, y=0.0)
        ch = _walker(me, [(0, 0), (0, 40000)])
        ch._progress_at = 0.0
        lc._PLAN_GATE[0] = 1e9                            # someone else's search has the runner
        try:
            for t in range(1, 120, 5):
                self.assertTrue(ch._travel((0, 40000), float(t), "hunt far"))
                ch._give_up_if_stuck(float(t), "garner:far:1")
        finally:
            lc._PLAN_GATE[0] = 0.0
        self.assertNotIn("garner:far:1", ch.mind.unreachable)
        self.assertEqual(ch._progress_at, 116.0)
        self.assertEqual(ch.conn.walks, [])


class RunnerPauses(unittest.TestCase):
    def test_a_held_up_runner_moves_every_clock_on_by_the_lost_time(self):
        from topbots.live_character import LiveCharacter
        ch = SimpleNamespace(_progress_at=100.0, trip=[(1, 2), 5000.0, 100.0], area_quiet_since=95.0,
                             shopper=SimpleNamespace(wait_until=130.0),
                             promoter=SimpleNamespace(wait_until=50.0))   # an old, spent deadline
        LiveCharacter._after_runner_pause(ch, 100.0)
        LiveCharacter._after_runner_pause(ch, 100.2)                     # a normal round
        self.assertEqual((ch._progress_at, ch.trip[2]), (100.0, 100.0))
        LiveCharacter._after_runner_pause(ch, 130.2)                     # 30 s held up
        self.assertAlmostEqual(ch._progress_at, 129.8)
        self.assertAlmostEqual(ch.trip[2], 129.8)
        self.assertAlmostEqual(ch.area_quiet_since, 124.8)
        self.assertAlmostEqual(ch.shopper.wait_until, 159.8)
        self.assertEqual(ch.promoter.wait_until, 50.0)


class _Trash:
    """A bag whose server refuses to delete the manual (item 444) and deletes the rest."""

    def __init__(self, refuse_with=None):
        self.me_ = SimpleNamespace(bag_known=True, bag_free=lambda: 10, bag_ids={444: 1, 4264: 1})
        self.refuse_with = refuse_with
        self.delete_failures = []
        self.last_delete_sent = None
        self.asked = []
        self.clock = 0.0

    def me(self):
        return self.me_

    def discard_one_leftover(self, blocked=()):
        item = next((i for i in sorted(self.me_.bag_ids) if i not in blocked and self.me_.bag_ids[i]), None)
        if item is None:
            return False, None
        self.asked.append(item)
        self.last_delete_sent = (item, self.clock)
        if item == 444:
            if self.refuse_with:
                self.delete_failures.append((self.clock, item, self.refuse_with))
        else:
            self.me_.bag_ids[item] -= 1
        return True, {444: "Tier 1 Promotion Manual", 4264: "Fireworks"}[item]

    def discard_one_safe_stack(self, blocked=()):
        return False, None


class RefusedDeletions(unittest.TestCase):
    def _ch(self, conn):
        from topbots.live_character import LiveCharacter
        events = []
        ch = SimpleNamespace(conn=conn, next_trash=0.0, next_leftover=0.0,
                             _event=lambda kind, **f: events.append((kind, f)))
        ch._trash_settled = MethodType(LiveCharacter._trash_settled, ch)
        ch._trash_sent = MethodType(LiveCharacter._trash_sent, ch)
        return ch, events, LiveCharacter

    def _run(self, conn, until):
        ch, events, lc = self._ch(conn)
        t = 0.0
        while t < until:
            conn.clock = t
            lc._trash_junk(ch, t, busy=False)
            t += 0.5
        return events

    def test_a_refused_item_waits_a_minute_then_two_and_the_reason_is_written_down(self):
        conn = _Trash(refuse_with="bag locked")
        events = self._run(conn, 150.0)
        refused = [f for k, f in events if k == "trash_refused"]
        self.assertEqual([f["reason"] for f in refused], ["bag locked", "bag locked"])
        self.assertEqual([f["retry_in"] for f in refused], [60, 120])
        self.assertEqual(conn.asked.count(444), 2)        # not 80 times
        self.assertEqual(conn.asked.count(4264), 1)       # the others still go

    def test_no_answer_and_no_change_counts_as_refused(self):
        conn = _Trash(refuse_with=None)
        events = self._run(conn, 30.0)
        refused = [f for k, f in events if k == "trash_refused"]
        self.assertEqual(len(refused), 1)
        self.assertEqual(refused[0]["reason"], "no change in the bag")


class DeletionAnswers(unittest.TestCase):
    def test_a_refusal_after_a_deletion_is_the_deletion_s_not_a_pickup_s(self):
        try:
            from topbots.adapter_top import ACTION_ITEM_FAILED, MC_NOTIACTION, TopConnection, _Message
        except ImportError:
            self.skipTest("adapter needs cryptography")
        conn = TopConnection.__new__(TopConnection)
        conn._me = SimpleNamespace(id=7)
        conn._entities, conn._self_actor = {}, None
        conn.item_failures, conn.delete_failures = [], []
        conn._pending_pick = (555, conn.now() - 1.0)       # an older pickup still open
        conn._pending_delete = (444, conn.now())
        failed = struct.pack(">II", 7, 1) + bytes((ACTION_ITEM_FAILED,)) + struct.pack(">H", 6)
        conn._handle_packet(_Message(MC_NOTIACTION, failed))
        self.assertEqual([(i, r) for _t, i, r in conn.delete_failures], [(444, "can't be deleted")])
        self.assertEqual(conn.item_failures, [])
        conn._handle_packet(_Message(MC_NOTIACTION, failed))  # now it is the pickup's
        self.assertEqual([(i, r) for _t, i, r in conn.item_failures], [(555, "can't be deleted")])


class TimingNamesTheSlowBots(unittest.TestCase):
    def test_the_minute_report_names_the_slowest_bots_and_tick(self):
        from topbots.manager import RunnerTiming
        t = RunnerTiming(every=1)
        t.add_bot("A", 0.010, "hunt")
        t.add_bot("B", 2.500, "shopping")
        t.add_bot("A", 0.020, "hunt")
        report = t.round_done(0.0, 2.6, 2) or t.round_done(2.0, 0.1, 2)
        self.assertEqual(report["slowest_tick"], {"bot": "B", "ms": 2500, "doing": "shopping"})
        self.assertEqual(list(report["slowest_bots_ms"]), ["B", "A"])


if __name__ == "__main__":
    unittest.main()
