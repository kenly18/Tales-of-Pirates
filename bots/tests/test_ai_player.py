"""The AI plays the character (ONE-BOT-PLAN.md C8, owner decision D-S6).

The mind lists safe options, the AI picks one, and the mind plays on whenever the AI is
off, late, wrong or out of date. Survival is never the AI's to overrule.
"""
import contextlib
import io
import json
import random
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
sys.path.insert(0, str(HERE / "tools"))

from topbots import ai_player as AP  # noqa: E402
from topbots.manager import EventLog, IntentBox  # noqa: E402
from topbots.mind import Decision, Mate, Mind, Profile, Situation, SpotView  # noqa: E402

try:
    import cryptography  # noqa: F401
except ImportError:          # the mock-gate world test needs it, like test_live
    cryptography = None

SPOTS = [SpotView("garner:snail", "Sea Snail", 8, 1000, 1000, distance=900),
         SpotView("garner:clam", "Bubble Clam", 9, 5000, 5000, distance=6000),
         SpotView("garner:crab", "Crab", 11, 7000, 7000, distance=8000),
         SpotView("garner:oyster", "Oyster", 13, 9000, 9000, distance=12000),
         SpotView("garner:boss", "Wolf Boss", 30, 9500, 9500, distance=13000),
         SpotView("garner:later", "Phase Two", 50, 9900, 9900, distance=14000)]


def sit(**kw) -> Situation:
    base = dict(now=100.0, wall=1_000_000.0, name="Brin", level=12, job="Swordsman", map_name="garner",
                hp_pct=95, sp_pct=90, potions=5, bag_free=20, spots=list(SPOTS))
    base.update(kw)
    return Situation(**base)


def mind(name="Brin", **traits) -> Mind:
    p = Profile.for_name(name)
    for k, v in traits.items():
        setattr(p, k, v)
    return Mind(p, rng=random.Random(1))


def ids(menu, kind):
    return [o for o in menu if o.kind == kind]


class TheMenu(unittest.TestCase):
    def test_solo_menu_offers_where_it_is_and_the_best_safe_grounds(self):
        m = mind()
        m._set(sit(), Decision("hunt", "x", spot="garner:snail"))
        menu = AP.build_menu(m, sit(current_spot="garner:snail"))
        hunts = ids(menu, "hunt")
        self.assertEqual(hunts[0].spot, "garner:snail")
        self.assertTrue(hunts[0].label.startswith("keep hunting here"), hunts[0].label)
        offered = {o.spot for o in menu if o.spot}
        self.assertNotIn("garner:boss", offered)          # level 30 at level 12: never offered
        self.assertNotIn("garner:later", offered)         # above the level-45 phase
        self.assertLessEqual(len(hunts), 1 + AP.MAX_SPOTS)
        self.assertEqual([o.id for o in menu], list("ABCDEFGHIJ"[:len(menu)]))

    def test_grounds_are_judged_by_the_weakest_party_member(self):
        menu = AP.build_menu(mind(), sit(party=[Mate("Low", 6, 90, 100)]))
        self.assertTrue(all(s.level <= 9 for s in SPOTS if s.key in {o.spot for o in menu}))
        self.assertTrue(ids(menu, "leave_party"))
        self.assertFalse(ids(menu, "seek_party"))

    def test_in_a_party_with_a_plan_it_hunts_only_the_party_ground(self):
        menu = AP.build_menu(mind(), sit(party=[Mate("Ana", 12, 90, 100)], party_spot="garner:clam"))
        self.assertEqual([o.spot for o in ids(menu, "hunt")], ["garner:clam"])
        self.assertFalse(ids(menu, "explore"))

    def test_errands_rest_and_invites(self):
        menu = AP.build_menu(mind(), sit(bag_free=1, hp_pct=50),
                             invites=[("Toma", 13, "Crusader"), ("Zed", None, None), ("Ixi", 12, "Hunter")])
        self.assertIn("1 slot free", ids(menu, "town")[0].label)
        self.assertTrue(ids(menu, "rest"))
        self.assertEqual([o.who for o in ids(menu, "accept_invite")], ["Toma", "Zed"])   # at most two
        self.assertEqual([o.who for o in ids(menu, "decline_invite")], ["Toma", "Zed"])
        self.assertFalse(ids(menu, "seek_party"))                 # invites are on the menu instead
        self.assertLessEqual(len(menu), AP.MAX_OPTIONS)

    def test_no_rest_while_under_attack_and_no_town_trip_from_town(self):
        menu = AP.build_menu(mind(), sit(hp_pct=40, threats=2, fighting=True, bag_free=0, in_town=True))
        self.assertFalse(ids(menu, "rest"))
        self.assertFalse(ids(menu, "town"))


