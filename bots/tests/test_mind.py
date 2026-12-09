import random
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.mind import (Decision, Intent, Mate, Memory, Mind, Profile, Situation, SpotView,  # noqa: E402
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
        # With no food left (owner 2026-12-05: with food they keep eating and fighting).
        d = mind(caution=0.5).decide(sit(hp_pct=20, threats=2, fighting=True, potions=0))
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
        self.assertEqual(m.decide(sit(hp_pct=10, threats=1, fighting=True, potions=0)).activity, "retreat")

    def test_an_owner_order_beats_the_character_ai_and_the_mind(self):
        # Review of PR #28: an owner prefer_spot (+2) lost to the AI's own plan (+8).
        m = mind()
        m.add_intent(Intent(1, "prefer_spot", {"spot": "garner:clam"}, "AI plan", "character_ai", expires=1e9))
        m.add_intent(Intent(2, "prefer_spot", {"spot": "garner:oyster"}, "hunt there", "Kenly", expires=1e9))
        d = m.decide(sit(level=14))
        self.assertEqual((d.activity, d.spot), ("hunt", "garner:oyster"))
        self.assertIn("Kenly's order", d.reason)

    def test_an_owner_order_to_hunt_wins_over_wanting_to_socialize_or_explore(self):
        m = mind(social=1.0, immersion=1.0, achievement=0.0)
        m.add_intent(Intent(1, "prefer_spot", {"spot": "garner:snail"}, "level up", "Owner", expires=1e9))
        self.assertEqual(m.decide(sit()).activity, "hunt")

    def test_owner_avoid_makes_a_spot_impossible(self):
        m = mind()
        m.add_intent(Intent(1, "prefer_spot", {"spot": "garner:snail"}, "AI plan", "character_ai", expires=1e9))
        m.add_intent(Intent(2, "avoid_spot", {"spot": "garner:snail"}, "players there", "owner", expires=1e9))
        score, why = m.score_spot(SPOTS[0], sit())
        self.assertLessEqual(score, -1e9)
        self.assertIn("stay away", why)
        self.assertNotEqual(m.decide(sit()).spot, "garner:snail")

    def test_an_ai_avoid_only_lowers_a_spot(self):
        m = mind()
        m.add_intent(Intent(1, "avoid_spot", {"spot": "garner:snail"}, "meh", "character_ai", expires=1e9))
        self.assertGreater(m.score_spot(SPOTS[0], sit())[0], -1e9)

    def test_owner_orders_never_override_survival_or_the_level_phase(self):
        m = mind()
        m.add_intent(Intent(1, "prefer_spot", {"spot": "garner:snail"}, "go", "Kenly", expires=1e9))
        m.add_intent(Intent(2, "go_to_town", {}, "sell", "Kenly", expires=1e9))
        self.assertEqual(m.decide(sit(hp_pct=10, threats=1, fighting=True, potions=0)).activity, "retreat")
        high = SpotView("garner:lv46", "High Monster", 46, 0, 0)
        m.add_intent(Intent(3, "prefer_spot", {"spot": high.key}, "go", "Kenly", expires=1e9))
        self.assertLessEqual(m.score_spot(high, sit(level=45, job="Swordsman"))[0], -1e9)

    def test_owner_town_order_goes_to_town_and_ends_after_arriving(self):
        m = mind()
        m.add_intent(Intent(1, "prefer_spot", {"spot": "garner:snail"}, "AI", "character_ai", expires=1e9))
        m.add_intent(Intent(2, "go_to_town", {}, "sell the bag", "Kenly", expires=1e9))
        self.assertEqual(m.decide(sit()).activity, "town")
        self.assertEqual(m.decide(sit(now=150, in_town=True)).activity, "town")
        d = m.decide(sit(now=400, in_town=True))
        self.assertEqual(m.active_intents(400, "go_to_town"), [])
        self.assertNotEqual(d.reason, "Kenly: sell the bag")

    def test_an_owner_order_leads_a_party_member(self):
        # ChatGPT's repro on PR #29: the party plan used to bypass the owner's order.
        m = mind()
        m.add_intent(Intent(2, "prefer_spot", {"spot": "garner:oyster"}, "hunt there", "Kenly", expires=1e9))
        d = m.decide(sit(level=14, party=[Mate("Ally", 14, 90, 100)], party_spot="garner:clam"))
        self.assertEqual((d.activity, d.spot), ("hunt", "garner:oyster"))
        self.assertIn("Kenly's order", d.reason)

    def test_an_owner_order_too_strong_for_the_party_is_refused_with_the_reason(self):
        m = mind(aggression=0.2, caution=0.8)
        m.add_intent(Intent(2, "prefer_spot", {"spot": "garner:boss"}, "go", "Kenly", expires=1e9))
        party = sit(level=14, party=[Mate("Low", 6, 90, 100)], party_spot="garner:snail")
        self.assertIsNone(m.owner_spot(party)[0])
        self.assertIn("too strong for Low (lv6)", m.owner_spot(party)[1])
        d = m.decide(party)
        self.assertEqual(d.spot, "garner:snail")
        self.assertIn("Kenly's order refused", d.reason)

    def test_a_kind_of_monster_is_new_only_once_and_the_nearest_is_visited(self):
        # Live run 2026-12-09: each of 44 Little Squirt spots was a "new place" and the farthest
        # was picked; three level-1 explorers never hunted in two hours and died 7-8 times each.
        squirts = [SpotView(f"garner:littlesquirt:{i}", "Little Squirt", 3, 1000 * i, 0,
                            distance=1000.0 * i) for i in range(1, 8)]
        m = mind(immersion=0.95, achievement=0.3, caution=0.6)
        m.memory.spot("garner:littlesquirt:1").visits = 1          # hunted one Squirt spot
        d = m.decide(sit(level=4, spots=squirts))
        self.assertEqual(d.activity, "hunt", "every Squirt spot is the same kind: nothing new")
        snail = SpotView("garner:seasnail:3", "Sea Snail", 5, 0, 9000, distance=9000)
        far_snail = SpotView("garner:seasnail:9", "Sea Snail", 5, 0, 90000, distance=90000)
        m2 = mind(immersion=0.95, achievement=0.2, caution=0.6)
        m2.memory.spot("garner:littlesquirt:1").visits = 1
        for seed in range(10):                       # long at one spot: bored, so curious
            m2.rng = random.Random(seed)
            d = m2.decide(sit(level=4, spots=squirts + [far_snail, snail], spot_seconds=10_000))
            self.assertEqual((d.activity, d.spot), ("explore", "garner:seasnail:3"),
                             "the nearest new kind, not the farthest")
            m2.current = None

    def test_explorers_never_explore_ground_that_is_too_strong(self):
        crab = SpotView("garner:armoredcrab:8", "Armored Crab", 15, 0, 5000, distance=5000)
        squirt = SpotView("garner:littlesquirt:1", "Little Squirt", 3, 0, 1000, distance=1000)
        m = mind(immersion=1.0, achievement=0.1, caution=0.6)
        m.memory.spot(squirt.key).visits = 1
        for _ in range(20):
            d = m.decide(sit(level=1, spots=[squirt, crab]))
            self.assertNotEqual(d.spot, crab.key, "a level-1 went exploring level-15 Crab ground")

    def test_only_the_odd_one_out_leaves_a_party_whose_levels_spread_too_far(self):
        def leaves(level, others):
            party = [Mate(f"m{i}", lv, 90, 500) for i, lv in enumerate(others)]
            return mind().wants_to_leave(sit(level=level, party=party))[0]
        self.assertTrue(leaves(9, [14, 15, 17, 17]), "the level 9 is the odd one out")
        self.assertFalse(leaves(17, [9, 14, 15, 17]), "the 17s stay with the 14 and 15")
        self.assertFalse(leaves(15, [9, 14, 17, 17]))
        self.assertFalse(leaves(12, [14, 15, 16, 17]), "a spread of 5 is a normal party")

    def test_expired_intents_are_dropped(self):
        m = mind()
        m.add_intent(Intent(1, "prefer_spot", {"spot": "garner:snail"}, "x", "owner", expires=50))
        self.assertEqual(m.active_intents(100.0), [])

    def test_party_wishes_and_leaving(self):
        social = mind(social=0.95)
        self.assertTrue(social.wants_party(sit(minutes_alone=30))[0])
        social.add_intent(Intent(10, "seek_party", {}, "I want company", "character_ai", expires=1e9))
        self.assertTrue(social.wants_party(sit(minutes_alone=30))[0])
        loner = mind(social=0.05, achievement=0.2)
        self.assertFalse(loner.wants_party(sit(minutes_alone=30))[0])
        party = [Mate("Ayla", 12, 90, 300)]
        social.add_intent(Intent(11, "leave_party", {}, "ready to go solo", "character_ai", expires=1e9))
        leave, why = social.wants_to_leave(sit(party=party, party_minutes=500))
        self.assertTrue(leave)
        self.assertIn("ready to go solo", why)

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

    def test_a_recovered_resting_character_can_join_a_party(self):
        resting = mind(social=1.0)
        resting.p.caution = 0.0
        resting.current = Decision("rest", "recovering")
        resting.memory.person("Ayla").seconds_together = 10000
        self.assertTrue(resting.accept_invite(sit(hp_pct=90, sp_pct=90), "Ayla", 12)[0])
        ok, why = resting.accept_invite(sit(hp_pct=60, sp_pct=60), "Ayla", 12)
        self.assertFalse(ok)
        self.assertIn("recovering", why)


class RestingDoesNotIdle(unittest.TestCase):
    """Live run 2026-12-05: 10 of 20 characters stood in town at 100% HP waiting on SP."""

    def test_full_hp_and_half_sp_goes_hunting_not_resting(self):
        m = mind(caution=0.5)
        m._set(sit(), Decision("rest", "x"))
        d = m.decide(sit(hp_pct=100, sp_pct=55, now=200.0))
        self.assertNotEqual(d.activity, "rest", d)

    def test_nearly_empty_sp_still_rests(self):
        d = mind(caution=0.5).decide(sit(hp_pct=100, sp_pct=5))
        self.assertEqual(d.activity, "rest", d)

    def test_low_hp_still_rests(self):
        d = mind(caution=0.5).decide(sit(hp_pct=30, sp_pct=100))
        self.assertEqual(d.activity, "rest", d)

    def test_a_rest_that_drags_on_with_hp_fine_ends(self):
        m = mind(caution=0.5)
        s0 = sit(hp_pct=70, sp_pct=5, now=100.0)
        self.assertEqual(m.decide(s0).activity, "rest")
        self.assertEqual(m.decide(sit(hp_pct=72, sp_pct=6, now=200.0)).activity, "rest")
        self.assertNotEqual(m.decide(sit(hp_pct=72, sp_pct=6, now=100.0 + 181)).activity, "rest")


class FightOnWithFood(unittest.TestCase):
    """Live run 2026-12-05: bots walked away at 25-35% HP with cakes and died from behind."""

    def test_with_food_it_never_runs_it_keeps_eating(self):
        for kw in ({"threats": 1}, {"threats": 2}, {"threats": 1, "hp_pct": 8}):
            args = dict(hp_pct=20, potions=5, fighting=True); args.update(kw)
            self.assertNotEqual(mind(caution=0.5).decide(sit(**args)).activity, "retreat", kw)

    def test_no_food_or_zero_sp_means_run(self):
        for kw in ({"potions": 0}, {"potions": 5, "sp_pct": 0}):
            args = dict(hp_pct=20, threats=1, fighting=True); args.update(kw)
            self.assertEqual(mind(caution=0.5).decide(sit(**args)).activity, "retreat", kw)


if __name__ == "__main__":
    unittest.main()


class LiveRunFixes(unittest.TestCase):
    """What the first live run of the world (2026-11-30) showed."""

    SNAILS = [SpotView(f"garner:seasnail:{i}", "Sea Snail", 8, 1000 * i, 0, distance=3000 + 500 * i)
              for i in range(1, 7)]

    def test_on_the_way_to_a_spot_it_does_not_keep_changing_its_mind(self):
        for name in ("Ayla", "Bram", "Cleo", "Dov", "Eda"):
            m = mind(name, achievement=0.5, immersion=0.6)
            m.rng = random.Random(7)
            picked = set()
            for t in range(40):
                d = m.decide(sit(now=100 + 6 * t, spots=list(self.SNAILS), current_spot=None))
                picked.add(d.spot)
            self.assertEqual(len(picked), 1, f"{name} kept switching: {picked}")

    def test_a_spot_across_the_map_loses_to_a_near_one(self):
        m = mind(immersion=0.6)
        near = SpotView("garner:seasnail:near", "Sea Snail", 8, 0, 0, distance=4000)
        far = SpotView("garner:seasnail:far", "Sea Snail", 8, 0, 0, distance=145000)
        for _ in range(10):
            m._spot_taste.clear()
            m._spot_taste.update({far.key: 0.35, near.key: -0.35})
            self.assertGreater(m.score_spot(near, sit())[0], m.score_spot(far, sit())[0])

    def test_quiet_area_can_trigger_party_seeking_after_spot_change(self):
        m = mind(social=0.55, patience=0.24, achievement=0.2)
        spots = [SpotView("garner:seasnail:16", "Sea Snail", 8, 0, 0, distance=200, others_there=0),
                 SpotView("garner:bubbleclam:2", "Bubble Clam", 9, 1400, 0, distance=1400),
                 SpotView("garner:seasnail:3", "Sea Snail", 8, 9000, 0, distance=9000)]
        d = m.decide(sit(spots=spots, current_spot="garner:seasnail:16", spot_seconds=20))
        self.assertEqual(d.spot, "garner:seasnail:16")
        d = m.decide(sit(now=200, spots=spots, current_spot="garner:seasnail:16",
                         spot_seconds=120, spot_quiet_seconds=60))
        self.assertNotEqual(d.spot, "garner:seasnail:16")
        self.assertTrue(d.wants_party)
        self.assertTrue(m.wants_party(sit(spot_quiet_seconds=60))[0])
        m.add_intent(Intent(7, "seek_party", {}, "everything here is taken", "character_ai", expires=1e9))
        self.assertTrue(m.wants_party(sit(spot_quiet_seconds=60))[0])

    def test_a_level_3_is_not_scared_of_level_3_monsters(self):
        m = mind(aggression=0.1, caution=0.43)
        squirt = SpotView("garner:littlesquirt:44", "Little Squirt", 3, 0, 0, distance=1000)
        self.assertNotIn("too strong", m.score_spot(squirt, sit(level=3))[1])

    def test_party_seeking_uses_social_and_progression_rules_without_ai(self):
        m = mind(social=0.34, achievement=0.51)
        self.assertFalse(m.wants_party(sit(minutes_alone=2))[0])
        self.assertTrue(m.wants_party(sit(minutes_alone=12))[0])
        m.add_intent(Intent(8, "seek_party", {}, "party would help", "character_ai", expires=1e9))
        self.assertTrue(m.wants_party(sit(minutes_alone=12))[0])
        loner = mind(social=0.1, achievement=0.1)
        self.assertFalse(loner.wants_party(sit(minutes_alone=60))[0])

    def test_level_goal_favors_safe_xp_and_enforces_the_level_45_phase(self):
        m = mind(achievement=0.8, immersion=0.0, caution=0.1)
        spot = SpotView("garner:lv20", "Forest Spirit", 20, 0, 0)
        d = m.decide(sit(level=20, job="Swordsman", spots=[spot]))
        self.assertEqual(d.spot, spot.key)
        self.assertIn("working toward level 45", d.reason)
        over_phase = SpotView("garner:lv46", "High Monster", 46, 0, 0)
        self.assertIsNone(m.best_spot(sit(level=45, job="Swordsman", spots=[over_phase]))[0])

    def test_level_45_prefers_safe_forsaken_city_over_local_or_ai_preference(self):
        m = mind(achievement=0.8, immersion=0.0, caution=0.1)
        local = SpotView("garner:forestspirit:1", "Forest Spirit", 44, 0, 0)
        fc = SpotView("abandonedcity3:undead:1", "Undead", 42, 0, 0)
        m.add_intent(Intent(1, "prefer_spot", {"spot": local.key}, "AI suggestion",
                            "character_ai", expires=1e9))
        d = m.decide(sit(level=45, job="Swordsman", map_name="abandonedcity3",
                         spots=[local, fc]))
        self.assertEqual(d.spot, fc.key)
        self.assertIn("level goal reached; sustainable capstone farm", d.reason)
        self.assertIn("waiting for the Forsaken City route", m.score_spot(local, sit(
            level=45, job="Swordsman", map_name="abandonedcity3", spots=[local, fc]))[1])

    def test_forsaken_city_waits_at_level_cap_when_route_or_safe_party_is_unavailable(self):
        cautious = mind(achievement=0.8, immersion=0.0, caution=0.8)
        local = SpotView("garner:forestspirit:1", "Forest Spirit", 44, 0, 0)
        fallback = sit(level=45, job="Swordsman", map_name="garner", spots=[local])
        d = cautious.decide(fallback)
        self.assertEqual(d.activity, "rest")
        self.assertIsNone(d.spot)
        self.assertIn("source-backed route", d.reason)
        self.assertEqual(cautious.wants_party(fallback), (True, "Forsaken City is safer with a party"))
        solo = mind(achievement=0.8, immersion=0.0, caution=0.1)
        self.assertEqual(solo.decide(sit(level=44, spots=[local])).activity, "hunt")
        capped = solo.decide(sit(now=101, level=45, current_spot=local.key, spots=[local]))
        self.assertEqual(capped.activity, "rest")
        party_plan = cautious.decide(sit(
            level=45, map_name="garner", party=[Mate("Mate", 45, 90, 100)],
            party_spot=local.key, spots=[local]))
        self.assertEqual(party_plan.activity, "rest")
        disengaging = cautious.decide(sit(level=45, map_name="garner", threats=1, fighting=True))
        self.assertEqual(disengaging.activity, "retreat")
        self.assertIn("preserve Forsaken City eligibility", disengaging.reason)

        cautious_fc = mind(achievement=0.8, immersion=0.0, caution=0.8)
        unsafe_fc = SpotView("abandonedcity:undead:1", "Undead", 42, 0, 0)
        waiting = cautious_fc.decide(sit(level=45, job="Swordsman", map_name="abandonedcity",
                                         spots=[unsafe_fc]))
        self.assertEqual(waiting.activity, "rest")
        self.assertIn("safe party/travel option", waiting.reason)
        self.assertEqual(cautious_fc.best_spot(sit(level=46, job="Swordsman", map_name="abandonedcity",
                                                 spots=[unsafe_fc]))[0], None)

    def test_forsaken_city_entry_requires_every_party_member_to_be_level_45(self):
        m = mind(achievement=0.8, immersion=0.0, caution=0.1)
        fc = SpotView("abandonedcity3:undead:1", "Undead", 42, 0, 0)
        for member_level in (29, 30, 44, 46):
            score, reason = m.score_spot(
                fc, sit(level=45, job="Swordsman", map_name="abandonedcity3",
                        party=[Mate("Teammate", member_level, 90, 100)], spots=[fc]))
            self.assertLessEqual(score, -1e9)
            self.assertIn("every party member", reason)

    def test_later_phase_maps_are_never_hunting_targets_at_level_45(self):
        m = mind(achievement=1.0, immersion=0.0, caution=0.0)
        for map_id in ("darkswamp", "puzzleworld", "puzzleworld2", "garner2"):
            spot = SpotView(f"{map_id}:monster:1", "Monster", 40, 0, 0)
            self.assertIsNone(m.best_spot(sit(level=45, job="Swordsman", map_name=map_id,
                                             spots=[spot]))[0], map_id)

    def test_a_spot_it_could_not_walk_to_is_dropped_for_a_while(self):
        m = mind()
        spots = [SpotView("garner:seasnail:11", "Sea Snail", 8, 0, 0, distance=3000),
                 SpotView("garner:seasnail:13", "Sea Snail", 8, 0, 0, distance=6000)]
        m._spot_taste.update({"garner:seasnail:11": 0.3, "garner:seasnail:13": 0.0})
        self.assertEqual(m.decide(sit(spots=spots)).spot, "garner:seasnail:11")
        m.unreachable["garner:seasnail:11"] = 100 + 600
        self.assertEqual(m.decide(sit(now=110, spots=spots)).spot, "garner:seasnail:13")
        self.assertIn("can't find a way", m.score_spot(spots[0], sit(now=110))[1])

    def test_passing_through_another_spot_does_not_change_its_mind(self):
        m = mind("BotArrow", achievement=0.5, immersion=0.5)
        spots = [SpotView("garner:seasnail:19", "Sea Snail", 8, 5000, 0, distance=5000),
                 SpotView("garner:littlesquirt:42", "Little Squirt", 3, 0, 0, distance=300),
                 SpotView("garner:littlesquidy:23", "Little Squidy", 5, 2000, 0, distance=2000)]
        m._spot_taste.update({"garner:seasnail:19": 0.3, "garner:littlesquirt:42": 0.0,
                              "garner:littlesquidy:23": 0.0})
        first = m.decide(sit(level=9, spots=spots)).spot
        for t in range(20):
            d = m.decide(sit(now=110 + 6 * t, level=9, spots=spots, current_spot="garner:littlesquirt:42",
                             spot_seconds=6 * t))
            self.assertEqual(d.spot, first)

    def test_even_a_good_spot_gets_old(self):
        m = mind("BotScout", achievement=0.7, patience=0.5, caution=0.6)
        spots = [SpotView("garner:littlesquidy:22", "Little Squidy", 5, 0, 0, distance=100),
                 SpotView("garner:littlesquidy:20", "Little Squidy", 5, 3000, 0, distance=3000),
                 SpotView("garner:littlesquirt:43", "Little Squirt", 3, 2000, 0, distance=2000)]
        m._spot_taste.update({s.key: 0.0 for s in spots})
        m._spot_taste["garner:littlesquidy:22"] = 0.35
        here = "garner:littlesquidy:22"
        self.assertEqual(m.decide(sit(level=9, spots=spots, current_spot=here, spot_seconds=60)).spot, here)
        long = 2.5 * m.p.spot_patience + 10
        d = m.decide(sit(now=200, level=9, spots=spots, current_spot=here, spot_seconds=long))
        self.assertNotEqual(d.spot, here)
