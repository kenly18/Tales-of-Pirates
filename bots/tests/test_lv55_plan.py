"""Owner 2026-12-11, the level 55 plan (Dark Swamp class guides, 200 skill points each):

* "Clerics cast Revival on dead party members (and buy Revival Clovers), and Recover on anyone
  silenced or slowed" - correct.
* "Energy Shield on during fights, dropped when SP gets low" - correct.
* "Tanks use Taunt when a monster hits someone else" - "correct, but not in boss fights".
* "Stealth only for travel or escape" - correct.
* Crusaders and Sharpshooters: "maybe find a mix"; Crusader on bosses: "stun attack and runs
  back when stun ends".
* Max every skill after the guide's priorities; bolts stay first.

Skill, item and state IDs are the Go-Live server's (skillinfo.txt, skilleffect.lua, variable.lua).
"""
from __future__ import annotations

import struct
import unittest
from types import SimpleNamespace

from topbots.live_kit import (CONCEAL_STATE, ENERGY_SHIELD, RECOVER, REVIVAL, REVIVAL_CLOVER, SHADOW_SLASH,
                              SHIELD_STATE, SP_HOLY_WATER, STEALTH, TAUNT, KitSettings, LiveFighter, LiveSkill,
                              Restore, RestoreTable, SkillTable, buff_fits, is_boss)
from topbots.live_party import PartyMember, PartySettings, _State

SILENCED, CRIPPLED, BLACKOUT = 26, 39, 45


def _skill(sid, name, kind, target=4, reach=800, helpful=False, apply=1, active=True):
    return LiveSkill(sid, name, frozenset({13}), active, helpful, apply, target, reach, "fn", kind)


SKILLS = [
    _skill(REVIVAL, "Revival", "other", target=6, helpful=True),
    _skill(RECOVER, "Recover", "other", target=5, reach=1000, helpful=True),
    _skill(ENERGY_SHIELD, "Energy Shield", "buff", target=1, reach=0, helpful=True),
    _skill(TAUNT, "Taunt", "debuff", apply=3),
    _skill(STEALTH, "Stealth", "buff", target=1, reach=0, helpful=True),
    _skill(SHADOW_SLASH, "Shadow Slash", "damage", reach=200),
    _skill(81, "Illusion Slash", "damage", apply=3),
]


class _Conn:
    def __init__(self, known, sp=300, max_sp=400, bag=None, ready=None, states=None):
        self.me_ = SimpleNamespace(id=1, name="Cleric01", x=0, y=0, hp=900, max_hp=1000, sp=sp,
                                   max_sp=max_sp, bag_ids=dict(bag or {}), job="Cleric",
                                   hp_pct=lambda: 100.0 * self.me_.hp / self.me_.max_hp)
        self.known = dict(known)
        self.ready = set(known) if ready is None else set(ready)
        self.state_map = states                      # None: this connection can't see states
        self.casts, self.moves, self.t = [], [], 100.0
        self.mates = []

    def me(self):
        return self.me_

    def now(self):
        return self.t

    def skill_levels(self):
        return dict(self.known)

    def default_skill(self):
        return 36

    def skill_cost(self, sid):
        return 20

    def skill_ready(self, sid):
        return sid in self.ready

    def cast(self, sid, target_id=None):
        self.casts.append((sid, target_id))
        self.ready.discard(sid)
        return True

    def move_to(self, x, y):
        self.moves.append((round(x), round(y)))
        return True

    def party_members(self):
        return list(self.mates)


if True:   # states() only on connections that can see them, like the live adapter
    def _states(self, entity_id):
        return frozenset((self.state_map or {}).get(entity_id, ()))


class _StateConn(_Conn):
    states = _states


def _fighter(conn, build="Cleric"):
    table = SkillTable({k.id: k for k in SKILLS})
    restores = RestoreTable({SP_HOLY_WATER: Restore(SP_HOLY_WATER, 0, 150, 0, 0, 1)})
    f = LiveFighter(conn, table, restores, KitSettings(potion_jitter_pct=0))
    f.build = lambda: build
    return f


def _mate(i, hp=800, x=300, y=0, job="13"):
    return SimpleNamespace(id=i, name=f"Mate{i}", hp=hp, max_hp=1000, x=x, y=y, job=job)


