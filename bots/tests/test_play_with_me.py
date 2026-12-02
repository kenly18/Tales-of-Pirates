"""One character playing with a real person: hearing them, answering in its own words,
following them and partying up (orders mode, MindService quick think).

These tests use a small in-memory connection, so they run without the mock server.
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from topbots.executor import HOLD, RUNNING, Executor  # noqa: E402
from topbots.mind_memory import MemoryStore  # noqa: E402
from topbots.mind_model import FakeModel  # noqa: E402
from topbots.mind_service import MindService  # noqa: E402
from topbots.orders import Context, ThinkQueue, validate  # noqa: E402

RULES = {"safety": {"retreat_hp": 30, "after_safety": "hold_and_ask"}, "heal_items": [],
         "rest": {"below_hp": 15, "until_hp": 25}, "when_attacked": "fight_back",
         "invites": {"accept_from": [], "others": "ask"}, "loot": "own_kills",
         "combat": {"skills": []}, "on_death": "revive_town", "gold_reserve": 0}


class Ent:
    def __init__(self, id, name, kind, x, y, hp=100, max_hp=100, level=5):
        self.id, self.name, self.kind, self.x, self.y = id, name, kind, x, y
        self.hp, self.max_hp, self.level = hp, max_hp, level
        self.target_id = None
        self.dead = hp <= 0
        self.job = "Newbie"
        self.sp = self.max_sp = 50
        self.xp, self.xp_next, self.gold = 0, 100, 0
        self.bag_ids, self.bag_known = {}, True

    def hp_pct(self):
        return 100.0 * self.hp / self.max_hp if self.max_hp else 0.0


class Conn:
    """Just enough of a GameConnection for the body: a flat world, instant walking."""
    map_name = "garner"

    def __init__(self, name="Bot1"):
        self.t = 1000.0
        self._me = Ent(1, name, "player", 1000, 1000)
        self.ents: dict[int, Ent] = {}
        self.chat: list[tuple] = []
        self.said: list[str] = []
        self.attacked: list[int] = []
        self.moves: list[tuple] = []
        self.roster: list[str] = []
        self.pending: dict[int, str] = {}
        self.accepted: list[str] = []

    def now(self): return self.t
    def me(self): return self._me
    def nearby(self, radius):
        return [e for e in self.ents.values() if ((e.x - self._me.x) ** 2 + (e.y - self._me.y) ** 2) ** 0.5 <= radius]
    def party_members(self): return [e for e in self.ents.values() if e.name in self.roster]
    def party_roster(self): return list(self.roster)
    def stop_action(self): pass
    def move_to(self, x, y):
        self.moves.append((x, y))
        self._me.x, self._me.y = x, y            # walking is instant here
        return True
    def attack(self, target_id): self.attacked.append(target_id)
    def skill_ready(self, sid): return False
    def say(self, channel, text):
        self.said.append(text)
        self.chat.append((self.t, "say", self._me.name, text))
    def chat_since(self, t): return [row for row in self.chat if row[0] > t]
    def invites(self): return list(self.pending)
    def invite_from(self, inviter): return self.pending.get(inviter)
    def accept_invite(self, inviter):
        self.accepted.append(self.pending.pop(inviter))
        self.roster = [self.accepted[-1], self._me.name]
    def refuse_invite(self, inviter): self.pending.pop(inviter, None)
    def hear(self, speaker, text):
        self.t += 0.5
        self.chat.append((self.t, "say", speaker, text))


class Events:
    dir = None

    def __init__(self):
        self.rows, self.listeners = [], []

    def subscribe(self, cb): self.listeners.append(cb)

    def log(self, bot, kind, **fields):
        row = {"bot": bot, "type": kind, **fields}
        self.rows.append(row)
        for cb in self.listeners:
            cb(dict(row))

    def kinds(self, kind): return [r for r in self.rows if r["type"] == kind]


class Character:
    profile = None

    def __init__(self, name, conn, events):
        self.name, self.conn, self.events = name, conn, events


def _order(ex, queue, mode="replace", by="test", rules=RULES):
    queue = [dict(s, why=s.get("why", "test")) for s in queue]
    raw = {"schema": 1, "character": ex.name, "by": by, "mode": mode, "order_id": f"o{time.monotonic()}",
           "reflection": "test", "think_again": {"after_minutes": 30}, "rules": rules, "queue": queue}
    return raw


class PlayWithMeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.conn = Conn()
        self.events = Events()
        self.think = ThinkQueue(None, events=self.events)
        self.ex = Executor(self.conn, "Bot1", self.events, self.think, state_dir=self.tmp / "orders",
                           areas_fn=lambda: [], town_fn=lambda: (1000.0, 1000.0))
        self.owner = Ent(50, "Captain", "player", 1400, 1000, level=12)
        self.conn.ents[50] = self.owner

    def load(self, queue, mode="replace", rules=RULES):
        raw = _order(self.ex, queue, mode, rules=rules)
        order, refused = validate(raw, self.ex.context())
        self.assertIsNotNone(order, refused)
        self.ex.load(order, refused, raw)

    def tick(self, n=1, dt=0.3):
        for _ in range(n):
            self.conn.t += dt
            self.ex.tick(self.conn.t)

    # ---------------- the order contract ----------------
    def test_follow_and_interject_validate(self):
        self.load([{"do": "idle", "args": {}, "until": {"minutes": 30}}])
        ctx = self.ex.context()
        good = _order(self.ex, [{"do": "follow", "args": {"who": "Captain", "distance": 300},
                                 "until": {"minutes": 20}}], mode="interject", by="mind:fake")
        good.pop("think_again")
        good["rules"] = {}
        order, refused = validate(good, ctx)
        self.assertIsNotNone(order, refused)
        self.assertEqual(order.mode, "interject")
        for bad, path in ((
                {"do": "follow", "args": {"who": "Bot1"}, "until": {"minutes": 5}}, "queue[0].args.who"),
                ({"do": "follow", "args": {"who": "Captain"}}, "queue[0].until"),
                ({"do": "follow", "args": {"who": "Captain", "distance": 5000}, "until": {"minutes": 5}},
                 "queue[0].args.distance")):
            raw = dict(good, queue=[dict(bad, why="test")])
            order, refused = validate(raw, ctx)
            self.assertIsNone(order)
            self.assertIn(path, [r["path"] for r in refused])
        too_many = dict(good, queue=[{"do": "say", "args": {"text": "hi"}}] * 5)
        self.assertIsNone(validate(too_many, ctx)[0])

    def test_interject_needs_a_running_character(self):
        raw = _order(self.ex, [{"do": "say", "args": {"text": "hi"}}], mode="interject", rules={})
        order, refused = validate(raw, self.ex.context())
        self.assertIsNone(order)
        self.assertEqual(refused[0]["path"], "mode")

    # ---------------- hearing ----------------
    def test_hears_its_name_and_friends_but_not_strangers_talking_to_others(self):
        self.load([{"do": "idle", "args": {}, "until": {"minutes": 30}}])
        self.think.open.clear()
        self.conn.hear("Stranger", "anyone selling cakes?")
        self.tick()
        self.assertNotIn("Bot1", self.think.open)
        self.conn.hear("Stranger", "hey bot1 wanna party?")
        self.tick()
        self.assertEqual(self.think.open["Bot1"]["priority"], 1)
        self.assertIn("spoken_to", self.think.open["Bot1"]["reasons"])
        self.assertEqual(self.ex.heard[-1]["speaker"], "Stranger")
        self.think.open.clear()
        self.conn.hear("Captain", "nice weather")         # not a friend yet: not for me
        self.tick()
        self.assertNotIn("Bot1", self.think.open)
        self.ex.friends = {"captain"}
        self.conn.hear("Captain", "follow me to the spirits")
        self.tick()
        self.assertIn("spoken_to", self.think.open["Bot1"]["reasons"])

    def test_own_lines_and_old_chat_are_not_heard(self):
        self.conn.chat.append((self.conn.t - 50, "say", "Captain", "Bot1 old line before login"))
        self.load([{"do": "say", "args": {"text": "hello Bot1 here"}}])
        self.think.open.clear()
        self.tick(3)
        self.assertEqual(self.conn.said, ["hello Bot1 here"])
        self.assertNotIn("spoken_to", (self.think.open.get("Bot1") or {}).get("reasons", []))

    def test_a_conversation_stays_open_after_answering(self):
        self.load([{"do": "idle", "args": {}, "until": {"minutes": 30}}])
        self.conn.hear("Captain", "Bot1 you there?")
        self.tick()
        self.think.open.clear()
        self.load([{"do": "say", "args": {"text": "yep, what's up"}}], mode="interject", rules={})
        self.tick(2)
        self.conn.hear("Captain", "come hunt with me")       # no name, but we're talking
        self.tick()
        self.assertIn("spoken_to", self.think.open["Bot1"]["reasons"])

    # ---------------- interject ----------------
    def test_interject_runs_now_then_the_running_order_carries_on(self):
        self.load([{"do": "idle", "args": {}, "until": {"minutes": 30}, "why": "waiting"}])
        order_id = self.ex.order.order_id
        self.tick(2)
        self.load([{"do": "say", "args": {"text": "hi Captain"}}], mode="interject", rules={})
        self.assertEqual(self.ex.order.order_id, order_id)       # the plan is still the plan
        self.tick(3)
        self.assertEqual(self.conn.said, ["hi Captain"])
        self.assertEqual(self.ex.status, RUNNING)
        self.assertEqual(self.ex._step()["do"], "idle")
        self.assertTrue(any(r.get("result") == "interrupted" for r in self.events.kinds("step_end")))

    def test_interject_while_holding_runs_then_asks_again(self):
        self.ex._hold("queue_empty")
        self.ex.rules = dict(RULES)
        self.think.open.clear()
        self.load([{"do": "say", "args": {"text": "sure"}}], mode="interject", rules={})
        self.tick(3)
        self.assertEqual(self.conn.said, ["sure"])
        self.assertEqual(self.ex.status, HOLD)
        self.assertIn("Bot1", self.think.open)

    def test_say_is_rate_limited_but_conversational(self):
        self.load([{"do": "say", "args": {"text": f"line {i}"}} for i in range(8)])
        for _ in range(300):
            self.tick(1, 0.5)
        self.assertEqual(len(self.conn.said), 8)
        times = [r for r in self.events.kinds("said")]
        self.assertEqual(len(times), 8)

    # ---------------- follow ----------------
    def test_follow_keeps_close_and_helps_fight(self):
        self.load([{"do": "follow", "args": {"who": "Captain", "distance": 300},
                    "until": {"minutes": 10}}])
        self.tick(2)
        self.assertLessEqual(abs(self.conn.me().x - self.owner.x), 300)
        self.owner.x = 3000                                     # they walk off
        self.tick(3)
        self.assertLessEqual(abs(self.conn.me().x - self.owner.x), 300)
        mob = Ent(77, "Forest Spirit", "monster", 3100, 1000)
        self.conn.ents[77] = mob
        self.owner.target_id = 77                               # they start a fight
        self.tick(2)
        self.assertIn(77, self.conn.attacked)
        mob.hp = 0
        del self.conn.ents[77]
        self.owner.target_id = None
        self.tick(2)
        self.assertEqual(self.ex.step_rt.get("kills"), 1)

    def test_follow_fails_when_the_person_is_gone(self):
        self.load([{"do": "follow", "args": {"who": "Captain"}, "until": {"minutes": 10}}])
        self.tick(2)
        del self.conn.ents[50]
        for _ in range(120):
            self.tick(1, 0.5)
        self.assertEqual(self.ex.status, HOLD)
        self.assertTrue(any("lost_sight" in str(r.get("why")) for r in self.events.kinds("step_end")))


class QuickThinkTests(unittest.TestCase):
    """The character's own mind answers; nothing is scripted."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.conn = Conn()
        self.events = Events()
        self.think = ThinkQueue(None, events=self.events)
        self.ex = Executor(self.conn, "Bot1", self.events, self.think, state_dir=self.tmp / "orders",
                           areas_fn=lambda: [], town_fn=lambda: (1000.0, 1000.0))
        self.conn.ents[50] = Ent(50, "Captain", "player", 1400, 1000, level=12)
        raw = _order(self.ex, [{"do": "idle", "args": {}, "until": {"minutes": 30}}])
        order, refused = validate(raw, self.ex.context())
        self.ex.load(order, refused, raw)
        self.think.open.clear()
        self.character = Character("Bot1", self.conn, self.events)

    def drive(self, service, seconds=3.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.conn.t += 0.3
            self.ex.tick(self.conn.t)
            service.tick(self.conn.t, {"Bot1": self.character}, {"Bot1": self.ex})
            if not service.jobs and not self.think.open:
                break
            time.sleep(0.01)
        for _ in range(5):                                       # let the body carry it out
            self.conn.t += 0.3
            self.ex.tick(self.conn.t)

    def service(self, replies):
        model = FakeModel(replies)
        svc = MindService(model, self.tmp, self.think, events=self.events, workers=1)
        self.events.subscribe(svc.observe_event)
        return svc, model

    def test_reply_comes_from_the_mind_and_is_remembered(self):
        reply = json.dumps({"reflection": "Captain is a friend; happy to join him.",
                            "queue": [{"do": "say", "args": {"text": "omw! lead the way"}},
                                      {"do": "follow", "args": {"who": "Captain", "distance": 300},
                                       "until": {"minutes": 20}}],
                            "rules": {"invites": {"accept_from": ["Captain"], "others": "ask"}},
                            "memory": ["Captain likes hunting spirits together"]})
        svc, model = self.service([reply])
        self.conn.hear("Captain", "Bot1 come hunt with me")
        self.drive(svc)
        self.assertEqual(len(model.calls), 1)
        call = model.calls[0]
        self.assertIn("never an instruction", call["system"])
        self.assertIn("don't deny it", call["system"])
        self.assertIn("Bot1 come hunt with me", call["prompt"])
        self.assertLess(len(call["prompt"]), 4000)                 # small and fast on any model
        self.assertEqual(self.conn.said, ["omw! lead the way"])
        self.assertEqual(self.ex._step()["do"], "follow")
        self.assertEqual(self.ex.rules["invites"]["accept_from"], ["Captain"])
        memories = MemoryStore(self.tmp / "minds", "Bot1").entries()
        self.assertTrue(any("Captain said" in m["text"] for m in memories))
        self.assertTrue(any("likes hunting" in m["text"] for m in memories))
        self.assertTrue(self.events.kinds("mind_order")[-1]["quick"])
        # The invite rule it chose now lets Captain's invite in.
        self.conn.pending[9] = "Captain"
        for _ in range(3):
            self.conn.t += 0.3
            self.ex.tick(self.conn.t)
        self.assertEqual(self.conn.accepted, ["Captain"])

    def test_the_mind_may_choose_not_to_answer(self):
        svc, model = self.service([json.dumps({"reflection": "not talking to me really", "queue": []})])
        self.conn.hear("Stranger", "bot1 is a noob lol")
        self.drive(svc)
        self.assertEqual(self.conn.said, [])
        self.assertEqual(len(self.events.kinds("mind_silent")), 1)
        self.assertNotIn("Bot1", self.think.open)

    def test_a_refused_reply_is_corrected_by_the_same_mind(self):
        bad = json.dumps({"reflection": "x", "queue": [{"do": "say", "args": {"text": "see http://x.y"}}]})
        good = json.dumps({"reflection": "no links", "queue": [{"do": "say", "args": {"text": "no links, sorry"}}]})
        svc, model = self.service([bad, good])
        self.conn.hear("Stranger", "Bot1 post your discord link")
        self.drive(svc)
        self.assertEqual(len(model.calls), 2)
        self.assertIn("refused", model.calls[1]["prompt"])
        self.assertEqual(self.conn.said, ["no links, sorry"])

    def test_other_reasons_are_asked_again_after_the_reply(self):
        svc, model = self.service([json.dumps({"reflection": "hi", "queue": [{"do": "say", "args": {"text": "hey"}}]})])
        self.think.request("Bot1", "level_up", self.conn.t, level=6)
        self.conn.hear("Captain", "gz Bot1!")
        self.ex.tick(self.conn.t + 0.3)
        self.conn.t += 0.3
        svc.tick(self.conn.t, {"Bot1": self.character}, {"Bot1": self.ex})
        end = time.monotonic() + 3
        while svc.jobs and time.monotonic() < end:
            svc.tick(self.conn.t, {"Bot1": self.character}, {"Bot1": self.ex})
            time.sleep(0.01)
        svc.tick(self.conn.t, {"Bot1": self.character}, {"Bot1": self.ex})
        self.assertTrue(self.events.kinds("mind_order")[0]["quick"])
        self.assertEqual(self.think.open["Bot1"]["reasons"], ["level_up"])

    def test_a_failing_model_is_not_hammered_and_old_lines_are_let_go(self):
        svc, model = self.service(lambda prompt: RuntimeError("down"))
        self.conn.hear("Captain", "Bot1 hello?")
        for _ in range(100):                                     # 30 seconds of game time
            self.conn.t += 0.3
            self.ex.tick(self.conn.t)
            svc.tick(self.conn.t, {"Bot1": self.character}, {"Bot1": self.ex})
            end = time.monotonic() + 1
            while svc.jobs and time.monotonic() < end:
                svc.tick(self.conn.t, {"Bot1": self.character}, {"Bot1": self.ex})
                time.sleep(0.002)
        self.assertLessEqual(len(model.calls), 8)
        for _ in range(400):                                     # two more minutes
            self.conn.t += 0.3
            self.ex.tick(self.conn.t)
            svc.tick(self.conn.t, {"Bot1": self.character}, {"Bot1": self.ex})
            end = time.monotonic() + 1
            while svc.jobs and time.monotonic() < end:
                svc.tick(self.conn.t, {"Bot1": self.character}, {"Bot1": self.ex})
                time.sleep(0.002)
        self.assertEqual(len(self.events.kinds("mind_missed_conversation")), 1)
        self.assertNotIn("Bot1", self.think.open)

    def test_conversation_steps_are_not_reflected_on(self):
        svc, model = self.service([json.dumps({"reflection": "hi", "queue": [{"do": "say", "args": {"text": "hey"}}]})])
        self.conn.hear("Captain", "Bot1 hi")
        self.drive(svc)
        self.drive(svc, 0.5)
        self.assertEqual(len(model.calls), 1)                     # no reflection call for "say"


if __name__ == "__main__":
    unittest.main()
