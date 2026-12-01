"""The character-AI runner must not load the retired scripted chooser."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from run_ai_world import require_mind_enabled  # noqa: E402


class AIWorldImportBoundaryTests(unittest.TestCase):
    def test_live_runner_refuses_a_disabled_mind(self):
        with self.assertRaisesRegex(ValueError, "no stand-in or scripted fallback"):
            require_mind_enabled({"mind": {"enabled": False}})

    def test_live_runner_requires_an_enabled_model_mind(self):
        settings = {"enabled": True, "provider": "ollama", "model": "test-model"}
        self.assertIs(require_mind_enabled({"mind": settings}), settings)

    def test_model_runner_does_not_import_scripted_character_or_manager(self):
        code = (
            "import run_ai_world, sys; "
            "forbidden = {'topbots.mind', 'topbots.live_character', "
            "'topbots.live_party', 'topbots.live_society', 'topbots.manager', "
            "'topbots.brain'}; "
            "loaded = forbidden.intersection(sys.modules); "
            "assert not loaded, f'legacy chooser imported: {sorted(loaded)}'"
        )
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, text=True,
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
