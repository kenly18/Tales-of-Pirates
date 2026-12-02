import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from manage import cmd_status
from topbots.adapter_top import (
    CM_REQUEST_TRADE, CM_TRADE_ITEM, ROLE_TRADE_BUY, TRADE_GOODS,
    TopConnection, _Reader, _u16, _u32,
)
from topbots.career import Career, Step
from topbots.npc_progression import (book_vendors, eligible_class_books, npc_shop_stock,
                                     peter_menu_option, teleport_option)


class NpcProgressionTests(unittest.TestCase):
    def test_server_stock_parser_finds_shop_books_and_placed_vendor(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            scripts = root / "script" / "MisScript"
            scripts.mkdir(parents=True)
            (scripts / "NpcScript01.lua").write_text(
                "function r_talk55()\nInitTrade()\nOther(3206)\nOther(3207)\nend\n"
                "function r_talk56()\nInitTrade()\nOther(9000)\nend\n", encoding="cp1252")
            npc = SimpleNamespace(id=9, name="Grocery - Amos", dialog_script="r_talk55")
            catalog = SimpleNamespace(npcs_by_map={"magicsea": [npc]})
            self.assertEqual(npc_shop_stock(root)["r_talk55"], frozenset({3206, 3207}))
            vendors = book_vendors(root, catalog, {3206, 9999})
            self.assertEqual([(v["map"], v["city"], v["npc"].name) for v in vendors[3206]],
                             [("magicsea", "Shaitan City", "Grocery - Amos")])
            self.assertEqual(vendors[9999], [])

    def test_teleporter_uses_only_the_server_supplied_city_option(self):
        options = ("Teleport: Shaitan City", "Teleport: Icicle Castle", "Nothing")
        self.assertEqual(teleport_option(1, options, "Icicle Castle"), 1)
        self.assertIsNone(teleport_option(1, options, "Argent City"))

    def test_peter_menu_path_selects_upgrade_then_planned_first_job(self):
        self.assertEqual(peter_menu_option(1, ("Job class upgrades",), 1), 0)
        self.assertEqual(peter_menu_option(2, ("Choose a first job", "Choose a second job"), 1), 0)
        self.assertEqual(peter_menu_option(3, ("Hunter", "Swordsman", "Back"), 1), 1)
        self.assertEqual(peter_menu_option(12, ("Confirm first-job upgrade",), 1), 0)
        self.assertIsNone(peter_menu_option(30, ("Return",), 1))

    def test_class_book_filter_uses_only_books_the_character_can_learn_now(self):
        books = [
            SimpleNamespace(item_id=10, skill_id=100, advised_class=1, advised_level=1, price=20),
            SimpleNamespace(item_id=11, skill_id=101, advised_class=1, advised_level=1, price=10),
            SimpleNamespace(item_id=12, skill_id=102, advised_class=2, advised_level=1, price=1),
        ]

        class Knowledge:
            def books_for(self, job):
                return books

            def book_usable(self, item_id, job, level, skills):
                return (item_id != 11, "not eligible")

        found = eligible_class_books(Knowledge(), 1, 10, {100: 0}, {12: 1})
        self.assertEqual([book.item_id for book in found], [10])

    def test_career_unlocks_peter_at_level_ten(self):
        career = Career("Test", first_class=1)
        knowledge = SimpleNamespace(chests={}, books_for=lambda _job: [])
        career.update(knowledge, level=9, job=0, bag={}, skills={})
        step = next(s for s in career.steps if s.key == "class_quest")
        self.assertEqual((step.status, step.level), ("next", 10))
        career.update(knowledge, level=10, job=0, bag={}, skills={})
        step = next(s for s in career.steps if s.key == "class_quest")
        self.assertEqual(step.status, "now")
        self.assertIn("Peter", step.why)

    def test_saved_career_plan_migrates_old_level_nine_blocker(self):
        career = Career("Test", first_class=4, steps=[
            Step("class_quest", "Explorer promotion quest", 9,
                 status="blocked", why="class quests are not automated yet")
        ])
        knowledge = SimpleNamespace(chests={}, books_for=lambda _job: [])
        career.update(knowledge, level=10, job=0, bag={}, skills={})
        step = next(s for s in career.steps if s.key == "class_quest")
        self.assertEqual((step.title, step.level, step.status),
                         ("become an Explorer at Peter", 10, "now"))

    def test_class_books_in_bag_are_not_marked_done_until_learned(self):
        book = SimpleNamespace(item_id=3164, name="Concentration", skill_id=66,
                               advised_class=1)

        class Knowledge:
            chests = {}

            def books_for(self, _job):
                return [book]

            def book_usable(self, _item, _job, _level, _skills):
                return True, "ok"

        career = Career("Test", first_class=1)
        career.update(Knowledge(), level=10, job=1, bag={3164: 1}, skills={})
        step = next(s for s in career.steps if s.key == "class_skills")
        self.assertEqual((step.status, step.why), ("now", "read Concentration from the bag"))
        career.update(Knowledge(), level=10, job=1, bag={}, skills={66: 1})
        step = next(s for s in career.steps if s.key == "class_skills")
        self.assertEqual(step.status, "done")

    def test_career_does_not_block_on_books_no_npc_sells(self):
        books = [SimpleNamespace(item_id=3164, name="Concentration", skill_id=66,
                                 advised_class=1, advised_level=1),
                 SimpleNamespace(item_id=9999, name="Unavailable Book", skill_id=67,
                                 advised_class=1, advised_level=1)]

        class Knowledge:
            chests = {}
            sold_skill_books = {3164}

            def books_for(self, _job):
                return books

            def book_usable(self, _item, _job, _level, _skills):
                return True, "ok"

        career = Career("Test", first_class=1)
        career.update(Knowledge(), level=10, job=1, bag={}, skills={66: 1})
        step = next(s for s in career.steps if s.key == "class_skills")
        self.assertEqual((step.status, step.why),
                         ("done", "all currently learnable class books sold by NPCs are learned"))

    def test_trade_page_parser_and_buy_packet_use_server_reported_indices(self):
        conn = object.__new__(TopConnection)
        conn.trade_pages = {}
        npc_id = 77
        page = (_u32(npc_id) + bytes((1,)) + _u32(0) + bytes((1, 2, 2))
                + _u16(3164) + _u16(3160))
        conn._parse_trade_page(_Reader(page))
        self.assertEqual(conn.trade_pages[npc_id], {2: (3164, 3160)})

        conn._entities = {npc_id: SimpleNamespace(kind="npc")}
        conn._bag_known = True
        conn._bag_capacity = 4
        conn._bag = {0: (999, 1), 2: (998, 1)}
        conn.poll = Mock()
        conn._send = Mock()
        self.assertTrue(conn.buy_from_npc(npc_id, 3160, 1))
        command, payload = conn._send.call_args.args
        self.assertEqual(command, CM_REQUEST_TRADE)
        self.assertEqual(payload, _u32(npc_id) + _u16(CM_TRADE_ITEM)
                         + bytes((ROLE_TRADE_BUY, 2, 1, 1, 1)))
        self.assertEqual(TRADE_GOODS, 2)

    def test_manager_status_survives_unknown_hp(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            (data / "state").mkdir()
            (data / "state" / "world.json").write_text(json.dumps({
                "updated": "test", "online": [{"bot": "Bot1", "level": None,
                "hp_pct": None, "activity": None, "party": []}], "parties": [],
            }), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = cmd_status(data, SimpleNamespace(bot=None))
            self.assertEqual(result, 0)
            self.assertIn("Bot1", output.getvalue())
            self.assertIn("lv?", output.getvalue())
            self.assertIn("HP   ?", output.getvalue())


if __name__ == "__main__":
    unittest.main()
