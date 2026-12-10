"""Review tests for PR #16 (Claude, 2026-12-04): cake-only restock, safe bag cleanup, the shop
page parser, the hurt watchdog under damage, and the invite re-check.

Run with:  python3 -m unittest tests.test_cake_restock   (from the bots folder)
Small fakes only; no GateServer and no `cryptography` needed, except the packet tests, which skip.
"""
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.live_cake_buyer import CAKE_ID, CAKE_TARGET, LiveCakeBuyer  # noqa: E402
from topbots.live_items import ItemTable, LiveAppraiser, LiveItem  # noqa: E402
from topbots.live_party import HURT_STEP_AWAY_AFTER, HURT_TO_TOWN_AFTER, PartyMember, _State  # noqa: E402

VENDOR = SimpleNamespace(name="Physician - Ditto", dialog_script="r_talk03", x=223000, y=277000)
GARNER = "garner"


def _item(item_id, name, price=2, type_=41, deletable=True, stack=10):
    return LiveItem(id=item_id, name=name, type=type_, tradable=True, pickable=True, stack=stack,
                    price=price, level=0, deletable=deletable)


class FakeMe:
    def __init__(self, cakes=0, gold=500, free=5, x=190000.0, y=290000.0):
        self.bag_ids = {CAKE_ID: cakes} if cakes else {}
        self.gold, self.free, self.x, self.y = gold, free, x, y
        self.name, self.bag_known, self.level = "Bot9Blade", True, 12
        self.hp, self.max_hp, self.dead = 100, 200, False

    def bag_free(self):
        return self.free

    def hp_pct(self):
        return 100.0 * self.hp / self.max_hp


class FakeShopConn:
    """Enough of TopConnection for the buyer; the 'server' answers every request."""

    def __init__(self, me, junk=None, vendor_visible=True, offers_cakes=True, buy_works=True,
                 cleanup_immediate=False):
        self.me_, self.map_name = me, GARNER
        self.world_catalog = SimpleNamespace(npcs_for_map=lambda m: (VENDOR,) if m == GARNER else ())
        self.items = ItemTable({CAKE_ID: _item(CAKE_ID, "Ditto Cake", price=1, type_=31, stack=50)})
        self.dialogues, self.trade_pages = [], {}
        self.moves, self.sent, self.deleted = [], [], []
        self.junk = junk                       # (grid, item_id, count, name) the policy would offer
        self.vendor_visible, self.offers_cakes, self.buy_works = vendor_visible, offers_cakes, buy_works
        self.cleanup_immediate = cleanup_immediate
        self.slots, self.pending = {}, None

    def me(self):
        if self.pending is not None:                  # the server's answer arrives a few polls later
            self.pending -= 1
            if self.pending <= 0:
                self.me_.free += 1
                self.pending = None
        return self.me_

    def nearby(self, radius):
        if not self.vendor_visible:
            return []
        return [SimpleNamespace(kind="npc", id=77, name=VENDOR.name, x=VENDOR.x, y=VENDOR.y)]

    def walkable(self, x, y):
        return True

    def move_to(self, x, y):
        self.moves.append((x, y))
        self.me_.x, self.me_.y = x, y          # teleports: walking is not what is under test
        return True

    def bag_slots(self):
        return dict(self.slots)

    def discard_one_safe_stack(self):
        if self.junk is None:
            return False, None
        grid, item_id, _count, name = self.junk
        self.deleted.append(grid)
        if self.cleanup_immediate:
            self.me_.free += 1                       # inventory packet arrived before the next poll
        else:
            self.pending = 3
        return True, name

    def request_talk(self, npc_id):
        self.sent.append(("talk", npc_id))
        self.dialogues.append(SimpleNamespace(npc_id=npc_id, page=1, text="hi", options=("Trade", "Leave")))

    def select_talk_option(self, npc_id, page, index):
        self.sent.append(("option", index))
        if self.offers_cakes:
            self.trade_pages[npc_id] = {2: (CAKE_ID,)}

    def buy_from_npc(self, npc_id, item_id, count):
        self.sent.append(("buy", item_id, count))
        if self.buy_works:
            self.me_.bag_ids[CAKE_ID] = self.me_.bag_ids.get(CAKE_ID, 0) + count
        return True


def _run(buyer, start=0.0, seconds=200.0, **kw):
    t, results = start, []
    while t < start + seconds:
        results.append(buyer.step(t, **kw))
        t += 1.0
    return results


