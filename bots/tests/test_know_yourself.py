"""Knowing the game and yourself: knowledge.py, selfcare.py, career.py.

The fixture in tests/fixtures/knowledge holds exact lines from the Go-Live server files
(skillinfo.txt, ItemInfo.txt, variable.lua, ItemEffect.lua, MissionScript01.lua, npclist.txt).

Run with:  python3 -m pytest -q tests/test_know_yourself.py   (from the bots folder)
"""
import random
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from topbots.career import Career, class_fit  # noqa: E402
from topbots.knowledge import NEWBIE_STRIKE, NEWBIE_STRIKE_BOOK, GameKnowledge  # noqa: E402
from topbots.manager import IntentBox  # noqa: E402
from topbots.mind import Profile  # noqa: E402
from topbots.selfcare import CHECK_AFTER, SelfCare  # noqa: E402

K = GameKnowledge.load(HERE / "fixtures" / "knowledge")
CONCENTRATION_BOOK, SWORD_MASTERY_BOOK = 3164, 3160
LANCE, AMI = 1, 4


def profile(**kw):
    base = dict(name="Test", achievement=0.5, social=0.5, immersion=0.5, caution=0.5,
                aggression=0.5, chattiness=0.5, patience=0.5)
    base.update(kw)
    return Profile(**base)


class KnowledgeFromTheServerFiles(unittest.TestCase):
    def test_newbie_strike_is_book_6050_for_levels_1_to_10(self):
        book = K.books[NEWBIE_STRIKE_BOOK]
        self.assertEqual((book.name, book.skill_id, book.min_level, book.max_level),
                         ("Newbie Strike", NEWBIE_STRIKE, 1, 10))
        self.assertEqual(K.skills[NEWBIE_STRIKE].point_cost, 0)

    def test_the_newbie_chest_chain(self):
        first = K.chests[436]
        self.assertEqual((first.min_level, first.needs_class, first.free_slots, first.next_chest),
                         (5, False, 4, 437))
        self.assertIn(NEWBIE_STRIKE_BOOK, first.gives)
        self.assertEqual((K.chests[437].min_level, K.chests[437].needs_class), (10, True))

    def test_class_quests_come_with_their_real_conditions_and_steps(self):
        sword = K.promotions[1]
        self.assertEqual((sword.name, sword.min_level, sword.from_job, sword.bodies),
                         ("Swordsman Promotion", 9, 0, (1, 2, 3)))
        self.assertTrue(any("Piglets" in s for s in sword.steps))
        self.assertEqual({p.job for p in K.classes_for(AMI)}, {4, 5})      # Explorer, Herbalist

    def test_book_rules_follow_the_server_and_the_book(self):
        self.assertTrue(K.book_usable(NEWBIE_STRIKE_BOOK, 0, 5, {})[0])
        self.assertIn("up to level 10", K.book_usable(NEWBIE_STRIKE_BOOK, 0, 11, {})[1])
        self.assertIn("already know", K.book_usable(NEWBIE_STRIKE_BOOK, 0, 6, {NEWBIE_STRIKE: 1})[1])
        self.assertIn("not for a Newbie", K.book_usable(CONCENTRATION_BOOK, 0, 10, {})[1])
        self.assertTrue(K.book_usable(CONCENTRATION_BOOK, 1, 10, {})[0])
        self.assertIn("needs Concentration", K.book_usable(SWORD_MASTERY_BOOK, 1, 30, {})[1])

    def test_newbie_guide_is_known(self):
        self.assertEqual(K.npc("Newbie Guide", "Argent").name, "Newbie Guide - Senna")


class FakeServer:
    """Enough of a connection for SelfCare: a bag, skills, and what using an item does."""

    def __init__(self, level=5, job=0, bag=None, takes=True):
        self.level, self.job, self.takes = level, job, takes
        self.bag = dict(bag or {})
        self.skills = {}
        self.used = []

    def me(self):
        return SimpleNamespace(level=self.level, bag_ids=dict(self.bag), bag_known=True, bag_size=24,
                               slots_used=lambda: len(self.bag))

    def job_id(self):
        return self.job

    def skill_levels(self):
        return dict(self.skills)

    def use_item(self, item):
        if self.bag.get(item, 0) <= 0:
            return False
        self.used.append(item)
        if self.takes:
            self.bag[item] -= 1
            if not self.bag[item]:
                del self.bag[item]
            if item in K.chests:
                for got in K.chests[item].gives:
                    self.bag[got] = self.bag.get(got, 0) + 1
            elif item in K.books:
                self.skills[K.books[item].skill_id] = 1
        return True


