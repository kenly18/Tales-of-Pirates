"""PR #38 (ChatGPT, owner request 2026-12-12): at level 50 the class's Evanescence chest and
level-50 jewelry from Lamon, one matching Virgo look from the character's Apparel Seller and a
class weapon look from the Weapons Seller, without duplicates; Dark Swamp gem advice at 55.

Claude's review fixes, tested here:
* the apparel sellers keep their stock in Lua tables walked by loops, which the shop catalog
  didn't read, so none of the looks were ever asked for;
* an appearance item has the same item type as real gear but only fits the look slots (19+):
  it was "outgrown gear" to sell at the next gear vendor (then free to buy again), and could be
  picked as a weapon or armor;
* the class chest is bought once: after its gear is outgrown and sold, it isn't bought again.
IDs are the Go-Live server's (NpcScript01.lua r_talk221, NpcScript08.lua, ItemInfo.txt).
"""
from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from topbots import gear as G
from topbots.career import Career
from topbots.game_knowledge import planning_guide_context
from topbots.live_catalog import LiveWorldCatalog
from topbots.live_items import ItemTable, LiveItem
from topbots.live_progress import LiveProgress, ProgressSettings
from topbots.live_shopper import (APPAREL_VENDOR_BY_BODY, LAMON, WEAPONS_APPAREL_VENDOR, LiveShopper)

VIRGO_ROBE = LiveItem(8537, "Lance Virgo Robe", 22, bodies=(1,), jobs=(-1,), slots=(21,))
GUN_LOOK = LiveItem(5095, "Battle Gun Apparel", 4, bodies=(1, 2, 3, 4), jobs=(-1,), slots=(27,))
REAL_GUN = LiveItem(1400, "Gun", 4, level=10, bodies=(1, 2, 3, 4), jobs=(2, 12), slots=(9,))
RING = LiveItem(346, "Eye of Lightning", 26, level=50, jobs=(-1,), slots=(7, 8))

NPC_SCRIPT = """
local go_live_vendor_stock = {
    lance_equip = {
        8536, 8537, 8538,
        8539
    },
    lance_other = { 5426 },
    weapons = { 5087, 5095 }
}

local function go_live_lance_apparel()
    Talk(1, "Lance: Apparel for your class. Everything is free.")
    InitTrade()
    for _, id in ipairs(go_live_vendor_stock.lance_equip) do Defence(id) end
    for _, id in ipairs(go_live_vendor_stock.lance_other) do Other(id) end
end

local function go_live_weapons_apparel()
    InitTrade()
    for _, id in ipairs(go_live_vendor_stock.weapons) do Weapon(id) end
end

function gl_lance_shop() go_live_lance_apparel() end
function gl_weap_shop() go_live_weapons_apparel() end

function r_talk221()
\tTalk(1, "Lamon")
\tInitTrade()
\tOther(3412)
\tOther(346)
\tOther(462)
end
"""


def _catalog():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "script" / "MisScript").mkdir(parents=True)
    (tmp / "script" / "MisScript" / "NpcScript08.lua").write_text(NPC_SCRIPT, encoding="cp1252")
    cat = LiveWorldCatalog.__new__(LiveWorldCatalog)
    cat.resource_dir = tmp
    return cat


class TheCatalogReadsTheApparelSellers(unittest.TestCase):
    def test_table_stock_behind_a_one_line_npc_function(self):
        cat = _catalog()
        self.assertEqual(cat.shop_stock("gl_lance_shop"), (8536, 8537, 8538, 8539, 5426))
        self.assertEqual(cat.shop_stock("gl_weap_shop"), (5087, 5095))
        self.assertEqual(cat.shop_stock("r_talk221"), (3412, 346, 462))     # plain lines as before


class ApparelIsNotGear(unittest.TestCase):
    def test_look_slots_only(self):
        self.assertTrue(G.is_apparel(VIRGO_ROBE))
        self.assertTrue(G.is_apparel(GUN_LOOK))
        self.assertFalse(G.is_apparel(REAL_GUN))
        self.assertFalse(G.is_apparel(RING))

    def test_never_put_on_as_a_weapon_or_armor(self):
        conn = SimpleNamespace(
            me=lambda: SimpleNamespace(name="Shot", job="Sharpshooter", level=50, bag_ids={5095: 1, 8537: 1}),
            items=ItemTable({i.id: i for i in (VIRGO_ROBE, GUN_LOOK, REAL_GUN, RING)}),
            equipped=lambda: {}, can_wear=lambda i: True, skill_levels=lambda: {}, job_id=lambda: 12,
            bag_slots=lambda: {0: (5095, 1), 1: (8537, 1)})
        p = LiveProgress(conn, ProgressSettings(), rng=random.Random(1))
        self.assertFalse(p.needs_gear_now())          # bare hands, but a gun look is no weapon


