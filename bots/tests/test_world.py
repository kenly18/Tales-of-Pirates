"""Characters with their own minds, on the mock GateServer: no configured leader.

Run with:  python3 -m pytest -q tests/test_world.py   (from the bots folder)
"""
import json
import secrets as token_secrets
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

try:
    import cryptography  # noqa: F401
except ImportError:  # pragma: no cover
    cryptography = None

if cryptography is not None:
    from mock_gate import Actor, MockGate
    from test_live import ACCOUNTS, _tables, _until
    from topbots.adapter_top import TopConnection
    from topbots.live_character import LiveCharacter, hunting_areas
    from topbots.live_society import Society
    from topbots.mind import Decision, Intent
    from topbots.manager import EventLog, IntentBox, StateWriter

SPOTS = [SimpleNamespace(key="s1", map_name="garner", monster_id=103, monster_name="Forest Spirit",
                         level=5, x=1200, y=1000, spawn_count=3),
         SimpleNamespace(key="s2", map_name="garner", monster_id=104, monster_name="Wolf King",
                         level=30, x=3000, y=1000, spawn_count=1)]
FORSAKEN_SPOTS = [SimpleNamespace(key="fc1", map_key="abandonedcity", map_name="Forsaken City",
                                  monster_id=201, monster_name="Forsaken Guard", level=30,
                                  x=1000, y=1000, spawn_count=1)]


class FakeCatalog:
    """The real catalog, with two hunting areas added (the mock map has no spawn scripts)."""

    def __init__(self, real=None):
        self.real = real

    def spots_for_map(self, map_name):
        if map_name == "garner":
            return tuple(SPOTS)
        if map_name == "abandonedcity":
            return tuple(FORSAKEN_SPOTS)
        return ()

    def npcs_for_map(self, map_name):
        return self.real.npcs_for_map(map_name) if self.real is not None else ()

    def __getattr__(self, name):
        if self.real is None:
            raise AttributeError(name)
        return getattr(self.real, name)


