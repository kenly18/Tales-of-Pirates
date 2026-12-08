"""The owner view must use recorded state safely and keep feedback local."""
import json
import tempfile
import unittest
from pathlib import Path

from datetime import datetime

from control_room_data import (alerts, character_state, event_key, recent_events, recent_feedback,
                               recent_trace, record_feedback, world_state)

NOW = datetime(2026, 12, 8, 12, 0, 0).timestamp()


def ts(seconds_ago: float) -> str:
    return datetime.fromtimestamp(NOW - seconds_ago).isoformat(timespec="seconds")


def flags(state=None, events=(), acks=None, watch=None, now=NOW):
    base = {"hp_pct": 90, "position": [100, 100], "default_skill": 25, "bag": "5/24",
            "stat_points": 0, "skill_points": 0, "reserved_skill_points": 0,
            "decision": {"activity": "hunt"}}
    base.update(state or {})
    return alerts("Bot01", base, list(events), acks or {}, {} if watch is None else watch, now)


class ControlRoomDataTests(unittest.TestCase):
    def test_reads_state_events_trace_and_saves_feedback(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("state", "logs", "rl-traces"):
                (root / name).mkdir()
            state = {"bot": "BotBlade", "level": 15, "position": [12, 34]}
            (root / "state" / "world.json").write_text(json.dumps({"online": [{"bot": "BotBlade"}]}))
            (root / "state" / "BotBlade.json").write_text(json.dumps(state))
            (root / "logs" / "BotBlade-20261208.jsonl").write_text(
                json.dumps({"bot": "BotBlade", "type": "move", "to": [22, 34]}) + "\n")
            (root / "rl-traces" / "BotBlade.jsonl").write_text(json.dumps({"state": {"xp": 5}}) + "\n")
            self.assertEqual(world_state(root)[0]["online"][0]["bot"], "BotBlade")
            self.assertEqual(character_state(root, "BotBlade"), state)
            events = recent_events(root, "BotBlade")
            self.assertEqual(events[0]["type"], "move")
            self.assertEqual(recent_trace(root, "BotBlade")[0]["state"]["xp"], 5)
            record_feedback(root, "BotBlade", "stuck", "Walk around the fence", state, events)
            saved = json.loads((root / "owner-feedback" / "BotBlade.jsonl").read_text())
            self.assertEqual(saved["state"]["position"], [12, 34])
            self.assertEqual(saved["note"], "Walk around the fence")
            self.assertEqual(recent_feedback(root, "BotBlade")[0]["id"], saved["id"])

    def test_rejects_path_traversal_and_unknown_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaises(ValueError):
                character_state(root, "../BotBlade")
            with self.assertRaises(ValueError):
                record_feedback(root, "BotBlade", "execute", "", {}, [])

    def test_fifty_character_snapshot_is_readable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "state").mkdir()
            online = []
            for number in range(50):
                name = f"Bot{number:02d}"
                online.append({"bot": name, "level": 15, "hp_pct": 75, "activity": "hunt"})
                (root / "state" / f"{name}.json").write_text(
                    json.dumps({"bot": name, "position": [2000 + number, 3000], "bag": "10/24"}))
            (root / "state" / "world.json").write_text(json.dumps({"online": online}))
            world, age = world_state(root)
            self.assertEqual(len(world["online"]), 50)
            self.assertEqual(character_state(root, "Bot49")["position"], [2049, 3000])
            self.assertLess(age, 10)


class EventKeyTests(unittest.TestCase):
    def test_the_key_names_one_event_whatever_arrives_later(self):
        # Review of PR #28: picking by list position attached the wrong event after a refresh.
        first = [{"ts": ts(30), "type": "stuck", "spot": "a"}, {"ts": ts(20), "type": "move", "to": [1, 2]}]
        picked = event_key(first[0])
        later = first + [{"ts": ts(5), "type": "decision", "reason": "new"}]
        by_key = {event_key(e): e for e in reversed(later[-30:])}
        self.assertEqual(by_key[picked]["type"], "stuck")
        self.assertNotEqual(event_key(first[0]), event_key(first[1]))
        self.assertNotEqual(event_key({"ts": "t", "type": "x", "a": 1}), event_key({"ts": "t", "type": "x", "a": 2}))