class SelfCareTests(unittest.TestCase):
    def run_care(self, server, seconds=40):
        events = []
        care = SelfCare(server, K, rng=random.Random(1), event=lambda kind, **f: events.append((kind, f)))
        said = []
        t = 0.0
        while t < seconds:
            out = care.step(t, busy=False)
            if out:
                said.append(out)
            t += 0.5
        return care, said, events

    def test_a_level_5_newbie_opens_the_chest_and_learns_newbie_strike(self):
        server = FakeServer(level=5, bag={436: 1})
        care, said, events = self.run_care(server)
        self.assertEqual(server.used[:2], [436, NEWBIE_STRIKE_BOOK])
        self.assertIn("learned Newbie Strike", said)
        self.assertEqual([k for k, _ in events], ["opened", "learned"])
        self.assertIn(437, server.bag)                     # the next chest, waiting for level 10
        self.assertIn("level 10", care.summary()["waiting"]["Winged Chest"])

    def test_a_chest_short_of_bag_room_asks_for_room(self):
        """Live run 2026-12-05: a Winged Chest waited all evening for 9 free slots."""
        bag = {437: 1}
        bag.update({50000 + i: 1 for i in range(20)})              # 21 of 24 slots used
        server = FakeServer(level=10, job=1, bag=bag)
        care, said, _ = self.run_care(server, 5)
        self.assertEqual(server.used, [])
        self.assertEqual(server.wanted_free_slots, 9)
        self.assertIn("9 free bag slots", care.summary()["waiting"]["Winged Chest"])

    def test_a_chest_waiting_for_level_does_not_ask_for_room(self):
        bag = {437: 1}
        bag.update({50000 + i: 1 for i in range(20)})
        server = FakeServer(level=9, job=1, bag=bag)
        self.run_care(server, 5)
        self.assertEqual(getattr(server, "wanted_free_slots", 0), 0)

    def test_a_level_3_waits_for_the_chest(self):
        server = FakeServer(level=3, bag={436: 1})
        care, said, _ = self.run_care(server, 10)
        self.assertEqual(server.used, [])
        self.assertIn("level 5", care.summary()["waiting"]["Newbie Chest"])

    def test_not_in_a_fight(self):
        server = FakeServer(level=5, bag={436: 1})
        care = SelfCare(server, K, rng=random.Random(1))
        for t in range(20):
            care.step(float(t), busy=True)
        self.assertEqual(server.used, [])

    def test_a_class_book_waits_for_a_skill_point_and_keeps_one_reserved(self):
        """Live run 2026-12-04: books read with 0 skill points were refused every login."""
        server = FakeServer(level=10, job=1, bag={CONCENTRATION_BOOK: 1})
        server.points = 0
        server.skill_points = lambda: server.points
        care, said, _ = self.run_care(server, 10)
        self.assertEqual(server.used, [], "read a book with no skill point")
        self.assertEqual(server.reserved_skill_points, 1)
        self.assertIn("skill point", care.summary()["waiting"]["Concentration"])
        server.points = 1                                       # a level-up
        care, said, _ = self.run_care(server, 10)
        self.assertEqual(server.used, [CONCENTRATION_BOOK])

    def test_when_the_server_wont_take_it_it_stops_and_logs_a_struggle(self):
        server = FakeServer(level=5, bag={436: 1}, takes=False)
        care, said, events = self.run_care(server, 4 * CHECK_AFTER + 20)
        self.assertEqual(server.used.count(436), 2)
        self.assertEqual(events[-1][0], "struggle")
        self.assertIn("Newbie Chest", care.summary()["gave_up"])


class CareerTests(unittest.TestCase):
    def career(self, body=LANCE, **traits):
        c = Career(name="Test")
        c.choose(K, profile(**traits), body, random.Random(3))
        return c

    def test_the_class_fits_the_personality_and_the_body(self):
        self.assertEqual(self.career(aggression=0.95, caution=0.1).first_class, 1)          # Swordsman
        self.assertEqual(self.career(body=AMI, social=0.95, caution=0.8, aggression=0.1).first_class, 5)
        ami = self.career(body=AMI, aggression=0.99, caution=0.0)
        self.assertIn(ami.first_class, (4, 5))                  # an Ami can't be a Swordsman here
        self.assertIn("Swordsman" if ami.first_class == 1 else "Ami", ami.class_reason)
        self.assertGreater(class_fit(profile(aggression=0.9), 1), class_fit(profile(aggression=0.9), 5))

    def test_steps_follow_the_character(self):
        c = self.career(aggression=0.9)
        c.update(K, level=3, job=0, bag={436: 1}, skills={})
        status = {s.key: s.status for s in c.steps}
        self.assertEqual((status["newbie_chest"], status["newbie_strike"], status["class_quest"]),
                         ("next", "next", "next"))
        c.update(K, level=5, job=0, bag={436: 1}, skills={})
        self.assertEqual(c.focus().key, "newbie_chest")
        c.update(K, level=6, job=0, bag={437: 1}, skills={NEWBIE_STRIKE: 1})
        status = {s.key: s.status for s in c.steps}
        self.assertEqual((status["newbie_chest"], status["newbie_strike"]), ("done", "done"))
        c.update(K, level=9, job=0, bag={437: 1}, skills={NEWBIE_STRIKE: 1})
        self.assertEqual({s.key: s.status for s in c.steps}["class_quest"], "next")
        c.update(K, level=10, job=0, bag={437: 1}, skills={NEWBIE_STRIKE: 1})
        self.assertEqual(c.focus().key, "class_quest")
        self.assertEqual(c.focus().status, "now")           # Peter promotes: nothing is blocked
        self.assertIn("Peter", c.focus().title)
        c.update(K, level=10, job=1, bag={437: 1}, skills={})
        status = {s.key: s.status for s in c.steps}
        self.assertEqual(status["class_quest"], "done")
        self.assertEqual(c.focus().key, "class_skills")

    def test_missing_newbie_strike_past_level_10_is_a_blocked_step(self):
        c = self.career()
        c.update(K, level=11, job=0, bag={}, skills={})
        step = next(s for s in c.steps if s.key == "newbie_strike")
        self.assertEqual(step.status, "blocked")

    def test_struggles_are_noticed_and_logged_once_an_hour(self):
        c = self.career()
        t0 = time.time()
        # No Newbie Chest and no Newbie Strike: a blocked step (the class change no longer is
        # one, since Peter promotes on the spot).
        c.update(K, level=9, job=0, bag={}, skills={}, wall=t0)
        later = t0 + 50 * 60
        found = c.check_struggles(level=9, playing_minutes=50, deaths=[later - 60, later - 120, later - 300],
                                  wall=later)
        kinds = {s["kind"] for s in found}
        self.assertEqual(kinds, {"blocked_step", "no_level", "dying"})
        self.assertEqual(c.check_struggles(level=9, playing_minutes=51, deaths=[], wall=later + 60), [])
        self.assertEqual({x["kind"] for x in c.struggles}, {"blocked_step", "no_level"})

    def test_the_manager_can_choose_the_class(self):
        c = self.career(aggression=0.95)
        c.set_class(5, "ChatGPT", "the world needs healers")
        c.choose(K, profile(aggression=0.95), LANCE, random.Random(1))
        self.assertEqual((c.first_class, c.chosen_by), (5, "ChatGPT"))
        self.assertEqual(c.summary()["class"], "Herbalist")


