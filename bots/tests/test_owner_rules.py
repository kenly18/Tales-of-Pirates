"""The owner teaches item rules in the Control Room; every character follows them live."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

from control_room_data import read_item_rules, set_item_rule  # noqa: E402
from topbots.live_items import ItemTable, LiveAppraiser  # noqa: E402
from topbots.owner_rules import OwnerRules  # noqa: E402
import test_cake_restock as shop  # noqa: E402
from test_cake_restock import _item, _run  # noqa: E402
from topbots.live_cake_buyer import LiveCakeBuyer  # noqa: E402


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class RulesFile(unittest.TestCase):
    def test_saved_rules_reach_a_running_character_without_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            data, clock = Path(folder), Clock()
            rules = OwnerRules(data, clock=clock)
            self.assertIsNone(rules.item_rule(1705))
            set_item_rule(data, 1705, "Octopus Ink", "junk", "drops everywhere, worth 36 gold", "Kenly")
            self.assertIsNone(rules.item_rule(1705), "re-read at most every 30 s")
            clock.t = 31
            self.assertEqual(rules.item_rule(1705), "junk")
            set_item_rule(data, 1705, "Octopus Ink", None, "", "Kenly")
            clock.t = 62
            self.assertIsNone(rules.item_rule(1705))

    def test_a_broken_file_keeps_the_last_good_rules(self):
        with tempfile.TemporaryDirectory() as folder:
            data, clock = Path(folder), Clock()
            set_item_rule(data, 444, "Tier 1 Promotion Manual", "keep", "needed later", "Kenly")
            rules = OwnerRules(data, clock=clock)
            self.assertEqual(rules.item_rule(444), "keep")
            (data / "owner-rules" / "items.json").write_text("{half", encoding="utf-8")
            clock.t = 31
            self.assertEqual(rules.item_rule(444), "keep")

    def test_every_rule_is_also_a_lesson_for_the_ai_reviewers(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            set_item_rule(data, 1705, "Octopus Ink", "junk", "worthless", "Kenly")
            lesson = json.loads((data / "owner-feedback" / "_item_rules.jsonl").read_text().splitlines()[0])
            self.assertEqual((lesson["item"], lesson["rule"], lesson["why"], lesson["status"]),
                             (1705, "junk", "worthless", "new"))
            self.assertEqual(read_item_rules(data)[1705]["name"], "Octopus Ink")
            with self.assertRaises(ValueError):
                set_item_rule(data, 1705, "Octopus Ink", "burn", "", "Kenly")


class FixedRules:
    def __init__(self, rules):
        self.rules = rules

    def item_rule(self, item_id):
        return self.rules.get(item_id)


class SellingFollowsTheOwner(unittest.TestCase):
    """The shop of the selling tests; only the owner's rules differ."""
    _conn = shop.SellingJunk._conn

    def test_junk_sells_even_a_name_that_is_normally_kept_and_keep_blocks_a_sale(self):
        conn = self._conn(cakes=20, bag={0: (444, 1), 1: (4396, 9), 2: (4422, 2)})
        conn.items.items[444] = _item(444, "Tier 1 Promotion Manual", price=320)
        conn.owner_rules = FixedRules({444: "junk", 4422: "keep"})
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertEqual(sorted(g for g, _n in conn.sales), [0, 1])
        self.assertIn(2, conn.slots, "the owner said always keep it")

    def test_discarding_follows_the_rules_too(self):
        table = ItemTable({1: _item(1, "Octopus Ink", price=36), 2: _item(2, "Kept Thing", price=1),
                           3: _item(3, "Bound Junk", price=1, deletable=False)})
        policy = LiveAppraiser(table)
        policy.owner_rules = FixedRules({1: "junk", 2: "keep", 3: "junk"})
        self.assertTrue(policy.safe_to_discard(1), "owner junk may be dropped when the bag is full")
        self.assertFalse(policy.safe_to_discard(2))
        self.assertFalse(policy.safe_to_discard(3), "the server's own 'can't delete' still wins")


if __name__ == "__main__":
    unittest.main()
