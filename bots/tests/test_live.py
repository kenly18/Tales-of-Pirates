"""Live-adapter tests against the offline MockGate (needs the `cryptography` package).

Run with:  python3 -m unittest discover -s tests   (from the bots folder)
"""
import sys
import tempfile
import time
import unittest
import struct
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

try:
    import cryptography  # noqa: F401
except ImportError:  # pragma: no cover
    cryptography = None

if cryptography is not None:
    from mock_gate import (BOLT, DEFAULT_SKILL, HEAL, ITEMS, MONSTER_ID, NPC_ID, TEMPEST,
                           MockGate)  # noqa: E402
    from run_party import MAX_RECONNECT_ATTEMPTS, _reconnect_delay  # noqa: E402
    from topbots.adapter_top import TopConnection  # noqa: E402
    from topbots.game import Entity
    from topbots.live_party import PartyMember, PartySettings  # noqa: E402

ACCOUNTS = {"lead": ("pw-lead", "Ayla"), "f1": ("pw-f1", "Bram"), "f2": ("pw-f2", "Cass"),
            "stranger": ("pw-x", "Zed")}


def _tables() -> str:
    d = tempfile.mkdtemp()
    map_dir = Path(d, "garner")
    map_dir.mkdir()
    block_width, block_height = 4096, 32
    block = bytearray(8 + (block_width // 8) * block_height)
    struct.pack_into("<ii", block, 0, block_width, block_height)
    block_y, block_x = 3, 2
    block[8 + block_y * (block_width // 8) + block_x // 8] |= 1 << (7 - block_x % 8)
    map_dir.joinpath("garner.blk").write_bytes(block)
    area_width, area_height = 32, 32
    area = bytearray(8 + area_width * area_height * 3)
    struct.pack_into("<II", area, 0, area_width, area_height)
    for offset in range(8, len(area), 3):
        struct.pack_into("<H", area, offset, 1)
    map_dir.joinpath("garner.atr").write_bytes(area)
    other_map = Path(d, "ascaron")
    other_map.mkdir()
    other_map.joinpath("ascaron.blk").write_bytes(block)
    other_map.joinpath("ascaron.atr").write_bytes(area)
    Path(d, "monsterlist.txt").write_text("//id\tname\n103\tForest Spirit\n", encoding="cp1252")
    Path(d, "npclist.txt").write_text("//id\tname\n1\tShipyard Keeper\n", encoding="cp1252")
    # The real column layout: 0 ID, 1 name, 10 type, 16 tradable, 17 pickable, 20 stack,
    # 22 price, 24 level (see topbots/live_items.py). A '//' comment must be ignored.
    prices = {1: 40, 1847: 20, 3141: 0, 3142: 0, 4407: 15, 4999: 0, 5100: 1, 15: 900,
              436: 0, 437: 0, 6050: 0}
    rows = ["//ID\tName\tIcon ... the header line of the real file is a comment"]
    for item_id, (name, kind) in sorted({**ITEMS, 15: ("Fine Blade", 1)}.items()):
        f = [""] * 30
        f[0], f[1], f[10] = str(item_id), name, str(kind)
        f[16], f[17] = ("0" if kind == 42 else "1"), ("0" if item_id == 5100 else "1")
        f[20], f[22], f[24] = ("99" if kind in (31, 41) else "1"), str(prices[item_id]), "1"
        rows.append("\t".join(f) + "   // trailing comment")
    Path(d, "ItemInfo.txt").write_text("\n".join(rows) + "\n", encoding="cp1252")
    Path(d, "mapinfo.txt").write_text(
        "//ID\tFile\tName\t...\n1\tgarner\tAscaron\t1\t0,0\t0,0\t255,255,255\n"
        "2\tascaron\tAscaron\t1\t0,0\t0,0\t255,255,255\n",
        encoding="cp1252")
    character = [""] * 62
    character[0], character[1], character[4] = str(MONSTER_ID), "Forest Spirit", "5"
    character[46], character[47] = "1", "100"
    character[60], character[61] = "4", "80"
    Path(d, "CharacterInfo.txt").write_text(
        "//ID\tName\t...\n" + "\t".join(character) + "\n", encoding="cp1252")
    map_dir.joinpath("garnermonster_conf.lua").write_text(
        "-- CreateCha(%d, 99999, 99999, 0, 10)\n"
        "ForestSpirit = CreateCha(%d, 100, 200, 0, 10)\n"
        "ForestSpirit2 = CreateCha(%d, 4100, 200, 0, 10)\n"
        "ForestSpirit3 = CreateCha(%d, 8100, 200, 0, 10)\n"
        % (MONSTER_ID, MONSTER_ID, MONSTER_ID, MONSTER_ID), encoding="cp1252")
    npc = ["0", "Shipyard Keeper", "1", "11", "7", "218700,277600",
           "218700,277600", "180", "Argent City", "1", "0", "TeleportCity", "0"]
    map_dir.joinpath("garnernpc.txt").write_text(
        "//Serial\tNPC Name\t...\n" + "\t".join(npc) + "\n", encoding="cp1252")
    # skillinfo.txt: 1 name, 3 classes, 9 active, 10 helpful, 15 apply point, 16 range,
    # 17 target, 29 effect function (see topbots/live_kit.py).
    skills = [(25, "Sword Attack", "0,10", 1, 0, 1, 100, 4, "0"),
              (HEAL, "Heal", "5,10;13,10", 1, 1, 1, 1000, 5, "Skill_Xzy_End"),
              (BOLT, "Spiritual Bolt", "5,10;13,10", 1, 0, 1, 800, 4, "Skill_Xlcz_End"),
              (TEMPEST, "Tempest Boost", "5,10;13,10", 1, 1, 1, 800, 5, "Skill_Fzlz_End"),
              (98, "Recover", "5,10;13,10", 1, 1, 1, 1000, 5, "Skill_Hfs_End"),
              (62, "Sword Mastery", "1,10", 2, 1, 1, 0, 1, "0")]
    lines = ["//ID\tSkill Name\t..."]
    for sid, name, jobs, active, helpful, apply, reach, target, fn in skills:
        f = [""] * 74
        f[0], f[1], f[3], f[9], f[10], f[15], f[16], f[17], f[29] = (
            str(sid), name, jobs, str(active), str(helpful), str(apply), str(reach), str(target), fn)
        lines.append("\t".join(f))
    Path(d, "skillinfo.txt").write_text("\n".join(lines) + "\n", encoding="cp1252")
    calc = Path(d, "script", "calculate")
    calc.mkdir(parents=True)
    calc.joinpath("skilleffect.lua").write_text(
        "function Skill_Xzy_End(ATKER, DEFER, sklv)\n  local hp = Hp_Endure_Dmg(DEFER, -100)\nend\n"
        "function Skill_Xlcz_End(ATKER, DEFER, sklv)\n  Hp_Endure_Dmg(DEFER, 30)\nend\n"
        "function Skill_Fzlz_End(ATKER, DEFER, sklv)\n  AddState(ATKER, DEFER, 24, sklv, 60)\nend\n"
        "function Skill_Hfs_End(ATKER, DEFER, sklv)\n  RemoveState(DEFER, 5)\nend\n", encoding="cp1252")
    calc.joinpath("variable.lua").write_text(
        "Server.Restore.Life[1847] = {Amount = {HP = 20, SP = 0}, Percentage = {HP = 0, SP = 0}, "
        "State = nil, StateLevel = nil, StateTime = nil, Cooldown = 1}  -- Health Potion\n"
        "Server.Restore.Life[1848] = {Amount = {HP = 80, SP = 0}, Percentage = {HP = 0, SP = 0}, "
        "State = nil, StateLevel = nil, StateTime = nil, Cooldown = 1}  -- Bread\n", encoding="cp1252")
    return d


def _until(pred, seconds=6.0, step=0.05, also=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if also:
            also()
        if pred():
            return True
        time.sleep(step)
    return False


@unittest.skipIf(cryptography is None, "live tests need the cryptography package")
class LiveAdapterTests(unittest.TestCase):
    def setUp(self):
        self.reaction_patches = [
            patch("topbots.live_party.random.gauss", return_value=0.02),
            patch("topbots.live_party.random.expovariate", return_value=0.02),
        ]
        for reaction_patch in self.reaction_patches:
            reaction_patch.start()
        self.gate = MockGate(ACCOUNTS)
        self.tables = _tables()
        self.conns = []

    def tearDown(self):
        for c in self.conns:
            c.close()
        self.gate.close()
        for reaction_patch in self.reaction_patches:
            reaction_patch.stop()

    def connect(self, account, tables=True):
        pw, name = ACCOUNTS[account]
        c = TopConnection("127.0.0.1", self.gate.port, account, pw, name, timeout=10,
                          resource_dir=self.tables if tables else None)
        self.conns.append(c)
        return c

    def _fresh_account(self, account="fresh", pw="pw-fresh"):
        self.gate.passwords[account] = pw
        self.gate.characters[account] = ""
        return pw

    def test_a_fresh_account_gets_a_pin_and_a_new_character(self):
        from topbots.adapter_top import new_character_look
        pw = self._fresh_account()
        look = new_character_look("Dorin", body="Phyllis")
        self.assertEqual((look["birth"], look["type"]), ("Argent City", 3))
        self.assertTrue(2124 <= look["hair"] < 2132 and 2554 <= look["face"] < 2562)
        c = TopConnection("127.0.0.1", self.gate.port, "fresh", pw, "Dorin", timeout=10,
                          resource_dir=self.tables, create=look, pin="4321")
        self.conns.append(c)
        self.assertTrue(c.created_character and c.created_pin)
        self.assertEqual(c.me().name, "Dorin")
        self.assertEqual(self.gate.created[-1][:3], ("fresh", "Dorin", "Argent City"))
        c.close()
        # Next time it's an ordinary login: nothing is created again.
        again = TopConnection("127.0.0.1", self.gate.port, "fresh", pw, "Dorin", timeout=10,
                              resource_dir=self.tables, create=look, pin="4321")
        self.conns.append(again)
        self.assertFalse(again.created_character or again.created_pin)
        self.assertEqual(len(self.gate.created), 1)

    def test_a_fresh_account_without_a_pin_explains_what_to_do(self):
        from topbots.adapter_top import LoginRejected
        pw = self._fresh_account()
        with self.assertRaises(LoginRejected) as caught:
            TopConnection("127.0.0.1", self.gate.port, "fresh", pw, "Dorin", timeout=10)
        self.assertEqual(caught.exception.code, 534)
        self.assertIn("--create-missing", str(caught.exception))

    def test_a_taken_name_or_bad_birthplace_is_reported(self):
        from topbots.adapter_top import new_character_look
        pw = self._fresh_account()
        with self.assertRaisesRegex(ValueError, "taken"):
            TopConnection("127.0.0.1", self.gate.port, "fresh", pw, "Ayla", timeout=10,
                          create=new_character_look("Ayla"), pin="4321")
        with self.assertRaisesRegex(ValueError, "birthplace"):
            new_character_look("Dorin", birth="Atlantis")
        with self.assertRaisesRegex(ValueError, "letters or digits"):
            TopConnection("127.0.0.1", self.gate.port, "fresh", pw, "Bad Name", timeout=10,
                          create=new_character_look("x"), pin="4321")

    def test_old_characters_are_deleted_from_character_selection(self):
        """retire_characters.py: stay at selection, delete with the PIN, keep the new one."""
        import retire_characters
        from topbots.adapter_top import new_character_look
        pw = self._fresh_account()
        self.gate.char_lists["fresh"] = ["OldBot", "Keeper"]
        self.gate.pins["fresh"] = "4321"
        c = TopConnection("127.0.0.1", self.gate.port, "fresh", pw, None, timeout=10)
        self.conns.append(c)
        self.assertEqual(retire_characters.doomed(c.character_slots, "keeper"), ["OldBot"])
        with self.assertRaisesRegex(ValueError, "PIN"):
            c.delete_character("OldBot", "0000")
        c.delete_character("OldBot", "4321")
        self.assertEqual(self.gate.deleted, [("fresh", "OldBot")])
        self.assertEqual([(e["index"], e["name"]) for e in c.character_slots], [(0, "Keeper")])
        with self.assertRaisesRegex(ValueError, "no character"):
            c.delete_character("OldBot", "4321")
        c.logout()
        # The world then creates the new character on the emptied account as usual.
        self.gate.char_lists["fresh"] = []
        made = TopConnection("127.0.0.1", self.gate.port, "fresh", pw, "ChampTank01", timeout=10,
                             create=new_character_look("ChampTank01", body="Carsise"), pin="4321")
        self.conns.append(made)
        self.assertEqual(made.me().name, "ChampTank01")

    def test_the_old_party_runner_refuses_to_run(self):
        """Rule 0: a bot not managed by an AI does not run."""
        import io
        import contextlib
        import run_party
        out = io.StringIO()
        with patch.object(sys, "argv", ["run_party.py", "party.toml"]), contextlib.redirect_stderr(out):
            self.assertEqual(run_party.main(), 2)
        self.assertIn("Rule 0", out.getvalue())

    def test_login_see_and_survive_keepalives(self):
        a = self.connect("lead")
        b = self.connect("f1")
        self.assertEqual(a.me().name, "Ayla")
        self.assertEqual(a.map_name, "garner")
        self.assertTrue(_until(lambda: any(e.name == "Bram" for e in a.nearby(5000))))
        monster = next(e for e in a.nearby(5000) if e.id == MONSTER_ID)
        self.assertEqual(monster.kind, "monster")       # see-type byte + tables
        bram = next(e for e in a.nearby(5000) if e.name == "Bram")
        self.assertEqual((bram.kind, bram.level), ("player", 10))   # 5 instance attrs parsed
        time.sleep(3)                                    # several keep-alive frames and a ping
        self.assertTrue(_until(lambda: self.gate.pings >= 1, also=a.poll))
        self.assertTrue(all(s.alive for s in self.gate.players()))
        self.assertEqual(a.protocol_errors, [])
        self.assertFalse([l for l in self.gate.log if l.startswith("drop")])
        self.assertGreater(sum(s.heartbeats_seen for s in self.gate.players()), 0)

    def test_world_catalog_uses_source_spawns_and_npcs(self):
        a = self.connect("lead")
        world = a.world_catalog
        self.assertIsNotNone(world)
        self.assertIs(world.items, a.items)
        self.assertIs(world.skills, a.skills)
        self.assertEqual(world.maps["garner"], "Ascaron")
        self.assertEqual(world.monster_name(MONSTER_ID), "Forest Spirit")
        spots = world.spots_for_map("GARNER")
        self.assertEqual(len(spots), 2)
        spot = next(s for s in spots if s.spawn_count == 2)
        self.assertEqual((spot.x, spot.y, spot.radius, spot.spawn_count), (100, 200, 4000.0, 2))
        self.assertEqual((spot.level, spot.spawn_count), (4, 2))
        self.assertEqual(world.areas[spot.key], (100.0, 200.0, 4000.0, ("Forest Spirit",)))
        self.assertEqual(world.monsters["Forest Spirit"].drops, (("Short Sword", 1.0),))
        npc = world.npcs_for_map("garner")[0]
        self.assertEqual((npc.name, npc.x, npc.y, npc.dialog_script),
                         ("Shipyard Keeper", 218700, 277600, "TeleportCity"))

    def test_loaded_terrain_rejects_blocked_moves(self):
        a = self.connect("lead")
        self.assertIsNotNone(a.terrain)
        self.assertTrue(a.walkable(100, 100))
        self.assertFalse(a.walkable(125, 175))
        self.assertFalse(a.move_to(125, 175))
        self.assertFalse([e for e in self.gate.actions if e[1] == "move"])

    def test_npc_dialogue_selects_a_received_option_and_processes_map_switch(self):
        a = self.connect("lead")
        self.assertTrue(_until(lambda: any(e.id == NPC_ID and e.kind == "npc"
                                           for e in a.nearby(5000))))
        a.request_talk(NPC_ID)
        self.assertTrue(_until(lambda: any(d.npc_id == NPC_ID and d.options for d in a.dialogues),
                               also=a.poll))
        menu = next(d for d in reversed(a.dialogues) if d.npc_id == NPC_ID and d.options)
        self.assertEqual(menu.options, ("Travel to Ascaron", "Cancel"))
        with self.assertRaises(ValueError):
            a.select_talk_option(NPC_ID, menu.page, 2)
        a.select_talk_option(NPC_ID, menu.page, 0)
        self.assertTrue(_until(lambda: a.map_name == "ascaron", also=a.poll))
        self.assertEqual(a.map_events[-1][1:], ("garner", "ascaron"))
        self.assertIsNotNone(a.terrain)
        self.assertFalse(any(e.kind == "npc" for e in a.nearby(5000)))

    def test_old_ticket_returns_to_recorded_spawn_only_when_source_table_confirms_it(self):
        a = self.connect("lead")
        self.assertTrue(_until(lambda: a.me().bag_known, also=a.poll))
        session = next(s for s in self.gate.players() if s.actor.name == "Ayla")
        self.gate.give_item(session, 3, 3141)
        self.assertTrue(_until(lambda: a.me().bag_ids.get(3141) == 1, also=a.poll))
        a.go_to_town()
        self.assertTrue(_until(lambda: a.map_name == "ascaron", also=a.poll))
        self.assertEqual(a.map_events[-1][1:], ("garner", "ascaron"))
        self.assertEqual(a.me().bag_ids.get(3141, 0), 0)
        self.assertIn(("Ayla", "return", 3141), self.gate.actions)

    def test_move_sends_terrain_aware_smoothed_path(self):
        a = self.connect("lead")
        start = (a.me().x, a.me().y)
        self.assertTrue(a.move_to(225, 225))
        self.assertTrue(_until(lambda: any(e[0] == "Ayla" and e[1] == "move"
                                           for e in self.gate.actions)))
        action = next(e for e in self.gate.actions if e[0] == "Ayla" and e[1] == "move")
        points = action[4]
        self.assertEqual(points[0], start)
        self.assertEqual(points[-1], (225, 225))
        self.assertLessEqual(len(points), 32)

    def test_move_fails_closed_when_map_terrain_is_missing(self):
        Path(self.tables, "garner", "garner.blk").unlink()
        a = self.connect("lead")
        self.assertIsNone(a.terrain)
        self.assertFalse(a.move_to(225, 225))
        self.assertFalse([e for e in self.gate.actions if e[1] == "move"])

    def test_attack_uses_default_skill(self):
        a = self.connect("lead")
        # Login returns once the map is entered; nearby actors arrive just after.
        self.assertTrue(_until(lambda: any(e.id == MONSTER_ID for e in a.nearby(5000))))
        a.attack(MONSTER_ID)
        self.assertTrue(_until(lambda: ("Ayla", "attack", MONSTER_ID) in self.gate.actions))
        self.assertNotIn(f"skill inexistence: 0", self.gate.log)
        self.assertEqual(a._default_skill, DEFAULT_SKILL)

    def test_party_forms_follows_and_assists(self):
        conns = [self.connect(acc) for acc in ("lead", "f1", "f2")]
        quick = PartySettings(invite_every=1, move_every=0.2, attack_every=0.3, follow_distance=100)
        bots = [PartyMember(c, leader="Ayla", members=["Bram", "Cass"], settings=quick,
                            log=lambda *_: None) for c in conns]

        def step():
            for b in bots:
                b.tick()

        self.assertTrue(_until(lambda: all(len(c.party_roster()) == 3 for c in conns), also=step),
                        self.gate.log)
        self.assertEqual(conns[1].party_leader(), "Ayla")
        self.assertTrue(_until(lambda: any(a[0] == "Bram" and a[1] == "move" for a in self.gate.actions),
                               also=step))
        self.gate.monster.hp = 40          # long enough for the followers to join in
        self.assertTrue(_until(lambda: {"Bram", "Cass"} <= {a[0] for a in self.gate.actions
                                                            if a[1] in ("attack", "cast")}, also=step),
                        self.gate.actions[-10:])
        self.assertFalse([l for l in self.gate.log if l.startswith(("drop", "skill", "bad target"))])

    def test_move_refusal_backs_off_before_repathing(self):
        lead, follower = self.connect("lead"), self.connect("f1")
        quick = PartySettings(invite_every=0.1, move_every=60, follow_distance=10)
        lead_bot = PartyMember(lead, leader="Ayla", members=["Bram"], settings=quick,
                               log=lambda *_: None)
        follower_bot = PartyMember(follower, leader="Ayla", settings=quick, log=lambda *_: None)
        self.gate.fail_next_move = True

        def step():
            lead_bot.tick()
            follower_bot.tick()

        self.assertTrue(_until(lambda: follower_bot.state.move_refusals == 1,
                               also=step), self.gate.log)
        self.assertEqual(self.gate.move_requests.count("Bram"), 1)
        self.assertEqual(follower_bot.state.move_refusals, 1)
        self.assertGreater(follower_bot.state.move_retry_after, follower.now())
        follower_bot.state.last_move = -1e9
        follower_bot.tick()
        self.assertEqual(self.gate.move_requests.count("Bram"), 1)

    def test_reaction_sample_and_timer_jitter_are_bounded_by_profile(self):
        conn = self.connect("lead")
        bot = PartyMember(conn, leader="Ayla",
                          settings=PartySettings(reaction_mu=0.3, reaction_sigma=0,
                                                 reaction_tau=0.2))
        with patch("topbots.live_party.random.gauss", return_value=0.3), \
                patch("topbots.live_party.random.expovariate", return_value=0.2):
            self.assertAlmostEqual(bot._reaction_delay(), 0.5)
        bot.state.next_decision_at = conn.now() + 10
        bot.tick()
        self.assertGreater(bot.state.next_decision_at, conn.now() + 9)
        with patch("topbots.live_party.random.uniform", return_value=1.1):
            self.assertFalse(bot._timer_due(1.05, 0, 1, "test"))
            self.assertTrue(bot._timer_due(1.1, 0, 1, "test"))
        with self.assertRaises(ValueError):
            PartySettings(second_target_chance=1.1)

    def test_perception_radius_caps_search_and_delays_drop_notice(self):
        conn = self.connect("lead")
        bot = PartyMember(conn, leader="Ayla", settings=PartySettings(
            perception_radius=80, drop_notice_min=1, drop_notice_max=1))
        # Nearby actors arrive just after login; wait for them before testing the cap.
        self.assertTrue(_until(lambda: bot._nearby(5000)))
        nearby = bot._nearby(5000)
        self.assertTrue(all(((e.x - conn.me().x) ** 2 + (e.y - conn.me().y) ** 2) ** 0.5 <= 80
                            for e in nearby))
        bot.s.perception_radius = 1200
        bot.state.fought[MONSTER_ID] = conn.now()
        session = next(s for s in self.gate.players() if s.actor.name == "Ayla")
        self.gate.drop_loot(session)
        self.assertTrue(_until(lambda: any(e.kind == "item" for e in conn.nearby(5000))))
        self.assertFalse(bot._loot(conn.now()))
        self.assertTrue(bot.state.noticed_items)
        self.assertEqual(self.gate.picks, [])
        self.assertTrue(bot._loot(conn.now() + 2))
        self.assertTrue(_until(lambda: bool(self.gate.picks)))

    def test_safe_second_choice_and_cautious_mood(self):
        bot = PartyMember(self.connect("lead"), leader="Ayla",
                          settings=PartySettings(second_target_chance=1, curiosity_chance=0,
                                                 caution_after_death=180, caution_hp_bonus=10))
        me = SimpleNamespace(x=0, y=0, level=10)
        near = Entity(1, "monster", "Near", 10, 0, level=8, hp=10)
        second = Entity(2, "monster", "Second", 20, 0, level=8, hp=10)
        with patch("topbots.live_party.random.random", return_value=0):
            self.assertIs(bot._choose_target([near, second], me), second)
            self.assertIs(bot._choose_target([near, second], me), near)
        now = bot.conn.now()
        bot.state.cautious_until = now + 90
        self.assertAlmostEqual(bot._hp_floor(now), 40)
        self.assertAlmostEqual(bot._hp_floor(now + 180), 35)

    def test_grudge_and_curiosity_prefer_safe_visible_types(self):
        bot = PartyMember(self.connect("lead"), leader="Ayla",
                          settings=PartySettings(curiosity_chance=0, second_target_chance=0))
        me = SimpleNamespace(x=0, y=0, level=12)
        other = Entity(1, "monster", "Other", 10, 0, level=10, hp=10)
        grudge = Entity(2, "monster", "Forest Spirit", 100, 0, level=8, hp=10)
        bot.state.grudge_type, bot.state.grudge_level = "Forest Spirit", 8
        self.assertIs(bot._choose_target([other, grudge], me), grudge)
        bot.state.grudge_type = None
        bot.state.seen_monster_types.add("other")
        bot.s.curiosity_chance = 1
        with patch("topbots.live_party.random.random", return_value=0):
            self.assertIs(bot._choose_target([other, grudge], me), grudge)

    def test_idle_emote_uses_a_universal_pose_and_the_real_facing(self):
        # B5 review fix: the first version only waved, and always sent angle 0, which
        # snaps the character to face north on everyone's screen.
        from topbots.adapter_top import UNIVERSAL_POSES, facing_toward
        conn = self.connect("lead")
        bot = PartyMember(conn, leader="Ayla")
        me = conn.me()
        conn.move_to(me.x + 300, me.y)                     # walk east
        east = facing_toward(me.x, me.y, me.x + 300, me.y)
        self.assertEqual(conn.facing(), east)
        bot.state.idle_emote_at = conn.now() - 1
        bot._maybe_idle_emote(conn.now())
        self.assertTrue(_until(lambda: any(a[:2] == ("Ayla", "emote") and a[2] in UNIVERSAL_POSES
                                           and a[3] == east for a in self.gate.actions)),
                        (self.gate.actions, self.gate.log))
        with self.assertRaises(ValueError):
            conn.emote(16)                                 # sitting needs a scene seat

    def test_facing_matches_the_client_formula(self):
        from topbots.adapter_top import facing_toward
        # CCharacter::_GetTargetAngle: FixAngle(180 - degrees(atan2(dx, dy)))
        self.assertEqual(facing_toward(0, 0, 0, 100), 180)
        self.assertEqual(facing_toward(0, 0, 0, -100), 0)
        self.assertEqual(facing_toward(0, 0, 100, 0), 90)
        self.assertEqual(facing_toward(0, 0, -100, 0), 270)
        self.assertIsNone(facing_toward(5, 5, 5, 5))

    def test_d_progress_packets_match_the_server(self):
        a = self.connect("lead")
        self.assertEqual((a.stat_points(), a.skill_points()), (4, 1))
        self.assertTrue(a.upgrade_skill(DEFAULT_SKILL))
        # Cmd_ReassignAttr adds each value to the stat and sums them against ATTR_AP.
        self.assertTrue(a.add_stat_points({"str": 3, "luk": 1}))
        self.assertFalse(a.add_stat_points({"str": 5}))            # more than the 4 points
        self.assertFalse(a.add_stat_points({"unknown": 1}))
        a.request_mission_log()
        a.repair_ask(123, 456, 1, 3)
        a.repair_answer(True)
        a.life_skill_start(0, NPC_ID)
        a.life_skill_ask(1, NPC_ID, [0, 1, 2, 3])                 # break: 4 grids, ASK
        a.life_skill_ask(3, NPC_ID, [0, 1, 2, 3, 4, 5], extra=80, confirm=True)   # cook: ASR + percent
        a.select_boat(NPC_ID, 0)
        self.assertTrue(_until(lambda: sum(e[1] == "life_skill" for e in self.gate.actions) == 3
                               and any(e[1] == "boat" for e in self.gate.actions)), self.gate.actions)
        self.assertIn(("Ayla", "stats", ((25, 3), (30, 1))), self.gate.actions)
        self.assertIn(("Ayla", "skill_up", DEFAULT_SKILL, 1), self.gate.actions)
        self.assertIn(("Ayla", "mission_log"), self.gate.actions)
        self.assertIn(("Ayla", "repair", 123, 456, 1, 3), self.gate.actions)
        self.assertIn(("Ayla", "repair_answer", 1), self.gate.actions)
        self.assertIn(("Ayla", "life_skill", 80, 0, NPC_ID, ()), self.gate.actions)
        self.assertIn(("Ayla", "life_skill", 81, 1, NPC_ID, (0, 1, 2, 3)), self.gate.actions)
        self.assertIn(("Ayla", "life_skill", 80, 3, NPC_ID, (0, 1, 2, 3, 4, 5, 80)), self.gate.actions)
        self.assertIn(("Ayla", "boat", 341), self.gate.actions)
        with self.assertRaises(ValueError):
            a.life_skill_ask(9, NPC_ID, [])
        with self.assertRaises(ValueError):
            a.life_skill_ask(0, NPC_ID, [0, 1])                     # compose needs 6 grids
        with self.assertRaises(ValueError):
            a.life_skill_ask(2, NPC_ID, [0, 1, 2, 3, 4, 5])         # found needs its extra value

    def test_equipment_from_login_and_gear_checks(self):
        a = self.connect("lead")
        self.assertEqual(a.equipped(), {2: 15})                    # the mock wears item 15 on the body
        self.assertEqual(a.body(), 1)

    def test_follower_ignores_strangers_and_leaving_clears_roster(self):
        lead, f1, zed = self.connect("lead"), self.connect("f1"), self.connect("stranger")
        follower = PartyMember(f1, leader="Ayla", log=lambda *_: None)
        self.assertTrue(zed.invite_name("Bram"))
        self.assertTrue(_until(lambda: "Zed invited Bram" in self.gate.log))
        _until(lambda: False, seconds=0.5, also=follower.tick)     # the follower answers it
        self.assertEqual(f1.invites(), [])                          # refused, not left open
        self.assertEqual(f1.party_roster(), [])
        self.assertNotIn("Bram joined Zed's party", self.gate.log)
        leader = PartyMember(lead, leader="Ayla", members=["Bram"], settings=PartySettings(invite_every=1),
                             log=lambda *_: None)
        self.assertTrue(_until(lambda: f1.party_roster() == ["Ayla", "Bram"],
                               also=lambda: (leader.tick(), follower.tick())))
        f1.leave_party()
        self.assertTrue(_until(lambda: f1.party_roster() == [] and lead.party_roster() == []))

    def test_party_member_rebinds_after_disconnect_and_forms_party_again(self):
        lead, follower = self.connect("lead"), self.connect("f1")
        lead_bot = PartyMember(lead, leader="Ayla", members=["Bram"], log=lambda *_: None)
        follower_bot = PartyMember(follower, leader="Ayla", log=lambda *_: None)
        self.assertTrue(_until(lambda: lead.party_roster() == ["Ayla", "Bram"],
                               also=lambda: (lead_bot.tick(), follower_bot.tick())))
        old_session = next(s for s in self.gate.players() if s.actor.name == "Ayla")
        old_session.drop("test disconnect")

        def disconnected():
            try:
                lead.poll()
            except ConnectionError:
                return True
            return False

        self.assertTrue(_until(disconnected))
        self.assertTrue(_until(lambda: not self.gate.team))
        replacement = self.connect("lead")
        lead_bot.replace_connection(replacement)
        self.assertIsNone(lead_bot.state.target)
        self.assertTrue(_until(lambda: replacement.party_roster() == ["Ayla", "Bram"],
                               also=lambda: (lead_bot.tick(), follower_bot.tick())))

    def test_reconnect_backoff_is_bounded_and_limited(self):
        self.assertEqual(_reconnect_delay(1), 5)
        self.assertEqual(_reconnect_delay(MAX_RECONNECT_ATTEMPTS), 60)
        self.assertEqual(_reconnect_delay(MAX_RECONNECT_ATTEMPTS + 10), 60)

    # ---------------- the bag and looting ----------------
    def test_bag_is_read_at_login_including_a_ship_deed(self):
        a = self.connect("lead")
        me = a.me()
        self.assertTrue(me.bag_known)
        self.assertEqual(me.bag, {"Health Potion": 5, "Ship Deed": 1, "Short Sword": 1})
        self.assertEqual((me.bag_size, me.slots_used(), me.bag_free()), (24, 3, 21))
        self.assertEqual(me.job, "Newbie")
        self.assertEqual(a.protocol_errors, [])     # the deed's extra field was consumed

    def test_without_the_item_table_the_bag_stays_unknown(self):
        a = self.connect("lead", tables=False)
        self.assertFalse(a.me().bag_known)
        self.assertEqual(a.me().bag, {})
        self.assertEqual(a.protocol_errors, [])

    def test_party_loots_its_kill_and_judges_each_item(self):
        lead, f1 = self.connect("lead"), self.connect("f1")
        lines = []
        quick = PartySettings(invite_every=1, move_every=0.2, attack_every=0.3, follow_distance=100,
                              loot_every=0.2)
        bots = [PartyMember(c, leader="Ayla", members=["Bram"], settings=quick, log=lines.append)
                for c in (lead, f1)]

        def step():
            for b in bots:
                b.tick()

        self.assertTrue(_until(lambda: len(lead.party_roster()) == 2, also=step))
        self.gate.monster.hp = 3
        self.assertTrue(_until(lambda: {i for _n, i in self.gate.picks} == {4407, 4999}, seconds=10,
                               also=step), (self.gate.picks, self.gate.log[-5:], lines[-8:]))
        _until(lambda: False, seconds=0.5, also=step)
        got = [l for l in lines if " got " in l]
        self.assertTrue(any("Wolf Fang" in l and "-> sell" in l for l in got), got)
        self.assertTrue(any("Pirate Crest" in l and "-> quest" in l for l in got), got)
        owner = {"Ayla": lead, "Bram": f1}
        for name, item_id in self.gate.picks:
            self.assertGreaterEqual(owner[name].me().bag_ids.get(item_id, 0), 1)

    def test_refusals_are_respected(self):
        lead, zed = self.connect("lead"), self.connect("stranger")
        lines = []
        stranger = PartyMember(zed, leader="Zed", settings=PartySettings(loot_every=0.1), log=lines.append)
        stranger.state.fought[MONSTER_ID] = zed.now()          # pretend Zed fought it too
        self.gate.monster.hp = 0
        self.gate.drop_loot(next(s for s in self.gate.players() if s.actor.name == "Ayla"),
                            extra=[(5100, 1)])
        self.assertTrue(_until(lambda: len([e for e in zed.nearby(3000) if e.kind == "item"]) == 3))
        # Zed reacts like a person (walk, reaction delay): its first pick-up request came 0.9-1.7 s
        # after the drop on a quiet machine, and the refusal under 0.1 s later. The old fixed 2 s
        # window ran out first on a busy CI runner (Python 3.13 job, PR #21). Wait for the refusal
        # to be handled, then keep ticking a while to prove Zed does not ask again.
        self.assertTrue(_until(lambda: bool(stranger.state.loot_skip), seconds=10.0, also=stranger.tick),
                        (stranger.state.loot_tries, getattr(zed, "item_failures", None), lines[-6:]))
        _until(lambda: False, seconds=1.0, also=stranger.tick)
        tries = stranger.state.loot_tries
        self.assertEqual(self.gate.picks, [])                    # Ayla's drops are protected
        self.assertTrue(stranger.state.loot_skip)                # ...so Zed gave up on them
        self.assertTrue(all(n <= 1 for n in tries.values()), tries)
        rock = next(e for e in zed.nearby(3000) if getattr(e, "item_id", 0) == 5100)
        self.assertNotIn(rock.id, tries)                         # never asked for the unpickable rock

    def test_full_bag_pauses_looting(self):
        self.gate.monster.hp = 0
        a = self.connect("lead")
        sess = next(s for s in self.gate.players() if s.actor.name == "Ayla")
        sess.actor.bag = {g: (1, 1) for g in range(24)}         # full, server side
        bot = PartyMember(a, leader="Ayla", settings=PartySettings(loot_every=0.1), log=lambda *_: None)
        bot.appraiser = None                                     # the bot's own bag view is stale
        bot.state.fought[MONSTER_ID] = a.now()
        self.gate.drop_loot(sess)
        self.assertTrue(_until(lambda: any(e.kind == "item" for e in a.nearby(3000))))
        _until(lambda: False, seconds=5, also=bot.tick)
        self.assertGreater(bot.state.bag_full_until, a.now())
        self.assertEqual(sum(bot.state.loot_tries.values()), 1)  # one try, then it waits

    def test_full_bag_goes_to_town_once_and_keeps_playing(self):
        # C3 review fix: a full bag used to freeze the bot and spend an Old Ticket on every
        # check. Now it makes one trip per full-bag episode and keeps playing (no looting).
        a = self.connect("lead")
        bot = PartyMember(a, leader="Ayla", settings=PartySettings(
            routine_check_every=0.1, afk_every_min=3600, afk_every_max=7200,
            afk_min=300, afk_max=600), log=lambda *_: None)
        trips = []
        full = SimpleNamespace(name="Ayla", bag_known=True, bag_free=lambda: 0, hp=100, max_hp=100,
                               dead=False, hp_pct=lambda: 100.0, x=0, y=0)
        now = a.now()
        with patch.object(a, "me", return_value=full), patch.object(a, "go_to_town", lambda: trips.append(1)):
            for step in range(5):
                bot.state.next_routine_at = now + step
                self.assertFalse(bot._daily_routine(now + step))
        self.assertEqual(trips, [1])
        self.assertFalse(bot.state.routine_paused)

    def test_an_unknown_bag_is_not_treated_as_full(self):
        # Without ItemInfo.txt the bag reports 0 free slots; that must not send the bot to town.
        a = self.connect("lead")
        bot = PartyMember(a, leader="Ayla", settings=PartySettings(
            afk_every_min=3600, afk_every_max=7200), log=lambda *_: None)
        trips = []
        unknown = SimpleNamespace(name="Ayla", bag_known=False, bag_free=lambda: 0, hp=100, max_hp=100,
                                  dead=False, hp_pct=lambda: 100.0, x=0, y=0)
        now = a.now()
        bot.state.next_routine_at = now
        with patch.object(a, "me", return_value=unknown), patch.object(a, "go_to_town", lambda: trips.append(1)):
            self.assertFalse(bot._daily_routine(now))
        self.assertEqual(trips, [])

    def test_afk_waits_for_a_quiet_moment_and_ends_if_attacked(self):
        a = self.connect("lead")
        bot = PartyMember(a, leader="Ayla", settings=PartySettings(
            afk_every_min=1, afk_every_max=1, afk_min=600, afk_max=600, routine_check_every=3600,
            chat_lines=False), log=lambda *_: None)
        now = a.now()
        bot.state.last_fight_at = now - 2                 # just fought: not a safe moment
        bot.state.next_afk_at = now
        self.assertFalse(bot._daily_routine(now))
        self.assertEqual(bot.state.afk_until, 0)
        self.assertGreater(bot.state.next_afk_at, now)
        later = now + 60
        bot.state.last_fight_at = now - 600
        bot.state.next_afk_at = later
        self.assertTrue(bot._daily_routine(later))        # quiet now: steps away
        hurt = SimpleNamespace(name="Ayla", bag_known=True, bag_free=lambda: 5, hp=10, max_hp=100,
                               dead=False, hp_pct=lambda: 10.0, x=0, y=0)
        with patch.object(a, "me", return_value=hurt):
            self.assertFalse(bot._daily_routine(later + 5))   # attacked while away: back
        self.assertEqual(bot.state.afk_until, 0)

    def test_short_afk_break_is_bounded_and_pauses_actions(self):
        a = self.connect("lead")
        bot = PartyMember(a, leader="Ayla", settings=PartySettings(
            afk_every_min=1, afk_every_max=1, afk_min=2, afk_max=2,
            routine_check_every=3600), log=lambda *_: None)
        now = a.now()
        bot.state.next_afk_at = now
        self.assertTrue(bot._daily_routine(now))
        self.assertGreater(bot.state.afk_until, now)

    # ---------------- potions and skills ----------------
    def _party(self, quick=None):
        lead, f1 = self.connect("lead"), self.connect("f1")
        lines = []
        s = quick or PartySettings(invite_every=1, move_every=0.2, attack_every=0.3, follow_distance=100)
        bots = [PartyMember(c, leader="Ayla", members=["Bram"], settings=s, log=lines.append) for c in (lead, f1)]

        def step():
            for b in bots:
                b.tick()
        self.assertTrue(_until(lambda: len(lead.party_roster()) == 2, also=step))
        return lead, f1, bots, lines, step

    def test_skill_and_potion_tables_load(self):
        a = self.connect("f1")
        kinds = {k.name: k.kind for k in a.skills.skills.values()}
        self.assertEqual((kinds["Heal"], kinds["Spiritual Bolt"], kinds["Tempest Boost"], kinds["Recover"]),
                         ("heal", "damage", "buff", "other"))
        self.assertFalse(a.skills.get(62).usable)                    # passive
        self.assertEqual(a.restores.get(1847).hp, 20)
        self.assertEqual(a.me().job, "Cleric")
        self.assertEqual(sorted(a.skill_levels()), sorted([25, HEAL, BOLT, TEMPEST]))
        self.assertTrue(a.skill_ready(HEAL) and a.skill_ready("Heal"))

    def test_cleric_heals_a_hurt_party_member(self):
        lead, f1, bots, lines, step = self._party()
        lead_id = lead.me().id
        bots[0].fighter = None                                       # keep the leader from drinking
        self.gate.hurt("Ayla", 90)
        self.assertTrue(_until(lambda: lead_id in f1.team_status(), also=step))  # CMD_MC_TEAM
        self.assertTrue(_until(lambda: ("Bram", "cast", HEAL, lead_id) in self.gate.actions, also=step),
                        lines[-6:])
        self.assertTrue(_until(lambda: lead.me().hp >= 190, also=step))
        self.assertTrue(any("heal Ayla with Heal" in l for l in lines))

    def test_cleric_buffs_and_uses_skills_in_a_fight(self):
        lead, f1, bots, lines, step = self._party()
        self.gate.monster.hp = 40
        self.assertTrue(_until(lambda: {(a[0], a[2]) for a in self.gate.actions if a[1] == "cast"}
                               >= {("Bram", TEMPEST), ("Bram", BOLT)}, seconds=8, also=step),
                        (self.gate.actions[-8:], lines[-8:]))
        self.assertFalse([l for l in self.gate.log if l.startswith(("drop", "skill", "bad target"))])
        casts = [a for a in self.gate.actions if a[0] == "Bram" and a[1] == "cast" and a[2] == TEMPEST]
        self.assertLessEqual(len(casts), 2)                          # buffs are not spammed

    def test_drinks_when_low_with_independent_reaction_delays(self):
        lead, f1, bots, lines, step = self._party()
        bots[1].fighter.s.heal_pct = 0                           # no heals: test the potions alone
        self.gate.hurt("Ayla", 60)
        self.gate.hurt("Bram", 60)                                   # both drink in the same tick
        self.assertTrue(_until(lambda: {a[0] for a in self.gate.actions if a[1] == "drink"} == {"Ayla", "Bram"},
                               seconds=8, also=step), (self.gate.log[-6:], self.gate.actions[-6:]))
        self.assertLess(lead.me().bag_ids.get(1847, 0), 5)

    def test_no_potion_at_zero_sp(self):
        a = self.connect("lead")
        bot = PartyMember(a, leader="Ayla", log=lambda *_: None)
        sess = next(s for s in self.gate.players() if s.actor.name == "Ayla")
        sess.actor.sp = 0
        self.gate.hurt("Ayla", 40)
        _until(lambda: False, seconds=1.0, also=bot.tick)
        self.assertNotIn(("Ayla", "drink", 1847), self.gate.actions)
        self.assertFalse(any("can't drink" in l for l in self.gate.log))  # it didn't even try

    def test_a_stale_target_is_dropped_when_the_server_says_no_target(self):
        a = self.connect("lead")
        bot = PartyMember(a, leader="Ayla", settings=PartySettings(attack_every=0.2), log=lambda *_: None)
        self.assertTrue(_until(lambda: any(e.id == MONSTER_ID for e in a.nearby(5000))))
        self.gate.monster.hp = 0                      # dead on the server, but nobody was told
        self.assertTrue(_until(lambda: MONSTER_ID in bot.state.gone, also=bot.tick))
        self.assertIsNone(bot.state.target)
        _until(lambda: False, seconds=0.5, also=bot.tick)
        refusals = [l for l in self.gate.log if l.startswith("bad target")]
        self.assertLessEqual(len(refusals), 2)        # it stopped asking

    # ---------------- review fixes (Claude, 2026-11-29) ----------------
    def test_a_stunned_move_refusal_also_backs_off(self):
        """CharacterCmd.cpp refuses moves with ACTFORBID (stunned, asleep, speed 0)."""
        lead, follower = self.connect("lead"), self.connect("f1")
        quick = PartySettings(invite_every=0.1, move_every=60, follow_distance=10)
        lead_bot = PartyMember(lead, leader="Ayla", members=["Bram"], settings=quick, log=lambda *_: None)
        follower_bot = PartyMember(follower, leader="Ayla", settings=quick, log=lambda *_: None)
        self.gate.fail_next_move, self.gate.move_fail_reason = True, 0

        def step():
            lead_bot.tick()
            follower_bot.tick()
        self.assertTrue(_until(lambda: any(r == "actions forbidden now" for _t, _a, r in follower.action_failures),
                               also=step), self.gate.log)
        # B1: the bot handles it on its next decision, after a human reaction delay.
        self.assertTrue(_until(lambda: follower_bot.state.move_refusals == 1, also=step))
        self.assertGreater(follower_bot.state.move_retry_after, follower.now())


    def test_reconnect_waits_while_the_old_session_is_still_online(self):
        import run_party
        from topbots.adapter_top import ERR_AP_ONLINE
        pw, name = ACCOUNTS["lead"]
        self.gate.login_refusals = [ERR_AP_ONLINE]

        def connect():
            c = TopConnection("127.0.0.1", self.gate.port, "lead", pw, name, timeout=10, resource_dir=self.tables)
            self.conns.append(c)
            return c
        first = run_party.attempt_reconnect(connect, 0)
        self.assertEqual(first[0], "retry", first)              # not fatal: it clears on its own
        self.assertIn("1104", first[2])
        second = run_party.attempt_reconnect(connect, 1)
        self.assertEqual(second[0], "ok", second)
        self.assertEqual(second[1].me().name, "Ayla")

    def test_a_wrong_password_gives_up_on_that_bot_only(self):
        import run_party

        def connect():
            return TopConnection("127.0.0.1", self.gate.port, "lead", "wrong", "Ayla", timeout=10,
                                 resource_dir=self.tables)
        result = run_party.attempt_reconnect(connect, 0)
        self.assertEqual(result[0], "give_up", result)

        def down():
            raise ConnectionError("server down")
        self.assertEqual(run_party.attempt_reconnect(down, 0)[0], "retry")
        self.assertEqual(run_party.attempt_reconnect(down, run_party.MAX_RECONNECT_ATTEMPTS - 1)[0], "give_up")

if __name__ == "__main__":
    unittest.main()