class ChooseClassInstruction(unittest.TestCase):
    def box(self, body=AMI, job=0):
        career = Career(name="Ada")
        ch = SimpleNamespace(name="Ada", knowledge=K, _body=lambda: body, career=career,
                             conn=SimpleNamespace(job_id=lambda: job))
        career.choose(K, profile(), body, random.Random(1))
        return IntentBox(Path("/nonexistent"), ch, log=lambda *_: None), ch

    def test_only_classes_the_server_allows(self):
        box, _ = self.box(body=AMI)
        ok, why, _ = box.validate({"seq": 1, "verb": "choose_class", "args": {"class": "Swordsman"}}, 0.0)
        self.assertFalse(ok)
        self.assertIn("body", why)
        ok, why, intent = box.validate({"seq": 2, "verb": "choose_class", "args": {"class": "herbalist"},
                                        "reason": "healer", "source": "ChatGPT"}, 0.0)
        self.assertTrue(ok, why)
        self.assertEqual(intent.args, {"class": "Herbalist", "job": 5})


if __name__ == "__main__":
    unittest.main()


class ReportTests(unittest.TestCase):
    def test_the_report_reads_time_variety_party_and_progress_from_the_log(self):
        import json as _json
        import tempfile
        from topbots.report import character_report, format_report, read_events
        logs = Path(tempfile.mkdtemp())
        rows = [
            ("10:00:00", "login", {}),
            ("10:00:00", "decision", {"activity": "rest", "level": 5, "party": []}),
            ("10:10:00", "decision", {"activity": "hunt", "spot": "garner:snail:1", "level": 5, "party": []}),
            ("10:30:00", "learned", {"book": "Newbie Strike"}),
            ("10:40:00", "decision", {"activity": "hunt", "spot": "garner:clam:2", "level": 6,
                                      "party": ["Bram"]}),
            ("10:50:00", "death", {}),
            ("10:55:00", "struggle", {"what": "blocked_step", "detail": "class quest: not automated"}),
            ("11:00:00", "logout", {}),
            ("11:30:00", "login", {}),                                      # killed run: no logout
            ("11:30:00", "decision", {"activity": "explore", "level": 6, "party": []}),
            ("11:40:00", "decision", {"activity": "hunt", "spot": "garner:clam:2", "level": 6, "party": []}),
        ]
        with open(logs / "Ada-20261130.jsonl", "w", encoding="utf-8") as fh:
            for t, kind, f in rows:
                fh.write(_json.dumps({"schema": 1, "ts": f"2026-11-30T{t}+00:00", "bot": "Ada",
                                      "type": kind, **f}) + "\n")
        events = read_events(logs)
        r = character_report(events["Ada"])
        self.assertEqual(r["online_minutes"], 70.0)
        self.assertEqual((r["share"]["rest"], r["spots"], r["activities"]), (14, 2, 3))
        self.assertEqual(r["levels"], "5 -> 6")
        self.assertEqual(r["learned"], ["Newbie Strike"])
        self.assertEqual(r["struggles"], ["class quest: not automated"])
        self.assertGreater(r["party_pct"], 0)
        self.assertIn("Ada", format_report({"Ada": r}))
