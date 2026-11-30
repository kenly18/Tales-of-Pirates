import random
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.mind import (Intent, Mate, Memory, Mind, Profile, Situation, SpotView,  # noqa: E402
                          load_self, save_self)

SPOTS = [SpotView("garner:snail", "Sea Snail", 8, 1000, 1000, distance=2000),
         SpotView("garner:clam", "Bubble Clam", 9, 5000, 5000, distance=6000),
         SpotView("garner:oyster", "Oyster", 13, 9000, 9000, distance=12000),
         SpotView("garner:boss", "Wolf Boss", 30, 9500, 9500, distance=13000)]


def sit(**kw) -> Situation:
    base = dict(now=100.0, wall=1_000_000.0, name="Brin", level=12, job="Newbie", map_name="garner",
                hp_pct=90, sp_pct=90, potions=5, bag_free=20, spots=list(SPOTS))
    base.update(kw)
    return Situation(**base)


def mind(name="Brin", **traits) -> Mind:
    p = Profile.for_name(name)
    for k, v in traits.items():
        setattr(p, k, v)
    return Mind(p, rng=random.Random(1))


class MindTests(unittest.TestCase):
    def test_low_hp_under_attack_means_retreat_not_standing_still(self):
        d = mind(caution=0.5).decide(sit(hp_pct=20, threats=2, fighting=True))
        self.assertEqual(d.activity, "retreat")
        self.assertIn("HP 20%", d.reason)

    def test_after_getting_away_it_rests_until_recovered(self):
        m = mind(caution=0.5)
        m.decide(sit(hp_pct=20, threats=1, fighting=True))
        d = m.decide(sit(now=110, hp_pct=30, threats=0))
        self.assertEqual(d.activity, "rest")
        d = m.decide(sit(now=150, hp_pct=70, sp_pct=70, threats=0))
        self.assertEqual(d.activity, "rest")                     # still under its "rested" level
        d = m.decide(sit(now=200, hp_pct=99, sp_pct=99, threats=0))
        self.assertEqual(d.activity, "hunt")

    def test_a_full_bag_sends_it_to_town(self):
        self.assertEqual(mind().decide(sit(bag_free=0)).activity, "town")

    def test_dangerous_spots_are_judged_by_the_weakest_party_member(self):
        m = mind(aggression=0.9, caution=0.1)
        strong = m.score_spot(SPOTS[2], sit(level=14))[0]
        with_newbie = m.score_spot(SPOTS[2], sit(level=14, party=[Mate("Low", 6, 90, 100)]))[0]
        self.assertGreater(strong, with_newbie)
        _, why = m.score_spot(SPOTS[3], sit(level=14))
        self.assertIn("too strong", why)

    def test_bots_with_different_personalities_choose_differently(self):
        choices = set()
        for name in ("Ayla", "Brin", "Cato", "Dax", "Eve", "Finn", "Gus", "Hal", "Ivy", "Jo"):
            m = Mind(Profile.for_name(name), rng=random.Random(name))
            d = m.decide(sit(name=name))
            choices.add((d.activity, d.spot))
        self.assertGreater(len(choices), 1)

    def test_a_bot_sticks_with_its_spot_for_a_while_then_moves_on_when_quiet(self):
        m = mind(patience=0.5, achievement=0.5, immersion=0.0)
        first = m.decide(sit(current_spot="garner:clam", spot_seconds=30))
        self.assertEqual(first.spot, "garner:clam")
        later = m.decide(sit(now=400, current_spot="garner:clam", spot_seconds=600, spot_quiet_seconds=400))
        self.assertNotEqual(later.spot, "garner:clam")

    def test_an_intent_steers_but_cannot_override_survival(self):
        m = mind()
        m.add_intent(Intent(1, "prefer_spot", {"spot": "garner:snail"}, "quest drop", "llama", expires=1e9))
        self.assertEqual(m.decide(sit()).spot, "garner:snail")
        self.assertEqual(m.decide(sit(hp_pct=10, threats=1, fighting=True)).activity, "retreat")

    def test_expired_intents_are_dropped(self):
        m = mind()
        m.add_intent(Intent(1, "prefer_spot", {"spot": "garner:snail"}, "x", "owner", expires=50))
        self.assertEqual(m.active_intents(100.0), [])

    def test_party_wishes_and_leaving(self):
        social = mind(social=0.95)
        self.assertTrue(social.wants_party(sit(minutes_alone=30))[0])
        loner = mind(social=0.05, achievement=0.2)
        self.assertFalse(loner.wants_party(sit(minutes_alone=30))[0])
        party = [Mate("Ayla", 12, 90, 300)]
        leave, why = social.wants_to_leave(sit(party=party, party_minutes=500))
        self.assertTrue(leave)
        self.assertIn("min", why)

    def test_memory_and_profile_survive_a_restart(self):
        p = Profile.for_name("Cato")
        mem = Memory()
        mem.spot("garner:clam").visits = 3
        mem.person("Ayla").seconds_together = 4000
        mem.note("death", "died to an Oyster", importance=3)
        with tempfile.TemporaryDirectory() as d:
            save_self(p, mem, Path(d))
            p2, mem2 = load_self("Cato", Path(d))
        self.assertEqual(p2, p)
        self.assertEqual(mem2.spots["garner:clam"].visits, 3)
        self.assertGreater(mem2.person("ayla").liking(), 0.4)
        self.assertEqual(mem2.events[-1]["kind"], "death")

    def test_invites_depend_on_who_asks_and_how_the_bot_feels(self):
        friendly = mind(social=1.0)
        friendly.memory.person("Ayla").seconds_together = 10000
        self.assertTrue(friendly.accept_invite(sit(), "Ayla", 12)[0])
        self.assertFalse(friendly.accept_invite(sit(), "Ayla", 30)[0])          # level gap
        busy = mind(social=1.0)
        busy.decide(sit(bag_free=0))
        self.assertEqual(busy.accept_invite(sit(), "Ayla", 12), (False, "busy (town)"))


if __name__ == "__main__":
    unittest.main()
