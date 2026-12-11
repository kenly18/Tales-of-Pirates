"""Fixes for the 2026-12-04 live run: a failing cake held a whole party idle for 25 minutes,
hurt characters stood still, and a lone elite's spawn point was chosen as a hunting spot.

Run with:  python3 -m unittest tests/test_stuck_fixes.py   (from the bots folder)
These use small fakes, so they need neither the mock GateServer nor `cryptography`.
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.live_character import elite_monster_ids, hunting_areas  # noqa: E402
from topbots.live_kit import KitSettings, LiveFighter, Restore, RestoreTable  # noqa: E402
from topbots.live_party import (HURT_GIVE_UP_AFTER, HURT_STEP_AWAY_AFTER,  # noqa: E402
                                HURT_TO_TOWN_AFTER, PartyMember, _State)

CAKE = 10000


class FakeMe:
    def __init__(self, hp=6, max_hp=199, cakes=3):
        self.hp, self.max_hp, self.sp, self.max_sp = hp, max_hp, 41, 41
        self.x, self.y = 193421.0, 298369.0
        self.dead = False
        self.bag_ids = {CAKE: cakes}
        self.name = "Bot13Leader"

    def hp_pct(self) -> float:
        return 100.0 * self.hp / self.max_hp


class FakeConn:
    """A server that silently ignores every item use (what the 2026-12-04 logs show)."""

    def __init__(self, me, map_name="garner", town=(200000.0, 250000.0), monsters=()):
        self.me_ = me
        self.map_name = map_name
        self.uses = 0
        self.moves = []
        self.item_failures = []
        self.monsters = list(monsters)
        self.world_catalog = SimpleNamespace(map_starts={map_name: town})
        self.items = SimpleNamespace(name=lambda i: "Ditto Cake" if i == CAKE else f"item#{i}")

    def me(self):
        return self.me_

    def use_item(self, item):
        self.uses += 1
        return True                      # the packet is sent; the server does nothing

    def move_to(self, x, y):
        self.moves.append((x, y))
        return True

    def nearby(self, radius):
        return self.monsters


def _fighter(conn, **kit):
    restores = RestoreTable({CAKE: Restore(CAKE, 180.0, 0.0, 0.0, 0.0, 1)})
    return LiveFighter(conn, skills=None, restores=restores, settings=KitSettings(**kit))


class PotionRetryIsBounded(unittest.TestCase):
    def test_an_item_that_never_lands_is_paused_and_the_tick_is_released(self):
        me = FakeMe()
        conn = FakeConn(me)
        kit = _fighter(conn)
        t = 100.0
        released_at = None
        tries_sent = 0
        for step in range(40):                 # 40 ticks, 2 s apart: far fewer than 818 tries
            blocked = kit.drink_if_needed(t)
            if not blocked and released_at is None:
                released_at = t
            t += 2.0
        tries_sent = conn.uses
        self.assertIsNotNone(released_at, "drink_if_needed held the tick forever")
        self.assertLessEqual(released_at - 100.0, 12.0)
        self.assertLessEqual(tries_sent, 3 * 3, "it kept hammering the same item")
        self.assertTrue(kit.heal_stalled(released_at))
        self.assertEqual(kit.state.stall_events[0][1], CAKE)
        self.assertEqual(kit.state.stall_events[0][2], 3)

    def test_pause_grows_with_each_strike_and_is_capped(self):
        me = FakeMe()
        kit = _fighter(FakeConn(me), drink_pause=20.0, drink_pause_max=60.0)
        t = 0.0
        for _ in range(400):
            kit.drink_if_needed(t)
            t += 1.0
        pauses = [e[3] for e in kit.state.stall_events]
        self.assertEqual(pauses[:3], [20.0, 40.0, 60.0])
        self.assertTrue(all(p <= 60.0 for p in pauses))

    def test_a_use_that_lands_resets_the_count(self):
        me = FakeMe()
        conn = FakeConn(me)
        kit = _fighter(conn)
        self.assertTrue(kit.drink_if_needed(0.0))
        me.bag_ids[CAKE] = 2                   # the server took the cake
        me.hp = 186
        me.hp = 20                             # still low, so it needs another
        self.assertTrue(kit.drink_if_needed(3.0))        # confirmed, then a new use goes out
        self.assertEqual(kit.state.drink_fails.get(CAKE, 0), 0)
        self.assertFalse(kit.heal_stalled(3.0))

    def test_rising_hp_confirms_a_use_even_if_the_bag_count_lags(self):
        me = FakeMe(hp=30, max_hp=199)
        kit = _fighter(FakeConn(me))
        kit.drink_if_needed(0.0)
        me.hp = 150
        kit.drink_if_needed(0.5)
        self.assertEqual(kit.state.drink_fails.get(CAKE, 0), 0)
        self.assertEqual(kit.state.stall_events, [])


def _member(me, conn):
    m = PartyMember.__new__(PartyMember)
    m.conn, m.state = conn, _State()
    m.logged = []
    m.log = m.logged.append
    m._event = lambda kind, **f: m.logged.append((kind, f))
    m._nearby = lambda radius: [e for e in conn.nearby(radius)]
    return m


class HurtWatchdog(unittest.TestCase):
    def test_stuck_hurt_character_steps_away_then_walks_to_town_then_says_so(self):
        monster = SimpleNamespace(kind="monster", hp=90, x=193500.0, y=298369.0)
        me = FakeMe(hp=6)
        conn = FakeConn(me, monsters=[monster])
        m = _member(me, conn)
        self.assertFalse(m._hurt_watchdog(0.0))                       # starts the clock
        self.assertFalse(m._hurt_watchdog(HURT_STEP_AWAY_AFTER - 1))
        self.assertTrue(m._hurt_watchdog(HURT_STEP_AWAY_AFTER + 1))   # stage 1
        gx, gy = conn.moves[-1]
        self.assertLess(gx, me.x, "should step away from a monster on its east side")
        self.assertFalse(m._hurt_watchdog(HURT_STEP_AWAY_AFTER + 2))  # not repeated every tick
        self.assertTrue(m._hurt_watchdog(HURT_TO_TOWN_AFTER + 1))     # stage 2: on foot to town
        self.assertEqual(conn.moves[-1], (200000.0, 250000.0))
        n = len(conn.moves)
        self.assertFalse(m._hurt_watchdog(HURT_TO_TOWN_AFTER + 3))    # a leg every 6 s, not every tick
        self.assertTrue(m._hurt_watchdog(HURT_TO_TOWN_AFTER + 8))
        self.assertEqual(len(conn.moves), n + 1)
        self.assertFalse(m._hurt_watchdog(HURT_GIVE_UP_AFTER + 1))    # stage 3: only says so
        self.assertTrue(any(isinstance(x, tuple) and x[0] == "stuck_hurt" for x in m.logged))

    def test_a_change_in_hp_or_position_resets_the_clock(self):
        me = FakeMe(hp=6)
        conn = FakeConn(me)
        m = _member(me, conn)
        m._hurt_watchdog(0.0)
        me.hp = 12                                                    # a heal landed
        self.assertFalse(m._hurt_watchdog(HURT_STEP_AWAY_AFTER + 5))
        self.assertEqual(conn.moves, [])
        self.assertFalse(m._hurt_watchdog(HURT_STEP_AWAY_AFTER + 6))

    def test_a_healthy_or_dead_character_is_left_alone(self):
        me = FakeMe(hp=190)
        conn = FakeConn(me)
        m = _member(me, conn)
        for t in (0.0, 100.0, 1000.0):
            self.assertFalse(m._hurt_watchdog(t))
        me.hp, me.dead = 0, True
        for t in (2000.0, 3000.0):
            self.assertFalse(m._hurt_watchdog(t))
        self.assertEqual(conn.moves, [])

    def test_stall_note_names_the_item_and_the_server_reason(self):
        me = FakeMe()
        conn = FakeConn(me)
        conn.item_failures.append((1.0, None, "busy"))
        m = _member(me, conn)
        kit = _fighter(conn)
        kit.state.stall_events.append((5.0, CAKE, 3, 20.0))
        m._note_potion_stalls(kit, 5.0)
        text = [x for x in m.logged if isinstance(x, str)][0]
        self.assertIn("Ditto Cake", text)
        self.assertIn("'busy'", text)
        self.assertIn("pausing it for 20s", text)
        m._note_potion_stalls(kit, 6.0)
        self.assertEqual(len([x for x in m.logged if isinstance(x, str)]), 1)   # said once


class EliteSpawnsAreNotHuntingSpots(unittest.TestCase):
    def _catalog(self):
        def mon(i, name, level, hp, attack):
            return SimpleNamespace(id=i, name=name, level=level, hp=hp, attack=attack)

        monsters = {m.id: m for m in (
            mon(213, "Bubble Clam", 9, 129, 34), mon(214, "Oyster", 13, 300, 62),
            mon(31, "Armored Crab", 15, 480, 73), mon(229, "Great King Clam", 15, 1080, 110),
            mon(39, "Sea Snail", 8, 126, 32))}
        spots = tuple(
            SimpleNamespace(key=f"garner:{m.name}:{n}", monster_id=m.id, monster_name=m.name,
                            level=m.level, x=1000 * m.id + n, y=2000, spawn_count=1)
            for m in monsters.values() for n in range(2))
        return SimpleNamespace(monsters_by_id=monsters, spots_for_map=lambda _m: spots)

    def test_great_king_clam_is_an_elite_and_its_peers_are_not(self):
        self.assertEqual(elite_monster_ids(self._catalog(), "garner"), {229})

    def test_hunting_areas_never_offer_an_elite(self):
        names = {a["monster"] for a in hunting_areas(self._catalog(), "garner")}
        self.assertNotIn("Great King Clam", names)
        self.assertIn("Armored Crab", names)
        self.assertIn("Bubble Clam", names)

    def test_a_map_with_too_few_peers_flags_nothing(self):
        catalog = self._catalog()
        two = {k: catalog.monsters_by_id[k] for k in (229, 214)}
        spots = tuple(s for s in catalog.spots_for_map("garner") if s.monster_id in two)
        small = SimpleNamespace(monsters_by_id=two, spots_for_map=lambda _m: spots)
        self.assertEqual(elite_monster_ids(small, "garner"), set())


class ServerNoticesAreKept(unittest.TestCase):
    """MC_SYSINFO (517) is where the server says why it refused something."""

    def setUp(self):
        try:
            from topbots.adapter_top import MC_SYSINFO, TopConnection, _Message
        except ImportError:                                     # no `cryptography` in this environment
            self.skipTest("adapter needs cryptography")
        self.MC_SYSINFO, self._Message = MC_SYSINFO, _Message
        self.conn = TopConnection.__new__(TopConnection)
        self.conn.sysinfo = []
        self.conn.now = lambda: 42.0

    def _packet(self, text: bytes):
        import struct
        return self._Message(self.MC_SYSINFO, struct.pack(">H", len(text)) + text)

    def test_the_notice_text_is_kept_without_its_terminator(self):
        self.conn._handle_packet(self._packet(b"Target item is locked.\0"))
        self.assertEqual(self.conn.sysinfo, [(42.0, "Target item is locked.")])

    def test_an_empty_notice_is_ignored_and_the_list_is_trimmed(self):
        self.conn._handle_packet(self._packet(b"\0"))
        self.assertEqual(self.conn.sysinfo, [])
        for i in range(60):
            self.conn._handle_packet(self._packet(f"n{i}".encode() + b"\0"))
        self.assertEqual(len(self.conn.sysinfo), 50)
        self.assertEqual(self.conn.sysinfo[-1][1], "n59")

    def test_a_stall_note_prefers_a_fresh_server_notice(self):
        me = FakeMe()
        conn = FakeConn(me)
        conn.sysinfo = [(4.0, "You cannot use items now.")]
        member = _member(me, conn)
        kit = _fighter(conn)
        kit.state.stall_events.append((5.0, CAKE, 3, 20.0))
        member._note_potion_stalls(kit, 5.0)
        text = [x for x in member.logged if isinstance(x, str)][0]
        self.assertIn("You cannot use items now.", text)


class LogAnalyzer(unittest.TestCase):
    def _log(self):
        def status(hp, x=1000, y=2000, target="None", lv=7, xp=500, party="no party"):
            return (f"  Bot9Leader   Lv{lv}  XP {xp} Newbie     HP {hp}/200 SP 40/40  bag 14/24  gold 10  "
                    f"party: {party}  target: {target}  at ({x},{y})")
        lines = [status(200, target="55"), status(8, 5000, 5000, "55")]          # a sudden drop at (5000, 5000)
        for _ in range(8):                                                         # then frozen for 2 minutes
            lines += [status(8, 5000, 5000, "55"), "Bot9Leader: used Ditto Cake at 8/200 HP"]
        return "\n".join(lines) + "\n"

    def test_it_finds_the_frozen_character_the_potion_loop_and_the_drop(self):
        import tempfile
        import analyze_party_logs as a
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "run-party.log")
            path.write_text(self._log())
            r = a.analyse([path])
        self.assertEqual(r["characters"], 1)
        self.assertEqual(r["frozen_hurt"][0]["character"], "Bot9Leader")
        self.assertGreaterEqual(r["frozen_hurt"][0]["samples"], 8)
        self.assertEqual(r["frozen_hurt"][0]["potion_lines_at_that_hp"], 8)
        self.assertEqual(r["potion_loops"][0]["repeats"], 8)
        self.assertEqual(r["sudden_hp_drops"]["total"], 1)
        self.assertEqual(r["sudden_hp_drops"]["hotspots"][0]["near"], (5000, 5000))
        self.assertIn("Hurt and frozen", a.format_text(r))


class WeaponGuard(unittest.TestCase):
    """Live run 2026-12-04: Bot3Leader held a weapon with no basic attack and never hit anything."""

    def _progress(self, default, bag, worn, items):
        from topbots.live_progress import LiveProgress, ProgressSettings
        me = SimpleNamespace(name="Bot3Leader", bag_ids=dict(bag), level=15)
        conn = SimpleNamespace(me=lambda: me, items=items, equipped=lambda: dict(worn),
                               can_wear=lambda i: True, default_skill=lambda: state["default"])
        state = {"default": default, "equipped": []}

        def equip(item_id):
            state["equipped"].append(item_id)
            state["default"] = 25 if item_id == 1 else 0           # item 1 is a sword it can use
            return True
        conn.equip = equip
        p = LiveProgress(conn, ProgressSettings(enabled=True))
        return p, state

    def _items(self):
        from topbots.live_items import ItemTable, LiveItem
        def w(i, name, lv, t=1):
            return LiveItem(id=i, name=name, type=t, tradable=True, pickable=True, stack=1, price=10, level=lv,
                            deletable=True, slots=(9,))
        return ItemTable({1: w(1, "Short Sword", 5), 2: w(2, "Pickaxe", 10, t=19)})     # 19: pickaxes

    def test_a_weapon_that_removes_the_basic_attack_is_taken_off_again(self):
        p, state = self._progress(25, {2: 1, 1: 1}, {9: 1}, self._items())
        p.state.weapon_check = (4.0, 1, 2, "Pickaxe")
        state["default"] = 0                                        # the Pickaxe went on
        self.assertIn("took off Pickaxe", p._weapon_guard(5.0))
        self.assertEqual(state["equipped"], [1])
        self.assertIn(2, p.state.bad_weapons)

    def test_a_character_logging_in_without_a_basic_attack_tries_its_other_weapons(self):
        p, state = self._progress(0, {1: 1}, {9: 2}, self._items())
        self.assertIsNone(p._weapon_guard(0.0))
        self.assertIsNone(p._weapon_guard(5.0))                     # waits 10 s for the skill bag
        self.assertIn("switching to Short Sword", p._weapon_guard(11.0))
        self.assertIsNone(p._weapon_guard(16.0))                    # the check passes: it can attack
        self.assertEqual(state["default"], 25)

    def test_a_character_holding_a_pickaxe_swaps_it_for_any_weapon(self):
        p, state = self._progress(25, {1: 1}, {9: 2}, self._items())
        self.assertIsNone(p._weapon_guard(0.0))
        self.assertIn("switching to Short Sword", p._weapon_guard(11.0))

    def test_pickaxes_are_tools_not_armor(self):
        self.assertEqual(self._items().get(2).kind, "tool")

    def test_a_higher_level_tool_is_never_chosen_over_the_sword_it_fights_with(self):
        p, state = self._progress(25, {2: 1}, {9: 1}, self._items())
        p.state.gear_due = 0.0
        p.state.seen_bag = frozenset({2})
        self.assertIsNone(p._gear(1.0))
        self.assertEqual(state["equipped"], [])

    def test_nothing_happens_while_the_basic_attack_is_there(self):
        p, state = self._progress(25, {1: 1, 2: 1}, {9: 1}, self._items())
        for t in range(0, 60, 5):
            self.assertIsNone(p._weapon_guard(float(t)))
        self.assertEqual(state["equipped"], [])


class UnseenDeath(unittest.TestCase):
    """Live run 2026-12-04: deaths came only in skill-hit packets, which were ignored, so dead
    characters 'rested' at their last HP for 25 minutes and never revived."""

    def test_a_skill_hit_packet_updates_my_hp_and_a_lethal_one_marks_me_dead(self):
        try:
            from topbots.adapter_top import (ACTION_SKILL_TAR, ATTR_HP, MC_NOTIACTION, TopConnection,
                                             _Message)
        except ImportError:
            self.skipTest("adapter needs cryptography")
        import struct
        conn = TopConnection.__new__(TopConnection)
        conn._me = SimpleNamespace(id=7)
        conn._attrs, conn._self_actor, conn._entities = {ATTR_HP: 400}, None, {}
        conn.sysinfo = []

        def hit(hp, attacker_part=True):
            body = struct.pack(">II", 7, 1) + bytes((ACTION_SKILL_TAR, 0)) + struct.pack(">H", 0) + bytes((0, 0, 0))
            body += struct.pack(">Iii", 99, 1, 2) + struct.pack(">Iii", 25, 3, 4) + struct.pack(">H", 300)
            body += bytes((2,)) + struct.pack(">H", 1) + bytes((ATTR_HP,)) + struct.pack(">i", hp)
            body += bytes((0,))                                         # no skill states
            body += (bytes((1,)) + struct.pack(">H", 0) + bytes((2,)) + struct.pack(">H", 0)) if attacker_part else bytes((0,))
            return _Message(MC_NOTIACTION, body)

        conn._handle_packet(hit(120))
        self.assertEqual(conn._attrs[ATTR_HP], 120)
        conn._handle_packet(hit(0, attacker_part=False))
        self.assertEqual(conn._attrs[ATTR_HP], 0)

    def test_a_frozen_hurt_character_asks_to_revive_once_then_walks_to_town(self):
        me = FakeMe(hp=6)
        conn = FakeConn(me)
        conn.revives = 0
        conn.revive = lambda: setattr(conn, "revives", conn.revives + 1)
        m = _member(me, conn)
        m._hurt_watchdog(0.0)
        m._hurt_watchdog(HURT_STEP_AWAY_AFTER + 1)
        me.x, me.y = conn.moves[-1]                                   # it did step away...
        m._hurt_watchdog(HURT_STEP_AWAY_AFTER + 2)                    # ...which restarts the clock
        for t in range(int(HURT_STEP_AWAY_AFTER) + 3, int(HURT_STEP_AWAY_AFTER + HURT_TO_TOWN_AFTER) + 30, 3):
            m._hurt_watchdog(float(t))
        self.assertEqual(conn.revives, 1)
        self.assertTrue(any(isinstance(x, tuple) and x[0] == "hurt_revive_attempt" for x in m.logged))


class TownPoints(unittest.TestCase):
    def test_every_map_with_npcs_has_a_town_point_on_an_npc(self):
        from topbots.live_catalog import LiveWorldCatalog
        cat = LiveWorldCatalog.__new__(LiveWorldCatalog)
        town = [SimpleNamespace(x=1000 + i, y=1000, name=f"n{i}") for i in range(5)]
        far = [SimpleNamespace(x=90000, y=90000, name="hermit")]
        cat.npcs_by_map = {"Garner": tuple(town + far)}
        self.assertIn(cat.map_starts["garner"], {(n.x, n.y) for n in town})


class SkillPointsAreKeptForBooks(unittest.TestCase):
    def test_points_reserved_for_a_waiting_book_are_not_spent_on_raising_skills(self):
        from topbots.live_progress import LiveProgress, ProgressSettings
        raised = []
        names = {25: "Short Staff", 97: "Heal", 99: "Spiritual Bolt"}
        conn = SimpleNamespace(me=lambda: SimpleNamespace(name="BotCleric", bag_ids={}, level=12,
                                                          job="Herbalist"),
                               skills=SimpleNamespace(get=lambda sid: SimpleNamespace(name=names[sid])),
                               skill_levels=lambda: {25: 1, 97: 1, 99: 1}, default_skill=lambda: 25,
                               skill_points=lambda: 1, upgrade_skill=lambda s: raised.append(s) or True,
                               reserved_skill_points=1)
        p = LiveProgress(conn, ProgressSettings(enabled=True))
        for t in range(0, 60, 2):
            p._skills(float(t))
        self.assertEqual(raised, [], "spent the point a book needs")
        conn.reserved_skill_points = 0
        for t in range(60, 2000, 2):
            p._skills(float(t))
            if raised:
                break
        self.assertEqual(raised, [99])                       # the guide: Heal 1, then Spiritual Bolt


class HuntDoesNotShuttle(unittest.TestCase):
    """Live run 2026-12-05: bots walked back to the spot centre between kills with monsters beside them."""

    def _char(self, me, target, spot):
        from topbots import live_character as lc
        ch = lc.LiveCharacter.__new__(lc.LiveCharacter)
        ch.conn = SimpleNamespace(me=lambda: me)
        ch.decision = SimpleNamespace(point=spot, spot="garner:bubbleclam:5")
        ch.calls = []
        ch._threats = lambda me: []
        ch._loot = lambda now: False
        ch._in_fight = lambda: False
        ch._pick_target = lambda me, now: target
        ch._travel = lambda point, now, label: ch.calls.append("travel") or True
        ch._give_up_if_stuck = lambda now, spot: None
        ch._fight = lambda t, now: ch.calls.append(("fight", t.id))
        ch.area_quiet_since = None
        return ch

    def test_a_monster_in_reach_is_fought_instead_of_walking_back(self):
        me = SimpleNamespace(x=1000.0, y=1000.0)
        ch = self._char(me, SimpleNamespace(id=5), (2500.0, 1000.0))      # 1500 from the spot centre
        ch._do_hunt(1.0)
        self.assertEqual(ch.calls, [("fight", 5)])

    def test_far_from_the_spot_it_goes_back_first(self):
        me = SimpleNamespace(x=1000.0, y=1000.0)
        ch = self._char(me, SimpleNamespace(id=5), (9000.0, 1000.0))
        ch._do_hunt(1.0)
        self.assertEqual(ch.calls, ["travel"])


class SmarterHunting(unittest.TestCase):
    """Live run 2026-12-05: 167 party plan changes in 28 minutes, long walks, mobbing one monster."""

    def test_a_far_spot_costs_much_more_than_a_near_one(self):
        from topbots.mind import Mind, Profile, Situation, SpotView
        m = Mind(Profile.for_name("Brin"))
        sit = Situation(now=100.0, wall=1_000_000.0, name="Brin", level=13, job="Swordsman", map_name="garner",
                        hp_pct=90, sp_pct=90, potions=5, bag_free=20, spots=[])
        near = SpotView("garner:oyster:1", "Oyster", 13, 0, 0, distance=1000)
        far = SpotView("garner:oyster:2", "Oyster", 13, 0, 0, distance=51000)
        self.assertGreater(m.score_spot(near, sit)[0] - m.score_spot(far, sit)[0], 2.0)

    def _society(self, votes_by_time):
        from topbots.live_society import PartyPlan, Society
        soc = Society.__new__(Society)
        soc.plans, soc.events, soc.log = {}, None, lambda *a: None
        import random as _r
        soc.rng = _r.Random(1)
        key = frozenset({"a", "b"})
        state = {"votes": votes_by_time[0]}
        def member(name):
            ch = SimpleNamespace(name=name, area_key=None, area_quiet_since=None, next_think=0.0,
                                 profile=SimpleNamespace(chattiness=0.5), areas=lambda: [], _line=lambda *a, **k: None)
            ch.conn = SimpleNamespace(party_roster=lambda: ["a", "b"])
            ch.situation = lambda now: SimpleNamespace(party_spot=None)
            ch.mind = SimpleNamespace(vote=lambda sit: dict(state["votes"]))
            return ch
        return soc, key, state, [member("a"), member("b")]

    def test_a_party_keeps_its_spot_for_five_minutes_unless_it_goes_quiet(self):
        soc, key, state, members = self._society([{"s1": 1.0, "s2": 0.0}])
        soc._plan_parties(0.0, members)
        self.assertEqual(soc.plans[key].spot, "s1")
        state["votes"] = {"s1": 0.0, "s2": 10.0}                 # s2 suddenly looks far better
        soc._plan_parties(60.0, members)
        self.assertEqual(soc.plans[key].spot, "s1", "switched inside five minutes")
        soc._plan_parties(400.0, members)
        self.assertEqual(soc.plans[key].spot, "s2")

    def test_an_owner_order_moves_the_party_at_once(self):
        # Review of PR #29: the party plan held its spot and the owner's order never reached it.
        soc, key, state, members = self._society([{"s1": 1.0, "s2": 0.0}])
        soc._plan_parties(0.0, members)
        members[1].mind.owner_spot = lambda sit: (SimpleNamespace(key="s2"), "")
        soc._plan_parties(30.0, members)                       # inside the five-minute hold
        self.assertEqual(soc.plans[key].spot, "s2")

    def test_a_quiet_spot_is_left_at_once(self):
        soc, key, state, members = self._society([{"s1": 1.0, "s2": 0.0}])
        soc._plan_parties(0.0, members)
        state["votes"] = {"s1": 0.0, "s2": 0.5}
        members[0].area_key, members[0].area_quiet_since = "s1", 0.0
        soc._plan_parties(60.0, members)
        self.assertEqual(soc.plans[key].spot, "s2")


    def test_a_quiet_spot_is_left_even_when_it_still_wins_the_vote(self):
        # Live run 2026-12-09: the vote picked the emptied spot again, so five bots stood at
        # one spawn with no monster in sight 30-72% of the time.
        soc, key, state, members = self._society([{"s1": 5.0, "s2": 1.0, "s3": 0.5}])
        for ch in members:
            ch.mind.crowded = {}
        soc._plan_parties(0.0, members)
        self.assertEqual(soc.plans[key].spot, "s1")
        members[0].area_key, members[0].area_quiet_since = "s1", 10.0
        soc._plan_parties(30.0, members)
        self.assertEqual(soc.plans[key].spot, "s1", "quiet for 20 s only: not yet")
        soc._plan_parties(45.0, members)
        self.assertEqual(soc.plans[key].spot, "s2", "quiet for 35 s: move on, even though s1 votes best")
        self.assertTrue(all(ch.mind.crowded["s1"] > 45.0 for ch in members), "the empty spot is left alone")

    def test_parties_only_take_members_within_five_levels_of_everyone(self):
        from topbots.live_society import LEVEL_GAP, Society
        soc = Society.__new__(Society)
        soc.plans, soc.events, soc.log, soc.invited_at = {}, None, lambda *a: None, {}
        import random as _r
        soc.rng = _r.Random(3)
        invited = []

        def ch(name, level, roster=(), leader=None, social=0.5):
            c = SimpleNamespace(name=name, profile=SimpleNamespace(social=social, chattiness=0.5),
                                decision=SimpleNamespace(wants_party=not roster, activity="hunt"),
                                offline=False, _line=lambda *a, **k: None)
            c.conn = SimpleNamespace(party_roster=lambda: list(roster), party_leader=lambda: leader,
                                     me=lambda: SimpleNamespace(level=level),
                                     invite_name=lambda guest: invited.append((name, guest)) or True)
            c.mind = SimpleNamespace(memory=SimpleNamespace(person=lambda n: SimpleNamespace(liking=lambda: 0.0)))
            return c
        host = ch("host", 9, roster=("host", "mate"), leader="host")
        mate = ch("mate", 13, roster=("host", "mate"), leader="host")
        soc.plans[frozenset({"host", "mate"})] = SimpleNamespace(spot="s1")
        looking = [ch("lv17", 17), ch("lv12", 12)]
        soc._match(0.0, [host, mate] + looking)
        self.assertIn(("host", "lv12"), invited)
        self.assertNotIn(("host", "lv17"), invited, f"a level 17 joined a level 9-13 party (gap {LEVEL_GAP})")


class FoodAlwaysWorks(unittest.TestCase):
    """ItemMedKit refuses all food at 0 SP; live run 2026-12-05: SP spent on skills, cakes failed, death."""

    def _kit(self, sp):
        from topbots.live_kit import FOOD_SP_FLOOR
        me = FakeMe()
        me.sp, me.max_sp, me.hp, me.max_hp = sp, 100, 150, 200
        conn = FakeConn(me)
        conn.casts = []
        conn.cast = lambda skill_id, target: conn.casts.append(skill_id) or True
        conn.skill_ready = lambda skill_id: True
        kit = _fighter(conn)
        strike = SimpleNamespace(id=25, name="Newbie Strike", reach=200, target=1)
        kit.my_skills = lambda kind: [strike] if kind == "damage" else []
        kit.is_healer = lambda: False
        return kit, conn, FOOD_SP_FLOOR

    def test_no_skill_is_cast_at_or_under_the_food_floor(self):
        kit, conn, floor = self._kit(int(floor_value()))
        self.assertIsNone(kit.act(SimpleNamespace(id=9, name="Clam"), [], 1.0))
        self.assertEqual(conn.casts, [])

    def test_skills_are_cast_above_the_floor(self):
        kit, conn, floor = self._kit(50)
        self.assertIn("Newbie Strike", kit.act(SimpleNamespace(id=9, name="Clam"), [], 1.0))

    def test_cakes_are_eaten_from_60_percent(self):
        from topbots.live_kit import KitSettings
        self.assertEqual(KitSettings().potion_hp_pct, 60)


def floor_value():
    from topbots.live_kit import FOOD_SP_FLOOR
    return FOOD_SP_FLOOR


if __name__ == "__main__":
    unittest.main()
