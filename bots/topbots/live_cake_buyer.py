"""Town errands at Ditto for the live world runner: sell junk when the bag is full, and buy cakes.

Selling (2026-12-04 live run): with nothing sold, a full bag sent characters to town and back
again and again, and blocked the cake purchase. Only stacks the appraiser calls "sell" go, and a
general material only when the mission scripts were read and do not name it.
"""
from __future__ import annotations

import math

CAKE_ID = 10000
CAKE_VENDOR_SCRIPT = "r_talk03"
# One full stack of Ditto Cakes (they stack to 99), topped up when under 30. Live run 2026-12-05:
# a local PC change set both to 999, so every character bought about 980 cakes in ten bag slots,
# filled its bag, and then shuttled to town and back with nothing to sell.
CAKE_TOP_UP_AT = 30
CAKE_TARGET = 99
TALK_RADIUS = 500.0
TRAVEL_TIMEOUT = 180.0
ROOM_WANTED = 1          # bag free slots at or below this send the character to sell
MAX_SALES = 12           # stacks sold per visit


class LiveCakeBuyer:
    """A character buys its own cakes from Argent, then resumes its existing hunt plan."""

    def __init__(self, conn, log=print, event=None):
        self.conn, self.log, self.event = conn, log, event
        self.phase = "idle"
        self.vendor = None
        self.npc_id = None
        self.dialogue_mark = None
        self.before_count = 0
        self.wait_until = 0.0
        self.next_action_at = 0.0
        self.failed_until = 0.0
        self.move_attempts = 0
        self.vendor_distance = math.inf
        self.cleanup_free_before = 0
        self.cleanup_name = ""
        self.sold = 0
        self.selling = None          # (grid, item_id, count, name) sent, waiting for the bag
        self.sold_names: list[str] = []

    def _sellable(self, me) -> list[tuple[int, int, int, str]]:
        """Bag stacks safe to sell to a shop, cheapest first: never cakes, quest items or kept things."""
        c = self.conn
        policy = getattr(c, "item_policy", None)
        table = getattr(c, "items", None)
        if policy is None or table is None or not hasattr(c, "bag_slots"):
            return []
        refs_known = getattr(policy, "_script_refs_known", False)
        refs = getattr(policy, "_script_item_refs", frozenset())
        out = []
        for grid, (item_id, count) in sorted(c.bag_slots().items()):
            item = table.get(item_id)
            if item_id == CAKE_ID and item is not None and item.tradable:
                # Cakes above one full stack are surplus: sell only the extra.
                held = sum(n for i, n in c.bag_slots().values() if i == CAKE_ID)
                already = sum(n for _v, _g, i, n, _name in out if i == CAKE_ID)
                extra = min(int(count), held - CAKE_TARGET - already)
                if extra > 0:
                    out.append((0, int(grid), item_id, min(extra, 255), item.name))
                continue
            if item is None or count <= 0 or not item.tradable:
                continue
            if policy.judge(item_id, me).action != "sell":
                continue
            if item.kind == "weapon" and self._needs_a_weapon(item_id):
                continue                          # holding a pickaxe or nothing: keep a weapon to wear
            if item.kind not in ("weapon", "armor", "potion") and (not refs_known or item_id in refs):
                continue                          # a material a mission might want: keep it
            if item.kind == "potion":
                # Only the surplus above what a fighter keeps (2 x the potion goal), counted over
                # every stack of this potion, so one big stack is never sold down to nothing.
                keep = 2 * int(getattr(policy, "potion_goal", 10))
                held = sum(n for i, n in c.bag_slots().values() if i == item_id)
                already = sum(n for _v, _g, i, n, _name in out if i == item_id)
                count = min(int(count), held - keep - already)
                if count <= 0:
                    continue
            out.append((item.price * count, int(grid), item_id, min(int(count), 255), item.name))
        return [(g, i, n, name) for _v, g, i, n, name in sorted(out)]

    def _needs_a_weapon(self, item_id: int) -> bool:
        c = self.conn
        table = getattr(c, "items", None)
        if table is None or not hasattr(c, "equipped"):
            return False
        worn = [table.get(i) for i in c.equipped().values()]
        if any(rec is not None and rec.kind == "weapon" for rec in worn):
            return False
        can_wear = getattr(c, "can_wear", None)
        return can_wear is None or bool(can_wear(item_id))

    def _reset(self):
        self.phase = "idle"
        self.vendor = None
        self.npc_id = None
        self.dialogue_mark = None
        self.move_attempts = 0
        self.vendor_distance = math.inf
        self.cleanup_free_before = 0
        self.cleanup_name = ""
        self.sold = 0
        self.selling = None
        self.sold_names = []

    def _fail(self, now: float, why: str) -> bool:
        self.failed_until = now + 300.0
        self.log(f"{self.conn.me().name}: cake restock paused for 5 minutes; {why}")
        if self.event is not None:
            self.event("cake_restock_failed", reason=why)
        self._reset()
        return False

    def _vendor_for(self):
        catalog = getattr(self.conn, "world_catalog", None)
        if catalog is None:
            return None
        return next((npc for npc in catalog.npcs_for_map("garner")
                     if str(npc.dialog_script).casefold() == CAKE_VENDOR_SCRIPT), None)

    def _visible_npc(self, vendor):
        try:
            nearby = self.conn.nearby(1_500)
        except (AttributeError, RuntimeError):
            return None
        matches = [entity for entity in nearby if entity.kind == "npc"
                   and entity.name.casefold() == vendor.name.casefold()
                   and math.hypot(entity.x - vendor.x, entity.y - vendor.y) <= 1_000]
        return min(matches, key=lambda e: math.hypot(e.x - vendor.x, e.y - vendor.y), default=None)

    def _new_menu(self):
        menus = []
        for dialogue in reversed(self.conn.dialogues):
            if dialogue is self.dialogue_mark:
                break
            if dialogue.npc_id == self.npc_id and dialogue.options:
                menus.insert(0, dialogue)
        return menus[-1] if menus else None

    def step(self, now: float, *, in_fight: bool = False) -> bool:
        """Advance one shop step; False releases the character's normal mind."""
        c = self.conn
        if in_fight or str(getattr(c, "map_name", "")).casefold() != "garner":
            if self.phase != "idle":
                self._reset()
            return False
        me = c.me()
        if not getattr(me, "bag_known", True):
            return False
        current = int((me.bag_ids or {}).get(CAKE_ID, 0))
        if now < self.failed_until:
            return False
        needs_cakes = current < CAKE_TOP_UP_AT and me.gold > 0
        wanted = max(ROOM_WANTED + 1, int(getattr(c, "wanted_free_slots", 0) or 0))
        needs_room = self.phase == "idle" and me.bag_free() < wanted and bool(self._sellable(me))
        if self.phase == "idle" and not (needs_cakes or needs_room):
            return False
        if self.phase == "cleanup":
            free = c.me().bag_free()
            if free > self.cleanup_free_before:
                self.log(f"{c.me().name}: safely discarded {self.cleanup_name} to make room for Ditto Cakes")
                if self.event is not None:
                    self.event("bag_cleanup", item=self.cleanup_name)
                self._reset()
            elif now >= self.wait_until:
                return self._fail(now, "safe inventory cleanup did not free a slot")
            else:
                self.next_action_at = now + 0.5
                return True
        if self.phase == "idle":
            record = getattr(c, "items", {}).get(CAKE_ID)
            if record is not None and c.me().bag_free() <= 0 and not self._sellable(c.me()):
                slots = c.bag_slots() if hasattr(c, "bag_slots") else {}
                stack_max = max(1, int(getattr(record, "stack", 1)))
                cake_space = sum(stack_max - qty for _grid, (item, qty) in slots.items()
                                 if item == CAKE_ID and qty < stack_max)
                if cake_space <= 0:
                    discard = getattr(c, "discard_one_safe_stack", None)
                    free_before_delete = c.me().bag_free()
                    ok, name = discard() if callable(discard) else (False, None)
                    if not ok:
                        return self._fail(now, "bag full; no safe-to-delete general materials")
                    # Snapshot before sending the async delete action: a fast bag update can
                    # arrive before the next tick, and a post-send baseline would miss it.
                    self.cleanup_free_before = free_before_delete
                    self.cleanup_name = str(name or "general material")
                    self.phase = "cleanup"
                    self.wait_until = now + 6
                    self.next_action_at = now + 0.5
                    self.log(f"{c.me().name}: deleting safe-to-discard {self.cleanup_name} for cake space")
                    return True
            self.vendor = self._vendor_for()
            if self.vendor is None:
                return self._fail(now, "Ditto's Argent shop is missing from the map catalog")
            self.phase = "approach"
            self.wait_until = now + TRAVEL_TIMEOUT
        if now < self.next_action_at:
            return True
        vendor = self.vendor
        if vendor is None:
            self._reset()
            return False
        if self.phase == "approach":
            me = c.me()
            distance = math.hypot(me.x - vendor.x, me.y - vendor.y)
            npc = self._visible_npc(vendor)
            npc_distance = math.hypot(npc.x - me.x, npc.y - me.y) if npc is not None else math.inf
            if distance > TALK_RADIUS or (npc is not None and npc_distance > TALK_RADIUS):
                if distance < self.vendor_distance - 100:
                    self.move_attempts = 0
                self.vendor_distance = distance
                if self.move_attempts >= 6:
                    return self._fail(now, "could not reach Ditto")
                candidates = [(vendor.x + dx, vendor.y + dy)
                              for dx, dy in ((0, 0), (200, 0), (0, 200), (-200, 0), (0, -200))]
                spot = next((xy for xy in sorted(candidates, key=lambda xy: math.hypot(xy[0]-me.x, xy[1]-me.y))
                             if not hasattr(c, "walkable") or c.walkable(*xy)), None)
                if spot is None or not c.move_to(*spot):
                    self.move_attempts += 1
                    self.next_action_at = now + 3
                    return True
                self.move_attempts += 1
                self.next_action_at = now + 8
                return True
            if npc is None:
                if now >= self.wait_until:
                    return self._fail(now, "Ditto is not visible near his catalog location")
                self.next_action_at = now + 1
                return True
            self.npc_id = npc.id
            self.dialogue_mark = c.dialogues[-1] if c.dialogues else None
            try:
                c.request_talk(npc.id)
            except (AttributeError, ValueError, RuntimeError):
                return self._fail(now, "server rejected the talk request")
            self.phase = "menu"
            self.wait_until = now + 8
            self.next_action_at = now + 0.5
            return True
        if self.phase == "menu":
            menu = self._new_menu()
            if menu is None:
                if now >= self.wait_until:
                    return self._fail(now, "no shop menu arrived")
                self.next_action_at = now + 0.5
                return True
            option = next((i for i, label in enumerate(menu.options)
                           if any(word in label.casefold() for word in ("trade", "shop", "buy"))), None)
            if option is None:
                return self._fail(now, "Ditto did not offer a shop option")
            try:
                c.trade_pages.pop(self.npc_id, None)
                c.select_talk_option(self.npc_id, menu.page, option)
            except (AttributeError, ValueError, RuntimeError):
                return self._fail(now, "server rejected the shop menu selection")
            self.phase = "trade"
            self.wait_until = now + 8
            self.next_action_at = now + 0.5
            return True
        if self.phase == "selling":
            grid, item_id, count, name = self.selling
            held = c.bag_slots().get(grid) if hasattr(c, "bag_slots") else None
            if held is None or held[0] != item_id or held[1] < count:
                self.sold += 1
                self.sold_names.append(name)
                self.selling = None
                self.phase = "trade"
                self.next_action_at = now + 0.5
                return True
            if now >= self.wait_until:
                why = "the shop did not take the sale"
                notes = [t for at, t in getattr(c, "sysinfo", [])[-3:] if now - at <= 30] if hasattr(c, "sysinfo") else []
                return self._fail(now, why + (f" (server: {notes[-1]!r})" if notes else ""))
            self.next_action_at = now + 0.5
            return True
        if self.phase == "trade":
            stock = getattr(c, "trade_pages", {}).get(self.npc_id)
            if stock is not None and self.sold < MAX_SALES and hasattr(c, "sell_to_npc"):
                junk = self._sellable(c.me())
                if junk:
                    grid, item_id, count, name = junk[0]
                    if not c.sell_to_npc(self.npc_id, grid, count):
                        return self._fail(now, f"could not send the sale of {name}")
                    self.selling = (grid, item_id, count, name)
                    self.phase = "selling"
                    self.wait_until = now + 5
                    self.next_action_at = now + 0.5
                    return True
            if stock is not None and self.sold:
                self.log(f"{c.me().name}: sold {self.sold} stack(s) at Ditto ({', '.join(self.sold_names[:4])}"
                         f"{'...' if len(self.sold_names) > 4 else ''})")
                if self.event is not None:
                    self.event("sold_junk", stacks=self.sold, items=self.sold_names[:12])
                self.sold, self.sold_names = 0, []
            current = int((c.me().bag_ids or {}).get(CAKE_ID, 0))
            if stock is not None and (current >= CAKE_TOP_UP_AT or c.me().gold <= 0):
                self._reset()
                return False                      # room made, no cakes needed: back to playing
            stock = stock or {}
            if any(CAKE_ID in item_ids for item_ids in stock.values()):
                current = int((c.me().bag_ids or {}).get(CAKE_ID, 0))
                item_table = getattr(c, "items", None)
                record = item_table.get(CAKE_ID) if item_table is not None else None
                if record is None:
                    return self._fail(now, "cake is missing from the item table")
                count = min(255, max(0, CAKE_TARGET - current))   # the trade packet's count is one byte
                price = max(0, int(record.price))
                if price:
                    count = min(count, c.me().gold // price)
                slots = c.bag_slots() if hasattr(c, "bag_slots") else {}
                stack_max = max(1, int(getattr(record, "stack", 1)))
                cake_space = sum(stack_max - qty for _grid, (item, qty) in slots.items()
                                 if item == CAKE_ID and qty < stack_max)
                if cake_space <= 0 and c.me().bag_free() <= 0:
                    return self._fail(now, "bag full; no safe-to-delete general materials")
                if count < 1:
                    return self._fail(now, "not enough gold")
                if not c.buy_from_npc(self.npc_id, CAKE_ID, count):
                    return self._fail(now, "server rejected the cake purchase")
                self.before_count = current
                self.phase = "purchase"
                self.wait_until = now + 6
                self.next_action_at = now + 0.5
                return True
            if now >= self.wait_until:
                return self._fail(now, "Ditto's server trade page did not list cakes")
            self.next_action_at = now + 0.5
            return True
        if self.phase == "purchase":
            current = int((c.me().bag_ids or {}).get(CAKE_ID, 0))
            if current > self.before_count:
                bought = current - self.before_count
                self.log(f"{c.me().name}: bought {bought} Ditto Cakes; resuming the hunt")
                if self.event is not None:
                    self.event("cake_restocked", count=bought)
                self._reset()
                return True
            if now >= self.wait_until:
                return self._fail(now, "bag did not confirm the purchase")
            self.next_action_at = now + 0.5
            return True
        self._reset()
        return False
