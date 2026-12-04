"""The executor and safety reflex against the mock server (AI-BOT-BUILD-SPEC 4-6, WP-1.3/1.4/2.2/2.5)."""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import cryptography  # noqa: F401
except ImportError:  # pragma: no cover
    cryptography = None

if cryptography is not None:
    from mock_gate import MockGate  # noqa: E402
    from test_live import ACCOUNTS, _tables  # noqa: E402
    from topbots.adapter_top import TopConnection  # noqa: E402
    from topbots.executor import HOLD, NO_ORDER, RUNNING, Executor  # noqa: E402
    from topbots.orders import Context, ThinkQueue, validate  # noqa: E402
    from topbots.travel import NO_PROGRESS, Travel  # noqa: E402

AREA = {"key": "garner:forestspirit:g1", "monster": "Forest Spirit", "level": 5, "x": 1200, "y": 1000,
        "points": [(1200, 1000), (3000, 1000)]}
RULES = {"safety": {"retreat_hp": 30, "after_safety": "hold_and_ask"},
         "heal_items": [{"item_id": 1847, "at_hp": 20, "in_fight": True}],
         "rest": {"below_hp": 15, "until_hp": 25}, "when_attacked": "fight_back",
         "invites": {"accept_from": [], "others": "decline"}, "loot": "own_kills",
         "combat": {"skills": []}, "on_death": "revive_town", "gold_reserve": 0}


class Events:
    def __init__(self):
        self.rows = []

    def log(self, bot, kind, **fields):
        self.rows.append((kind, fields))

    def kinds(self, kind):
        return [f for k, f in self.rows if k == kind]