def _monster(i=50, max_hp=900, target_id=None, x=150, y=0, name="Swamp Man"):
    return SimpleNamespace(id=i, name=name, hp=max_hp // 2, max_hp=max_hp, x=x, y=y, level=50,
                           target_id=target_id)


class Revival(unittest.TestCase):
    def test_a_fallen_mate_gets_revival_and_it_uses_a_clover(self):
        conn = _Conn({REVIVAL: 1}, bag={REVIVAL_CLOVER: 3})
        done = _fighter(conn).act(None, [_mate(5, hp=0)], 100.0)
        self.assertEqual(conn.casts, [(REVIVAL, 5)], done)

    def test_no_clover_no_revival(self):
        conn = _Conn({REVIVAL: 1}, bag={})
        _fighter(conn).act(None, [_mate(5, hp=0)], 100.0)
        self.assertEqual(conn.casts, [])

    def test_the_same_mate_is_not_offered_it_again_straight_away(self):
        conn = _Conn({REVIVAL: 1}, bag={REVIVAL_CLOVER: 3})
        f = _fighter(conn)
        f.act(None, [_mate(5, hp=0)], 100.0)
        conn.ready.add(REVIVAL)
        f.act(None, [_mate(5, hp=0)], 110.0)
        self.assertEqual(conn.casts, [(REVIVAL, 5)])


class Recover(unittest.TestCase):
    def test_a_silenced_mate_is_cured(self):
        conn = _StateConn({RECOVER: 4}, states={6: {SILENCED}})
        _fighter(conn).act(None, [_mate(6)], 100.0)
        self.assertEqual(conn.casts, [(RECOVER, 6)])

    def test_a_crippled_cleric_cures_herself(self):
        conn = _StateConn({RECOVER: 4}, states={1: {CRIPPLED}})
        _fighter(conn).act(None, [], 100.0)
        self.assertEqual(conn.casts, [(RECOVER, None)])

    def test_nobody_hurt_by_a_state_no_recover(self):
        conn = _StateConn({RECOVER: 4}, states={6: {SHIELD_STATE}})
        _fighter(conn).act(None, [_mate(6)], 100.0)
        self.assertEqual(conn.casts, [])


class EnergyShield(unittest.TestCase):
    def test_on_when_a_fight_starts(self):
        conn = _StateConn({ENERGY_SHIELD: 5}, sp=300, states={})
        done = _fighter(conn).act(_monster(), [], 100.0)
        self.assertEqual(conn.casts[:1], [(ENERGY_SHIELD, None)], done)

    def test_off_when_sp_runs_low(self):
        conn = _StateConn({ENERGY_SHIELD: 5}, sp=80, states={1: {SHIELD_STATE}})    # 20% SP
        _fighter(conn).act(_monster(), [], 100.0)
        self.assertEqual(conn.casts[:1], [(ENERGY_SHIELD, None)])

    def test_left_alone_when_on_and_sp_is_fine(self):
        conn = _StateConn({ENERGY_SHIELD: 5}, sp=300, states={1: {SHIELD_STATE}})
        _fighter(conn).act(_monster(), [], 100.0)
        self.assertNotIn((ENERGY_SHIELD, None), conn.casts)

    def test_never_toggled_blind(self):
        conn = _Conn({ENERGY_SHIELD: 5}, sp=300)                          # no state view
        _fighter(conn).act(_monster(), [], 100.0)
        self.assertNotIn((ENERGY_SHIELD, None), conn.casts)

    def test_if_my_states_never_show_it_the_shield_is_left_alone(self):
        conn = _StateConn({ENERGY_SHIELD: 5}, sp=300, states={})
        f = _fighter(conn)
        for t in range(100, 140, 2):
            conn.ready.add(ENERGY_SHIELD)
            f.act(_monster(), [], float(t))
        self.assertEqual(conn.casts.count((ENERGY_SHIELD, None)), 1)

    def test_not_switched_on_out_of_a_fight(self):
        conn = _StateConn({ENERGY_SHIELD: 5}, sp=300, states={})
        _fighter(conn).act(None, [], 100.0)
        self.assertEqual(conn.casts, [])


