"""Owner 2026-12-11: buy better gear, keep chest gear that rolled better stats, two swords."""
from __future__ import annotations

import random
import unittest
from types import SimpleNamespace

from topbots import gear as G
from topbots.live_items import ItemTable, LiveItem
from topbots.live_progress import LiveProgress, ProgressSettings

BODY = (1, 2, 3, 4)


def sword(i, name, lv, mn, mx, off=True):
    return LiveItem(i, name, 1, level=lv, bodies=BODY, jobs=(1, 8, 9), slots=(9, 6) if off else (9,),
                    base=((34, mn), (35, mx)), lhand=1 if off else 0)


def armor(i, name, lv, defence, slot=2, t=22):
    return LiveItem(i, name, t, level=lv, bodies=BODY, jobs=(-1,), slots=(slot,), base=((36, defence),))


SHORT = sword(1, "Short Sword", 10, 30, 38)
LONG = sword(2, "Long Sword", 20, 56, 70)
FENCING = sword(3, "Fencing Sword", 25, 79, 97)
GREAT = LiveItem(4, "Steel Greatsword", 2, level=20, bodies=BODY, jobs=(1, 8), slots=(9,), need=(9, 6),
                 base=((34, 40), (35, 50)))
BOW = LiveItem(5, "Short Bow", 3, level=10, bodies=BODY, jobs=(2, 12), slots=(6,), need=(9, 6),
               base=((34, 30), (35, 40)))
GUN = LiveItem(6, "Flintlock", 4, level=10, bodies=BODY, jobs=(12,), slots=(9,), need=(9, 6),
               base=((34, 20), (35, 30)))
CHEST_ARMOR = armor(7, "Chest Tunic", 10, 6)
SHOP_ARMOR = armor(8, "Shop Tunic", 15, 9)
ITEMS = ItemTable({r.id: r for r in (SHORT, LONG, FENCING, GREAT, BOW, GUN, CHEST_ARMOR, SHOP_ARMOR)})
JOB_IDS = {"Swordsman": 1, "Hunter": 2, "Herbalist": 5, "Champion": 8, "Crusader": 9, "Sharpshooter": 12}


class ServerLikeConn:
    """Equips the way Cmd_UseEquipItem / Cmd_UnfixItem do."""

    def __init__(self, job, worn=None, bag=(), learned=None, level=30):
        self._me = SimpleNamespace(name="Rin", job=job, level=level, bag_ids={}, stats={})
        self.items = ITEMS
        self.worn = {}          # slot -> (item ID, rolled stats); 9999 marks a two-handed item's other hand
        self.bag = {}           # grid -> (item ID, rolled stats)
        self.learned = dict(learned or {})
        self.log = []
        for slot, (item, rolled) in (worn or {}).items():
            self._wear(slot, item, rolled)
        for item, rolled in bag:
            self._to_bag(item, rolled)

    def _to_bag(self, item, rolled):
        grid = next(g for g in range(48) if g not in self.bag)
        self.bag[grid] = (item, dict(rolled or {}))
        self._me.bag_ids[item] = self._me.bag_ids.get(item, 0) + 1

    def _wear(self, slot, item, rolled):
        self.worn[slot] = (item, dict(rolled or {}))
        for other in ITEMS.get(item).need:
            if other != slot:
                self.worn[other] = (9999, {})

    def _take_off(self, slot):
        held = self.worn.pop(slot, None)
        if held is None:
            return
        if held[0] == 9999:
            other = 9 if slot == 6 else 6
            return self._take_off(other)
        for other, h in list(self.worn.items()):
            if h[0] == 9999:
                del self.worn[other]
        self._to_bag(*held)

    # connection API
    def me(self):
        return self._me

    def skill_levels(self):
        return dict(self.learned)

    def default_skill(self):
        return 25

    def equipped(self):
        return {s: h[0] for s, h in self.worn.items()}

    def worn_attrs(self):
        return {s: dict(h[1]) for s, h in self.worn.items() if h[0] != 9999}

    def bag_entries(self):
        return [(g, i, 1, dict(a)) for g, (i, a) in sorted(self.bag.items())]

    def can_wear(self, item_id):
        return ITEMS.get(item_id).wearable_by(JOB_IDS.get(self._me.job, 0), 1, self._me.level)

    def equip(self, item_id):
        grid = next(g for g, (i, _a) in self.bag.items() if i == item_id)
        return self.equip_grid(grid)

    def equip_grid(self, grid, offhand=False):
        item, rolled = self.bag.pop(grid)
        self._me.bag_ids[item] -= 1
        rec = ITEMS.get(item)
        if offhand:
            assert rec.type == 1 and 6 in rec.slots
            slot = 6
        else:
            slot = next((s for s in rec.slots if s not in self.worn), rec.slots[0])
        for s in set(rec.need) | {slot}:
            self._take_off(s)
        self._wear(slot, item, rolled)
        self.log.append(("equip", rec.name, slot))
        return True

    def unequip(self, slot):
        self.log.append(("off", slot))
        self._take_off(slot)
        return True