class ThePrompt(unittest.TestCase):
    def test_the_prompt_stays_short_even_on_a_big_map(self):
        m = mind()
        for i in range(30):
            m.memory.note("place", f"found the area number {i} with a long description of what is there")
        many = [SpotView(f"garner:s{i}", f"Monster {i}", 8 + i % 5, i * 100, i * 50, distance=i * 300)
                for i in range(60)]
        s = sit(spots=many, party=[Mate(f"Mate{i}", 12, 90, 100) for i in range(4)])
        menu = AP.build_menu(m, s, invites=[("A", 12, "Hunter"), ("B", 12, "Hunter")])
        user = AP.render(AP.describe(m, s), menu)
        # About 4 characters a token: well under 600 tokens per character, plus a shared system text.
        self.assertLess(len(user), 2400, user)
        self.assertLess(len(AP.SYSTEM), 1200)

    def test_the_answer_schema_lists_exactly_the_menu(self):
        menu = AP.build_menu(mind(), sit())
        self.assertEqual(AP.schema(menu)["properties"]["pick"]["enum"], [o.id for o in menu])

    def test_answers_are_parsed_and_checked(self):
        menu = AP.build_menu(mind(), sit())
        opt, why, say = AP.parse('```json\n{"pick": "b", "why": "better xp", "say": "brb"}\n```', menu)
        self.assertEqual((opt.id, why, say), ("B", "better xp", "brb"))
        with self.assertRaises(ValueError):
            AP.parse('{"pick": "Z", "why": "", "say": ""}', menu)
        with self.assertRaises(ValueError):
            AP.parse("I would hunt snails", menu)
        self.assertEqual(AP.parse('{"pick": "A", "why": "x", "say": "send me gold pls"}', menu)[2], "")
        self.assertEqual(AP.parse('{"pick": "A", "why": "x", "say": "visit www.x.io"}', menu)[2], "")
        self.assertLessEqual(len(AP.parse('{"pick": "A", "why": "x", "say": "' + "a" * 200 + '"}', menu)[2]), 80)


class TheMindKeepsTheAIsPick(unittest.TestCase):
    def test_the_ai_pick_wins_over_the_minds_own_choice(self):
        m = mind()
        own = m.decide(sit())
        other = next(k for k in ("garner:clam", "garner:snail") if k != own.spot)
        m.set_ai_choice("hunt", "clams drop what I need", 500.0, other)
        d = m.decide(sit(now=101.0))
        self.assertEqual((d.activity, d.spot), ("hunt", other))
        self.assertTrue(d.reason.startswith("AI: "), d.reason)

    def test_survival_still_wins(self):
        m = mind()
        m.set_ai_choice("hunt", "keep going", 500.0, "garner:crab")
        d = m.decide(sit(hp_pct=15, threats=2, fighting=True, potions=0))
        self.assertEqual(d.activity, "retreat")

    def test_a_pick_that_becomes_impossible_falls_back_to_the_mind(self):
        m = mind()
        m.set_ai_choice("hunt", "big xp", 500.0, "garner:later")     # above the level phase
        d = m.decide(sit())
        self.assertFalse(d.reason.startswith("AI: "))
        self.assertIsNone(m.ai_choice)
        self.assertIn("isn't allowed", m.ai_dropped)

    def test_a_pick_ends_when_its_time_is_up(self):
        m = mind()
        m.set_ai_choice("hunt", "x", 150.0, "garner:crab")
        self.assertEqual(m.decide(sit(now=120.0)).spot, "garner:crab")
        m.decide(sit(now=151.0))
        self.assertIsNone(m.ai_choice)
        self.assertEqual(m.ai_dropped, "time to choose again")

    def test_nothing_free_at_the_picked_ground_ends_the_pick(self):
        m = mind(patience=0.5)
        m.set_ai_choice("hunt", "x", 900.0, "garner:crab")
        m.decide(sit(current_spot="garner:crab", spot_quiet_seconds=60))
        self.assertIsNone(m.ai_choice)
        self.assertIn("garner:crab", m.crowded)

    def test_too_hurt_without_food_ends_a_hunting_pick(self):
        m = mind(caution=0.5)
        m.set_ai_choice("hunt", "x", 900.0, "garner:crab")
        d = m.decide(sit(hp_pct=10, potions=0))
        self.assertEqual(d.activity, "rest")
        self.assertIn("food", m.ai_dropped)

    def test_only_activities_can_be_picked(self):
        with self.assertRaises(ValueError):
            mind().set_ai_choice("retreat", "x", 900.0)