class CakeBuyer(unittest.TestCase):
    def test_a_character_without_cakes_walks_to_ditto_buys_and_is_released(self):
        conn = FakeShopConn(FakeMe(cakes=0))
        events = []
        buyer = LiveCakeBuyer(conn, log=lambda *_: None, event=lambda k, **f: events.append((k, f)))
        results = _run(buyer)
        self.assertIn(("buy", CAKE_ID, CAKE_TARGET), conn.sent)
        self.assertEqual(conn.me_.bag_ids[CAKE_ID], CAKE_TARGET)
        self.assertEqual(events[-1][0], "cake_restocked")
        self.assertFalse(results[-1], "must hand the character back to its normal mind")
        self.assertTrue(any(results), "must hold the tick while shopping")

    def test_a_character_with_enough_cakes_is_never_touched(self):
        conn = FakeShopConn(FakeMe(cakes=5))
        self.assertFalse(any(_run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=30)))
        self.assertEqual((conn.moves, conn.sent), ([], []))

    def test_it_buys_only_what_gold_allows(self):
        conn = FakeShopConn(FakeMe(cakes=0, gold=7))
        _run(LiveCakeBuyer(conn, log=lambda *_: None))
        self.assertIn(("buy", CAKE_ID, 7), conn.sent)

    def test_a_fight_or_another_map_releases_it_at_once(self):
        conn = FakeShopConn(FakeMe(cakes=0))
        buyer = LiveCakeBuyer(conn, log=lambda *_: None)
        self.assertTrue(buyer.step(0.0))                         # started walking
        self.assertFalse(buyer.step(1.0, in_fight=True))
        self.assertEqual(buyer.phase, "idle")
        conn.map_name = "darkblue"
        self.assertFalse(buyer.step(2.0))

    def test_a_full_bag_with_nothing_safe_to_delete_gives_up_for_five_minutes_without_deleting(self):
        conn = FakeShopConn(FakeMe(cakes=0, free=0), junk=None)
        buyer = LiveCakeBuyer(conn, log=lambda *_: None)
        self.assertFalse(buyer.step(0.0))
        self.assertEqual(conn.deleted, [])
        self.assertEqual(conn.sent, [])
        self.assertGreater(buyer.failed_until, 299.0)
        self.assertFalse(buyer.step(100.0))                      # still paused

    def test_a_full_bag_frees_exactly_one_safe_stack_then_shops(self):
        conn = FakeShopConn(FakeMe(cakes=0, free=0), junk=(3, 4396, 9, "Frozen Root"))
        _run(LiveCakeBuyer(conn, log=lambda *_: None))
        self.assertEqual(conn.deleted, [3])
        self.assertIn(("buy", CAKE_ID, CAKE_TARGET), conn.sent)

    def test_it_does_not_miss_a_slot_when_delete_is_confirmed_immediately(self):
        conn = FakeShopConn(FakeMe(cakes=0, free=0), junk=(3, 4396, 9, "Frozen Root"),
                            cleanup_immediate=True)
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=200)
        self.assertEqual(conn.deleted, [3])
        self.assertIn(("buy", CAKE_ID, CAKE_TARGET), conn.sent)

    def test_a_vendor_that_never_appears_or_never_lists_cakes_fails_closed(self):
        for kw in ({"vendor_visible": False}, {"offers_cakes": False}, {"buy_works": False}):
            conn = FakeShopConn(FakeMe(cakes=0), **kw)
            buyer = LiveCakeBuyer(conn, log=lambda *_: None)
            results = _run(buyer, seconds=200)
            self.assertFalse(results[-1], kw)
            self.assertGreater(buyer.failed_until, 0, kw)
            self.assertEqual(conn.deleted, [], kw)