def run(conn, build=None, seconds=400):
    p = LiveProgress(conn, ProgressSettings(gear_delay_min=1, gear_delay_max=2), rng=random.Random(3))
    if build:
        p.fixed_build = build
    for t in range(seconds):
        p._gear(float(t))
    return p


def names(conn):
    return {s: ITEMS.get(h[0]).name for s, h in conn.worn.items() if h[0] != 9999}


class ChestGearKeepsItsPlace(unittest.TestCase):
    def test_a_better_rolled_chest_item_is_not_replaced_by_a_higher_level_shop_item(self):
        conn = ServerLikeConn("Champion", worn={2: (7, {36: 20})}, bag=[(8, {})])   # rolled DEF 20 vs 9
        run(conn, build="Champion (tank)")
        self.assertEqual(names(conn)[2], "Chest Tunic")

    def test_a_shop_item_that_really_is_better_goes_on(self):
        conn = ServerLikeConn("Champion", worn={2: (7, {})}, bag=[(8, {})])          # DEF 6 vs 9
        run(conn, build="Champion (tank)")
        self.assertEqual(names(conn)[2], "Shop Tunic")

    def test_of_two_copies_the_better_roll_is_worn(self):
        conn = ServerLikeConn("Champion", bag=[(8, {36: 10}), (8, {36: 14})])
        run(conn, build="Champion (tank)")
        self.assertEqual(conn.worn[2], (8, {36: 14}))


class TwoSwords(unittest.TestCase):
    def test_a_crusader_puts_a_second_sword_in_its_other_hand(self):
        conn = ServerLikeConn("Crusader", worn={9: (2, {})}, bag=[(1, {})])
        run(conn, build="Crusader")
        self.assertEqual(names(conn), {9: "Long Sword", 6: "Short Sword"})

    def test_a_better_sword_goes_in_the_main_hand_and_the_old_one_moves_over(self):
        conn = ServerLikeConn("Crusader", worn={9: (1, {})}, bag=[(3, {})])
        run(conn, build="Crusader")
        self.assertEqual(names(conn), {9: "Fencing Sword", 6: "Short Sword"})

    def test_the_better_sword_ends_in_the_main_hand(self):
        conn = ServerLikeConn("Crusader", worn={9: (1, {}), 6: (3, {})})
        run(conn, build="Crusader")
        self.assertEqual(names(conn), {9: "Fencing Sword", 6: "Short Sword"})

    def test_three_swords_keep_the_best_two(self):
        conn = ServerLikeConn("Crusader", worn={9: (1, {}), 6: (2, {})}, bag=[(3, {})])
        run(conn, build="Crusader")
        self.assertEqual(names(conn), {9: "Fencing Sword", 6: "Long Sword"})

    def test_a_swordsman_heading_for_crusader_holds_two_swords_too(self):
        conn = ServerLikeConn("Swordsman", worn={9: (2, {})}, bag=[(1, {})])
        run(conn, build="Crusader")
        self.assertEqual(set(names(conn)), {9, 6})

    def test_a_sword_that_cannot_go_in_the_off_hand_stays_in_the_bag(self):
        right_only = sword(9, "Broadsword", 10, 40, 50, off=False)
        ITEMS.items[9] = right_only
        try:
            conn = ServerLikeConn("Crusader", worn={9: (3, {})}, bag=[(9, {})])
            run(conn, build="Crusader")
            self.assertNotIn(6, conn.worn)
        finally:
            del ITEMS.items[9]