class Taunt(unittest.TestCase):
    def test_a_tank_pulls_a_monster_off_a_mate(self):
        conn = _Conn({TAUNT: 1})
        _fighter(conn, "Champion (tank)").act(_monster(target_id=7), [_mate(7)], 100.0)
        self.assertEqual(conn.casts, [(TAUNT, 50)])

    def test_never_on_a_boss(self):
        conn = _Conn({TAUNT: 1})
        boss = _monster(max_hp=50000, target_id=7, name="Swamp Champion")
        _fighter(conn, "Champion (tank)").act(boss, [_mate(7)], 100.0)
        self.assertNotIn((TAUNT, 50), conn.casts)

    def test_not_when_it_is_already_on_me_or_for_a_damage_build(self):
        conn = _Conn({TAUNT: 1})
        _fighter(conn, "Champion (tank)").act(_monster(target_id=1), [_mate(7)], 100.0)
        _fighter(conn, "Champion (damage)").act(_monster(target_id=7), [_mate(7)], 100.0)
        self.assertNotIn((TAUNT, 50), conn.casts)

    def test_bosses_by_hp_or_name(self):
        self.assertTrue(is_boss(_monster(max_hp=25000)))                 # Master Swamp Bog
        self.assertFalse(is_boss(_monster(max_hp=17200)))                # Swamp Warden
        self.assertTrue(is_boss(_monster(max_hp=0, name="Huge Mud Monster")))


class Stealth(unittest.TestCase):
    def test_never_a_fight_buff(self):
        self.assertFalse(buff_fits(STEALTH, "Crusader"))
        conn = _StateConn({STEALTH: 3}, states={})
        _fighter(conn, "Crusader").act(_monster(), [], 100.0)
        self.assertNotIn((STEALTH, None), conn.casts)

    def test_cast_for_a_walk_once_until_it_wears_off(self):
        conn = _StateConn({STEALTH: 3}, states={})
        f = _fighter(conn, "Crusader")
        self.assertEqual(f.conceal(100.0), "Stealth")
        conn.ready.add(STEALTH)
        conn.state_map = {1: {CONCEAL_STATE}}
        self.assertIsNone(f.conceal(115.0))
        self.assertEqual(conn.casts, [(STEALTH, None)])


class CrusaderOnABoss(unittest.TestCase):
    def test_opens_with_shadow_slash(self):
        conn = _StateConn({SHADOW_SLASH: 10, 81: 10}, states={})
        _fighter(conn, "Crusader").act(_monster(max_hp=50000, name="Swamp Champion"), [], 100.0)
        self.assertEqual(conn.casts, [(SHADOW_SLASH, 50)])


# ---------------------------------------------------------------- the party member
def _member(conn, build):
    m = PartyMember.__new__(PartyMember)
    m.conn, m.state, m.s, m.log = conn, _State(), PartySettings(), lambda *a: None
    m.fighter = _fighter(conn, build)
    return m


class Footwork(unittest.TestCase):
    def test_a_hurt_crusader_steps_back_to_the_cleric_and_returns_when_healed(self):
        conn = _StateConn({81: 10}, states={})
        conn.mates = [_mate(9, x=-800, y=0)]
        conn.me_.hp = 350
        m = _member(conn, "Crusader")
        self.assertTrue(m._footwork(_monster(), 100.0))
        self.assertEqual(conn.moves, [(-800, 0)])
        conn.me_.hp = 750
        self.assertFalse(m._footwork(_monster(), 103.0))

    def test_not_while_the_monster_is_stunned(self):
        conn = _StateConn({81: 10}, states={50: {BLACKOUT}})
        conn.mates = [_mate(9, x=-800, y=0)]
        conn.me_.hp = 350
        self.assertFalse(_member(conn, "Crusader")._footwork(_monster(), 100.0))

    def test_on_a_boss_it_backs_off_when_the_stun_ends_and_goes_in_when_shadow_slash_is_ready(self):
        conn = _StateConn({SHADOW_SLASH: 10}, states={}, ready=())       # Shadow Slash cooling down
        m = _member(conn, "Crusader")
        boss = _monster(max_hp=50000, x=150, name="Swamp Champion")
        self.assertTrue(m._footwork(boss, 100.0))
        self.assertTrue(conn.moves and conn.moves[0][0] < 0)            # away from the boss
        conn.state_map = {50: {BLACKOUT}}
        self.assertFalse(m._footwork(boss, 105.0))                      # stunned: hit it
        conn.state_map, conn.ready = {}, {SHADOW_SLASH}
        self.assertFalse(m._footwork(boss, 110.0))                      # ready: go in

    def test_a_sharpshooter_steps_back_once_from_a_slowed_monster(self):
        conn = _StateConn({}, states={50: {CRIPPLED}})
        m = _member(conn, "Sharpshooter")
        self.assertTrue(m._footwork(_monster(x=150), 100.0))
        self.assertEqual(conn.moves, [(-550, 0)])
        self.assertFalse(m._footwork(_monster(x=150), 103.0))           # once per monster

    def test_a_sharpshooter_stands_when_the_monster_is_not_slowed(self):
        conn = _StateConn({}, states={})
        self.assertFalse(_member(conn, "Sharpshooter")._footwork(_monster(x=150), 100.0))

    def test_a_sharpshooter_keeps_a_boss_at_range(self):
        conn = _StateConn({}, states={})
        self.assertTrue(_member(conn, "Sharpshooter")._footwork(_monster(max_hp=40000, x=300), 100.0))

    def test_other_builds_just_fight(self):
        conn = _StateConn({}, states={})
        conn.me_.hp = 100
        self.assertFalse(_member(conn, "Champion (tank)")._footwork(_monster(), 100.0))


