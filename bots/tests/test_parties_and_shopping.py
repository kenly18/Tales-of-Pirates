"""Owner 2026-12-10: set parties with a leader; vials, SP water, class books and the fairy from
the Argent vendors; an emergency ticket above half HP; no bosses."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from topbots.adapter_top import NpcDialogue
from topbots.live_kit import CAKE, HP_VIAL, SP_HOLY_WATER, KitSettings, LiveFighter, Restore, RestoreTable, SkillTable
from topbots.live_shopper import (DITTO, EGG_OF_MORDO, GREAT_AUTO_RATION, JIMBERRY, MARRIAM, MORDO_JUNIOR, SENNA,
                                  STANDARD_BERSERK, STANDARD_MAGIC, STANDARD_MEDITATION, STANDARD_RECOVER,
                                  LiveFairy, LiveShopper, fruit_for, pet_skills_for)


class _Me(SimpleNamespace):
    def bag_free(self):
        return self.free

    def hp_pct(self):
        return 100.0 * self.hp / self.max_hp


def _me(**kw):
    base = dict(name="Cleric01", x=0.0, y=0.0, level=12, gold=5_000_000, bag_ids={}, free=20, bag_known=True,
                dead=False, hp=500, max_hp=500, sp=200, max_sp=200, id=1)
    base.update(kw)
    return _Me(**base)


class _Items:
    def __init__(self):
        self.rows = {MORDO_JUNIOR: SimpleNamespace(type=59, name="Mordo Junior", price=1, stack=1)}

    def get(self, item):
        return self.rows.get(item, SimpleNamespace(type=31, name=f"item {item}", price=1, stack=99))

    def __len__(self):
        return 1


class WhatToBuy(unittest.TestCase):
    def _shopper(self, me, build="Cleric", fairy_skills=(), worn=None):
        conn = SimpleNamespace(me=lambda: me, items=_Items(), equipped=lambda: dict(worn or {}),
                               skill_levels=lambda: {}, job_id=lambda: 13)
        return LiveShopper(conn, build=lambda: build, career=SimpleNamespace(fairy_skills=list(fairy_skills)))

    def test_a_new_character_gets_the_whole_list(self):
        me = _me()
        want = self._shopper(me).wanted(me)
        self.assertEqual(dict(want[SENNA]), {HP_VIAL: 99, SP_HOLY_WATER: 99, 3094: 20})   # + Amplifiers of Strive
        self.assertNotIn(DITTO, want)                       # owner 2026-12-11: no cakes with vials
        self.assertEqual([i for i, _n in want[MARRIAM]],
                         [EGG_OF_MORDO, STANDARD_RECOVER, STANDARD_MEDITATION, STANDARD_MAGIC, GREAT_AUTO_RATION, 280])

    def test_a_stocked_character_with_its_fairy_buys_nothing(self):
        me = _me(bag_ids={HP_VIAL: 60, SP_HOLY_WATER: 60, GREAT_AUTO_RATION: 10, 276: 10, 3094: 10})
        shopper = self._shopper(me, build="Crusader",
                                fairy_skills=(STANDARD_RECOVER, STANDARD_MAGIC, STANDARD_BERSERK),
                                worn={16: MORDO_JUNIOR})
        self.assertEqual(shopper.wanted(me), {})

    def test_fighters_get_berserk_and_their_fruit(self):
        self.assertEqual(pet_skills_for("Champion (tank)"), (STANDARD_RECOVER, STANDARD_MAGIC, STANDARD_BERSERK))
        self.assertEqual(pet_skills_for("Voyager (SPR)"), (STANDARD_RECOVER, STANDARD_MEDITATION, STANDARD_MAGIC))
        self.assertEqual({b: fruit_for(b) for b in ("Crusader", "Champion (damage)", "Sharpshooter",
                                                     "Cleric", "Seal Master", "Voyager (CON)")},
                         {"Crusader": 276, "Champion (damage)": 276, "Sharpshooter": 278, "Cleric": 280,
                          "Seal Master": 280, "Voyager (CON)": 279})

    def test_class_books_are_the_guides_skills_it_can_read(self):
        me = _me(level=12)
        books = {3001: SimpleNamespace(skill_id=97), 3002: SimpleNamespace(skill_id=99),
                 3003: SimpleNamespace(skill_id=500)}
        skills = {97: SimpleNamespace(name="Heal"), 99: SimpleNamespace(name="Spiritual Bolt"),
                  500: SimpleNamespace(name="Something Else")}
        k = SimpleNamespace(books=books, skills=skills,
                            book_usable=lambda item, job, level, known, **kw: (item != 3002, "needs level 15"))
        shopper = self._shopper(me)
        shopper.k = k
        # 3002 not yet; 3003 is outside the guide, bought after the guide's books (owner
        # 2026-12-11: 200 skill points, max every class skill).
        self.assertEqual(shopper.class_books(me, "Cleric"), [3001, 3003])


class _World:
    """Argent's four vendors, close together; buying fills the bag."""

    def __init__(self, me):
        self.me_ = me
        self.dialogues, self.trade_pages, self.calls = [], {}, []
        spots = {"bt_newuser001": (222375, 278525, "Newbie Guide - Senna", 21),
                 "r_talk09": (221150, 278125, "Innkeeper - Marriam", 10),
                 "r_talk03": (225075, 277025, "Physican - Ditto", 8),
                 "r_talk07": (223200, 272900, "Grocery - Jimberry", 18)}
        self.npcs = [SimpleNamespace(name=n, x=x, y=y, dialog_script=s, id=i) for s, (x, y, n, i) in spots.items()]
        self.world_catalog = SimpleNamespace(npcs_for_map=lambda m: self.npcs)
        self.map_name = "garner"
        self.items = _Items()
        self.stock = {21: [HP_VIAL, SP_HOLY_WATER, 3094], 10: [EGG_OF_MORDO, STANDARD_RECOVER, STANDARD_MEDITATION,
                                                       STANDARD_MAGIC, STANDARD_BERSERK, GREAT_AUTO_RATION, 276, 278, 279, 280],
                      8: [CAKE], 18: []}

    def me(self):
        return self.me_

    def equipped(self):
        return {}

    def skill_levels(self):
        return {}

    def job_id(self):
        return 13

    def nearby(self, r):
        return [SimpleNamespace(kind="npc", name=n.name, x=n.x, y=n.y, id=n.id) for n in self.npcs
                if abs(n.x - self.me_.x) + abs(n.y - self.me_.y) <= 3 * r]

    def go_to_town(self):
        return False

    def move_to(self, x, y):
        self.me_.x, self.me_.y = x, y            # walks there at once
        self.calls.append(("move", int(x), int(y)))
        return True

    def request_talk(self, npc_id):
        self.dialogues.append(NpcDialogue(npc_id, 1, "hi", ("Item Mall goods (1 Gold)" if npc_id in (21, 10)
                                                           else "Trade", "Bye")))

    def select_talk_option(self, npc_id, page, option):
        self.trade_pages[npc_id] = {0: tuple(self.stock[npc_id])}

    def buy_from_npc(self, npc_id, item, count):
        self.calls.append(("buy", npc_id, item, count))
        bag = self.me_.bag_ids
        bag[item] = bag.get(item, 0) + count
        return True