class RightWeaponForTheClass(unittest.TestCase):
    def test_a_champion_switches_from_a_sword_to_a_greatsword(self):
        conn = ServerLikeConn("Champion", worn={9: (3, {})}, bag=[(4, {})])      # weaker but needed
        run(conn, build="Champion (damage)")
        self.assertEqual(names(conn), {9: "Steel Greatsword"})
        self.assertEqual(conn.worn[6][0], 9999)                                   # both hands

    def test_a_champion_does_not_hold_two_swords(self):
        conn = ServerLikeConn("Swordsman", worn={9: (2, {})}, bag=[(1, {})])
        run(conn, build="Champion (damage)")
        self.assertNotIn(6, conn.worn)

    def test_a_sharpshooter_moves_to_a_gun_once_it_has_firegun_mastery(self):
        conn = ServerLikeConn("Sharpshooter", worn={6: (5, {})}, bag=[(6, {})])
        run(conn, build="Sharpshooter")
        self.assertEqual(names(conn), {6: "Short Bow"})                          # bow skills first
        conn.learned[G.FIREGUN_MASTERY] = 1
        run(conn, build="Sharpshooter")
        self.assertEqual(names(conn), {9: "Flintlock"})


    def test_a_healer_puts_the_newbie_sword_away_for_a_staff(self):
        # Owner video 2026-12-11: Cleric06 (Lv 32) still held the Newbie Sword with a Wooden
        # Stave and a Wooden Stick in its bag. Spiritual Bolt needs a staff (skillinfo 1,9).
        newbie = LiveItem(20, "Newbie Sword", 1, level=7, bodies=(), jobs=(-1,), slots=(9,), need=(9, 6),
                          base=((34, 29), (35, 33)))
        stave = LiveItem(21, "Wooden Stave", 9, level=15, bodies=BODY, jobs=(5, 13, 14), slots=(9,),
                         need=(9, 6), base=((30, 1), (34, 65), (35, 81)))
        stick = LiveItem(22, "Wooden Stick", 9, level=20, bodies=BODY, jobs=(5, 13, 14), slots=(9,),
                         need=(9, 6), base=((30, 2), (34, 84), (35, 104)))
        ITEMS.items.update({20: newbie, 21: stave, 22: stick})
        try:
            conn = ServerLikeConn("Herbalist", worn={9: (20, {})}, bag=[(21, {}), (22, {})], level=32)
            run(conn, build="Cleric")
            self.assertEqual(names(conn), {9: "Wooden Stick"})
            self.assertEqual(conn.worn[6][0], 9999)
        finally:
            for i in (20, 21, 22):
                del ITEMS.items[i]


class Scores(unittest.TestCase):
    def test_build_stats_count_for_more_than_other_stats(self):
        crus = G.GearProfile("Crusader", "Crusader", {"str": 4, "agi": 1})
        self.assertGreater(crus.score({G.STR: 5}), crus.score({G.SPR: 5}))
        cleric = G.GearProfile("Cleric", "Cleric", {"spr": 1})
        self.assertGreater(cleric.score({G.SPR: 5}), cleric.score({G.STR: 5}))
        self.assertGreater(crus.score({G.MNATK: 20, G.MXATK: 20}), cleric.score({G.MNATK: 20, G.MXATK: 20}))

    def test_shop_stats_are_the_range_minimums(self):
        self.assertEqual(G.shop_stats(LONG), {34: 56, 35: 70})
        self.assertEqual(G.item_stats(LONG, {34: 66}), {34: 66, 35: 70})

    def test_off_hand_share_follows_dual_sword_mastery(self):
        self.assertEqual(G.offhand_share({}), 0.0)
        self.assertAlmostEqual(G.offhand_share({G.DUAL_SWORD_MASTERY: 2}), 0.16)


if __name__ == "__main__":
    unittest.main()


class _Catalog:
    def __init__(self, stock):
        self.stock = stock

    def shop_stock(self, script):
        return self.stock.get(script, ())

    def npcs_for_map(self, _map):
        return [SimpleNamespace(dialog_script=s, name=s, x=0, y=0) for s in self.stock]


def shopper_for(conn, build, stock, gold=1_000_000, keep=()):
    from topbots.live_shopper import LiveShopper
    conn._me.gold = gold
    conn.world_catalog = _Catalog(stock)
    conn.owner_rules = SimpleNamespace(keep=lambda item: item in keep)
    p = LiveProgress(conn, ProgressSettings())
    p.fixed_build = build
    return LiveShopper(conn, build=lambda: build, progress=lambda: p, log=lambda *_a: None)


class BuyingGear(unittest.TestCase):
    def test_a_better_shop_piece_is_bought_and_a_better_chest_piece_is_not_replaced(self):
        conn = ServerLikeConn("Champion", worn={2: (7, {})})                     # DEF 6
        shop = shopper_for(conn, "Champion (tank)", {"bt_npcsale001": (8,)})     # DEF 9
        self.assertIn(("bt_npcsale001", 8), shop.gear_wants(conn.me()))
        conn = ServerLikeConn("Champion", worn={2: (7, {36: 20})})               # rolled DEF 20
        shop = shopper_for(conn, "Champion (tank)", {"bt_npcsale001": (8,)})
        self.assertEqual(shop.gear_wants(conn.me()), [])

    def test_gear_already_in_the_bag_is_not_bought_again(self):
        conn = ServerLikeConn("Champion", worn={2: (7, {})}, bag=[(8, {})])
        shop = shopper_for(conn, "Champion (tank)", {"bt_npcsale001": (8,)})
        self.assertEqual(shop.gear_wants(conn.me()), [])

    def test_a_champion_buys_a_greatsword_and_a_crusader_a_second_sword(self):
        conn = ServerLikeConn("Champion", worn={9: (3, {})})
        shop = shopper_for(conn, "Champion (damage)", {"r_trade01": (1, 2, 4)})
        self.assertEqual(shop.gear_wants(conn.me()), [("r_trade01", 4)])
        conn = ServerLikeConn("Crusader", worn={9: (3, {})})
        shop = shopper_for(conn, "Crusader", {"r_trade01": (1, 2)})
        self.assertEqual(shop.gear_wants(conn.me()), [("r_trade01", 2)])           # the better spare

    def test_no_gear_is_bought_into_the_vial_money(self):
        conn = ServerLikeConn("Champion", worn={2: (7, {})})
        shop = shopper_for(conn, "Champion (tank)", {"bt_npcsale001": (8,)}, gold=15_000)
        self.assertEqual(shop.gear_wants(conn.me()), [])