# ---------------------------------------------------------------- the planner, with fakes
class FakeMe:
    def __init__(self):
        self.name, self.level, self.dead, self.bag_known, self.hp, self.free = "Brin", 12, False, True, 90, 20

    def bag_free(self):
        return self.free


class FakeConn:
    def __init__(self):
        self.map_name, self._me = "garner", FakeMe()
        self.pending_invites, self.refused, self.accepted, self.said = {}, [], [], []
        self.roster = []

    def me(self):
        return self._me

    def invites(self):
        return list(self.pending_invites)

    def invite_from(self, i):
        return self.pending_invites.get(i)

    def refuse_invite(self, i):
        self.refused.append(self.pending_invites.pop(i, None))

    def accept_invite(self, i):
        self.accepted.append(self.pending_invites.pop(i, None))

    def party_roster(self):
        return list(self.roster)

    def say(self, channel, text):
        self.said.append(text)


class FakeChar:
    def __init__(self):
        self.name, self.conn, self.mind, self.society = "Brin", FakeConn(), mind(), None
        self.decision, self.next_think, self.spots = None, 0.0, list(SPOTS)
        self.mind_handled_invites = 0
        self.logged = []

    def situation(self, now):
        return sit(now=now, spots=list(self.spots))

    def areas(self):
        return [{"key": s.key, "monster": s.monster, "level": s.level, "x": s.x, "y": s.y} for s in self.spots]

    def _in_fight(self):
        return False

    def _handle_invites(self, now):
        self.mind_handled_invites += 1
        for i in list(self.conn.pending_invites):
            self.conn.refuse_invite(i)


class FakeModel:
    model = "fake"

    def __init__(self, answer='{"pick": "A", "why": "ok", "say": ""}', delay=0.0, error=None):
        self.answer, self.delay, self.error, self.asked = answer, delay, error, []

    def chat_full(self, system, user, schema=None, max_tokens=60, temperature=0.4, think=False):
        self.asked.append(user)
        time.sleep(self.delay)
        if self.error:
            raise self.error
        answer = self.answer(user, schema) if callable(self.answer) else self.answer
        return answer, {"prompt_tokens": 300, "answer_tokens": 20, "answer_ms": 300.0}


def pick_spot(spot):
    """A model that picks the option for this ground, whatever its letter."""
    def answer(user, schema):
        for line in user.splitlines():
            if f"at {spot}," in line or line.endswith(f"at {spot}"):
                return json.dumps({"pick": line[0], "why": "I like it", "say": ""})
        return '{"pick": "A", "why": "fallback", "say": ""}'
    return answer


