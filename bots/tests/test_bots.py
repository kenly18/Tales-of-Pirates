"""Run with:  python3 -m unittest discover -s tests   (from the topbots folder)"""
import io
import json
import random
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots import catalog as K, config  # noqa: E402
from topbots.brain import Advisor, Ollama, clean_line, validate_plan  # noqa: E402
from topbots.combat import Fighter  # noqa: E402
from topbots.items import Appraiser  # noqa: E402
from topbots.market import Market, Merchant  # noqa: E402
from topbots.player import Personality, Player  # noqa: E402
from topbots.sim import Monster, SimConnection, World  # noqa: E402
from topbots.society import Society  # noqa: E402

import run_sim  # noqa: E402


def world():
    w = World(seed=3)
    w.monsters.clear()
    return w


def char(w, name, model="Ami", job="Newbie", level=1, x=60.0, y=60.0):
    c = w.add_char(name, model)
    c.job, c.level, c.x, c.y = job, level, x, y
    c.hp, c.sp = c.max_hp, c.max_sp
    return c, SimConnection(w, c)


def monster(w, name="Piglet", level=3, x=100.0, y=100.0, target=None):
    m = Monster(w._id(), K.MONSTERS[name], level, "Belmont Plains")
    m.x, m.y, m.target = x, y, target
    w.monsters[m.id] = m
    return m


class GameRules(unittest.TestCase):
    def test_class_paths(self):
        self.assertIsNone(check := K.check_character("Ami", ["Herbalist", "Cleric"]))
        self.assertIn("can't be", K.check_character("Carsise", ["Herbalist", "Cleric"]))
        self.assertIn("doesn't come from", K.check_character("Phyllis", ["Hunter", "Cleric"]))
        self.assertEqual(K.skills_for("Cleric", 40)[:3], ["Basic Strike", "Heal", "Spirit Bolt"])

    def test_config(self):
        self.assertEqual(len(config.load(HERE / "bots.example.toml")["bot"]), 10)
        bad = '[you]\nname="You"\nmodel="Lance"\npath=["Swordsman"]\n[[bot]]\nname="A"\nmodel="Carsise"\npath=["Herbalist"]\ngreed=2\n'
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
            f.write(bad)
        with self.assertRaises(config.ConfigError) as e:
            config.load(Path(f.name))
        self.assertIn("Carsise can't be a Herbalist", str(e.exception))
        self.assertIn("greed must be between 0 and 1", str(e.exception))


class ClericKit(unittest.TestCase):
    def setUp(self):
        self.w = world()
        self.c, self.conn = char(self.w, "Gull", "Ami", "Herbalist", 16, 100, 100)
        self.tank, _ = char(self.w, "Anchor", "Carsise", "Swordsman", 16, 101, 100)
        self.w.invite(self.c, self.tank.id)
        self.w.accept(self.tank, self.c.id)
        self.f = Fighter(self.conn)

    def test_heals_first(self):
        self.tank.hp = int(self.tank.max_hp * 0.3)
        self.assertEqual(self.f.heal(self.conn.me(), self.conn.party_members()), "Heal on Anchor")

    def test_attacks_with_spells_when_nobody_needs_healing(self):
        m = monster(self.w, x=104, target=self.tank.id)
        me = self.conn.me()
        self.assertIsNone(self.f.heal(me, self.conn.party_members()))
        ents = [e for e in self.conn.nearby(20) if e.kind == "monster"]
        self.assertEqual(self.f.fight(me, ents[0], ents, "healer"), "Spirit Bolt on Piglet")
        self.assertLess(m.hp, m.max_hp)

    def test_buffs_the_party_in_a_fight(self):
        self.assertEqual(self.f.buff(self.conn.me(), self.conn.party_members(), True), "Blessing on the party")
        self.assertIn("buff_def", self.conn.party_members()[0].effects)