class _Conn:
    def __init__(self, level=50, job="Sharpshooter", body=1, bag=None, worn=None, free=20):
        self.me_ = SimpleNamespace(name="Shot", level=level, job=job, bag_ids=dict(bag or {}), bag_known=True,
                                   dead=False, gold=100_000, x=0, y=0, bag_free=lambda: free)
        self.worn = dict(worn or {})
        self.body_ = body
        self.world_catalog = SimpleNamespace(shop_stock=lambda s: {
            LAMON: (3410, 3411, 3412, 3413, 3414, 3415, 346, 462),
            APPAREL_VENDOR_BY_BODY[1]: (8536, 8537, 8538, 8539),
            WEAPONS_APPAREL_VENDOR: (5087, 5088, 5089, 5090, 5091, 5095)}.get(s, ()))
        names = {8536: "Lance Virgo Helm", 8537: "Lance Virgo Robe", 8538: "Lance Virgo Gloves",
                 8539: "Lance Virgo Shoes"}
        types = {8536: 20, 8537: 22, 8538: 23, 8539: 24, 5095: 4, 5087: 1, 5090: 2, 5091: 9, 5089: 7}
        self.items = SimpleNamespace(get=lambda i: SimpleNamespace(type=types.get(i, 31), name=names.get(i, str(i))))
        self.used = []

    def me(self):
        return self.me_

    def equipped(self):
        return dict(self.worn)

    def body(self):
        return self.body_

    def can_wear(self, item):
        return True

    def use_item(self, item):
        self.used.append(item)
        self.me_.bag_ids[item] -= 1
        return True


def _shopper(conn, career=None):
    return LiveShopper(conn, build=lambda: "Sharpshooter", knowledge=None, career=career or Career(name="Shot"),
                       log=lambda *a: None)


class TheClassChest(unittest.TestCase):
    def test_bought_at_level_50_not_before(self):
        self.assertEqual(_shopper(_Conn(level=50)).level50_wants(_Conn(level=50).me()), [(LAMON, 3412)])
        conn = _Conn(level=49)
        self.assertEqual(_shopper(conn).level50_wants(conn.me()), [])

    def test_not_with_too_little_room_for_its_four_pieces(self):
        conn = _Conn(free=4)
        self.assertEqual(_shopper(conn).level50_wants(conn.me()), [])

    def test_opened_once_and_never_bought_again(self):
        conn = _Conn(bag={3412: 1})
        career = Career(name="Shot")
        shopper = _shopper(conn, career)
        self.assertTrue(shopper._open_level50_chest(10.0, conn.me()))
        self.assertEqual(conn.used, [3412])
        self.assertTrue(shopper._open_level50_chest(11.0, conn.me()))   # sees it gone
        self.assertEqual(career.class_chest_opened, 3412)
        self.assertEqual(shopper.level50_wants(conn.me()), [])         # its gear sold later: no new chest


class TheLooks(unittest.TestCase):
    def test_one_virgo_set_for_the_body_and_the_class_weapon_look(self):
        conn = _Conn()
        want = _shopper(conn).appearance_wants(conn.me())
        self.assertEqual(want, [(APPAREL_VENDOR_BY_BODY[1], i) for i in (8536, 8537, 8538, 8539)]
                         + [(WEAPONS_APPAREL_VENDOR, 5095)])

    def test_nothing_twice(self):
        conn = _Conn(bag={8536: 1, 8537: 1, 8538: 1, 8539: 1, 5095: 1})
        self.assertEqual(_shopper(conn).appearance_wants(conn.me()), [])


class TheGemAdvice(unittest.TestCase):
    def test_only_at_55_in_dark_swamp(self):
        focus = planning_guide_context("Cleric", "darkswamp", 55)["current_character_focus"]
        self.assertIn("Staff", focus["dark_swamp_gemming"]["slots"])
        self.assertIn("level_50_equipment_preparation", focus)
        self.assertNotIn("dark_swamp_gemming", planning_guide_context("Cleric", "garner", 55)["current_character_focus"])
        self.assertNotIn("level_50_equipment_preparation",
                         planning_guide_context("Cleric", "garner", 45)["current_character_focus"])


if __name__ == "__main__":
    unittest.main()
