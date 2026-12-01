"""The live model-owned runner must not load the retired scripted chooser."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WorldImportBoundaryTests(unittest.TestCase):
    def test_live_runner_does_not_import_scripted_character_or_manager(self):
        code = ("import run_world, sys; "
                "forbidden = {'topbots.mind', 'topbots.live_character', "
                "'topbots.live_party', 'topbots.live_society', 'topbots.manager'}; "
                "loaded = forbidden.intersection(sys.modules); "
                "assert not loaded, f'legacy chooser imported: {sorted(loaded)}'")
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, text=True,
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()