class Items(unittest.TestCase):
    def setUp(self):
        self.w = world()
        self.c, self.conn = char(self.w, "Bilge", "Carsise", "Swordsman", 12)
        self.c.quest = {"job": "Champion", "kills": Counter()}
        self.a = Appraiser(["Swordsman", "Champion"], has_stall=True)

    def judge(self, name, qty=1, demand=None):
        self.c.bag[name] = qty
        return self.a.judge(name, self.conn.me(), Counter(demand or {})).action

    def test_decisions(self):
        self.assertEqual(self.judge("Iron Sword"), "equip")                     # better than the Short Sword
        self.assertEqual(self.judge("Ninja Mask"), "quest")                     # my Champion quest needs 1
        self.assertEqual(self.judge("Ninja Mask", 3, {"Ninja Mask": 2}), "stall")   # spare, others need it
        self.assertEqual(self.judge("Old Quiver", 3), "sell")                   # spare, nobody needs it
        self.assertEqual(self.judge("Attack Gem"), "stall")                     # never to a shop
        self.assertEqual(self.judge("Fairy Box"), "stall")
        self.assertEqual(self.judge("Broken Bone"), "sell")
        self.assertEqual(self.judge("Hunting Bow"), "stall")                    # gear for other classes
        self.assertEqual(self.a.judge("Mystery Orb", self.conn.me()).action, "later")   # unknown: keep

    def test_nothing_is_ever_given_away_and_valuables_never_dropped(self):
        for name in K.ITEMS:
            self.c.bag = {name: 1}
            self.assertNotEqual(self.a.judge(name, self.conn.me()).action, "give")
        self.c.bag = {"Attack Gem": 1, "Fairy Box": 1, "Ninja Mask": 1, "Torn Cloth": 1}
        self.assertEqual(self.a.make_room(self.conn.me())[0], "Torn Cloth")
        self.c.bag = {"Attack Gem": 1, "Fairy Box": 1}
        self.assertIsNone(self.a.make_room(self.conn.me()))

    def test_town_plan_moves_only_spares(self):
        self.c.bag = {"Ninja Mask": 3, "Broken Bone": 4, "Health Potion": 10}
        plan = self.a.town_plan(self.conn.me(), {}, Counter({"Ninja Mask": 1}))
        self.assertIn(("stall", "Ninja Mask", 2, "spare, and other players need it for their quests"), plan)
        self.assertIn(("sell", "Broken Bone", 4, "basic stuff for the shop"), plan)
        self.assertFalse([p for p in plan if p[1] == "Health Potion"])


class Economy(unittest.TestCase):
    def test_prices(self):
        m = Market()
        floor = m.floor("Cashmere")
        self.assertGreater(m.ask_price("Cashmere", 0, demand=3), m.ask_price("Cashmere", 0))
        self.assertLessEqual(m.ask_price("Fine Bow", 0, competitors=[500]), 475)
        self.assertGreaterEqual(m.ask_price("Cashmere", 0, competitors=[1]), floor)        # never below the floor
        self.assertLess(m.ask_price("Fine Bow", 0, listed_for=3600), m.ask_price("Fine Bow", 0))
        m.record(0, "Fine Bow", 620)
        self.assertEqual(m.recent_price("Fine Bow", 10), 620)

    def test_alt_stall_sale(self):
        w = world()
        owner, oconn = char(w, "Eel", "Phyllis", "Hunter", 20)
        alt, aconn = char(w, "EelTrade", "Phyllis")
        alt.bag, alt.gold = {}, 0
        buyer, bconn = char(w, "Cutlass", "Lance", "Swordsman", 20)
        buyer.gold = 1000
        owner.bag["Fine Sword"] = 1
        self.assertTrue(oconn.give("Fine Sword", 1, alt.id))
        p = Player("Eel", "Phyllis", ["Hunter"], oconn, Personality(), random.Random(1))
        merchant = Merchant(p, aconn, Market(), (alt.x, alt.y))
        merchant.step(w.t, Counter({"Fine Sword": 1}))
        price = w.stalls[alt.id]["Fine Sword"][1]
        self.assertTrue(bconn.buy_from_stall(alt.id, "Fine Sword", 1))
        self.assertEqual((buyer.gold, alt.gold, buyer.bag.get("Fine Sword")), (1000 - price, price, 1))
        w.t += 1
        merchant.step(w.t, Counter())
        self.assertEqual(merchant.earned, price)
        self.assertTrue(aconn.give_gold(price, owner.id))


class ClassChange(unittest.TestCase):
    def test_swordsman_quest(self):
        w = world()
        c, conn = char(w, "You", "Lance", level=10)
        self.assertTrue(conn.accept_quest("Swordsman"))
        c.quest["kills"]["Piglet"] = 12
        self.assertFalse(conn.complete_quest())                                  # no Cashmere yet
        c.bag["Cashmere"] = 3
        self.assertTrue(conn.complete_quest())
        me = conn.me()
        self.assertEqual((me.job, me.count("Cashmere"), me.count("Short Sword")), ("Swordsman", 0, 1))
        self.assertIn("Concentration", me.skills)


