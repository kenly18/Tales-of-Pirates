"""Owner 2026-12-11: attack skills as much as possible; bolt casters stop swinging their weapon."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from topbots.live_kit import (SP_HOLY_WATER, KitSettings, LiveFighter, LiveSkill, Restore, RestoreTable,
                              SkillTable, classify)
from topbots.live_party import PartyMember, _State

LIGHTNING_BOLT, SPIRITUAL_BOLT, ILLUSION_SLASH, SEAL_OF_ELDER = 214, 99, 81, 104

BOLT_BODY = """function Skill_Lj_End(atker, defer, sklv)
    local Damage = math.floor((80 + sklv * 10 + (Sta(atker)) * 6) + 3 * (Lv(atker)))
    AddState(atker, defer, STATE_MB, 2, 3)
    HP_Red_SkillS(atker, defer, Damage, false)
end"""
SEAL_BODY = """function Skill_Xzfy_End(atker, defer, sklv)
    local statetime = 10.5 + (sklv * 0.5)
    AddState(atker, defer, STATE_FY, sklv, statetime)
end"""


def _skill(sid, name, kind, apply=1, target=4, reach=800):
    return LiveSkill(sid, name, frozenset({16}), True, False, apply, target, reach, "fn", kind)


class _Conn:
    def __init__(self, known, sp=200, max_sp=400, bag=None, ready=()):
        self.me_ = SimpleNamespace(id=1, name="VoyagerSpr1", x=0, y=0, hp=900, max_hp=1000, sp=sp,
                                   max_sp=max_sp, bag_ids=dict(bag or {}))
        self.known, self.ready = dict(known), set(ready)
        self.casts, self.attacks, self.t = [], [], 100.0

    def me(self):
        return self.me_

    def now(self):
        return self.t

    def skill_levels(self):
        return dict(self.known)

    def default_skill(self):
        return 25

    def skill_cost(self, sid):
        return 20

    def skill_ready(self, sid):
        return sid in self.ready

    def cast(self, sid, target_id=None):
        self.casts.append((sid, target_id))
        self.ready.discard(sid)
        return True

    def attack(self, target_id):
        self.attacks.append(target_id)
        return True


def _fighter(conn, skills):
    table = SkillTable({k.id: k for k in skills})
    restores = RestoreTable({SP_HOLY_WATER: Restore(SP_HOLY_WATER, 0, 150, 0, 0, 1)})
    return LiveFighter(conn, table, restores, KitSettings(potion_jitter_pct=0))


class WhatCountsAsAnAttack(unittest.TestCase):
    def test_a_skill_that_deals_damage_is_an_attack_even_if_it_also_stuns(self):
        self.assertEqual(classify(False, BOLT_BODY), "damage")       # Lightning Bolt, every time it's ready

    def test_a_skill_that_only_adds_a_state_is_a_debuff(self):
        self.assertEqual(classify(False, SEAL_BODY), "debuff")       # Seal of Elder, once per monster

    def test_area_attacks_aimed_at_a_monster_are_used_but_ground_skills_are_not(self):
        self.assertTrue(_skill(ILLUSION_SLASH, "Illusion Slash", "damage", apply=3).usable)
        self.assertFalse(_skill(215, "Algae Entanglement", "damage", apply=2).usable)
        self.assertFalse(_skill(242, "Taunt", "debuff", apply=3).usable)


class AttackSkillsAsMuchAsPossible(unittest.TestCase):
    def test_a_healer_bolts_below_its_heal_reserve(self):
        heal = LiveSkill(97, "Heal", frozenset({13}), True, True, 1, 2, 800, "fn", "heal")
        bolt = _skill(SPIRITUAL_BOLT, "Spiritual Bolt", "damage")
        conn = _Conn({97: 1, SPIRITUAL_BOLT: 5}, sp=80, max_sp=400, ready={SPIRITUAL_BOLT})   # 20% SP
        monster = SimpleNamespace(id=7, name="Snail", hp=50, max_hp=100, x=300, y=0)
        done = _fighter(conn, [heal, bolt]).act(monster, [], 100.0)
        self.assertEqual(conn.casts, [(SPIRITUAL_BOLT, 7)], done)


class BoltCastersStopSwinging(unittest.TestCase):
    def _member(self, conn, fighter):
        m = SimpleNamespace(state=_State(), fighter=fighter, conn=conn, log=lambda *a: None,
                            s=SimpleNamespace(attack_every=3.0), _noticed_allies=lambda now: [])
        m._timer_due = lambda now, last, every, key: now - last >= every
        return m

    def test_while_the_bolt_cools_down_there_is_no_weapon_swing(self):
        bolt = _skill(LIGHTNING_BOLT, "Lightning Bolt", "damage")
        conn = _Conn({LIGHTNING_BOLT: 10}, ready={LIGHTNING_BOLT})
        fighter = _fighter(conn, [bolt])
        m = self._member(conn, fighter)
        monster = SimpleNamespace(id=7, name="Snail", level=3, hp=50, max_hp=100, x=300, y=0)
        for t in range(10):
            conn.t = 100.0 + t
            if t == 4:
                conn.ready.add(LIGHTNING_BOLT)                       # cooldown over
            PartyMember._attack(m, monster, conn.t)
        self.assertEqual([c[0] for c in conn.casts], [LIGHTNING_BOLT, LIGHTNING_BOLT])
        self.assertEqual(conn.attacks, [])
        self.assertEqual(m.state.target, 7)

    def test_short_of_sp_it_waits_for_water_and_without_water_it_swings(self):
        bolt = _skill(LIGHTNING_BOLT, "Lightning Bolt", "damage")
        conn = _Conn({LIGHTNING_BOLT: 10}, sp=10, max_sp=400, bag={SP_HOLY_WATER: 5})
        fighter = _fighter(conn, [bolt])
        self.assertTrue(fighter.waits_for_bolt(100.0))
        conn.me_.bag_ids = {}
        self.assertFalse(fighter.waits_for_bolt(100.0))

    def test_without_a_bolt_a_character_swings_as_before(self):
        conn = _Conn({})
        self.assertFalse(_fighter(conn, []).waits_for_bolt(100.0))

    def test_a_refused_skill_is_left_alone_and_the_target_kept(self):
        bolt = _skill(LIGHTNING_BOLT, "Lightning Bolt", "damage")
        conn = _Conn({LIGHTNING_BOLT: 10}, ready={LIGHTNING_BOLT})
        fighter = _fighter(conn, [bolt])
        monster = SimpleNamespace(id=7, name="Snail", hp=50, max_hp=100, x=300, y=0)
        fighter.act(monster, [], 100.0)
        self.assertTrue(fighter.skill_refused(100.5, "no such skill"))
        conn.ready.add(LIGHTNING_BOLT)
        fighter.act(monster, [], 101.0)
        self.assertEqual(len(conn.casts), 1)                          # benched, not cast again
        self.assertFalse(fighter.waits_for_bolt(101.0))               # so it swings instead
        self.assertFalse(fighter.skill_refused(200.0, "bad path"))    # other refusals: not the skill


if __name__ == "__main__":
    unittest.main()


class PartyBuffs(unittest.TestCase):
    """Owner 2026-12-11: Clerics and Seal Masters buff their party and themselves."""

    def _cleric(self, known, sp=300):
        skills = [LiveSkill(sid, name, frozenset({13}), True, True, 1, target, 800, "fn", "buff")
                  for sid, name, target in ((100, "Spiritual Fire", 5), (256, "Intense Magic", 5),
                                            (225, "Harden", 5), (106, "Energy Shield", 1),
                                            (102, "Tornado Swirl", 5))]
        conn = _Conn(known, sp=sp, max_sp=400, ready=set(known))
        conn.me_.job = "Cleric"
        conn.skill_ready = lambda sid: True
        return conn, _fighter(conn, skills)

    def _cast_all(self, conn, fighter, allies, enemy=None, t=100.0):
        for _ in range(20):
            if not fighter.act(enemy, allies, t):
                break
        return [(sid, tid) for sid, tid in conn.casts]

    def test_each_buff_goes_to_whoever_it_helps(self):
        conn, fighter = self._cleric({100: 5, 256: 5, 225: 3})
        champ = SimpleNamespace(id=21, name="ChampTank1", job="8", hp=900, max_hp=1000, x=100, y=0)
        voyager = SimpleNamespace(id=22, name="VoyagerSpr1", job="16", hp=900, max_hp=1000, x=100, y=0)
        casts = set(self._cast_all(conn, fighter, [champ, voyager]))
        self.assertIn((100, 21), casts)            # Spiritual Fire on the Champion
        self.assertNotIn((100, 22), casts)         # not on the Voyager (bolts don't use attack)
        self.assertIn((256, 22), casts)            # Intense Magic on the Voyager
        self.assertIn((256, None), casts)          # and on the Cleric herself
        self.assertNotIn((256, 21), casts)
        self.assertIn((225, 21), casts)            # Harden on everyone
        self.assertIn((225, 22), casts)

    def test_energy_shield_is_never_cast(self):
        conn, fighter = self._cleric({106: 10})
        monster = SimpleNamespace(id=7, name="Snail", hp=50, max_hp=100, x=300, y=0)
        self._cast_all(conn, fighter, [], enemy=monster)
        self.assertNotIn(106, [sid for sid, _t in conn.casts])

    def test_a_buff_is_recast_only_when_it_is_running_out(self):
        conn, fighter = self._cleric({225: 3})       # Harden: 180 s
        champ = SimpleNamespace(id=21, name="ChampTank1", job="8", hp=900, max_hp=1000, x=100, y=0)
        self._cast_all(conn, fighter, [champ], t=100.0)
        n = len(conn.casts)
        self._cast_all(conn, fighter, [champ], t=200.0)
        self.assertEqual(len(conn.casts), n)                       # still on
        self._cast_all(conn, fighter, [champ], t=100.0 + 0.86 * 180)
        self.assertGreater(len(conn.casts), n)                     # refreshed before it ends

    def test_short_buffs_wait_for_a_fight(self):
        conn, fighter = self._cleric({102: 3})       # Tornado Swirl: 42 s
        champ = SimpleNamespace(id=21, name="ChampTank1", job="8", hp=900, max_hp=1000, x=100, y=0)
        self.assertEqual(self._cast_all(conn, fighter, [champ]), [])
        monster = SimpleNamespace(id=7, name="Snail", hp=50, max_hp=100, x=300, y=0)
        self.assertIn((102, 21), self._cast_all(conn, fighter, [champ], enemy=monster))
