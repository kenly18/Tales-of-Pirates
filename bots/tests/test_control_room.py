"""The owner view must use recorded state safely and keep feedback local."""
import json
import tempfile
import unittest
from pathlib import Path

from control_room_data import character_state, recent_events, recent_feedback, recent_trace, record_feedback, world_state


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


if __name__ == "__main__":
    unittest.main()