class DiscardPolicy(unittest.TestCase):
    def _policy(self, items, scripts=None):
        table = ItemTable({i.id: i for i in items})
        if scripts is None:
            return LiveAppraiser(table)
        root = Path(tempfile.mkdtemp())
        mis = root / "script" / "MisScript"
        mis.mkdir(parents=True)
        (mis / "q1.lua").write_text(scripts, encoding="cp1252")
        return LiveAppraiser(table, resource_dir=root)

    def test_monster_junk_may_be_trashed_whatever_the_mission_scripts_say(self):
        # Owner 2026-12-09: junk can simply be trashed (it saves the trip to Ditto). The old
        # rule kept anything whose ID appeared in a mission script as any number.
        items = [_item(4396, "Frozen Root"), _item(4397, "Root")]
        for scripts in (None, 'TakeItem(4396)  ; "Root"', "local x = 12345"):
            policy = self._policy(items, scripts=scripts)
            self.assertTrue(policy.safe_to_discard(4396))
            self.assertTrue(policy.safe_to_discard(4397))

    def test_the_class_quest_item_i_keep_is_never_trashed(self):
        policy = self._policy([_item(1678, "Cashmere")])
        policy.keep_items = {1678: 3}
        self.assertFalse(policy.safe_to_discard(1678))

    def test_gear_potions_expensive_or_undeletable_items_are_never_offered(self):
        items = [_item(1, "Iron Sword", type_=1), _item(2, "Cake", type_=31), _item(3, "Gem of Soul"),
                 _item(4, "Shiny Pebble", price=500), _item(5, "Pebble", deletable=False)]
        policy = self._policy(items, scripts="")
        self.assertEqual([i for i in range(1, 6) if policy.safe_to_discard(i)], [])

    def test_a_recipe_is_never_offered_even_if_cheap_and_deletable(self):
        policy = self._policy([_item(6593, "Dumpling Recipe", price=1), _item(4396, "Frozen Root")], scripts="")
        self.assertFalse(policy.safe_to_discard(6593))
        self.assertTrue(policy.safe_to_discard(4396))
        self.assertEqual(policy.discard_candidate({0: (6593, 1)}), None)

    def test_the_cheapest_safe_stack_is_chosen_and_blocked_ids_are_skipped(self):
        items = [_item(10, "Frozen Root", price=2), _item(11, "Bee Antenna", price=12)]
        policy = self._policy(items, scripts="")
        bag = {0: (10, 3), 1: (11, 5)}
        self.assertEqual(policy.discard_candidate(bag)[:2], (0, 10))
        self.assertEqual(policy.discard_candidate(bag, blocked=[10])[:2], (1, 11))

    def test_real_item_table_if_present(self):
        base = Path(os.environ.get("TOP_RESOURCE_DIR", "/home/claude/data/mres/server/GameServer/resource"))
        if not (base / "ItemInfo.txt").exists() or not (base / "script" / "MisScript").is_dir():
            self.skipTest("no server resource folder here")
        table = ItemTable.load(base / "ItemInfo.txt")
        policy = LiveAppraiser(table, resource_dir=base)
        safe = [i for i in table.items.values() if policy.safe_to_discard(i.id)]
        self.assertTrue(safe, "expected some junk materials to qualify")
        self.assertTrue(all(i.type == 41 and 1 <= i.price < 500 and i.deletable for i in safe))


class ShopPackets(unittest.TestCase):
    def setUp(self):
        try:
            from topbots.adapter_top import TopConnection
        except ImportError:
            self.skipTest("adapter needs cryptography")
        self.TopConnection = TopConnection
        self.conn = TopConnection.__new__(TopConnection)
        self.conn.trade_pages = {}

    def _page(self, mode, pages):
        out = struct.pack(">IBIB", 77, mode, 0, len(pages))
        for item_type, ids in pages:
            out += bytes((item_type, len(ids)))
            for i in ids:
                out += struct.pack(">H", i)
                if mode == 2:
                    out += struct.pack(">HIB", 5, 100, 1)
        return out

    def test_an_ordinary_shop_page_and_a_goods_page_are_read_to_the_end(self):
        from topbots.adapter_top import _Reader
        for mode in (1, 2):
            r = _Reader(self._page(mode, [(0, (1, 2)), (2, (10000, 3844))]))
            self.conn._parse_trade_page(r)
            self.assertEqual(self.conn.trade_pages[77], {0: (1, 2), 2: (10000, 3844)})
            self.assertEqual(r.pos, len(r.data), "left bytes unread")

    def test_nonsense_pages_are_refused(self):
        from topbots.adapter_top import ProtocolError, _Reader
        with self.assertRaises(ProtocolError):
            self.conn._parse_trade_page(_Reader(struct.pack(">IBIB", 77, 1, 0, 9)))


