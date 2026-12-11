"""Owner video 2026-12-11: "they are still letting thing hit them without attacking back".

What the traces of that minute show (party of five, Lv 24-25, meadowdeer):
* They did swing, but the swings barely scratched. A Lv 24 Voyager took an Owlie three levels
  below it from 98% to 47% in two and a half minutes, at full SP, while it lost 50-80 HP every
  five seconds. The code running then (from that morning) counted Lightning Bolt as a debuff,
  because it also stuns, and cast it once per monster. The attack-skill change deployed at
  15:35 UTC counts it as an attack, but the bots had not been restarted.
* Herbalists never learned Spiritual Bolt. The book's text says "Class: Seal Master Level
  Requirement: Lv 40" and the bots followed the text, but the server teaches it to a Herbalist
  from level 10 (skillinfo 5,10; no level limit for book 3208 in variable.lua), and the owner's
  guide wants it then. Cleric06 reached Lv 32 with Heal, Vigor and 14 unspent points, still
  swinging a Newbie Sword with 5 STR.
* A monster standing on a cell no route leads to (a rock, across a rail) was dropped as "no way
  to reach it" although it was within reach and hitting the bot.
* Newbie Strike: the owner wants it to stop after the first class advancement.
"""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from test_responsiveness import _maze

from topbots.adapter_top import TopConnection
from topbots.knowledge import Book, GameKnowledge, SkillInfo
from topbots.live_kit import NEWBIE_STRIKE, KitSettings, LiveFighter, LiveSkill, RestoreTable, SkillTable
from topbots.selfcare import SelfCare

HEAL, VIGOR, SPIRITUAL_BOLT, SEAL_SKILL = 97, 79, 99, 500
BOLT_BOOK, SEAL_BOOK = 3208, 3299
SM_LV40 = "Class: Seal Master Level Requirement: Lv 40 Prerequisite: Recover Lv 1"


# ---------------------------------------------------------------------------- Newbie Strike
def _strike():
    return LiveSkill(NEWBIE_STRIKE, "Newbie Strike", frozenset(), True, False, 1, 4, 150, "Skill_Xs_End", "damage")


class _FightConn:
    def __init__(self, job_id=None, job_name=""):
        self.me_ = SimpleNamespace(id=1, name="Rin", x=0, y=0, hp=900, max_hp=1000, sp=300, max_sp=400,
                                   bag_ids={}, job=job_name)
        if job_id is not None:
            self.job_id = lambda: job_id
        self.casts, self.worn, self.t = [], {9: 20}, 100.0

    def me(self):
        return self.me_

    def now(self):
        return self.t

    def skill_levels(self):
        return {NEWBIE_STRIKE: 1}

    def default_skill(self):
        return 28

    def skill_cost(self, sid):
        return 5

    def skill_ready(self, sid):
        return True

    def cast(self, sid, target_id=None):
        self.casts.append(sid)
        return True

    def equipped(self):
        return dict(self.worn)


def _fighter(conn, skills):
    return LiveFighter(conn, SkillTable({k.id: k for k in skills}), RestoreTable({}),
                       KitSettings(potion_jitter_pct=0))


MONSTER = SimpleNamespace(id=7, name="Owlie", level=21, hp=900, max_hp=1000, x=100, y=0)


class NewbieStrikeStopsAfterTheFirstClass(unittest.TestCase):
    def test_a_newbie_uses_it(self):
        conn = _FightConn(job_id=0)
        _fighter(conn, [_strike()]).act(MONSTER, [], 100.0)
        self.assertEqual(conn.casts, [NEWBIE_STRIKE])

    def test_after_the_class_change_it_is_never_cast(self):
        for job in (1, 2, 4, 5):                                      # Swordsman, Hunter, Explorer, Herbalist
            conn = _FightConn(job_id=job)
            done = _fighter(conn, [_strike()]).act(MONSTER, [], 100.0)
            self.assertEqual(conn.casts, [], job)
            self.assertIsNone(done)                                   # the weapon swing instead

    def test_the_class_name_is_enough_when_the_job_number_is_not_known(self):
        conn = _FightConn(job_name="Voyager")
        _fighter(conn, [_strike()]).act(MONSTER, [], 100.0)
        self.assertEqual(conn.casts, [])
        conn = _FightConn(job_name="Newbie")
        _fighter(conn, [_strike()]).act(MONSTER, [], 100.0)
        self.assertEqual(conn.casts, [NEWBIE_STRIKE])


class ANewWeaponGivesARefusedSkillAnotherTry(unittest.TestCase):
    def test_spiritual_bolt_refused_with_a_sword_is_tried_again_with_a_staff(self):
        bolt = LiveSkill(SPIRITUAL_BOLT, "Spiritual Bolt", frozenset({5}), True, False, 1, 4, 800, "fn", "damage")
        conn = _FightConn(job_id=5)
        conn.skill_levels = lambda: {SPIRITUAL_BOLT: 1}
        fighter = _fighter(conn, [bolt])
        fighter.act(MONSTER, [], 100.0)
        self.assertTrue(fighter.skill_refused(100.5, "wrong caster"))  # a sword: benched
        conn.t = 101.0
        fighter.act(MONSTER, [], 101.0)
        self.assertEqual(conn.casts, [SPIRITUAL_BOLT])
        conn.worn = {9: 22, 6: 9999}                                  # the staff goes on
        conn.t = 102.0
        fighter.act(MONSTER, [], 102.0)
        self.assertEqual(conn.casts, [SPIRITUAL_BOLT, SPIRITUAL_BOLT])


