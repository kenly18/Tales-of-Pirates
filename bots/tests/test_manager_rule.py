"""Rule 0 (owner, 2026-11-30): a bot that is not managed by an AI does not run.

Run with:  python3 -m pytest -q tests/test_manager_rule.py   (from the bots folder)
"""
import contextlib
import io
import json
import secrets as token_secrets
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

import manage  # noqa: E402
from topbots.manager import (IntentBox, LlamaPlanner, ManagerLease, read_lease,
                             write_lease)  # noqa: E402
from topbots.mind import Intent  # noqa: E402


class StatusDisplayTests(unittest.TestCase):
    def test_status_tolerates_characters_whose_first_snapshot_is_partial(self):
        d = Path(tempfile.mkdtemp())
        state = d / "state"
        state.mkdir()
        (state / "world.json").write_text(json.dumps({"online": [
            {"bot": "Ayla", "level": None, "hp_pct": None, "activity": None, "party": []},
        ]}), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(manage.cmd_status(d, SimpleNamespace(bot=None)), 0)
        self.assertIn("Ayla", out.getvalue())
        self.assertIn("HP   ?%", out.getvalue())
        self.assertIn("starting", out.getvalue())
        self.assertIn("XP        ?", out.getvalue())

try:
    import cryptography  # noqa: F401
except ImportError:  # pragma: no cover
    cryptography = None

NOW = datetime(2026, 11, 30, 2, 45, tzinfo=timezone(timedelta(hours=-5)))


class LeaseTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "manager.json"

    def test_nobody_checked_in_means_not_managed(self):
        ok, who, _, why = read_lease(self.path, NOW)
        self.assertFalse(ok)
        self.assertIn("no AI manager", why)

    def test_a_check_in_is_valid_until_it_runs_out(self):
        write_lease(self.path, "ChatGPT", 2, "testing", wall=NOW)
        self.assertTrue(read_lease(self.path, NOW + timedelta(hours=1))[0])
        ok, who, _, why = read_lease(self.path, NOW + timedelta(hours=2, minutes=1))
        self.assertFalse(ok)
        self.assertEqual(who, "ChatGPT")
        self.assertIn("ran out", why)

    def test_check_ins_are_limited_to_12_hours(self):
        with self.assertRaises(ValueError):
            write_lease(self.path, "Claude", 13, wall=NOW)
        self.path.write_text(json.dumps({"manager": "Claude", "since": NOW.isoformat(),
                                         "until": (NOW + timedelta(days=30)).isoformat()}))
        self.assertFalse(read_lease(self.path, NOW)[0])

    def test_a_broken_or_anonymous_file_is_not_a_manager(self):
        self.path.write_text("{nope")
        self.assertFalse(read_lease(self.path, NOW)[0])
        self.path.write_text(json.dumps({"manager": "", "since": NOW.isoformat(),
                                         "until": (NOW + timedelta(hours=1)).isoformat()}))
        self.assertFalse(read_lease(self.path, NOW)[0])

    def test_the_world_rereads_the_file(self):
        lease = ManagerLease(self.path, every=0)
        self.assertFalse(lease.check(1.0))
        write_lease(self.path, "Claude", 1)
        self.assertTrue(lease.check(2.0))
        self.path.unlink()
        self.assertFalse(lease.check(3.0))


class ManageToolTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.world = self.dir / "world.toml"
        self.world.write_text('[world]\ndata_dir = "data"\n', encoding="utf-8")

    def run_tool(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = manage.main(["--world", str(self.world), *argv])
        return code, out.getvalue()

    def test_tell_needs_a_check_in_first(self):
        code, text = self.run_tool("tell", "Ayla", "seek_party", "--by", "ChatGPT", "--reason", "x")
        self.assertEqual(code, 1)
        self.assertIn("check in first", text)

    def test_check_in_status_tell_and_check_out(self):
        self.assertEqual(self.run_tool("checkin", "--by", "ChatGPT", "--hours", "1")[0], 0)
        code, text = self.run_tool("status")
        self.assertIn("MANAGED", text)
        code, _ = self.run_tool("tell", "Ayla", "prefer_spot", "spot=garner:bubbleclam:2",
                                "--by", "ChatGPT", "--reason", "Snails are crowded")
        self.assertEqual(code, 0)
        data = json.loads((self.dir / "data" / "intents" / "Ayla.json").read_text())
        entry = data["intents"][-1]
        self.assertEqual((entry["verb"], entry["args"], entry["source"]),
                         ("prefer_spot", {"spot": "garner:bubbleclam:2"}, "ChatGPT"))
        self.assertEqual(self.run_tool("checkout", "--by", "Claude")[0], 1)   # not Claude's
        self.assertEqual(self.run_tool("checkout", "--by", "ChatGPT")[0], 0)
        self.assertIn("NOT MANAGED", self.run_tool("status")[1])


class IntentMemoryTests(unittest.TestCase):
    def test_a_restart_does_not_apply_old_instructions_again(self):
        d = Path(tempfile.mkdtemp())
        applied = []
        ch = SimpleNamespace(name="Ayla")
        (d / "Ayla.json").write_text(json.dumps({"intents": [
            {"seq": 5, "verb": "seek_party", "args": {}, "reason": "lonely", "source": "ChatGPT"}]}))
        box = IntentBox(d, ch, log=lambda *_: None)
        with patch.object(IntentBox, "validate", lambda self, raw, now: (True, "ok", raw)), \
                patch.object(IntentBox, "apply", lambda self, intent, now: applied.append(intent)):
            box.poll(0.0)
            self.assertEqual(len(applied), 1)
            again = IntentBox(d, ch, log=lambda *_: None)        # the world restarted
            again.poll(0.0)
        self.assertEqual(len(applied), 1)


class CharacterPlannerTests(unittest.TestCase):
    def test_first_plans_are_spread_and_staleness_is_per_character(self):
        planner = LlamaPlanner(SimpleNamespace(model="test"), every_seconds=60,
                               max_workers=1, character_names=("Ayla", "Bram", "Cora"))
        try:
            self.assertEqual([planner._first_delay(n) for n in planner.character_names], [0, 20, 40])
            self.assertEqual(planner.stale_characters(("Ayla", "Bram"), 299, 0), [])
            planner.last_success_by_character["Ayla"] = 200
            self.assertEqual(planner.stale_characters(("Ayla", "Bram"), 301, 0), ["Bram"])
            self.assertEqual(planner.stale_characters(("Ayla",), 381, 0), ["Ayla"])
            planner.mark_online("Bram", 1000)
            self.assertEqual(planner.stale_characters(("Bram",), 1299, 0), [])
        finally:
            planner.close()

    def test_plan_is_recorded_and_major_character_change_requests_a_new_one(self):
        from topbots import manager as manager_module

        class FakeOllama:
            model = "test-model"

            def chat(self, *_args):
                return json.dumps({"action": {"verb": "prefer_spot",
                    "args": {"spot": "garner:clams:1"}, "reason": "safer XP"}})

        level = [9]
        me = SimpleNamespace(level=9, job="Newbie", bag_ids={})
        conn = SimpleNamespace(map_name="garner", me=lambda: me, job_id=lambda: 0,
                               skill_levels=lambda: {}, party_roster=lambda: [])
        character = SimpleNamespace(name="Ayla", conn=conn, knowledge=None, character_ai_status={},
                                    mind=SimpleNamespace(intents=[]))
        areas = [{"key": "garner:clams:1", "monster": "Bubble Clam", "level": 8}]
        applied = []
        box = SimpleNamespace(
            validate=lambda raw, now: (True, "ok", Intent(
                raw["seq"], raw["verb"], raw.get("args", {}), raw.get("reason", ""),
                raw.get("source", "character_ai"), now + 600)),
            _ack=lambda *_args: None,
            apply=lambda intent, _now: (applied.append(intent) or True),
        )
        planner = LlamaPlanner(FakeOllama(), every_seconds=60, max_workers=1,
                               character_names=("Ayla",))
        safe_state = {"bot": "Ayla", "job": "Newbie", "map": "garner", "level": 9}
        try:
            with patch.object(manager_module, "character_state", return_value=safe_state), \
                    patch.object(manager_module, "planning_guide_context", return_value={}), \
                    patch.object(manager_module, "live_game_knowledge", return_value={
                        "current_map_areas": [{"key": "garner:clams:1"}]}):
                planner.step(100, character, box, areas)       # initialize the stagger
                planner.step(100.1, character, box, areas)     # request the first plan
                deadline = time.monotonic() + 2
                while not planner.pending["Ayla"].done() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(planner.pending["Ayla"].done())
                planner.step(101, character, box, areas)       # consume the result
                self.assertEqual(character.character_ai_status["last_result"], "applied")
                self.assertEqual(character.character_ai_status["last_plan"][0]["reason"], "safer XP")
                self.assertEqual(len(applied), 1)
                self.assertTrue(planner.has_plan("Ayla", 101))

                me.level = 10
                planner.step(116, character, box, areas)       # level-up triggers new reasoning
                self.assertEqual(character.character_ai_status["trigger"], "world_change")
                self.assertIn("Ayla", planner.pending)
                planner.mark_online("Ayla", 117)
                self.assertFalse(planner.has_plan("Ayla", 117))
        finally:
            planner.close()


@unittest.skipIf(cryptography is None, "live tests need the cryptography package")
class WorldObeysTheRule(unittest.TestCase):
    """run_world.py on the mock GateServer: nobody plays without a manager."""

    def setUp(self):
        from mock_gate import MockGate
        from test_live import ACCOUNTS, _tables
        self.accounts = {name: (token_secrets.token_urlsafe(24), character)
                         for name, (_old_password, character) in ACCOUNTS.items()}
        self.gate = MockGate(self.accounts)
        self.dir = Path(tempfile.mkdtemp())
        self.world = self.dir / "world.toml"
        self.world.write_text(f"""
[server]
host = "127.0.0.1"
port = {self.gate.port}
resource_dir = "{Path(_tables()).as_posix()}"

[world]
data_dir = "data"

[manager]
character_ai_provider = "external"  # this test covers the lease; no local model is needed
require_character_ai = true

[[bot]]
account = "lead"
character = "Ayla"
[[bot]]
account = "f1"
character = "Bram"
""", encoding="utf-8")
        account_secrets = self.dir / "secrets.toml"
        entries = [f"{name} = {json.dumps(self.accounts[name][0])}" for name in ("lead", "f1")]
        account_secrets.write_text("[accounts]\n" + "\n".join(entries) + "\n", encoding="utf-8")
        self.argv = ["run_world.py", str(self.world), "--secrets", str(account_secrets)]
        self.data = self.dir / "data"

    def tearDown(self):
        self.gate.close()

    def run_world(self, seconds: float, during=None) -> str:
        import run_world
        out = io.StringIO()
        argv = self.argv + ["--minutes", str(seconds / 60)]
        worker = None
        if during is not None:
            worker = threading.Thread(target=during, daemon=True)
            worker.start()
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out):
            run_world.main()
        if worker is not None:
            worker.join(timeout=5)
        return out.getvalue()

    def events(self, kind: str) -> list:
        rows = []
        for f in (self.data / "logs").glob("*.jsonl"):
            rows += [json.loads(line) for line in f.read_text().splitlines()]
        return [r for r in rows if r["type"] == kind]

    def test_without_a_manager_nobody_logs_in(self):
        text = self.run_world(4)
        self.assertIn("no AI manager", text)
        self.assertEqual(self.events("login"), [])

    def test_a_check_in_brings_them_online_and_its_end_logs_them_off(self):
        def manager():
            time.sleep(1.0)
            write_lease(self.data / "manager.json", "Claude", 1)
            time.sleep(7.0)
            (self.data / "manager.json").unlink()
        text = self.run_world(14, during=manager)
        self.assertEqual({r["bot"] for r in self.events("login")}, {"Ayla", "Bram"}, text)
        offs = [r for r in self.events("logout") if "no AI manager" in r.get("reason", "")]
        self.assertEqual({r["bot"] for r in offs}, {"Ayla", "Bram"}, text)
        # They logged out the way the client does (CMD_CM_LOGOUT), not by dropping the line.
        self.assertEqual(sorted(self.gate.logouts), ["f1", "lead"], text)


if __name__ == "__main__":
    unittest.main()