@unittest.skipIf(cryptography is None, "live tests need the cryptography package")
class WorldTests(unittest.TestCase):
    def setUp(self):
        self.patches = [patch("topbots.live_party.random.gauss", return_value=0.02),
                        patch("topbots.live_party.random.expovariate", return_value=0.02)]
        for p in self.patches:
            p.start()
        self.accounts = {name: (token_secrets.token_urlsafe(24), character)
                         for name, (_old_password, character) in ACCOUNTS.items()}
        self.gate = MockGate(self.accounts)
        self.tables = _tables()
        self.data = Path(tempfile.mkdtemp())
        self.events = EventLog(self.data / "logs")
        self.society = Society(log=lambda *_: None, events=self.events, every=(0.2, 0.4))
        self.chars = []

    def tearDown(self):
        for ch in self.chars:
            ch.conn.close()
        self.gate.close()
        for p in self.patches:
            p.stop()

    def character(self, account, knowledge=None, party=None, members=(), **traits):
        pw, name = self.accounts[account]
        conn = TopConnection("127.0.0.1", self.gate.port, account, pw, name, timeout=10,
                             resource_dir=self.tables)
        conn.world_catalog = FakeCatalog(getattr(conn, "world_catalog", None))
        ch = LiveCharacter(conn, log=lambda *_: None, data_dir=self.data / "minds",
                           society=self.society, events=self.events, think_every=(0.2, 0.4),
                           knowledge=knowledge, party=party, party_members=members)
        for k, v in traits.items():
            setattr(ch.profile, k, v)
        self.chars.append(ch)
        return ch

    def run_world(self, seconds, until=None):
        def step():
            for ch in self.chars:
                ch.tick()
            self.society.step(time.monotonic())
        return _until(until or (lambda: False), seconds=seconds, step=0.05, also=step)

    def events_of(self, name, kind):
        rows = []
        for f in (self.data / "logs").glob(f"{name}-*.jsonl"):
            rows += [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines()]
        return [r for r in rows if r["type"] == kind]

    def test_a_newbie_opens_the_chest_reads_newbie_strike_and_has_a_career(self):
        """The optional AI can still choose an item/class through validated intents."""
        from topbots.knowledge import GameKnowledge
        from topbots.knowledge import JOBS
        k = GameKnowledge.load(Path(__file__).parent / "fixtures" / "knowledge")
        ch = self.character("lead", knowledge=k, chattiness=0.0, social=0.0)
        ch.selfcare.step = lambda *_: None  # isolate the optional manager-selected item flow
        box = IntentBox(self.data / "intents", ch, log=lambda *_: None, events=self.events)
        def choose(verb, args):
            ok, why, intent = box.validate({"seq": 1, "verb": verb, "args": args,
                                            "source": "character_ai", "reason": "test AI decision",
                                            "minutes": 1}, time.monotonic())
            self.assertTrue(ok, why)
            self.assertTrue(box.apply(intent, time.monotonic()), why)

        self.gate.give_item(self.gate.by_name("Ayla"), 20, 436)
        self.run_world(1)  # refresh the inventory from the mock server before the AI decides
        ch.state.target = None
        choose("use_item", {"item_id": 436})
        chest_opened = self.run_world(10, until=lambda: ch.conn.me().bag_ids.get(6050, 0) > 0)
        self.assertTrue(chest_opened, (self.gate.actions[-10:], self.gate.log[-10:], ch.selfcare.summary()))
        self.assertEqual(ch.conn.skill_levels().get(475, 0), 0,
                         (self.gate.actions, self.gate.log[-20:], ch.selfcare.summary()))
        self.run_world(4)  # respect the per-character item-use cooldown
        ch.state.target = None
        choose("use_item", {"item_id": 6050})
        learned = self.run_world(10, until=lambda: ch.conn.skill_levels().get(475, 0) > 0
                                 and any(a[1] == "use" and a[2] == 6050
                                         for a in self.gate.actions))
        self.assertTrue(learned, (self.gate.actions[-10:], self.gate.log[-10:], ch.selfcare.summary()))
        self.assertEqual([a[2] for a in self.gate.actions if a[1] == "use"], [436, 6050])
        self.run_world(5, until=lambda: bool(self.events_of("Ayla", "learned")))   # it checks, then logs
        self.assertTrue(self.events_of("Ayla", "opened") and self.events_of("Ayla", "learned"))
        # The AI chooses from server-legal paths; quest completion is a separate capability.
        legal = k.classes_for(ch._body(), 0)
        self.assertTrue(legal)
        choose("choose_class", {"class": JOBS[legal[0].job]})
        ch.next_career = 0
        self.run_world(1)
        steps = {s.key: s.status for s in ch.career.steps}
        self.assertEqual((steps["newbie_chest"], steps["newbie_strike"]), ("done", "done"))
        self.assertEqual(ch.career.focus().key, "class_quest")
        self.assertEqual(ch.career.first_class, legal[0].job)
        ch.save()
        self.assertTrue((self.data / "minds" / "Ayla.career.json").is_file())

    def test_the_rule_mind_sets_a_level_goal_and_learns_from_a_chest_without_ai(self):
        from topbots.knowledge import GameKnowledge
        k = GameKnowledge.load(Path(__file__).parent / "fixtures" / "knowledge")
        ch = self.character("lead", knowledge=k, chattiness=0.0, social=0.0)
        self.assertIsNotNone(ch.career.first_class)
        self.gate.give_item(self.gate.by_name("Ayla"), 20, 436)
        learned = self.run_world(25, until=lambda: ch.conn.skill_levels().get(475, 0) > 0)
        self.assertTrue(learned, (self.gate.actions[-10:], self.gate.log[-10:], ch.selfcare.summary()))
        goals = ch.mind.goals(time.monotonic())
        self.assertTrue(any(g["kind"] == "level" and g["value"] == 45 for g in goals))
        self.assertEqual([a[2] for a in self.gate.actions if a[1] == "use"], [436, 6050])
        self.run_world(5, until=lambda: bool(self.events_of("Ayla", "learned")))
        self.assertTrue(self.events_of("Ayla", "learned"))

    def test_level_45_character_routes_to_go_live_forsaken_portal(self):
        ch = self.character("lead", chattiness=0.0, social=0.0)
        ch.profile.caution = 0.0
        me = ch.conn.me()
        me.level, me.x, me.y = 45, 1000, 1000
        with patch.object(ch, "_walk_toward", return_value=True) as move:
            self.assertTrue(ch._travel_to_forsaken_city(time.monotonic()))
            move.assert_not_called()
        self.assertTrue(ch.forsaken_route_waiting_for_portal)
        portal = Actor(0x70000011, 0x70000012, 0x70000013, "Map Entry", 5000, 5000,
                       is_player=False)
        portal.event_name = "Forsaken City"
        session = next(s for s in self.gate.players() if s.actor.name == "Ayla")
        self.gate.see(session, portal)
        self.assertTrue(_until(lambda: any(
            entity.event_name == "Forsaken City" for entity in ch.conn.nearby(100_000))))
        with patch.object(ch, "_walk_toward", return_value=True) as move:
            self.assertTrue(ch._travel_to_forsaken_city(time.monotonic()))
        self.assertFalse(ch.forsaken_route_waiting_for_portal)
        move.assert_called_once_with((5000, 5000))
        self.assertTrue(ch.forsaken_route_active)
        self.assertFalse(ch.forsaken_route_waiting)

    def test_forsaken_route_respects_entry_levels_party_and_map_transition(self):
        ch = self.character("lead", chattiness=0.0, social=0.0)
        ch.profile.caution = 0.0
        me = ch.conn.me()
        me.x, me.y = 1000, 1000
        with patch.object(ch, "_walk_toward", return_value=True) as move:
            for level in (29, 44, 46):
                me.level = level
                self.assertFalse(ch._travel_to_forsaken_city(time.monotonic()))
            me.level = 45
            ch.conn.party_roster = lambda: ["Bram"]
            ch.society.member_info = lambda _name: {"level": 46, "hp_pct": 100.0, "activity": ""}
            self.assertFalse(ch._travel_to_forsaken_city(time.monotonic()))
            move.assert_not_called()

            ch.conn.party_roster = lambda: []
            with patch.object(ch.conn.world_catalog, "spots_for_map", return_value=()):
                self.assertFalse(ch._travel_to_forsaken_city(time.monotonic()))
            move.assert_not_called()

            for member_level in (30, 44):                       # owner 2026-12-04: bots enter at 45 only
                ch.conn.party_roster = lambda: ["Bram"]
                ch.society.member_info = lambda _name, lv=member_level: {"level": lv, "hp_pct": 100.0, "activity": ""}
                self.assertFalse(ch._travel_to_forsaken_city(time.monotonic()))
            move.assert_not_called()

            ch.conn.party_roster = lambda: ["Bram"]
            ch.society.member_info = lambda _name: {"level": 45, "hp_pct": 100.0, "activity": ""}
            portal = Actor(0x70000011, 0x70000012, 0x70000013, "Map Entry", 5000, 5000,
                           is_player=False)
            portal.event_name = "Forsaken City"
            session = next(s for s in self.gate.players() if s.actor.name == "Ayla")
            self.gate.see(session, portal)
            self.assertTrue(_until(lambda: any(
                entity.event_name == "Forsaken City" for entity in ch.conn.nearby(100_000))))
            self.assertTrue(ch._travel_to_forsaken_city(time.monotonic()))
            move.assert_called_once_with((5000, 5000))
            me.x, me.y = 5000, 5000
            self.assertTrue(ch._travel_to_forsaken_city(time.monotonic()))
            self.assertTrue(ch.forsaken_route_waiting)
            self.assertTrue(ch._travel_to_forsaken_city(time.monotonic()))
            move.assert_called_once_with((5000, 5000))
            ch.conn.map_name = "abandonedcity"
            self.assertFalse(ch._travel_to_forsaken_city(time.monotonic()))
            self.assertFalse(ch.forsaken_route_active)

    def test_external_character_action_gates_play_and_bad_route_fails_closed(self):
        ch = self.character("lead", chattiness=0.0, social=0.0)
        box = IntentBox(self.data / "intents", ch, log=lambda *_: None, events=self.events)
        now = time.monotonic()
        self.assertFalse(box.has_character_ai_action(now))
        raw = {"seq": 1, "verb": "prefer_spot", "args": {"spot": "garner:forestspirit:1"},
               "source": "ChatGPT", "reason": "observed better nearby XP", "minutes": 5}
        ok, why, intent = box.validate(raw, now)
        self.assertTrue(ok, why)
        self.assertTrue(box.apply(intent, now))
        self.assertTrue(box.has_character_ai_action(now))
        ch.mind.unreachable["garner:forestspirit:1"] = now + 60
        self.assertFalse(box.has_character_ai_action(now))

    def test_areas_group_spawn_points_and_have_stable_keys(self):
        areas = hunting_areas(FakeCatalog(), "garner")
        self.assertEqual([a["key"] for a in areas], ["garner:forestspirit:1", "garner:wolfking:1"])

    def test_characters_with_no_leader_form_a_party_and_fight_together(self):
        chars = [self.character(a, social=1.0, chattiness=0.0) for a in ("lead", "f1", "f2")]
        for index, ch in enumerate(chars, 1):
            ch.mind.add_intent(Intent(index, "seek_party", {}, "wants company", "character_ai",
                                      expires=time.monotonic() + 600))
        formed = self.run_world(20, until=lambda: len(self.gate.team) >= 2)
        self.assertTrue(formed, self.gate.log[-15:])
        # Nobody was told who leads; whoever started the group holds the invite right.
        leader = self.gate.team[0].actor.name
        self.assertIn(leader, ("Ayla", "Bram", "Cass"))
        self.assertTrue(any(r["accepted"] for c in ("Ayla", "Bram", "Cass") for r in self.events_of(c, "invite")))
        # The party agrees on the safe area (never the level-30 one) and they fight.
        self.run_world(10, until=lambda: any(self.society.plans.values()) and
                       len({a[0] for a in self.gate.actions if a[1] == "attack"}) >= 2)
        plan = next(iter(self.society.plans.values()))
        self.assertEqual(plan.spot, "garner:forestspirit:1")
        attackers = {a[0] for a in self.gate.actions if a[1] == "attack"}
        self.assertGreaterEqual(len(attackers), 2, self.gate.actions[-20:])
        # Each one explains itself in its log.
        decisions = self.events_of(leader, "decision")
        self.assertTrue(decisions and all(d["reason"] for d in decisions))

    def test_recovered_resting_characters_are_eligible_for_party_matching(self):
        chars = [self.character(a, social=1.0, chattiness=0.0) for a in ("lead", "f1")]
        for ch in chars:
            ch.profile.caution = 0.0
            ch.decision = Decision("rest", "recovered", wants_party=True)
        self.society._match(time.monotonic(), chars)
        sent = [r for c in ("Ayla", "Bram") for r in self.events_of(c, "invite_sent")]
        self.assertTrue(sent, "healthy resting characters remained excluded from party matching")

    def test_a_badly_hurt_character_retreats_instead_of_freezing(self):
        ch = self.character("lead", caution=0.5, social=0.0)
        ch._potions = lambda me: 0                  # nothing to eat: fleeing is the only way out
        self.run_world(10, until=lambda: ch.state.target is not None)
        self.assertIsNotNone(ch.state.target, self.gate.actions[-10:])
        self.gate.hurt("Ayla", 15)                  # 15 of 200 HP, mid-fight
        moves_before = len(self.gate.move_requests)
        self.run_world(5, until=lambda: ch.decision.activity == "retreat"
                       and len(self.gate.move_requests) > moves_before)
        self.assertEqual(ch.decision.activity, "retreat")
        self.assertIsNone(ch.state.target)
        self.assertGreater(len(self.gate.move_requests), moves_before)   # it moved away
        self.assertIn("getting out", ch.decision.reason)
        self.assertTrue(self.events_of("Ayla", "decision")[-1]["activity"] == "retreat")

    def test_with_food_and_one_monster_a_hurt_character_keeps_fighting(self):
        ch = self.character("lead", caution=0.5, social=0.0)
        ch._potions = lambda me: 10
        self.run_world(10, until=lambda: ch.state.target is not None)
        self.assertIsNotNone(ch.state.target, self.gate.actions[-10:])
        self.gate.hurt("Ayla", 50)                  # 25%: under the retreat line, but food in the bag
        hp_before = self.gate.monster.hp
        attacks_before = sum(1 for a in self.gate.actions if a[0] == "Ayla" and a[1] == "attack")

        def fought_on():
            attacks = sum(1 for a in self.gate.actions if a[0] == "Ayla" and a[1] == "attack")
            return attacks > attacks_before or self.gate.monster.hp < hp_before
        # The swing already running is not re-sent, so "fighting on" is a new attack request or
        # the monster losing HP, within a generous window.
        self.run_world(10, until=fought_on)
        self.assertNotEqual(ch.decision.activity, "retreat", ch.decision)
        self.assertTrue(fought_on(), "stood still under the floor instead of fighting on")

    def test_emergency_town_route_is_not_overwritten_by_retreat_movement(self):
        ch = self.character("lead", caution=0.5, social=0.0)
        # Owner 2026-12-10: the ticket is decided above half HP (the server refuses it below),
        # here with no food left; then the walk home must not be overwritten by retreat steps.
        me = SimpleNamespace(x=1000, y=1000, hp_pct=lambda: 55, id=1, dead=False, max_sp=0, sp=0, bag_ids={})
        threats = [SimpleNamespace(x=1200, y=1000, hp=100, kind="monster")]
        with (patch.object(ch.conn, "me", return_value=me),
              patch.object(ch, "_potions", return_value=0),
              patch.object(ch, "_threats", return_value=threats),
              patch.object(ch, "_at_town_spawn", return_value=False),
              patch.object(ch.conn, "go_to_town", return_value=True) as go_home,
              patch.object(ch.conn, "move_to") as retreat_move):
            self.assertTrue(ch._emergency_ticket(100.0))
            ch._do_retreat(101.0)
            self.assertEqual(go_home.call_count, 1)
            self.assertEqual(retreat_move.call_count, 0)
            ch._do_retreat(161.0)
            self.assertEqual(go_home.call_count, 2)
            self.assertEqual(retreat_move.call_count, 0)

    def test_a_set_party_forms_round_its_leader_and_takes_no_strangers(self):
        """Owner 2026-12-10: set parties. The leader invites its members; nobody else joins."""
        names = [self.accounts["lead"][1], self.accounts["f1"][1]]
        lead = self.character("lead", party="1", members=names, social=0.0)
        mate = self.character("f1", party="1", members=names, social=1.0)
        stranger = self.character("f2", social=1.0, sociability=1.0)
        grouped = lambda: (sorted(n.casefold() for n in lead.conn.party_roster())  # noqa: E731
                           == sorted(n.casefold() for n in names))
        self.assertTrue(self.run_world(20, until=grouped), lead.conn.party_roster())
        self.run_world(6)
        self.assertNotIn(stranger.name.casefold(), {n.casefold() for n in lead.conn.party_roster()})
        self.assertEqual({n.casefold() for n in mate.conn.party_roster()}, {n.casefold() for n in names})
        self.assertTrue(self.events_of(lead.name, "invite_sent"))

    def test_a_solo_character_leaves_another_players_monster_alone(self):
        ayla = self.character("lead", social=0.0)
        self.run_world(10, until=lambda: ayla.state.target is not None)
        self.assertIsNotNone(ayla.state.target)
        bram = self.character("f1", social=0.0)
        self.run_world(4)
        self.assertNotIn("Bram", {a[0] for a in self.gate.actions if a[1] in ("attack", "cast")},
                         "Bram took Ayla's monster")

    def test_manager_suggestions_are_checked_and_acknowledged(self):
        ch = self.character("lead", social=0.0)
        self.run_world(3, until=lambda: ch.decision is not None)
        box = IntentBox(self.data / "intents", ch, log=lambda *_: None, events=self.events)
        box.path.parent.mkdir(parents=True, exist_ok=True)
        box.path.write_text(json.dumps({"intents": [
            {"seq": 1, "verb": "prefer_spot", "args": {"spot": "garner:wolfking:1"}, "reason": "big xp",
             "source": "chatgpt"},
            {"seq": 2, "verb": "prefer_spot", "args": {"spot": "nowhere"}, "source": "chatgpt"},
            {"seq": 3, "verb": "fly", "source": "chatgpt"},
            {"seq": 4, "verb": "say", "args": {"text": "&kick everyone"}, "source": "chatgpt"},
            {"seq": 5, "verb": "set_goal", "args": {"kind": "level", "value": 15}, "reason": "class change",
             "source": "llama"},
        ]}), encoding="utf-8")
        box.poll(time.monotonic())
        acks = json.loads(box.ack_path.read_text(encoding="utf-8"))
        self.assertEqual(acks["1"]["status"], "rejected")
        self.assertIn("too strong", acks["1"]["why"])
        self.assertEqual(acks["2"]["status"], "rejected")
        self.assertEqual(acks["3"]["status"], "rejected")
        self.assertEqual(acks["4"]["status"], "accepted")      # sent with the command character stripped
        self.assertEqual(acks["5"]["status"], "accepted")
        self.assertTrue(_until(lambda: any(line.startswith("say Ayla: kick everyone") for line in self.gate.log)),
                        self.gate.log[-5:])
        self.assertEqual(ch.mind.goals(time.monotonic())[0]["kind"], "level")
        # An old seq is never applied twice.
        box.mtime = None
        box.poll(time.monotonic() + 3)
        self.assertEqual(sum(1 for line in self.gate.log if line.startswith("say Ayla: kick")), 1)

    def test_state_files_tell_the_manager_what_each_character_is_doing(self):
        ch = self.character("lead", social=0.0)
        self.run_world(3, until=lambda: ch.decision is not None)
        StateWriter(self.data / "state", every=0).write(time.monotonic(), [ch], self.society)
        state = json.loads((self.data / "state" / "Ayla.json").read_text(encoding="utf-8"))
        self.assertEqual(state["bot"], "Ayla")
        self.assertTrue(state["decision"]["reason"])
        world = json.loads((self.data / "state" / "world.json").read_text(encoding="utf-8"))
        # The areas never change, so they go to areas.json once instead of every few seconds.
        areas = json.loads((self.data / "state" / "areas.json").read_text(encoding="utf-8"))
        self.assertNotIn("areas", world)
        self.assertEqual([a["key"] for a in areas["garner"]],
                         ["garner:forestspirit:1", "garner:wolfking:1"])
        self.assertNotIn(self.accounts["lead"][0], json.dumps(state) + json.dumps(world))

    def test_a_character_remembers_between_sessions(self):
        ch = self.character("lead", social=0.0)
        self.run_world(6, until=lambda: ch.area_key is not None)
        ch.save()
        self.assertTrue((self.data / "minds" / "Ayla.mind.json").exists())
        saved = json.loads((self.data / "minds" / "Ayla.mind.json").read_text(encoding="utf-8"))
        self.assertIn("garner:forestspirit:1", saved["memory"]["spots"])
        self.assertEqual(saved["profile"]["name"], "Ayla")


if __name__ == "__main__":
    unittest.main()