# ---------------------------------------------------------------------------- the bolt book
def _knowledge():
    skills = {
        HEAL: SkillInfo(HEAL, "Heal", ((5, 10), (13, 10), (14, 10)), -1, ((-1, -1),), 1),
        VIGOR: SkillInfo(VIGOR, "Vigor", ((5, 10), (13, 10), (14, 10)), -1, ((-1, -1),), 1),
        SPIRITUAL_BOLT: SkillInfo(SPIRITUAL_BOLT, "Spiritual Bolt", ((5, 10), (13, 10), (14, 10)), -1,
                                  ((-1, -1),), 1),
        SEAL_SKILL: SkillInfo(SEAL_SKILL, "Some Seal", ((5, 10), (14, 10)), -1, ((-1, -1),), 1),
    }
    books = {BOLT_BOOK: Book(BOLT_BOOK, "Spiritual Bolt", SPIRITUAL_BOLT, None, None, 0, SM_LV40),
             SEAL_BOOK: Book(SEAL_BOOK, "Some Seal", SEAL_SKILL, None, None, 0, SM_LV40)}
    return GameKnowledge(skills=skills, books=books)


class TheBoltBookFollowsTheServerForGuideSkills(unittest.TestCase):
    def test_the_book_text_alone_would_keep_it_from_a_herbalist(self):
        k = _knowledge()
        known = {HEAL: 1, VIGOR: 8}
        self.assertEqual(k.book_usable(BOLT_BOOK, 5, 32, known), (False, "Spiritual Bolt is a Seal Master book"))
        self.assertEqual(k.book_usable(BOLT_BOOK, 5, 32, known, follow_advice=False), (True, "ok"))

    def test_the_server_rules_still_hold(self):
        k = _knowledge()
        self.assertFalse(k.book_usable(BOLT_BOOK, 1, 32, {}, follow_advice=False)[0])      # a Swordsman
        self.assertFalse(k.book_usable(BOLT_BOOK, 5, 32, {SPIRITUAL_BOLT: 1}, follow_advice=False)[0])


class _BookConn:
    def __init__(self, bag):
        self.me_ = SimpleNamespace(level=32, bag_ids=dict(bag), bag_known=True, bag_size=24,
                                   slots_used=lambda: 10)
        self.used = []
        self.skill_points = lambda: 14

    def me(self):
        return self.me_

    def job_id(self):
        return 5                                                       # Herbalist

    def skill_levels(self):
        return {HEAL: 1, VIGOR: 8}

    def use_item(self, item):
        self.used.append(item)
        return True


class AClericBuildHerbalistReadsTheBoltBook(unittest.TestCase):
    def _care(self, bag, guide):
        conn = _BookConn(bag)
        care = SelfCare(conn, _knowledge())
        care.guide_skills = lambda: {name.casefold() for name in guide}
        return conn, care

    def test_the_guide_skill_is_read(self):
        conn, care = self._care({BOLT_BOOK: 1}, ("Heal", "Spiritual Bolt", "Vigor"))
        self.assertEqual(care.step(100.0, busy=False), "reading Spiritual Bolt")
        self.assertEqual(conn.used, [BOLT_BOOK])

    def test_a_book_outside_the_guide_still_follows_its_text(self):
        conn, care = self._care({SEAL_BOOK: 1}, ("Heal", "Spiritual Bolt", "Vigor"))
        self.assertIsNone(care.step(100.0, busy=False))
        self.assertEqual(conn.used, [])
        self.assertEqual(care.waiting[SEAL_BOOK], "Some Seal is a Seal Master book")


# ---------------------------------------------------------------------------- reach
def _points(data):
    return [struct.unpack_from("<ii", data, i) for i in range(0, len(data), 8)]


class AttackFromWhereItStands(unittest.TestCase):
    """The wall of the test maze covers x 6400-6799 (cells 128-135) from y 400 down."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.walled = _maze(root, gap=False)

    def tearDown(self):
        self.tmp.cleanup()

    def _conn(self, reach=150):
        return SimpleNamespace(terrain=self.walled, _attack_reach=lambda skill_id=None: reach)

    def test_a_monster_in_reach_across_the_wall_is_hit_without_walking(self):
        me = SimpleNamespace(x=6375, y=10025)
        monster = SimpleNamespace(x=6475, y=10025)                    # on the wall itself, 100 away
        path = _points(TopConnection._approach(self._conn(), me, monster))
        self.assertEqual(path, [(6375, 10025), (6375, 10025)])         # two equal points: no walking

    def test_out_of_reach_behind_the_wall_there_is_still_no_way(self):
        me = SimpleNamespace(x=6375, y=10025)
        monster = SimpleNamespace(x=6900, y=10025)                    # the far side, 525 away
        self.assertIsNone(TopConnection._approach(self._conn(), me, monster))

    def test_a_monster_on_rock_is_walked_up_to_and_hit_from_the_edge(self):
        me = SimpleNamespace(x=6000, y=10025)
        monster = SimpleNamespace(x=6450, y=10025)                    # 50 into the wall
        path = _points(TopConnection._approach(self._conn(), me, monster))
        self.assertEqual(path[0], (6000, 10025))
        self.assertLessEqual(abs(path[-1][0] - 6450), 150)
        self.assertLess(path[-1][0], 6400)                             # it stays on walkable ground

    def test_a_bolt_reaches_over_the_wall_from_where_the_caster_stands(self):
        me = SimpleNamespace(x=6375, y=10025)
        monster = SimpleNamespace(x=6900, y=10025)
        path = _points(TopConnection._approach(self._conn(), me, monster, reach=800))
        self.assertEqual(path, [(6375, 10025), (6375, 10025)])


if __name__ == "__main__":
    unittest.main()