class ShoppingTrip(unittest.TestCase):
    def test_one_trip_visits_each_vendor_and_buys_the_list(self):
        me = _me(x=222000.0, y=278000.0)
        world = _World(me)
        events = []
        shopper = LiveShopper(world, build=lambda: "Cleric", career=SimpleNamespace(fairy_skills=[]),
                              log=lambda *a: None, event=lambda kind, **f: events.append((kind, f)))
        t = 0.0
        while t < 120:
            if not shopper.step(t) and t > 1:
                break
            t += 0.5
        bought = [c for c in world.calls if c[0] == "buy"]
        self.assertEqual({(npc, item) for _b, npc, item, _n in bought},
                         {(21, HP_VIAL), (21, SP_HOLY_WATER), (21, 3094), (10, EGG_OF_MORDO), (10, STANDARD_RECOVER),
                          (10, STANDARD_MEDITATION), (10, STANDARD_MAGIC), (10, GREAT_AUTO_RATION), (10, 280)})
        self.assertEqual(me.bag_ids[HP_VIAL], 99)
        self.assertEqual(events[0][0], "shopping")
        self.assertEqual(events[-1][0], "shopped")
        self.assertEqual(shopper.phase, "idle")
        # Stocked now: no second trip.
        self.assertFalse(shopper.step(t + 1000))

    def test_too_little_gold_no_trip(self):
        me = _me(gold=10)
        world = _World(me)
        shopper = LiveShopper(world, build=lambda: "Cleric", career=SimpleNamespace(fairy_skills=[]))
        self.assertFalse(shopper.step(1.0))


