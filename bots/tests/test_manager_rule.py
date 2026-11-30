"""Rule 0 (owner, 2026-11-30): a bot that is not managed by an AI does not run.

Run with:  python3 -m pytest -q tests/test_manager_rule.py   (from the bots folder)
"""
import contextlib
import io
import json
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
from topbots.manager import IntentBox, ManagerLease, read_lease, write_lease  # noqa: E402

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


@unittest.skipIf(cryptography is None, "live tests need the cryptography package")
class WorldObeysTheRule(unittest.TestCase):
    """run_world.py on the mock GateServer: nobody plays without a manager."""

    def setUp(self):
        from mock_gate import MockGate
        from test_live import ACCOUNTS, _tables
        self.gate = MockGate(ACCOUNTS)
        self.dir = Path(tempfile.mkdtemp())
        self.world = self.dir / "world.toml"
        self.world.write_text(f"""
[server]
host = "127.0.0.1"
port = {self.gate.port}
resource_dir = "{Path(_tables()).as_posix()}"

[world]
data_dir = "data"

[[bot]]
account = "lead"
character = "Ayla"
[[bot]]
account = "f1"
character = "Bram"
""", encoding="utf-8")
        secrets = self.dir / "secrets.toml"
        secrets.write_text('[accounts]\nlead = "pw-lead"\nf1 = "pw-f1"\n', encoding="utf-8")
        self.argv = ["run_world.py", str(self.world), "--secrets", str(secrets)]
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
