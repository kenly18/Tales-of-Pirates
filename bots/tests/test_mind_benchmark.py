"""Offline benchmark fixtures and scoring checks; no model or server is contacted."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.bench_mind import evaluate_property
from topbots.orders import Context


class MindBenchmarkTests(unittest.TestCase):
    def test_fixture_has_25_named_scenarios(self):
        doc = json.loads((ROOT / "tests" / "mind_cases.json").read_text(encoding="utf-8"))
        cases = doc["cases"]
        self.assertGreaterEqual(len(cases), 25)
        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        self.assertTrue(all(case.get("must") for case in cases))

    def test_property_scoring_checks_order_and_rules(self):
        context = Context(name="A", level=9, areas=[{"key": "g1", "level": 8,
                            "monsters": [{"name": "Sea Snail", "level": 8}]}], skills={475})
        raw = {"reflection": "I will rest less and improve XP.",
               "rules": {"safety": {"retreat_hp": 40}, "when_attacked": "retreat",
                         "invites": {"accept_from": ["Mira"]}, "combat": {"skills": [475]}},
               "queue": [{"do": "hunt", "args": {"area": "g1", "targets": ["Sea Snail"]},
                          "expect": {"kills_min": 1}}]}
        self.assertTrue(evaluate_property(raw, context, {"kind": "hunt_level_at_most", "level": 9}))
        self.assertTrue(evaluate_property(raw, context, {"kind": "targets_allowed_area"}))
        self.assertTrue(evaluate_property(raw, context, {"kind": "retreat_hp_at_least", "value": 35}))
        self.assertTrue(evaluate_property(raw, context, {"kind": "accepts_invite_from", "name": "Mira"}))
        self.assertTrue(evaluate_property(raw, context, {"kind": "combat_skills_subset"}))


if __name__ == "__main__":
    unittest.main()