class TheFairy(unittest.TestCase):
    def test_egg_then_fairy_then_skills_then_fruit(self):
        me = _me(bag_ids={EGG_OF_MORDO: 1, STANDARD_RECOVER: 1, STANDARD_MEDITATION: 1, STANDARD_MAGIC: 1, 280: 5})
        worn = {}
        used = []

        def use_item(item):
            used.append(item)
            me.bag_ids[item] -= 1
            if item == EGG_OF_MORDO:
                me.bag_ids[MORDO_JUNIOR] = 1
            return True

        def equip_fairy(item):
            used.append(("equip", item))
            me.bag_ids[item] -= 1
            worn[16] = item
            return True

        conn = SimpleNamespace(me=lambda: me, items=_Items(), equipped=lambda: dict(worn),
                               use_item=use_item, equip_fairy=equip_fairy)
        career = SimpleNamespace(fairy_skills=[])
        fairy = LiveFairy(conn, build=lambda: "Cleric", career=career, log=lambda *a: None)
        t = 0.0
        for _ in range(40):
            fairy.step(t)
            t += 1.5
        self.assertEqual(used[:2], [EGG_OF_MORDO, ("equip", MORDO_JUNIOR)])
        self.assertEqual(career.fairy_skills, [STANDARD_RECOVER, STANDARD_MEDITATION, STANDARD_MAGIC])
        self.assertIn(280, used)                 # a fruit, tried when the skills are done
        self.assertEqual(used.count(280), 1)     # and not again for FRUIT_TRY_EVERY

    def test_a_fairy_that_will_not_go_on_is_not_asked_every_second(self):
        me = _me(bag_ids={MORDO_JUNIOR: 1})
        tries = []
        conn = SimpleNamespace(me=lambda: me, items=_Items(), equipped=lambda: {},
                               use_item=lambda i: True, equip_fairy=lambda i: tries.append(i) or True)
        fairy = LiveFairy(conn, build=lambda: "Crusader", career=SimpleNamespace(fairy_skills=[]),
                          event=lambda *a, **k: None)
        for t in range(0, 60):
            fairy.step(float(t))
        self.assertLessEqual(len(tries), 2)

    def test_refusals_wait_longer_each_time_say_why_and_a_new_level_tries_again(self):
        # Live run 2026-12-11: five bots asked to wear Mordo Junior every minute for an hour.
        me = _me(bag_ids={MORDO_JUNIOR: 1})
        me.level = 9
        tries, events = [], []
        conn = SimpleNamespace(me=lambda: me, items=_Items(), equipped=lambda: {}, item_failures=[],
                               use_item=lambda i: True)

        def equip(item):
            tries.append(t)
            conn.item_failures.append((t, None, "level too low"))
            return True
        conn.equip_fairy = equip
        fairy = LiveFairy(conn, build=lambda: "Crusader", career=SimpleNamespace(fairy_skills=[]),
                          event=lambda kind, **f: events.append((kind, f)))
        t = 0.0
        while t < 500:
            fairy.step(t)
            t += 1.0
        self.assertEqual([f["retry_in"] for k, f in events], [60, 120, 240, 480])
        self.assertEqual({f["reason"] for k, f in events}, {"level too low"})
        self.assertEqual(tries, [0.0, 66.0, 192.0, 438.0])   # not 500 times
        me.level = 10                                      # a level up: worth asking again now
        fairy.step(t)
        self.assertEqual(len(tries), 4)                   # still waiting out the back-off...
        fairy.next_at = 0.0
        fairy.step(t + 1)
        fairy.step(t + 8)
        self.assertEqual(events[-1][1]["retry_in"], 60)    # ...but the count started over


class FoodAtZeroSp(unittest.TestCase):
    def test_at_zero_sp_only_cakes_are_eaten(self):
        me = _me(hp=100, max_hp=1000, sp=0, max_sp=300, bag_ids={HP_VIAL: 10, CAKE: 5})
        used = []
        conn = SimpleNamespace(me=lambda: me, use_item=lambda i: used.append(i) or True)
        restores = RestoreTable({CAKE: Restore(CAKE, 180, 0, 0, 0, 1), HP_VIAL: Restore(HP_VIAL, 800, 0, 0, 0, 1)})
        fighter = LiveFighter(conn, SkillTable(), restores, KitSettings(potion_jitter_pct=0))
        self.assertTrue(fighter.drink_if_needed(1.0))
        self.assertEqual(used, [CAKE])
        me.sp = 50
        fighter.state.drinking = None
        self.assertTrue(fighter.drink_if_needed(3.0))
        self.assertEqual(used[-1], HP_VIAL)                     # with SP, the vial (less waste)
        self.assertEqual(len(fighter.state.drank), 2)


