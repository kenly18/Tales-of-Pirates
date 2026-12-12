"""Live run 2026-12-10: every bot reacted only once every 2.5-13 seconds.

The runner gives each character one tick per round, and a round took 2.5-13 s (measured from the
rl-trace timestamps, which were set to one a second). A profile of the runner's own work for 50
characters (no network) found 970 ms a round on a fast machine: 624 ms re-voting every party's
spot every second, 320 ms rewriting the state files (with every hunting area of the map) every
second. These tests hold the fixes in place.
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import control_room_data as data  # noqa: E402
from topbots import live_society  # noqa: E402
from topbots.live_society import PLAN_EVERY, Society  # noqa: E402
from topbots.manager import RunnerTiming, StateWriter  # noqa: E402
from topbots.mind import Mind, Profile, Situation, SpotView, Intent  # noqa: E402


class TimingReport(unittest.TestCase):
    def test_a_report_once_a_minute_with_round_times_and_packets(self):
        t = RunnerTiming(every=60)
        conn = SimpleNamespace(packets_handled=0, packet_seconds=0.0)
        now = 0.0
        report = None
        while report is None:
            t.add("tick", 0.05)
            t.add("society", 0.01)
            conn.packets_handled += 100
            conn.packet_seconds += 0.002
            t.count_packets(conn)
            report = t.round_done(now, 0.25, online=50)
            now += 0.25
        self.assertEqual(report["online"], 50)
        self.assertAlmostEqual(report["round_p50"], 0.25)
        self.assertAlmostEqual(report["phases_ms"]["tick"], 50.0)
        self.assertGreater(report["packets_per_s"], 300)
        self.assertIsNone(t.round_done(now, 0.2, online=50))       # a new minute starts


class PartiesVoteNowAndThen(unittest.TestCase):
    def test_a_party_with_a_spot_re_votes_every_few_seconds_not_every_round(self):
        votes = []

        class Member:
            def __init__(self, name):
                self.name = name
                self.offline = False
                self.area_key, self.area_quiet_since = None, None
                self.profile = SimpleNamespace(chattiness=0.0)
                self.conn = SimpleNamespace(me=lambda: SimpleNamespace(level=10),
                                            party_roster=lambda: ["A", "B"])
                self.mind = SimpleNamespace(vote=lambda sit: votes.append(1) or {"s1": 1.0},
                                            owner_spot=lambda sit: (None, ""))
                self.decision = None

            def situation(self, now):
                return SimpleNamespace(party_spot=None)

            def areas(self):
                return [{"key": "s1", "monster": "Piglet"}]

            def _line(self, *a, **k):
                pass

        soc = Society(log=lambda *_: None, every=(1.0, 1.0))
        a, b = Member("A"), Member("B")
        soc.join(a)
        soc.join(b)
        soc._match = lambda now, chars: None
        for second in range(0, int(PLAN_EVERY * 3)):
            soc.step(float(second))
        # two members x (a first vote + one every PLAN_EVERY seconds), not 60 votes
        self.assertLessEqual(len(votes), 2 * 4)
        self.assertEqual(next(iter(soc.plans.values())).spot, "s1")


class ScoreOnceASituation(unittest.TestCase):
    def test_spot_scores_are_the_same_as_before_and_intents_still_count(self):
        mind = Mind(Profile("Ayla"))
        sit = Situation(now=10.0, wall=time.time(), name="Ayla", level=15, job="Swordsman",
                        map_name="garner", hp_pct=100, sp_pct=100, potions=5, bag_free=10)
        a = SpotView("garner:piglet:1", "Piglet", 14, 0.0, 0.0, 1000.0, 0, spawns=6)
        b = SpotView("garner:bear:1", "Bear", 16, 0.0, 0.0, 1000.0, 0, spawns=6)
        sit.spots = [a, b]
        first = mind.score_spot(a, sit)[0]
        self.assertEqual(first, mind.score_spot(a, sit)[0])
        mind.add_intent(Intent(1, "prefer_spot", {"spot": "garner:bear:1"}, "go", "Owner", 1e9))
        self.assertGreater(mind.score_spot(b, sit)[0], 50)          # the owner's order, seen at once
        mind.add_intent(Intent(2, "avoid_spot", {"spot": "garner:piglet:1"}, "no", "Owner", 1e9))
        self.assertLessEqual(mind.score_spot(a, sit)[0], -1e9)


class LighterStateFiles(unittest.TestCase):
    def test_areas_are_written_once_and_the_control_room_merges_them_back(self):
        d = Path(tempfile.mkdtemp())
        ch = SimpleNamespace(name="Ayla", areas=lambda: [{"key": "garner:piglet:1", "monster": "Piglet",
                                                           "level": 10, "x": 1, "y": 2, "spawns": 4}])
        w = StateWriter(d / "state", every=0)
        import topbots.manager as manager
        real = manager.character_state
        manager.character_state = lambda ch, now: {"bot": ch.name, "level": 10, "job": "Newbie", "map": "garner",
                                                   "hp_pct": 100, "party": [], "decision": None}
        try:
            w.write(1.0, [ch], None)
            first = (d / "state" / "areas.json").stat().st_mtime_ns
            time.sleep(0.01)
            w.write(2.0, [ch], None)
            self.assertEqual((d / "state" / "areas.json").stat().st_mtime_ns, first)
        finally:
            manager.character_state = real
        world = json.loads((d / "state" / "world.json").read_text(encoding="utf-8"))
        self.assertNotIn("areas", world)
        merged, age = data.world_state(d)
        self.assertEqual([a["key"] for a in merged["areas"]["garner"]], ["garner:piglet:1"])
        self.assertEqual([b["bot"] for b in merged["online"]], ["Ayla"])

    def test_in_the_background_the_runner_only_hands_over_the_snapshot(self):
        # Live run 2026-12-11: ~300 ms of every 5 s went to writing 51 files on the runner.
        d = Path(tempfile.mkdtemp())
        ch = SimpleNamespace(name="Ayla", areas=lambda: [])
        w = StateWriter(d / "state", every=0, background=True)
        import topbots.manager as manager
        real_state, real_write = manager.character_state, manager._write_text
        writes = []

        def slow_write(path, text):
            time.sleep(0.2)                              # a slow disk
            writes.append(path.name)
            real_write(path, text)
        manager.character_state = lambda ch, now: {"bot": ch.name, "level": int(now), "job": "Newbie",
                                                   "map": "garner", "hp_pct": 100, "party": [], "decision": None}
        manager._write_text = slow_write
        try:
            w.write(0.5, [ch], None)                     # a new map: areas.json is written at once
            started = time.perf_counter()
            for now in (1.0, 2.0, 3.0):
                w.write(now, [ch], None)
            self.assertLess(time.perf_counter() - started, 0.15)   # the runner did not wait
            deadline = time.time() + 5
            while time.time() < deadline:
                state = d / "state" / "Ayla.json"
                if state.exists() and json.loads(state.read_text(encoding="utf-8"))["level"] == 3:
                    break
                time.sleep(0.05)
        finally:
            manager.character_state, manager._write_text = real_state, real_write
        self.assertEqual(json.loads((d / "state" / "Ayla.json").read_text(encoding="utf-8"))["level"], 3)
        self.assertLess(writes.count("Ayla.json"), 3)                 # a waiting snapshot gave way

    def test_the_control_room_adds_up_shard_files(self):
        d = Path(tempfile.mkdtemp())
        (d / "state").mkdir()
        (d / "state" / "world.json").write_text(json.dumps({"online": [{"bot": "A"}], "parties": []}))
        (d / "state" / "world-2.json").write_text(json.dumps({"online": [{"bot": "B"}], "parties": []}))
        merged, _age = data.world_state(d)
        self.assertEqual(sorted(b["bot"] for b in merged["online"]), ["A", "B"])


class ControlRoomStats(unittest.TestCase):
    def test_the_five_stats_the_client_shows_with_the_build(self):
        state = {"job": "Swordsman", "career": {"class": "Swordsman", "then": "Crusader"},
                 "stats": {"str": 5, "dex": 18, "agi": 8, "con": 13, "sta": 5, "luk": 5}}
        self.assertEqual(data.stat_rows(state),
                         [("Str", 5), ("Agi", 8), ("Con", 13), ("Spr", 5), ("Acc", 18)])
        build, summary = data.stat_build(state)
        self.assertEqual(build, "Crusader")
        self.assertEqual(summary, "4 STR : 1 AGI")


if __name__ == "__main__":
    unittest.main()
