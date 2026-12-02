"""Measured movement and emergency behavior, without depending on live-server timing."""
from types import SimpleNamespace
import math
import unittest

from topbots.safety import SafetyReflex
from topbots.travel import ARRIVED, NO_PROGRESS, Travel


class FakeConnection:
    def __init__(self, x=0, y=0, hp=100, max_hp=100, attackers=(), move=True):
        self.clock = 0.0
        self.actor = SimpleNamespace(id=1, x=x, y=y, hp=hp, max_hp=max_hp, sp=100, max_sp=100,
                                     bag_ids={}, dead=False)
        self.actor.hp_pct = lambda: 100.0 * self.actor.hp / self.actor.max_hp
        self.enemies = list(attackers)
        self.move = move
        self.moves = []
        self.stopped = 0
        self.used = []
        self.restores = {}
        self.terrain = None
        self.world_catalog = SimpleNamespace(map_starts={"garner": (1000.0, 1000.0)})

    def now(self):
        return self.clock

    def me(self):
        return self.actor

    def nearby(self, _radius):
        return self.enemies

    def stop_action(self):
        self.stopped += 1

    def move_to(self, x, y):
        self.moves.append((x, y))
        if self.move:
            self.actor.x, self.actor.y = x, y
        return self.move

    def use_item(self, item):
        self.used.append(item)
        return True

    def walkable(self, _x, _y):
        return True