class NoEmergencyRetreat(unittest.TestCase):
    """Owner 2026-12-11: no emergency retreat; a low character drinks a vial and fights on."""

    def test_low_hp_in_a_fight_is_not_a_retreat(self):
        from topbots.mind import Mind, Profile, Situation
        m = Mind(Profile.for_name("Rin"))
        for potions in (40, 0):
            sit = Situation(now=100.0, wall=1_000_000.0, name="Rin", level=19, job="Crusader",
                            map_name="garner", hp_pct=12, sp_pct=50, potions=potions, bag_free=5,
                            spots=[], threats=2)
            self.assertNotEqual(m.decide(sit).activity, "retreat", potions)

    def test_there_is_no_emergency_ticket(self):
        from topbots import live_character as lc
        self.assertFalse(hasattr(lc.LiveCharacter, "_emergency_ticket"))


class SetParties(unittest.TestCase):
    def _member(self, name, members, society, roster=()):
        from topbots import live_character as lc
        ch = lc.LiveCharacter.__new__(lc.LiveCharacter)
        ch.name, ch.party_members, ch.society = name, [m.casefold() for m in members], society
        ch.party_name, ch.offline = "1", False
        ch.party_invited, ch.next_party_check = {}, 0.0
        ch.events_seen, ch.calls = [], []
        ch._event = lambda kind, **f: ch.events_seen.append((kind, f))
        ch._line = lambda *a, **k: None
        ch.conn = SimpleNamespace(party_roster=lambda: list(roster), invites=lambda: [],
                                  leave_party=lambda: ch.calls.append("leave"),
                                  invite_name=lambda n: ch.calls.append(("invite", n)) or True,
                                  accept_invite=lambda i: ch.calls.append(("accept", i)),
                                  refuse_invite=lambda i: ch.calls.append(("refuse", i)))
        society.characters[name.casefold()] = ch
        return ch

    def test_the_leader_invites_its_members_and_only_them(self):
        society = SimpleNamespace(characters={})
        names = ["ChampTank01", "Crusader01", "Cleric01"]
        lead = self._member("ChampTank01", names, society)
        self._member("Crusader01", names, society)
        self._member("Cleric01", names, society)
        self._member("Stranger", ["Stranger"], society)
        lead._keep_party_together(1.0)
        self.assertEqual(lead.calls, [("invite", "Crusader01"), ("invite", "Cleric01")])
        lead._keep_party_together(2.0)                     # not again straight away
        self.assertEqual(len(lead.calls), 2)

    def test_a_member_leaves_a_party_that_is_not_its_own(self):
        society = SimpleNamespace(characters={})
        names = ["ChampTank01", "Crusader01"]
        self._member("ChampTank01", names, society)
        member = self._member("Crusader01", names, society, roster=["Crusader01", "Stranger"])
        member._keep_party_together(1.0)
        self.assertEqual(member.calls, ["leave"])

    def test_the_first_member_online_leads_when_the_leader_is_not(self):
        society = SimpleNamespace(characters={})
        names = ["ChampTank01", "Crusader01", "Cleric01"]
        self._member("ChampTank01", names, society).offline = True
        crus = self._member("Crusader01", names, society)
        self._member("Cleric01", names, society)
        self.assertEqual(crus.acting_leader(), "crusader01")
        crus._keep_party_together(1.0)
        self.assertEqual(crus.calls, [("invite", "Cleric01")])

    def test_invites_from_outside_the_party_are_refused(self):
        society = SimpleNamespace(characters={})
        names = ["ChampTank01", "Crusader01"]
        member = self._member("Crusader01", names, society)
        member.conn.invites = lambda: [11, 12]
        member.conn.invite_from = lambda i: {11: "Stranger", 12: "ChampTank01"}[i]
        member._handle_invites(1.0)
        self.assertEqual(member.calls, [("refuse", 11), ("accept", 12)])

    def test_members_fight_near_the_leader_and_walk_back_when_far(self):
        from topbots import live_character as lc
        society = SimpleNamespace(characters={})
        names = ["ChampTank01", "Crusader01"]
        self._member("ChampTank01", names, society)
        member = self._member("Crusader01", names, society)
        leader_entity = SimpleNamespace(name="ChampTank01", x=0.0, y=0.0)
        member.conn.party_members = lambda: [leader_entity]
        moved = []
        member.conn.move_to = lambda x, y: moved.append((x, y)) or True
        member.state = SimpleNamespace(last_move=-1e9)
        member._in_fight = lambda: False
        me = SimpleNamespace(x=lc.PARTY_SPREAD + lc.REGROUP_SLACK + 500.0, y=0.0)
        self.assertEqual(member._party_anchor(me), (0.0, 0.0))
        self.assertTrue(member._regroup(5.0, me))
        self.assertEqual(moved, [(0.0, 0.0)])
        me.x = 800.0
        self.assertFalse(member._regroup(10.0, me))