class ThePlanner(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.events = EventLog(self.dir / "logs")
        self.ch = FakeChar()
        self.box = IntentBox(self.dir / "intents", self.ch, log=lambda *_: None, events=self.events)

    def planner(self, model, **kw):
        p = AP.AIPlayer(model, log=self.ch.logged.append, events=self.events, character_names=["Brin"], **kw)
        self.addCleanup(p.close)
        return p

    def run_until_answered(self, p, start=100.0, extra=0.0):
        """Ask, wait for the model thread, then let the planner use (or drop) the answer."""
        p.step(start, self.ch, self.box)                       # first call: schedules the first ask
        p.next_at["Brin"] = start                              # no stagger in tests
        p.step(start, self.ch, self.box)
        self.assertIn("Brin", p.pending, "a question should be on its way")
        deadline = time.time() + 5
        while not p.pending["Brin"].future.done() and time.time() < deadline:
            time.sleep(0.01)
        p.step(start + 0.5 + extra, self.ch, self.box)

    def logged(self, kind):
        rows = []
        for f in (self.dir / "logs").glob("*.jsonl"):
            rows += [json.loads(line) for line in f.read_text().splitlines()]
        return [r for r in rows if r["type"] == kind]

    def test_a_pick_is_used_and_logged(self):
        p = self.planner(FakeModel(pick_spot("garner:crab")))
        self.run_until_answered(p)
        c = self.ch.mind.ai_choice
        self.assertEqual((c.activity, c.spot), ("hunt", "garner:crab"))
        self.assertTrue(any(i.verb == "prefer_spot" and i.source == "character_ai"
                            for i in self.ch.mind.intents), "party votes see the pick too")
        rows = self.logged("ai_pick")
        self.assertEqual(rows[0]["spot"], "garner:crab")
        self.assertEqual(rows[0]["prompt_tokens"], 300)
        self.assertEqual(p.share(), 1.0)
        self.assertEqual(self.ch.mind.decide(sit(now=101.0)).spot, "garner:crab")

    def test_a_late_answer_is_dropped_and_the_mind_plays_on(self):
        p = self.planner(FakeModel(pick_spot("garner:crab"), delay=0.4), answer_within=0.2)
        self.run_until_answered(p)
        self.assertIsNone(self.ch.mind.ai_choice)
        self.assertEqual(p.counts["late"], 1)
        self.assertEqual(self.logged("ai_fallback")[0]["why"], "late")
        self.assertEqual(p._trigger(self.ch, 110.0), "", "after a miss the mind plays on for a while")

    def test_an_answer_for_something_no_longer_possible_is_dropped(self):
        p = self.planner(FakeModel(pick_spot("garner:crab"), delay=0.2))
        p.step(100.0, self.ch, self.box)
        p.next_at["Brin"] = 100.0
        p.step(100.0, self.ch, self.box)
        self.ch.spots = [s for s in SPOTS if s.key != "garner:crab"]      # the map changed meanwhile
        while not p.pending["Brin"].future.done():
            time.sleep(0.01)
        p.step(100.5, self.ch, self.box)
        self.assertIsNone(self.ch.mind.ai_choice)
        self.assertEqual(p.counts["stale"], 1)

    def test_a_model_error_falls_back_and_the_mind_answers_invites(self):
        self.ch.conn.pending_invites = {7: "Toma"}
        p = self.planner(FakeModel(error=OSError("connection refused")))
        self.run_until_answered(p)
        self.assertEqual(p.counts["error"], 1)
        self.assertEqual(self.ch.mind_handled_invites, 1)
        self.assertIn("connection refused", p.last_error)

    def test_an_invite_the_ai_saw_and_did_not_take_is_turned_down(self):
        self.ch.conn.pending_invites = {7: "Toma"}
        p = self.planner(FakeModel(pick_spot("garner:clam")))
        self.run_until_answered(p)
        self.assertEqual(self.ch.conn.refused, ["Toma"])

    def test_an_accepted_invite_is_joined(self):
        self.ch.conn.pending_invites = {7: "Toma"}

        def accept(user, schema):
            line = next(l for l in user.splitlines() if "invited me" in l)
            return json.dumps({"pick": line[0], "why": "friend", "say": "hi!"})
        p = self.planner(FakeModel(accept))
        self.run_until_answered(p)
        self.assertEqual(self.ch.conn.accepted, ["Toma"])
        self.assertEqual(self.ch.conn.said, ["hi!"])

    def test_a_line_about_gold_is_never_said(self):
        p = self.planner(FakeModel('{"pick": "A", "why": "x", "say": "send me gold"}'))
        self.run_until_answered(p)
        self.assertEqual(self.ch.conn.said, [])

    def test_no_question_while_dead_or_getting_away(self):
        p = self.planner(FakeModel())
        self.ch.decision = Decision("retreat", "x")
        p.step(100.0, self.ch, self.box)
        p.next_at["Brin"] = 100.0
        p.step(100.0, self.ch, self.box)
        self.assertNotIn("Brin", p.pending)

    def test_it_asks_again_when_something_changes_and_on_schedule(self):
        p = self.planner(FakeModel(pick_spot("garner:crab")), rethink_seconds=60)
        self.run_until_answered(p)
        self.assertEqual(p._trigger(self.ch, 103.0), "", "too soon after the last question")
        self.ch.conn.roster = ["Ana"]
        self.assertEqual(p._trigger(self.ch, 110.0), "something changed")
        self.ch.conn.roster = []
        self.assertEqual(p._trigger(self.ch, 110.0), "")
        self.assertEqual(p._trigger(self.ch, 100.0 + 70), "rethink")

    def test_a_timely_answer_counts_even_if_the_loop_notices_it_late(self):
        # With 50 characters one pass of the runner can take a second or more.
        p = self.planner(FakeModel(pick_spot("garner:crab")), answer_within=0.5)
        self.run_until_answered(p, extra=3.0)
        self.assertEqual(p.counts["picks"], 1)
        self.assertEqual(self.ch.mind.ai_choice.spot, "garner:crab")

    def test_staleness_is_reported_like_the_old_planner(self):
        p = self.planner(FakeModel())
        p.mark_online("Brin", 0.0)
        self.assertEqual(p.stale_characters(["Brin"], 1000.0, 0.0), ["Brin"])
        p.last_success_by_character["Brin"] = 990.0
        self.assertEqual(p.stale_characters(["Brin"], 1000.0, 0.0), [])


# ---------------------------------------------------------------- the bench and its cases
class _Server(BaseHTTPRequestHandler):
    answer = {"pick": "A", "why": "ok", "say": ""}

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append((self.path, body, self.headers.get("Authorization")))
        content = json.dumps(self.answer)
        if self.path == "/api/chat":
            out = {"message": {"content": content}, "prompt_eval_count": 320, "eval_count": 18,
                   "prompt_eval_duration": 2e8, "eval_duration": 3e8, "total_duration": 6e8}
        else:
            out = {"choices": [{"message": {"content": content}}],
                   "usage": {"prompt_tokens": 320, "completion_tokens": 18}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        data = json.dumps({"models": [{"name": "fake"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def fake_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Server)
    srv.seen = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def stop(srv):
    srv.shutdown()
    srv.server_close()


class TheBench(unittest.TestCase):
    def test_every_case_is_a_menu_the_ai_player_could_show(self):
        import bench_ai_player as B
        cases = B.load_cases()
        self.assertGreaterEqual(len(cases), 15)
        kinds = {"hunt", "explore", "town", "rest", "socialize", "seek_party", "leave_party",
                 "accept_invite", "decline_invite"}
        for c in cases:
            letters = [o.id for o in c["options"]]
            self.assertTrue(2 <= len(letters) <= AP.MAX_OPTIONS, c["id"])
            self.assertTrue(c["good"] and set(c["good"]) <= set(letters), c["id"])
            self.assertTrue(set(c["bad"]) <= set(letters) and not set(c["bad"]) & set(c["good"]), c["id"])
            self.assertTrue({o.kind for o in c["options"]} <= kinds, c["id"])
            self.assertTrue(c["me"].startswith("Me: ") and "\nPersonality: " in c["me"], c["id"])
            self.assertLess(len(c["prompt"]), 2400, c["id"])

    def test_the_bench_measures_choices_and_load_on_ollama(self):
        import bench_ai_player as B
        srv = fake_server()
        self.addCleanup(stop, srv)
        key = Path(tempfile.mkdtemp()) / "gw.key"
        key.write_text("secret-token\n")
        out = Path(tempfile.mkdtemp()) / "bench-results.json"
        with contextlib.redirect_stdout(io.StringIO()) as text:
            code = B.main(["--models", "fake", "--url", f"http://127.0.0.1:{srv.server_port}", "--repeat", "1",
                           "--load", "4", "--requests", "8", "--key-file", str(key), "--out", str(out)])
        result = json.loads(out.read_text())["fake"]
        self.assertEqual(result["quality"]["valid"], 1.0)
        self.assertEqual(result["quality"]["prompt_tokens"], 320)
        self.assertEqual(result["load"]["requests"], 8)
        self.assertGreater(result["load"]["per_second"], 0)
        self.assertIn("good", text.getvalue())
        self.assertEqual(code, 1, "always picking A is not good enough on these cases")
        path, body, auth = srv.seen[-1]
        self.assertEqual(path, "/api/chat")
        self.assertEqual(auth, "Bearer secret-token")
        self.assertFalse(body["think"])
        self.assertEqual(body["format"]["properties"]["pick"]["type"], "string")
        self.assertEqual(body["messages"][0]["content"], AP.SYSTEM)

    def test_the_bench_speaks_the_openai_api_for_vllm(self):
        import bench_ai_player as B
        srv = fake_server()
        self.addCleanup(stop, srv)
        client = B.OpenAIChat(f"http://127.0.0.1:{srv.server_port}", "Qwen/Qwen3-8B")
        row = B.ask(client, B.load_cases()[0])
        self.assertTrue(row["valid"], row)
        path, body, _ = srv.seen[-1]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(body["response_format"]["type"], "json_schema")
        self.assertFalse(body["chat_template_kwargs"]["enable_thinking"])


class TheWorldSettings(unittest.TestCase):
    def test_mode_and_key_file(self):
        import run_world
        self.assertEqual(run_world.ai_mode({}), "plays")
        self.assertEqual(run_world.ai_mode({"ai_mode": "Advises"}), "advises")
        with self.assertRaises(ValueError):
            run_world.ai_mode({"ai_mode": "rules"})
        d = Path(tempfile.mkdtemp())
        (d / "gw.key").write_text("abc\n")
        self.assertEqual(run_world.ai_api_key({"ai_api_key_file": "gw.key"}, d / "world.toml"), "abc")
        self.assertEqual(run_world.ai_api_key({}, d / "world.toml"), "")
        with self.assertRaises(ValueError):
            run_world.ai_api_key({"ai_api_key_file": "missing.key"}, d / "world.toml")


@unittest.skipIf(cryptography is None, "live tests need the cryptography package")
class TheWorldWithAnAIThatPlays(unittest.TestCase):
    """run_world.py on the mock GateServer with ai_mode = "plays" and a fake model server."""

    def test_characters_play_with_ai_picks(self):
        import secrets as token_secrets

        import run_world
        from mock_gate import MockGate
        from test_live import ACCOUNTS, _tables
        srv = fake_server()
        self.addCleanup(stop, srv)
        accounts = {name: (token_secrets.token_urlsafe(24), character)
                    for name, (_old, character) in ACCOUNTS.items()}
        gate = MockGate(accounts)
        self.addCleanup(gate.close)
        d = Path(tempfile.mkdtemp())
        world = d / "world.toml"
        world.write_text(f"""
[server]
host = "127.0.0.1"
port = {gate.port}
resource_dir = "{Path(_tables()).as_posix()}"

[world]
data_dir = "data"

[manager]
character_ai_provider = "ollama"
ollama_url = "http://127.0.0.1:{srv.server_port}"
model = "fake"
ai_mode = "plays"
ai_rethink_seconds = 3

[[bot]]
account = "lead"
character = "Ayla"
""", encoding="utf-8")
        account_secrets = d / "secrets.toml"
        account_secrets.write_text(f'[accounts]\nlead = {json.dumps(accounts["lead"][0])}\n', encoding="utf-8")
        argv = ["run_world.py", str(world), "--secrets", str(account_secrets), "--supervisor", "Owner",
                "--minutes", str(12 / 60)]
        out = io.StringIO()
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            run_world.main()
        rows = []
        for f in (d / "data" / "logs").glob("*.jsonl"):
            rows += [json.loads(line) for line in f.read_text().splitlines()]
        self.assertTrue([r for r in rows if r["type"] == "login"], out.getvalue())
        picks = [r for r in rows if r["type"] == "ai_pick"]
        self.assertTrue(picks, out.getvalue())
        self.assertIn("Character AI plays", out.getvalue())
        self.assertIn("Character AI decided", out.getvalue())
        self.assertTrue(any(body["messages"][0]["content"] == AP.SYSTEM for _, body, _ in srv.seen))


if __name__ == "__main__":
    unittest.main()