class Parties(unittest.TestCase):
    def test_bots_form_parties_and_loyal_ones_join_you(self):
        w = World(seed=5)
        rng = random.Random(1)
        def player(name, model, path, **traits):
            c = w.add_char(name, model)
            c.level = 8
            return Player(name, model, path, SimConnection(w, c), Personality(**traits), rng)
        you = player("You", "Lance", ["Swordsman"], sociability=0)
        you.stand_in = True
        friend = player("Gull", "Ami", ["Herbalist"], loyalty=0.9, sociability=0.8)
        loner = player("Jolly", "Ami", ["Explorer"], loyalty=0.0, sociability=0.1)
        a = player("Bilge", "Carsise", ["Swordsman"], sociability=0.9)
        b = player("Harpoon", "Phyllis", ["Herbalist"], sociability=0.7)
        soc = Society([friend, loner, a, b], you)
        for p in (friend, loner):
            you.conn.invite(p.id)
        soc.step(0)
        w.t = 1
        soc.step(1)
        self.assertEqual(friend.conn.me().party_leader_id, you.id)
        self.assertIsNone(loner.conn.me().party_id)
        soc.next_match = 0
        soc.step(20)
        soc.step(21)
        self.assertIsNotNone(a.conn.me().party_id)
        self.assertEqual(a.conn.me().party_id, b.conn.me().party_id)


class FakeOllama(Ollama):
    def __init__(self, reply=None, fail=None):
        super().__init__()
        self.reply, self.fail, self.sent = reply, fail, []

    def _post(self, path, payload):
        self.sent.append(payload)
        if self.fail:
            raise self.fail
        return {"message": {"content": self.reply}}


class TheAI(unittest.TestCase):
    def test_required_ollama_model_must_be_installed(self):
        response = io.BytesIO(b'{"models":[{"name":"llama3.2:3b"}]}')
        with patch("topbots.brain.urllib.request.urlopen", return_value=response):
            self.assertEqual(Ollama(model="llama3.2:3b").require_model(), ["llama3.2:3b"])
        response = io.BytesIO(b'{"models":[{"name":"other:latest"}]}')
        with patch("topbots.brain.urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "not installed"):
                Ollama(model="llama3.2:3b").require_model()

    def test_validation(self):
        self.assertEqual(validate_plan({"area": "Marsh", "reason": "fits"}, 9)[0], "Marsh")
        for raw, lvl in (({"area": "Moon"}, 9), ({"area": "Solace Quarry"}, 5), (["Marsh"], 9)):
            with self.assertRaises(ValueError):
                validate_plan(raw, lvl)
        self.assertEqual(clean_line("&make 3569\n", 80), "make 3569")

    def _bot(self, advisor):
        w = World(seed=2)
        c = w.add_char("Inkcap", "Phyllis")
        c.level = 9
        return Player("Inkcap", "Phyllis", ["Herbalist"], SimConnection(w, c), Personality(), random.Random(1), advisor=advisor)

    def test_plan_used_rejected_or_ignored(self):
        good = Advisor(FakeOllama(json.dumps({"area": "Marsh", "reason": "quest drops"})))
        bot = self._bot(good)
        self.assertEqual(good.plan(bot, bot.conn.me(), [], 0), ("Marsh", "AI: quest drops"))
        self.assertIn("Marsh", good.ai.sent[0]["format"]["properties"]["area"]["enum"])
        risky = Advisor(FakeOllama(json.dumps({"area": "Solace Quarry", "reason": "yolo"})))
        self.assertIsNone(risky.plan(bot, bot.conn.me(), [], 0))
        self.assertEqual(risky.rejected, 1)
        down = Advisor(FakeOllama(fail=OSError("connection refused")))
        self.assertIsNone(down.plan(bot, bot.conn.me(), [], 0))
        self.assertEqual(down.failed, 1)
        # the bot still picks an area by itself
        self.assertIn(bot._choose_area(bot.conn.me(), 0, [])[0], K.AREAS)


class WholeSimulation(unittest.TestCase):
    def test_a_session_runs(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = run_sim.main(["--minutes", "30", "--quiet", "--seed", "2"])
        self.assertEqual(code, 0)
        self.assertIn("class changes", out.getvalue())


if __name__ == "__main__":
    unittest.main()