class PartyPlans(unittest.TestCase):
    def _society(self):
        import random as _r
        from topbots.live_society import Society
        soc = Society.__new__(Society)
        soc.plans, soc.events, soc.log, soc.rng = {}, None, lambda *a: None, _r.Random(1)
        soc.next_step = 0.0
        return soc

    def _member(self, name, party, roster, votes, leader):
        areas = [{"key": "a", "x": 0, "y": 0, "monster": "A"}, {"key": "b", "x": 3000, "y": 0, "monster": "B"},
                 {"key": "c", "x": 40000, "y": 0, "monster": "C"}]
        ch = SimpleNamespace(name=name, area_key=None, area_quiet_since=None, next_think=0.0,
                             profile=SimpleNamespace(chattiness=0.5), areas=lambda: areas,
                             _line=lambda *a, **k: None, party_members=[n.casefold() for n in roster])
        ch.acting_leader = lambda: leader.casefold()
        ch.conn = SimpleNamespace(party_roster=lambda: list(roster))
        ch.situation = lambda now: SimpleNamespace(party_spot=None)
        ch.mind = SimpleNamespace(vote=lambda sit: dict(votes), unreachable={})
        return ch

    def test_the_leaders_vote_counts_double(self):
        soc = self._society()
        lead = self._member("L", "1", ["L", "M"], {"a": 1.0, "c": 3.0}, "L")
        mate = self._member("M", "1", ["L", "M"], {"a": 4.0, "c": 0.5}, "L")
        soc._plan_parties(0.0, [lead, mate])
        self.assertEqual(soc.plans[frozenset({"l", "m"})].spot, "c")     # 2x3+0.5 beats 2x1+4

    def test_a_party_does_not_take_a_field_another_party_hunts(self):
        soc = self._society()
        p1 = [self._member("L", "1", ["L", "M"], {"a": 5.0, "b": 4.0, "c": 1.0}, "L"),
              self._member("M", "1", ["L", "M"], {"a": 5.0, "b": 4.0, "c": 1.0}, "L")]
        soc._plan_parties(0.0, p1)
        p2 = [self._member("X", "2", ["X", "Y"], {"a": 5.0, "b": 4.0, "c": 1.0}, "X"),
              self._member("Y", "2", ["X", "Y"], {"a": 5.0, "b": 4.0, "c": 1.0}, "X")]
        soc._plan_parties(1.0, p1 + p2)
        self.assertEqual(soc.plans[frozenset({"l", "m"})].spot, "a")
        self.assertEqual(soc.plans[frozenset({"x", "y"})].spot, "c")     # a and b (3,000 away) are taken


class Bosses(unittest.TestCase):
    def test_a_monster_with_far_more_hp_than_its_peers_is_left_alone(self):
        from topbots.live_character import elite_monster_ids
        mons = {1: SimpleNamespace(hp=480, attack=73), 2: SimpleNamespace(hp=457, attack=94),
                3: SimpleNamespace(hp=704, attack=96), 4: SimpleNamespace(hp=1713, attack=108)}
        spots = [SimpleNamespace(monster_id=i, level=lv) for i, lv in ((1, 15), (2, 19), (3, 22), (4, 20))]
        catalog = SimpleNamespace(spots_for_map=lambda m: spots, monsters_by_id=mons)
        self.assertEqual(elite_monster_ids(catalog, "garner"), {4})


if __name__ == "__main__":
    unittest.main()