class SellingOutgrownGear(unittest.TestCase):
    def test_only_wearable_gear_that_scores_below_what_is_worn_is_sold(self):
        future = armor(10, "Lv40 Tunic", 40, 30)
        ITEMS.items[10] = future
        try:
            conn = ServerLikeConn("Champion", level=20, worn={2: (8, {}), 9: (4, {})},
                                  bag=[(7, {}), (10, {}), (1, {})])
            shop = shopper_for(conn, "Champion (tank)", {})
            sold = {item for _g, item, _n in shop.outgrown(conn.me())}
            self.assertEqual(sold, {7})          # not the Lv40 tunic (can't wear yet), not the sword
        finally:
            del ITEMS.items[10]

    def test_the_owners_keep_items_and_a_crusaders_second_sword_are_kept(self):
        conn = ServerLikeConn("Champion", worn={2: (8, {})}, bag=[(7, {})])
        shop = shopper_for(conn, "Champion (tank)", {}, keep=(7,))
        self.assertEqual(shop.outgrown(conn.me()), [])
        conn = ServerLikeConn("Crusader", worn={9: (3, {})}, bag=[(1, {})])
        shop = shopper_for(conn, "Crusader", {})
        self.assertEqual(shop.outgrown(conn.me()), [])                          # still to go on
        conn = ServerLikeConn("Crusader", worn={9: (3, {}), 6: (2, {})}, bag=[(1, {})])
        shop = shopper_for(conn, "Crusader", {})
        self.assertEqual([i for _g, i, _n in shop.outgrown(conn.me())], [1])     # a third, worse sword


class ReadingRolledStats(unittest.TestCase):
    def test_instance_attributes_are_read_signed_and_stop_at_id_zero(self):
        import struct
        from topbots.adapter_top import _Reader, _read_inst_attrs
        pairs = [(34, 66), (26, 0xFFFE), (0, 0), (29, 9), (0, 0)]     # STR -2; CON after the end is junk
        r = _Reader(b"".join(struct.pack(">HH", a, v) for a, v in pairs))
        self.assertEqual(_read_inst_attrs(r), {34: 66, 26: -2})
        self.assertEqual(r.pos, 20)                                     # all five pairs consumed


class ArmFirst(unittest.TestCase):
    """Owner 2026-12-11: new characters went to fight the minute they spawned, the Newbie Knife
    still in the bag, and died. Putting on a weapon or armor where nothing is worn comes first,
    within a couple of seconds, even in a fight."""

    def _items(self):
        knife = LiveItem(30, "Newbie Knife", 1, level=1, bodies=(), jobs=(-1,), slots=(9,), base=((34, 5), (35, 7)))
        vest = LiveItem(31, "Newbie Vest", 22, level=1, bodies=(), jobs=(-1,), slots=(2,), base=((36, 1),))
        ITEMS.items.update({30: knife, 31: vest})

    def tearDown(self):
        for i in (30, 31):
            ITEMS.items.pop(i, None)

    def test_a_fresh_newbie_arms_itself_in_a_fight(self):
        self._items()
        conn = ServerLikeConn("Newbie", bag=[(30, {}), (31, {})], level=1)
        p = LiveProgress(conn, ProgressSettings(), rng=random.Random(1))
        for t in range(8):
            p.act(float(t), busy=True)
        self.assertEqual(names(conn), {9: "Newbie Knife", 2: "Newbie Vest"})

    def test_nothing_urgent_once_armed(self):
        self._items()
        conn = ServerLikeConn("Newbie", worn={9: (30, {}), 2: (31, {})}, level=1)
        p = LiveProgress(conn, ProgressSettings(), rng=random.Random(1))
        self.assertFalse(p.needs_gear_now())
        self.assertIsNone(p.act(0.0, busy=True))
