"""Owner 2026-12-11: "you said some has full inventory, why, if they aren't picking items up, is it
items from the chest that they are supposed to delete if they won't use them".

Live run 2026-12-11: bags at 20-23 of 24 with no pickups at all. The newbie chests (ItemEffect.lua
NewbieChest) had filled them: Manuals (text only), fireworks, ten Tickets to Shaitan and ten to
Icicle, a Charmed Berry, and Newbie/Novice starter gear. The trash rules protected all of it, so
the Researching Chest (6 free slots) waited from level 20 to 35 and the later chests' class gear
never came. Owner: "yes this is trash, but keep the null exp stone as they will need it later".
"""
from __future__ import annotations

import unittest
from types import MethodType, SimpleNamespace

from topbots.live_character import LiveCharacter
from topbots.live_items import CHEST_LEFTOVERS, STARTER_GEAR, ItemTable, LiveAppraiser, LiveItem


def _item(i, name, type_=41, price=320, slots=(), deletable=True):
    return LiveItem(id=i, name=name, type=type_, tradable=True, pickable=True, stack=99, price=price,
                    level=0, deletable=deletable, slots=slots)


TABLE = ItemTable({
    8: _item(8, "Newbie Knife", 1, 27, slots=(9,)),
    289: _item(289, "Newbie Vest", 22, 65, slots=(2,)),
    465: _item(465, "Newbie Gloves", 23, 60, slots=(3,)),
    4308: _item(4308, "Novice Shirt", 22, 150, slots=(2,)),
    444: _item(444, "Tier 1 Promotion Manual"),
    445: _item(445, "Ticket Manual"),
    446: _item(446, "Emoticon Manual"),
    9621: _item(9621, "Null Experience Stone", 36, 0),
    4264: _item(4264, "Sunny Emote", 31, 1),
    3351: _item(3351, "Royal Salute A", 31, 1),
    4602: _item(4602, "Ticket to Argent", 36, 500),
    4603: _item(4603, "Ticket to Shaitan", 36, 500),
    4604: _item(4604, "Ticket to Icicle", 36, 500),
    3099: _item(3099, "SP Holy Water", 31, 1600),
    3848: _item(3848, "Constitution Recovery Vial", 31, 180),
    104: _item(104, "Wooden Stave", 9, 300, slots=(9,)),
    439: _item(439, "Researching Chest", 31, 0),
})
HERBALIST = 5
# Cleric06 at level 34 (state file, 2026-12-11), 21 of 24 slots
CLERIC06_BAG = {0: (104, 1), 1: (8, 1), 2: (289, 1), 3: (3848, 1), 4: (9621, 1), 5: (444, 1),
                9: (3099, 80), 10: (4308, 1), 13: (4603, 10), 14: (4604, 10), 15: (445, 1),
                16: (4602, 1), 17: (439, 1), 18: (4264, 1), 19: (3351, 1), 22: (446, 1)}
WORN = {1, 2, 4, 6, 9, 16}


class WhatGoes(unittest.TestCase):
    def setUp(self):
        self.policy = LiveAppraiser(TABLE)

    def test_chest_leftovers_go_and_supplies_stay(self):
        for item in (444, 445, 446, 4264, 3351, 4603, 4604):
            self.assertTrue(self.policy.safe_to_discard(item, HERBALIST), item)
        for item in (4602, 3099, 3848, 104, 439):            # Argent ticket, potions, staff, chest
            self.assertFalse(self.policy.safe_to_discard(item, HERBALIST), item)

    def test_the_null_experience_stone_is_kept_even_in_a_full_bag(self):
        self.assertFalse(self.policy.safe_to_discard(9621, HERBALIST))
        self.assertIsNone(self.policy.leftover_candidate({4: (9621, 1)}, HERBALIST, worn_slots=WORN))
        self.assertIsNone(self.policy.discard_candidate({4: (9621, 1)}, job=HERBALIST))
        self.policy.owner_rules = SimpleNamespace(item_rule=lambda i: None)
        self.assertFalse(self.policy.safe_to_discard(9621, HERBALIST))

    def test_starter_gear_goes_only_after_the_class(self):
        self.assertTrue(self.policy.safe_to_discard(8, HERBALIST))
        self.assertFalse(self.policy.safe_to_discard(8, 0))     # a Newbie still fights with it
        self.assertFalse(self.policy.safe_to_discard(8))

    def test_a_starter_piece_stays_when_nothing_else_is_worn_there(self):
        bag = {0: (465, 1)}                                     # Newbie Gloves, no gloves worn
        self.assertIsNone(self.policy.leftover_candidate(bag, HERBALIST, worn_slots=WORN))
        self.assertEqual(self.policy.leftover_candidate(bag, HERBALIST, worn_slots=WORN | {3})[1], 465)

    def test_what_the_owner_keeps_is_never_trashed(self):
        self.policy.owner_rules = SimpleNamespace(item_rule=lambda i: "keep" if i == 4603 else None)
        self.assertFalse(self.policy.safe_to_discard(4603, HERBALIST))

    def test_cleric06s_bag_clears_enough_for_the_researching_chest(self):
        bag = dict(CLERIC06_BAG)
        gone = []
        while (c := self.policy.leftover_candidate(bag, HERBALIST, worn_slots=WORN)) is not None:
            gone.append(c[3])
            del bag[c[0]]
        self.assertGreaterEqual(24 - len(bag), 6, gone)        # the Researching Chest needs 6
        self.assertNotIn("Ticket to Argent", gone)
        self.assertNotIn("Null Experience Stone", gone)
        self.assertIn((9621, 1), bag.values())
        self.assertTrue(set(CHEST_LEFTOVERS) and set(STARTER_GEAR))


class _Bag:
    def __init__(self, leftovers):
        self.leftovers = list(leftovers)
        self.me_ = SimpleNamespace(bag_known=True, bag_free=lambda: 10)
        self.trashed = []

    def me(self):
        return self.me_

    def discard_one_leftover(self):
        if not self.leftovers:
            return False, None
        name = self.leftovers.pop(0)
        self.trashed.append(name)
        return True, name

    def discard_one_safe_stack(self):
        return False, None


class TheyGoWithoutWaitingForAFullBag(unittest.TestCase):
    def _ch(self, conn):
        events = []
        ch = SimpleNamespace(conn=conn, next_trash=0.0, next_leftover=0.0,
                             _event=lambda kind, **f: events.append((kind, f)))
        ch._trash_settled = MethodType(LiveCharacter._trash_settled, ch)
        ch._trash_sent = MethodType(LiveCharacter._trash_sent, ch)
        return ch, events

    def test_leftovers_go_one_at_a_time_out_of_a_fight(self):
        conn = _Bag(["Ticket Manual", "Sunny Emote"])
        ch, events = self._ch(conn)
        self.assertFalse(LiveCharacter._trash_junk(ch, 0.0, busy=True))      # never in a fight
        self.assertTrue(LiveCharacter._trash_junk(ch, 0.0, busy=False))
        self.assertFalse(LiveCharacter._trash_junk(ch, 1.0, busy=False))     # a moment apart
        self.assertTrue(LiveCharacter._trash_junk(ch, 2.5, busy=False))
        self.assertEqual(conn.trashed, ["Ticket Manual", "Sunny Emote"])
        self.assertEqual(events[0][1]["why"], "chest leftover")
        self.assertFalse(LiveCharacter._trash_junk(ch, 5.0, busy=False))     # none left, bag has room


if __name__ == "__main__":
    unittest.main()