class AFallenBotWaitsForItsCleric(unittest.TestCase):
    def _dead(self, mates):
        conn = _Conn({})
        conn.me_.dead, conn.me_.hp = True, 0
        conn.mates = mates
        conn.relive_offer = None
        conn.revived_town = 0
        conn.accepted = 0

        def revive():
            conn.revived_town += 1

        def accept():
            conn.accepted += 1
            conn.relive_offer = None
        conn.revive, conn.accept_revival = revive, accept
        m = _member(conn, "Crusader")
        m._timer_due = lambda now, last, every, key: now - last >= every
        return conn, m

    def _tick(self, m, conn, t):
        conn.t = t
        PartyMember._death_step(m, conn.me_, t)

    def test_it_accepts_a_revival(self):
        conn, m = self._dead([_mate(9)])
        self._tick(m, conn, 100.0)
        conn.relive_offer = (101.0, 9)
        self._tick(m, conn, 102.0)
        self._tick(m, conn, 103.0)
        self.assertEqual((conn.accepted, conn.revived_town), (1, 0))

    def test_with_a_cleric_near_it_waits_before_going_to_town(self):
        conn, m = self._dead([_mate(9)])
        for t in (100.0, 120.0, 160.0):
            self._tick(m, conn, t)
        self.assertEqual(conn.revived_town, 0)
        self._tick(m, conn, 180.0)
        self.assertEqual(conn.revived_town, 1)

    def test_alone_it_goes_to_town_as_before(self):
        conn, m = self._dead([_mate(9, job="1")])                       # a Swordsman can't revive
        self._tick(m, conn, 100.0)
        self._tick(m, conn, 110.0)
        self.assertEqual(conn.revived_town, 1)


class TheAdapterSeesStatesAndRevivals(unittest.TestCase):
    def setUp(self):
        from topbots import adapter_top as a
        self.a = a
        self.conn = a.TopConnection.__new__(a.TopConnection)
        self.conn._states, self.conn.relive_offer = {}, None
        self.conn.now = lambda: 50.0

    def _state_block(self, ids):
        out = struct.pack(">IB", 1234, len(ids))
        for i in ids:
            out += struct.pack(">BBII", i, 1, 5000, 1000)
        return out

    def test_a_state_update_is_kept_per_character(self):
        a = self.a
        payload = struct.pack(">I", 77) + self._state_block([SILENCED, CRIPPLED])
        self.conn._handle_packet(a._Message(a.MC_SYNASKILLSTATE, payload))
        self.assertEqual(self.conn._states[77], frozenset({SILENCED, CRIPPLED}))

    def test_a_revival_offer_is_noted(self):
        a = self.a
        text = b"role Cleric01\n\n wish to revive you. Accept?\0"
        payload = struct.pack(">I", 9) + struct.pack(">H", len(text)) + text + bytes((a.RELIVE_ORIGIN,))
        self.conn._handle_packet(a._Message(a.MC_QUERY_RELIVE, payload))
        self.assertEqual(self.conn.relive_offer, (50.0, 9))


if __name__ == "__main__":
    unittest.main()