class SafetyTests(unittest.TestCase):
    def test_travel_reports_arrival_only_after_observed_position_reaches_radius(self):
        conn = FakeConnection()
        events = []
        trip = Travel(conn, (1000, 1000), radius=100, event=lambda k, **v: events.append((k, v)))
        self.assertEqual(trip.step(0), "walking")
        self.assertTrue(conn.moves)
        self.assertEqual(trip.step(1), ARRIVED)
        self.assertEqual([v["phase"] for k, v in events if k == "travel" and v.get("phase") == "arrived"],
                         ["arrived"])

    def test_travel_reports_no_progress_after_bounded_repath_attempts(self):
        conn = FakeConnection(move=False)
        trip = Travel(conn, (1000, 1000), event=lambda *_a, **_k: None,
                      progress_seconds=2, max_repaths=0, leg_every=0.2)
        self.assertEqual(trip.step(0), "walking")
        self.assertEqual(trip.step(2), NO_PROGRESS)

    def test_travel_backs_off_instead_of_resending_a_stalled_move_every_tick(self):
        conn = FakeConnection(move=False)
        trip = Travel(conn, (1000, 1000), event=lambda *_a, **_k: None,
                      progress_seconds=20, max_repaths=1, leg_every=2)
        trip.step(0)
        trip.step(1)
        self.assertEqual(len(conn.moves), 1)
        trip.step(2)
        self.assertEqual(len(conn.moves), 1)
        trip.step(3)
        trip.step(4)
        trip.step(5)
        self.assertEqual(len(conn.moves), 2)

    def test_low_hp_without_attackers_holds_position_and_logs_one_outcome(self):
        conn = FakeConnection(hp=10)
        events = []
        reflex = SafetyReflex(conn, "Ayla", lambda k, **v: events.append((k, v)),
                              town_point=lambda: conn.world_catalog.map_starts["garner"])
        rules = {"safety": {"retreat_hp": 35}, "heal_items": []}
        self.assertEqual(reflex.step(0, rules), "safe_wait")
        self.assertEqual(reflex.step(1, rules), None)
        outcomes = [v for k, v in events if k == "safety_outcome"]
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes[0]["result"], "safe_wait")

    def test_critical_login_snapshot_without_new_damage_can_still_walk_to_safety(self):
        conn = FakeConnection(hp=1, move=False)
        events = []
        reflex = SafetyReflex(conn, "Ayla", lambda k, **v: events.append((k, v)),
                              town_point=lambda: conn.world_catalog.map_starts["garner"])
        rules = {"safety": {"retreat_hp": 35}, "heal_items": []}

        self.assertEqual(reflex.step(0.0, rules), "safe_wait")
        # A single low HP snapshot with no attacker must not be misread as new
        # damage in retreat or send the character on a futile walk.
        self.assertEqual(reflex.step(0.2, rules), None)
        self.assertFalse(reflex.failed)
        self.assertEqual(len([v for k, v in events if k == "safety_outcome"]), 1)

    def test_safe_start_holds_low_hp_until_recovery_or_a_new_threat(self):
        conn = FakeConnection(hp=1)
        events = []
        reflex = SafetyReflex(conn, "Ayla", lambda k, **v: events.append((k, v)),
                              town_point=lambda: (conn.actor.x, conn.actor.y))
        rules = {"safety": {"retreat_hp": 35}, "heal_items": []}

        self.assertEqual(reflex.step(0.0, rules), "safe_wait")
        self.assertEqual(reflex.step(0.2, rules), None)
        self.assertEqual(len([v for k, v in events if k == "safety_start"]), 1)

        conn.enemies = [SimpleNamespace(kind="monster", hp=100, target_id=1, x=100, y=0)]
        self.assertEqual(reflex.step(2.0, rules), "active")
        self.assertEqual(len([v for k, v in events if k == "safety_start"]), 2)

    def test_unconfirmed_escape_without_a_safe_route_fails_once(self):
        attacker = SimpleNamespace(kind="monster", hp=100, target_id=1, x=100, y=0)
        conn = FakeConnection(hp=10, attackers=[attacker], move=False)
        events = []
        reflex = SafetyReflex(conn, "Ayla", lambda k, **v: events.append((k, v)), town_point=lambda: None)
        rules = {"safety": {"retreat_hp": 35}, "heal_items": []}
        self.assertEqual(reflex.step(0, rules), "active")
        self.assertEqual(reflex.step(5, rules), "active")
        self.assertEqual(reflex.step(10, rules), "failed")
        self.assertEqual(reflex.step(11, rules), "failed")
        outcomes = [v for k, v in events if k == "safety_outcome"]
        self.assertEqual(len(outcomes), 1)
        self.assertTrue(reflex.failed)

    def test_stalled_return_without_attacker_enters_recovery_hold(self):
        conn = FakeConnection(hp=10, move=False)
        events = []
        reflex = SafetyReflex(conn, "Ayla", lambda k, **v: events.append((k, v)))
        reflex.episode = {
            "id": "Ayla-safety-test", "trigger": "hard_floor", "started": 0.0,
            "hp_start": 10.0, "hp_min": 10.0, "last_hp": 10.0,
            "last_damage": None, "pos0": (conn.actor.x, conn.actor.y),
            "phase": "town", "tried": [], "moved": False,
            "travel": Travel(conn, (1000, 1000), event=lambda *_a, **_k: None,
                              progress_seconds=1, max_repaths=0, leg_every=0.2),
        }
        rules = {"safety": {"retreat_hp": 35}, "heal_items": []}

        self.assertEqual(reflex.step(0.0, rules), "active")
        self.assertEqual(reflex.step(2.0, rules), "safe_wait")
        outcome = next(v for k, v in events if k == "safety_outcome")
        self.assertEqual(outcome["result"], "safe_wait")
        self.assertEqual(outcome["attackers_end"], 0)

    def test_overlapping_monster_does_not_make_escape_target_current_position(self):
        attacker = SimpleNamespace(kind="monster", hp=100, target_id=1, x=0, y=0)
        conn = FakeConnection(hp=20, attackers=[attacker])
        events = []
        reflex = SafetyReflex(conn, "Ayla", lambda k, **v: events.append((k, v)))
        rules = {"safety": {"retreat_hp": 35}, "heal_items": []}

        self.assertEqual(reflex.step(0.0, rules), "active")
        target = next(v["to"] for k, v in events if k == "safety_phase" and v.get("phase") == "escape")
        self.assertGreater(math.hypot(target[0] - conn.actor.x, target[1] - conn.actor.y), 150)

    def test_escape_waits_for_quiet_window_without_reissuing_completed_move(self):
        attacker = SimpleNamespace(kind="monster", hp=100, target_id=1, x=0, y=0)
        conn = FakeConnection(hp=20, attackers=[attacker])
        events = []
        reflex = SafetyReflex(conn, "Ayla", lambda k, **v: events.append((k, v)))
        rules = {"safety": {"retreat_hp": 35}, "heal_items": []}

        self.assertEqual(reflex.step(0.0, rules), "active")
        self.assertEqual(reflex.step(0.2, rules), "active")
        for now in (1.0, 2.0, 3.0):
            self.assertEqual(reflex.step(now, rules), "active")
        escapes = [v for k, v in events if k == "safety_phase" and v.get("phase") == "escape"]
        self.assertEqual(len(escapes), 1)
        self.assertEqual(reflex.step(5.1, rules), "escaped")


if __name__ == "__main__":
    unittest.main()

