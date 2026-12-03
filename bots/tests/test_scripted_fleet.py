"""Run the actual fleet supervisor and stop command against a loopback gate."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from test_live import MockGate, _tables


class FleetTest(unittest.TestCase):
    def test_stop_releases_the_account_after_play(self):
        gate = MockGate({"lead": ("demo", "Ayla")})
        self.addCleanup(gate.close)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resource = Path(_tables()).as_posix()
            (root / "party.toml").write_text(
                f'[server]\nhost="127.0.0.1"\nport={gate.port}\nresource_dir="{resource}"\n'
                '[schedule]\nalways_on=true\n[[member]]\naccount="lead"\ncharacter="Ayla"\n')
            secrets = root / "demo.toml"
            secrets.write_text('[accounts]\nlead="demo"\n')
            runner = Path(__file__).resolve().parents[1] / "run_scripted_parties.py"
            args = [sys.executable, str(runner), "--root", tmp, "--secrets", str(secrets)]
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as proc:
                try:
                    end = time.monotonic() + 25
                    while proc.poll() is None and not gate.actions and time.monotonic() < end:
                        time.sleep(.1)
                    subprocess.run(args + ["--stop"], check=True, capture_output=True)
                    output, _ = proc.communicate(timeout=25)
                    self.assertEqual(proc.returncode, 0, output)
                    self.assertTrue(gate.actions)
                    self.assertIn("lead", gate.logouts)
                finally:
                    if proc.poll() is None:
                        proc.terminate()
