import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.monitoring import (StructuredLogger, bot_likeness_score,
                                daily_rollup, redact)  # noqa: E402
from topbots.motivation import Motivation  # noqa: E402
from topbots.planning import DailyPlan, RoutineLibrary  # noqa: E402
from topbots.safety import (GROUND_RULES, SendRateLimiter,
                            kill_switch_active, owner_trade_allowed)  # noqa: E402
from topbots.traces import HumanTrace, TraceRecorder, trace_near  # noqa: E402


class ManagementTests(unittest.TestCase):
    def test_redaction_and_jsonl_schema(self):
        text = "password=secret 10.0.0.2"
        self.assertNotIn("secret", redact(text))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "bot.jsonl")
            logger = StructuredLogger("Ayla", path, "s1")
            event = logger.emit("decision", "heal", hp=38)
            self.assertEqual(event["schema"], 1)
            self.assertIn("utc", event)
            self.assertTrue(path.is_file())

    def test_motivation_weights_and_daily_plan(self):
        profile = Motivation(achievement=0.5, social=0.25, immersion=0.25).normalized
        self.assertAlmostEqual(profile.achievement + profile.social + profile.immersion, 1)
        with tempfile.TemporaryDirectory() as d:
            plan = DailyPlan("Ayla", goals=["hunt", "sell"])
            plan.revise("bag full")
            plan.save(Path(d, "plan.json"))
            routines = RoutineLibrary(Path(d, "routines.json"))
            self.assertTrue(routines.verify("sell-run", {"success": True}))

    def test_trace_recording_nearby_and_safety(self):
        with tempfile.TemporaryDirectory() as d:
            recorder = TraceRecorder(Path(d, "owner.jsonl"))
            recorder.record("garner", 100, 200, "move", 1)
            trace = HumanTrace("garner", [(100, 200), (200, 200)])
            self.assertEqual(trace_near(trace, 120, 200), (200, 200))
            self.assertTrue(owner_trade_allowed("Owner", "Owner", ("Bram",)))
            self.assertFalse(owner_trade_allowed("Owner", "Stranger", ("Bram",)))
            stop = Path(d, "STOP")
            self.assertFalse(kill_switch_active(stop))
            stop.write_text("stop", encoding="utf-8")
            self.assertTrue(kill_switch_active(stop))
        self.assertIn("never scam", " ".join(GROUND_RULES))

    def test_likeness_and_rollup(self):
        events = [{"event_type": "death"}, {"event_type": "refusal"},
                  {"event_type": "party", "duration_s": 60, "activity": "party"},
                  {"event_type": "decision", "activity": "hunt", "lag_ms": 50}]
        score = bot_likeness_score(events)
        self.assertIn("score", score)
        rollup = daily_rollup(events)
        self.assertEqual(rollup["lag_p50_ms"], 50)
        limiter = SendRateLimiter(per_second=100)
        limiter.wait()