class DamageDoesNotRestartTheWatchdog(unittest.TestCase):
    def _member(self, me):
        conn = SimpleNamespace(me=lambda: me, nearby=lambda r: [], move_to=lambda x, y: True,
                               map_name=GARNER, world_catalog=SimpleNamespace(map_starts={GARNER: (1.0, 2.0)}))
        m = PartyMember.__new__(PartyMember)
        m.conn, m.state, m.logged = conn, _State(), []
        m.s = SimpleNamespace(perception_radius=3000)
        m.log = lambda *a: m.logged.append(a)
        m._event = lambda *a, **k: m.logged.append((a, k))
        return m

    def test_hits_taken_while_standing_still_do_not_postpone_the_escape(self):
        me = FakeMe()
        me.hp, me.x, me.y = 60, 5.0, 5.0
        m = self._member(me)
        acted = False
        for t in range(0, int(HURT_STEP_AWAY_AFTER) + 10, 3):
            me.hp = max(1, me.hp - 1)                    # a monster keeps hitting
            acted = m._hurt_watchdog(float(t)) or acted
        self.assertTrue(acted, "never stepped away while being hit")

    def test_regeneration_between_hits_still_counts_as_standing_still(self):
        """A +1 regen tick after each hit must not look like recovery (net HP is still falling)."""
        me = FakeMe()
        me.hp, me.x, me.y = 60, 5.0, 5.0
        m = self._member(me)
        acted = False
        for t in range(0, int(HURT_TO_TOWN_AFTER) + 10, 3):
            me.hp = me.hp - 6 if (t // 3) % 2 == 0 else me.hp + 1     # net loss, but HP rises on odd ticks
            me.hp = max(1, me.hp)
            acted = m._hurt_watchdog(float(t)) or acted
        self.assertTrue(acted, "a net-losing character never reached the escape threshold")


class SellingJunk(unittest.TestCase):
    """2026-12-04 live run: full bags sent characters to town and back with nothing sold."""

    def _conn(self, cakes, bag, free=0, refs_known=True, refs=()):
        conn = FakeShopConn(FakeMe(cakes=cakes, free=free))
        items = {CAKE_ID: _item(CAKE_ID, "Ditto Cake", price=1, type_=31, stack=50),
                 4396: _item(4396, "Frozen Root", price=2),
                 20: _item(20, "Newbie Sword", price=30, type_=1),
                 4422: _item(4422, "Tough Deer Skin", price=33),
                 3844: _item(3844, "Heaven's Berry", price=900)}
        conn.items = ItemTable(items)
        conn.item_policy = LiveAppraiser(conn.items)
        conn.item_policy._script_refs_known = refs_known
        conn.item_policy._script_item_refs = frozenset(refs)
        conn.slots = dict(bag)
        conn.sales = []

        def sell(npc_id, grid, count):
            conn.sales.append((grid, count))
            item_id, held = conn.slots[grid]
            if held - count <= 0:
                conn.slots.pop(grid)
                conn.me_.free += 1
            else:
                conn.slots[grid] = (item_id, held - count)
            return True
        conn.sell_to_npc = sell
        return conn

    def test_a_full_bag_sells_junk_and_keeps_valuables_then_goes_back_to_playing(self):
        bag = {0: (4396, 9), 1: (20, 1), 2: (3844, 1), 3: (CAKE_ID, 20)}
        conn = self._conn(cakes=20, bag=bag)
        events = []
        buyer = LiveCakeBuyer(conn, log=lambda *_: None, event=lambda k, **f: events.append((k, f)))
        results = _run(buyer, seconds=120)
        self.assertEqual(sorted(g for g, _n in conn.sales), [0, 1])
        self.assertIn(2, conn.slots, "a valuable item was sold")
        self.assertIn(3, conn.slots, "cakes were sold")
        self.assertNotIn(("buy", CAKE_ID, CAKE_TARGET), conn.sent, "enough cakes: nothing bought")
        self.assertTrue(any(k == "sold_junk" for k, _f in events))
        self.assertFalse(results[-1])
        self.assertEqual(conn.deleted, [], "selling, not deleting")

    def test_one_big_potion_stack_is_sold_only_down_to_the_fighting_reserve(self):
        """ChatGPT review of PR #21: 25 potions in one stack, goal 8, full bag: never sell them all."""
        conn = self._conn(cakes=20, bag={0: (1847, 25)})
        for _g, (i, n) in conn.slots.items():                    # the live bag counts every stack
            conn.me_.bag_ids[i] = conn.me_.bag_ids.get(i, 0) + n
        conn.items.items[1847] = _item(1847, "Medicated Bread", price=5, type_=31, stack=99)
        conn.item_policy = LiveAppraiser(conn.items, potion_goal=8)
        conn.item_policy._script_refs_known = True
        conn.item_policy._script_item_refs = frozenset()
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertEqual(conn.sales, [(0, 25 - 16)])
        self.assertEqual(conn.slots[0], (1847, 16))

    def test_potions_at_or_under_the_reserve_are_never_sold(self):
        conn = self._conn(cakes=20, bag={0: (1847, 10), 1: (1847, 6), 2: (20, 1)})
        for _g, (i, n) in conn.slots.items():                    # the live bag counts every stack
            conn.me_.bag_ids[i] = conn.me_.bag_ids.get(i, 0) + n
        conn.items.items[1847] = _item(1847, "Medicated Bread", price=5, type_=31, stack=99)
        conn.item_policy = LiveAppraiser(conn.items, potion_goal=8)
        conn.item_policy._script_refs_known = True
        conn.item_policy._script_item_refs = frozenset()
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertEqual([g for g, _n in conn.sales], [2])

    def test_a_potion_stack_before_junk_materials_does_not_crash(self):
        """Live 2026-12-10 09:24: a potion stack, then a material: AttributeError, runner down."""
        conn = self._conn(cakes=20, bag={0: (1847, 25), 1: (4396, 9)})
        for _g, (i, n) in conn.slots.items():
            conn.me_.bag_ids[i] = conn.me_.bag_ids.get(i, 0) + n
        conn.items.items[1847] = _item(1847, "Medicated Bread", price=5, type_=31, stack=99)
        conn.item_policy = LiveAppraiser(conn.items, potion_goal=8)
        conn.item_policy._script_refs_known = True
        conn.item_policy._script_item_refs = frozenset()
        conn.keep_items = {}
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertIn(1, [g for g, _n in conn.sales])

    def test_a_spare_weapon_is_kept_while_holding_no_weapon(self):
        conn = self._conn(cakes=20, bag={0: (20, 1), 1: (4396, 9)})
        conn.equipped = lambda: {9: 2}                            # a pickaxe in hand
        conn.items.items[2] = _item(2, "Pickaxe", price=10, type_=19)
        conn.can_wear = lambda i: True
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertNotIn(0, [g for g, _n in conn.sales], "sold the sword it needs")
        self.assertIn(1, [g for g, _n in conn.sales])

    def test_a_chest_that_needs_room_starts_a_selling_visit_before_the_bag_is_full(self):
        conn = self._conn(cakes=20, bag={0: (4396, 9), 1: (20, 1)}, free=4)
        self.assertFalse(any(_run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=10)))
        conn.wanted_free_slots = 6                     # a Flowery Chest: 4 free + 2 sold = 6
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertEqual(sorted(g for g, _n in conn.sales), [0, 1])

    def test_sells_first_then_buys_cakes_in_the_same_visit(self):
        conn = self._conn(cakes=0, bag={0: (4396, 9), 1: (20, 1)})
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=150)
        self.assertEqual(len(conn.sales), 2)
        self.assertIn(("buy", CAKE_ID, CAKE_TARGET), conn.sent)

    def test_monster_junk_sells_even_when_a_mission_script_contains_its_id(self):
        # Live run 2026-12-09: any material whose ID appeared in a mission script as any number
        # was kept, so nothing sold and 27 of 50 bags stayed full for two hours.
        for refs_known, refs in ((True, (4396, 4422)), (False, ())):
            conn = self._conn(cakes=20, bag={0: (4396, 9), 1: (4422, 2)}, refs_known=refs_known, refs=refs)
            _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
            self.assertEqual(sorted(g for g, _n in conn.sales), [0, 1])

    def test_my_class_quest_item_is_kept_and_only_the_surplus_sells(self):
        conn = self._conn(cakes=20, bag={0: (1678, 5), 1: (4396, 9)})
        conn.items.items[1678] = _item(1678, "Cashmere", price=12)
        conn.keep_items = {1678: 3}                                  # a future Swordsman
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertIn((0, 2), conn.sales, "only the 2 Cashmere above the quest's 3 are sold")
        self.assertEqual(conn.slots.get(0), (1678, 3))

    def test_keys_tokens_and_manuals_are_never_sold(self):
        conn = self._conn(cakes=20, bag={0: (444, 1), 1: (445, 1), 2: (4396, 9)})
        conn.items.items[444] = _item(444, "Tier 1 Promotion Manual", price=320)
        conn.items.items[445] = _item(445, "Ticket Manual", price=320)
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertEqual([g for g, _n in conn.sales], [2])

    def test_far_from_ditto_a_ticket_to_argent_is_used_once_then_the_rest_is_walked(self):
        # Live run 2026-12-09: town trips looked only for the Old Ticket while every character
        # carried ten Tickets to Argent, and they all "failed".
        conn = self._conn(cakes=20, bag={0: (4396, 9)})
        conn.me_.x, conn.me_.y = VENDOR.x - 60_000, VENDOR.y + 30_000
        rides = []

        def go_to_town():
            rides.append(1)
            conn.me_.x, conn.me_.y = VENDOR.x + 1_500, VENDOR.y + 900     # Argent's landing spot
            return True
        conn.go_to_town = go_to_town
        events = []
        _run(LiveCakeBuyer(conn, log=lambda *_: None, event=lambda k, **f: events.append(k)), seconds=120)
        self.assertEqual(len(rides), 1)
        self.assertIn("town_ticket", events)
        self.assertEqual([g for g, _n in conn.sales], [0])

    def test_without_a_ticket_or_close_by_it_simply_walks(self):
        conn = self._conn(cakes=20, bag={0: (4396, 9)})
        conn.me_.x, conn.me_.y = VENDOR.x - 60_000, VENDOR.y
        conn.go_to_town = lambda: False                              # no ticket, or HP under half
        _run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=120)
        self.assertEqual([g for g, _n in conn.sales], [0])
        near = self._conn(cakes=20, bag={0: (4396, 9)})
        near.me_.x, near.me_.y = VENDOR.x + 2_000, VENDOR.y
        near.go_to_town = lambda: self.fail("a ticket was used right next to Ditto")
        _run(LiveCakeBuyer(near, log=lambda *_: None), seconds=120)

    def test_a_trip_is_only_made_when_it_is_worth_it(self):
        # Live run 2026-12-09: three ticket rides in five minutes to sell one to four stacks.
        small = self._conn(cakes=20, bag={0: (4396, 9)}, free=2)
        self.assertFalse(any(_run(LiveCakeBuyer(small, log=lambda *_: None), seconds=20)))
        full = self._conn(cakes=20, bag={0: (4396, 9)}, free=0)
        _run(LiveCakeBuyer(full, log=lambda *_: None), seconds=120)
        self.assertEqual(len(full.sales), 1, "a completely full bag still sells what it can")
        chest = self._conn(cakes=20, bag={0: (4396, 9), 1: (4422, 2)}, free=4)
        chest.wanted_free_slots = 9                     # 4 free + 2 to sell can't reach 9
        self.assertFalse(any(_run(LiveCakeBuyer(chest, log=lambda *_: None), seconds=20)))

    def test_a_bag_with_room_and_enough_cakes_never_visits(self):
        conn = self._conn(cakes=20, bag={0: (4396, 9)}, free=5)
        self.assertFalse(any(_run(LiveCakeBuyer(conn, log=lambda *_: None), seconds=20)))
        self.assertEqual((conn.moves, conn.sales), ([], []))

    def test_a_refused_sale_fails_closed(self):
        conn = self._conn(cakes=20, bag={0: (20, 1)})
        conn.sell_to_npc = lambda npc, grid, count: True          # sent, but the bag never changes
        buyer = LiveCakeBuyer(conn, log=lambda *_: None)
        results = _run(buyer, seconds=120)
        self.assertFalse(results[-1])
        self.assertGreater(buyer.failed_until, 0)


class SalePacket(unittest.TestCase):
    def test_the_sale_packet_matches_the_client(self):
        try:
            from topbots.adapter_top import CM_REQUEST_TRADE, TopConnection
        except ImportError:
            self.skipTest("adapter needs cryptography")
        conn = TopConnection.__new__(TopConnection)
        conn.poll = lambda: None
        conn._entities = {77: SimpleNamespace(kind="npc")}
        conn.trade_pages = {77: {}}
        conn._bag_known, conn._bag = True, {5: (20, 3)}
        sent = []
        conn._send = lambda cmd, payload: sent.append((cmd, payload))
        self.assertTrue(conn.sell_to_npc(77, 5, 2))
        self.assertEqual(sent, [(CM_REQUEST_TRADE, struct.pack(">IH", 77, 309) + bytes((0, 5, 2)))])
        self.assertFalse(conn.sell_to_npc(77, 5, 4), "more than the stack holds")
        self.assertFalse(conn.sell_to_npc(77, 6, 1), "empty grid")
        conn.trade_pages = {}
        self.assertFalse(conn.sell_to_npc(77, 5, 1), "no shop page open")


if __name__ == "__main__":
    unittest.main()
