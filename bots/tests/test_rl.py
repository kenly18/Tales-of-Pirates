"""The training bridge must agree with the bot connection and remain offline."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

if all(importlib.util.find_spec(n) for n in ("gymnasium", "pettingzoo", "numpy", "stable_baselines3")):
    import numpy as np
    from gymnasium.utils.env_checker import check_env
    from rl.bridge import ACTIONS, FEATURES, observe, progress_flags
    from rl.env import SCENARIOS, TalesCombatEnv
    from rl.multi_env import TalesPartyEnv
    from rl.shadow import ShadowPolicy
    from rl.trace import LiveTrace
    from topbots.knowledge import GameKnowledge
else:
    np = None


@unittest.skipIf(np is None, "optional training dependencies not installed")
class TrainingBridgeTests(unittest.TestCase):
    def test_gymnasium_contract_and_reproducible_reset(self):
        env = TalesCombatEnv(max_steps=10)
        check_env(env, skip_render_check=True)
        first, info = env.reset(seed=7)
        again, _ = env.reset(seed=7)
        np.testing.assert_array_equal(first, again)
        self.assertEqual(len(first), len(FEATURES))
        self.assertEqual(info["source"], "approximate_simulator")
        self.assertEqual(len(ACTIONS), env.action_space.n)

    def test_attacks_use_connection_state_and_reject_overlevel_targets(self):
        env = TalesCombatEnv()
        env.reset(seed=2)
        conn = env.conn
        conn.c.level = 1
        for monster in env.world.monsters.values():
            monster.level = 20
        state, target, _ = observe(conn)
        self.assertIsNone(target)
        self.assertEqual(float(state[9]), 0.0)
        _, _, _, _, info = env.step(1)
        self.assertFalse(info["valid_action"])

    def test_stress_scenarios_expose_missing_live_conditions(self):
        for scenario in SCENARIOS:
            env = TalesCombatEnv(max_steps=3)
            state, info = env.reset(seed=7, options={"scenario": scenario})
            self.assertEqual(info["scenario"], scenario)
            self.assertTrue(env.observation_space.contains(state))
            if scenario == "no_target":
                self.assertEqual(float(state[9]), 0.0)
                _, _, _, _, result = env.step(1)
                self.assertFalse(result["valid_action"])
            if scenario == "low_health":
                self.assertLess(float(state[0]), 0.25)
            if scenario == "full_bag":
                self.assertEqual(env.conn.me().bag_free(), 0)
            if scenario == "overlevel":
                self.assertEqual(float(state[9]), 0.0)
            env.close()

    def test_source_backed_progression_flags_are_loaded(self):
        from pathlib import Path
        from topbots.game import Entity, Me
        root = Path(__file__).parent / "fixtures" / "knowledge"
        knowledge = GameKnowledge.load(root)
        env = TalesCombatEnv(knowledge=knowledge)
        env.reset(seed=1)
        self.assertEqual(len(progress_flags(env.conn, knowledge)), 3)
        self.assertGreater(len(knowledge.books), 0)
        me = Me(id=1, kind="player", name="Lance", x=0, y=0, level=5,
                hp=100, max_hp=100, model="Lance", job="Newbie", sp=40,
                max_sp=40, bag_size=24)
        me.bag_ids = {436: 1}
        monster = Entity(2, "monster", "Piglet", 2, 0, 5, 30, 30)
        conn = type("LiveShape", (), {"me": lambda self: me,
                                     "nearby": lambda self, radius: [monster],
                                     "skill_levels": lambda self: {}})()
        features, target, _ = observe(conn, knowledge, radius=100)
        self.assertEqual(target.id, 2)
        self.assertEqual(float(features[13]), 1.0, "level-5 Newbie Chest was not recognized")

    def test_party_shares_one_world_and_steps_all_characters(self):
        env = TalesPartyEnv(count=3, max_steps=3)
        obs, _ = env.reset(seed=1)
        self.assertEqual(set(obs), set(env.possible_agents))
        old = env.world.t
        obs, rewards, terms, truncs, infos = env.step({a: 1 for a in env.agents})
        self.assertEqual(env.world.t, old + 1)
        self.assertEqual(set(rewards), set(env.possible_agents))
        self.assertTrue(all(env.observation_space(a).contains(v) for a, v in obs.items()))

    def test_live_shadow_reads_without_sending_game_actions(self):
        env = TalesCombatEnv()
        env.reset(seed=3)
        conn = env.conn
        calls = []
        conn.attack = lambda *_: calls.append("attack")
        conn.move_to = lambda *_: calls.append("move")
        shadow = ShadowPolicy.__new__(ShadowPolicy)
        shadow.model = type("Model", (), {"predict": lambda self, obs, deterministic: (1, None)})()
        shadow.knowledge, shadow.every_seconds, shadow.last = None, 30, {}
        events = type("Events", (), {"log": lambda self, *a, **kw: calls.append((a, kw))})()
        shadow.observe("TrainingLance", conn, 10, events)
        shadow.observe("TrainingLance", conn, 11, events)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0][1], "rl_shadow")
        self.assertEqual(calls[0][1]["action"], "attack")

    def test_live_trace_records_server_outcome_without_sending_actions(self):
        env = TalesCombatEnv()
        env.reset(seed=3)
        conn = env.conn
        conn.map_name = "garner"
        conn.attack = lambda *_: self.fail("trace sent an attack")
        character = SimpleNamespace(conn=conn, decision=SimpleNamespace(activity="hunt"))
        with tempfile.TemporaryDirectory() as folder:
            trace = LiveTrace(folder, every_seconds=1)
            trace.record("TrainingLance", character, 1)
            conn.c.hp -= 7
            conn.c.gold += 1000
            trace.record("TrainingLance", character, 2)
            rows = [json.loads(line) for line in (Path(folder) / "TrainingLance.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["outcome_since_previous"])
        self.assertEqual(rows[1]["outcome_since_previous"]["hp_delta"], -7)
        self.assertEqual(rows[1]["outcome_since_previous"]["gold_delta"], 1000)
        self.assertEqual(rows[1]["state"]["x"], float(conn.me().x))
        self.assertEqual(rows[1]["outcome_since_previous"]["preceding_intent_activity"], "hunt")
        self.assertEqual(rows[1]["intent_activity"], "hunt")

    def test_live_trace_rotates_daily_and_caps_per_character_history(self):
        import os
        import time
        from datetime import datetime

        with tempfile.TemporaryDirectory() as folder:
            trace = LiveTrace(folder, max_bytes=40, max_archives=2)
            active = Path(folder) / "TrainingLance.jsonl"
            trace._append("TrainingLance", '{"seq":1}\n')
            yesterday = time.time() - 86400
            os.utime(active, (yesterday, yesterday))
            trace._append("TrainingLance", '{"seq":2}\n')
            old_day = datetime.fromtimestamp(yesterday).strftime("%Y%m%d")
            self.assertEqual(len(list(Path(folder).glob(f"TrainingLance-{old_day}-*.jsonl"))), 1)

            for number in range(3, 14):
                trace._append("TrainingLance", json.dumps({"seq": number}) + "\n")
            files = list(Path(folder).glob("TrainingLance*.jsonl"))
            self.assertLessEqual(len(files), 3)  # active and at most two archives
            self.assertTrue(all(p.stat().st_size <= 40 for p in files))
            rows = [json.loads(line) for p in files for line in p.read_text().splitlines()]
            self.assertEqual(max(row["seq"] for row in rows), 13)


if __name__ == "__main__":
    unittest.main()