class AlertTests(unittest.TestCase):
    def test_a_healthy_hunter_has_no_flags(self):
        self.assertEqual(flags(), [])

    def test_basic_flags(self):
        self.assertIn("DEAD", flags({"dead": True}))
        self.assertIn("LOW HP", flags({"hp_pct": 20}))
        self.assertIn("FULL BAG", flags({"bag": "24/24"}))
        self.assertIn("NO ATTACK (weapon)", flags({"default_skill": 0}))

    def test_idle_needs_a_minute_standing_still_with_nothing_to_hit(self):
        watch = {}
        self.assertEqual(flags(watch=watch, now=NOW), [])
        self.assertEqual(flags({"position": [110, 100]}, watch=watch, now=NOW + 30), [])
        self.assertIn("IDLE 70s", flags({"position": [105, 104]}, watch=watch, now=NOW + 70))
        self.assertEqual(flags({"position": [400, 100]}, watch=watch, now=NOW + 80), [])   # moved
        resting = {}
        flags({"decision": {"activity": "rest"}}, watch=resting, now=NOW)
        self.assertEqual(flags({"decision": {"activity": "rest"}}, watch=resting, now=NOW + 300), [])
        fighting = {}
        flags({"target": 77}, watch=fighting, now=NOW)
        self.assertEqual(flags({"target": 77}, watch=fighting, now=NOW + 300), [])

    def test_back_and_forth_between_two_grounds(self):
        spots = ["a", "b", "a", "b"]
        events = [{"ts": ts(500 - 100 * i), "type": "decision", "activity": "hunt", "spot": s}
                  for i, s in enumerate(spots)]
        self.assertIn("BACK AND FORTH a / b", flags(events=events))
        self.assertEqual(flags(events=events[:3]), [])                     # only 2 switches
        moving_on = [{"ts": ts(500 - 100 * i), "type": "decision", "activity": "hunt", "spot": s}
                     for i, s in enumerate(["a", "b", "c", "d"])]
        self.assertEqual(flags(events=moving_on), [])

    def test_hp_stalls_deaths_stuck_and_rejected_orders(self):
        self.assertIn("HP NOT RECOVERING", flags(events=[{"ts": ts(60), "type": "potion_stalled"}]))
        self.assertIn("HP NOT RECOVERING", flags(events=[{"ts": ts(60), "type": "hurt_step_away"}]))
        self.assertEqual(flags(events=[{"ts": ts(600), "type": "potion_stalled"}]), [])
        deaths = [{"ts": ts(100), "type": "death"}, {"ts": ts(1000), "type": "death"}]
        self.assertIn("DIED 2x IN 30 MIN", flags(events=deaths))
        self.assertEqual(flags(events=deaths[:1]), [])
        stuck = [{"ts": ts(100), "type": "stuck"}, {"ts": ts(300), "type": "stuck"}]
        self.assertIn("STUCK 2x IN 10 MIN", flags(events=stuck))
        acks = {"7": {"status": "rejected", "why": "spot is above the level phase", "at": ts(60)},
                "6": {"status": "accepted", "at": ts(30)}}
        self.assertIn("ORDER REJECTED: spot is above the level phase", flags(acks=acks))
        old = {"7": {"status": "rejected", "why": "x", "at": ts(3600)}}
        self.assertEqual(flags(acks=old), [])

    def test_unspent_points_only_after_ten_minutes_and_reserved_points_do_not_count(self):
        watch = {}
        self.assertEqual(flags({"stat_points": 3, "target": 9}, watch=watch, now=NOW), [])
        self.assertIn("UNSPENT POINTS", flags({"stat_points": 3, "target": 9}, watch=watch, now=NOW + 601))
        self.assertEqual(flags({"stat_points": 0, "target": 9}, watch=watch, now=NOW + 602), [])
        reserved = {}
        flags({"skill_points": 2, "reserved_skill_points": 2, "target": 9}, watch=reserved, now=NOW)
        self.assertEqual(flags({"skill_points": 2, "reserved_skill_points": 2, "target": 9}, watch=reserved, now=NOW + 900), [])


try:
    from streamlit.testing.v1 import AppTest
except ImportError:                       # streamlit is only installed on the PC that runs the page
    AppTest = None


@unittest.skipIf(AppTest is None, "streamlit is not installed")
class ControlRoomPageTests(unittest.TestCase):
    """Runs the real page with Streamlit's test harness (review of PR #29)."""

    def _world(self, root: Path, online: bool = True):
        import os
        from topbots.manager import write_lease
        data = root / "bot-data"
        for name in ("state", "logs", "intents"):
            (data / name).mkdir(parents=True, exist_ok=True)
        (root / "world.toml").write_text('[world]\ndata_dir = "bot-data"\n')
        bots = [{"bot": "Bot01", "level": 12, "hp_pct": 90, "activity": "hunt"}] if online else []
        (data / "state" / "world.json").write_text(json.dumps({"online": bots, "areas": {"garner": []}}))
        (data / "state" / "Bot01.json").write_text(json.dumps({"bot": "Bot01", "map": "garner",
                                                                "position": [1, 2]}))
        write_lease(data / "manager.json", "Kenly", 1, "test")
        os.environ["CONTROL_ROOM_WORLD"] = str(root / "world.toml")
        os.environ["CONTROL_ROOM_TEST"] = "1"
        return data

    def _page(self):
        return AppTest.from_file(str(Path(__file__).resolve().parent.parent / "control_room.py"),
                                 default_timeout=30).run()

    def test_a_confirmed_stop_checks_out_without_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            data = self._world(Path(folder))
            page = self._page()
            stop = next(b for b in page.button if b.label.startswith("Check out and stop"))
            self.assertTrue(stop.disabled)                               # needs the confirm tick
            page.checkbox(key="confirm_stop").check().run()
            stop = next(b for b in page.button if b.label.startswith("Check out and stop"))
            self.assertFalse(stop.disabled)
            stop.click().run()
            self.assertEqual(len(page.exception), 0, [e.value for e in page.exception])
            self.assertFalse(page.checkbox(key="confirm_stop").value)    # reset for next time
            self.assertFalse((data / "manager.json").exists())          # really checked out

    def test_actions_without_an_area_can_be_sent_when_the_map_has_no_areas(self):
        with tempfile.TemporaryDirectory() as folder:
            self._world(Path(folder))
            page = self._page()
            send = next(b for b in page.button if b.label == "Send validated action")
            self.assertFalse(send.disabled)


if __name__ == "__main__":
    unittest.main()