def _until(pred, tick, seconds=8.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        tick()
        if pred():
            return True
        time.sleep(0.05)
    return False


@unittest.skipIf(cryptography is None, "live tests need the cryptography package")
class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.gate = MockGate(ACCOUNTS)
        self.tables = _tables()
        self.tmp = Path(tempfile.mkdtemp())
        self.conns = []

    def tearDown(self):
        for c in self.conns:
            c.close()
        self.gate.close()

    def connect(self, account="lead"):
        pw, name = ACCOUNTS[account]
        c = TopConnection("127.0.0.1", self.gate.port, account, pw, name, timeout=10, resource_dir=self.tables)
        self.conns.append(c)
        _until(lambda: getattr(c.me(), "bag_known", False), lambda: None, 3)
        return c

    def executor(self, c, think=None, events=None):
        self.events = events or Events()
        self.think = think or ThinkQueue(None)
        return Executor(c, c.me().name, self.events, self.think, state_dir=self.tmp / "orders",
                        areas_fn=lambda: [AREA], town_fn=lambda: (1000.0, 1000.0))

    def send(self, ex, queue, rules=RULES, mode="replace"):
        raw = {"schema": 1, "character": ex.name, "by": "test", "mode": mode, "order_id": f"o{time.time()}",
               "reflection": "test order", "think_again": {"after_minutes": 30}, "rules": rules, "queue": queue}
        order, refused = validate(raw, ex.context())
        self.assertIsNotNone(order, refused)
        ex.load(order, refused, raw)
        return order

    def test_queue_runs_in_order_and_holds_when_done(self):
        c = self.connect()
        ex = self.executor(c)
        self.send(ex, [{"do": "travel", "args": {"to": AREA["key"]}, "why": "go"},
                       {"do": "hunt", "args": {"area": AREA["key"], "targets": ["Forest Spirit"]},
                        "until": {"minutes": 5, "kills": 1}, "why": "one kill"},
                       {"do": "return_town", "args": {"via": "walk"}, "why": "back"}])
        self.assertTrue(_until(lambda: ex.status == HOLD, ex.tick, 15), self.events.rows[-5:])
        ends = [(f["step"], f["result"]) for f in self.events.kinds("step_end")]
        self.assertEqual(ends, [("s1", "done"), ("s2", "done"), ("s3", "done")])
        self.assertEqual(self.events.kinds("step_end")[1]["measures"]["kills"], 1)
        self.assertEqual(ex.hold_reason, "queue_empty")
        self.assertIn("queue_empty", self.think.open[ex.name]["reasons"])
        self.assertTrue(any(a[1] == "attack" for a in self.gate.actions))

    def test_no_order_means_no_action(self):
        c = self.connect()
        ex = self.executor(c)
        ex.restore(None)
        before = len(self.gate.actions)
        _until(lambda: False, ex.tick, 2.0)
        self.assertEqual(ex.status, NO_ORDER)
        self.assertEqual(len(self.gate.actions), before)          # it chose nothing by itself
        self.assertIn("login", self.think.open[ex.name]["reasons"])

    def test_no_order_waits_for_the_ai_when_an_unknown_actor_attacks(self):
        c = self.connect()
        ex = self.executor(c)
        ex.restore(None)
        self.assertTrue(_until(lambda: any(e.name == "Forest Spirit" for e in c.nearby(1500)),
                               c.poll, 5), "the mock monster did not arrive before the assertion")
        monster = next(e for e in c.nearby(1500) if e.name == "Forest Spirit")
        monster.kind = "unknown"        # live name-table mismatch must not disable protection
        monster.target_id = c.me().id
        before = len(self.gate.actions)
        self.assertTrue(ex._when_attacked(c.now(), c.me()))
        self.assertEqual(len(self.gate.actions), before)       # no code-selected attack/retreat
        self.assertIn("safety", self.think.open[ex.name]["reasons"])

    def test_walk_with_frozen_moves_ends_in_no_progress(self):
        c = self.connect()
        # The shared mock gate reports the adapter's move request but does not offer a
        # freeze_moves control. Keep the real live connection for state polling while
        # suppressing only this test's movement sends.
        c.move_to = lambda *_args: True
        events = Events()
        tr = Travel(c, (6000, 1000), radius=200, event=events.log.__get__(events) and
                    (lambda kind, **f: events.rows.append((kind, f))), progress_seconds=0.6,
                    max_repaths=1, leg_every=0.2)
        self.assertTrue(_until(tr.done, tr.step, 6))
        self.assertEqual(tr.outcome, NO_PROGRESS)
        self.assertEqual(events.kinds("travel")[-1]["phase"], "no_progress")

    def test_safety_heals_below_the_floor_and_measures(self):
        c = self.connect()
        ex = self.executor(c)
        self.send(ex, [{"do": "idle", "until": {"minutes": 5}, "why": "wait"}])
        self.gate.hurt("Ayla", 20)                                   # 10% of 200: under the 15% floor
        self.assertTrue(_until(lambda: self.events.kinds("safety_outcome"), ex.tick, 8), self.events.rows[-6:])
        out = self.events.kinds("safety_outcome")[0]
        self.assertEqual(out["trigger"], "hard_floor")
        self.assertEqual(out["result"], "healed")
        self.assertGreater(out["hp_end"], out["hp_start"])
        self.assertTrue(any(a[1] == "drink" for a in self.gate.actions))
        _until(lambda: ex.status == HOLD, ex.tick, 3)
        self.assertEqual(ex.hold_reason, "safety_hold")             # hold_and_ask: the AI decides next

    def test_slow_decline_without_attacker_opens_no_episode(self):
        c = self.connect()
        self.gate.hurt("Ayla", 50)                                   # 25%: above the floor, nobody attacking
        _until(lambda: c.me().hp == 50, lambda: None, 3)
        ex = self.executor(c)                                        # the fall happened slowly, before
        self.send(ex, [{"do": "idle", "until": {"minutes": 5}, "why": "wait"}])
        _until(lambda: False, ex.tick, 1.0)
        self.assertEqual(self.events.kinds("safety_start"), [])

    def test_use_item_confirmed_by_the_bag(self):
        c = self.connect()
        ex = self.executor(c)
        self.gate.hurt("Ayla", 150)
        self.send(ex, [{"do": "use_item", "args": {"item_id": 1847}, "why": "top up"}])
        self.assertTrue(_until(lambda: self.events.kinds("step_end"), ex.tick, 8))
        self.assertEqual(self.events.kinds("step_end")[0]["result"], "done")
        self.assertEqual(self.events.kinds("item_use")[-1]["result"], "ok")

    def test_transient_disconnect_resumes_owner_stop_suspends(self):
        c = self.connect()
        ex = self.executor(c)
        self.send(ex, [{"do": "idle", "until": {"minutes": 5}, "why": "wait"},
                       {"do": "idle", "until": {"minutes": 5}, "why": "wait more"}])
        ex.pause_for("disconnect")
        ex2 = self.executor(c)
        ex2.restore(None)
        self.assertEqual(ex2.status, RUNNING)
        self.assertEqual(self.events.kinds("resume")[0]["how"], "auto_transient")
        ex2.pause_for("owner_stop")
        ex3 = self.executor(c)
        ex3.restore(None)
        self.assertEqual(ex3.status, NO_ORDER)
        self.assertTrue(ex3.suspended)
        self.assertIn("session_start", self.think.open[ex3.name]["reasons"])
        self.send(ex3, [], rules={}, mode="resume")
        self.assertEqual(ex3.status, RUNNING)

    def test_transient_resume_keeps_order_identity_and_measured_progress(self):
        c = self.connect()
        ex = self.executor(c)
        order = self.send(ex, [{"do": "idle", "until": {"minutes": 5}, "why": "wait"},
                               {"do": "idle", "until": {"minutes": 5}, "why": "wait more"}])
        ex.step_rt["kills"] = 7
        ex.step_rt["fought"] = {123: c.now()}
        ex.step_rt["counted"] = {122}
        ex.pause_for("disconnect")
        ex2 = self.executor(c)
        ex2.restore(None)
        self.assertEqual(ex2.status, RUNNING)
        self.assertEqual(ex2.order.order_id, order.order_id)
        self.assertEqual(ex2.step_rt["kills"], 7)
        self.assertEqual(ex2.step_rt["fought"], {123: ex2.step_rt["fought"][123]})
        self.assertEqual(ex2.step_rt["counted"], {122})


if __name__ == "__main__":
    unittest.main()
