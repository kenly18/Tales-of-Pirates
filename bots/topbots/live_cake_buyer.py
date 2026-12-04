"""Cake-only restocking for the live, per-character world runner."""
from __future__ import annotations

import math

CAKE_ID = 10000
CAKE_VENDOR_SCRIPT = "r_talk03"
CAKE_TOP_UP_AT = 5
CAKE_TARGET = 20
TALK_RADIUS = 500.0
TRAVEL_TIMEOUT = 180.0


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

    def _reset(self):
        self.phase = "idle"
        self.vendor = None
        self.npc_id = None
        self.dialogue_mark = None
        self.move_attempts = 0
        self.vendor_distance = math.inf
        self.cleanup_free_before = 0
        self.cleanup_name = ""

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
        if current >= CAKE_TOP_UP_AT and self.phase != "purchase":
            if self.phase != "idle":
                self._reset()
            return False
        if now < self.failed_until or me.gold <= 0:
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
            if record is not None and c.me().bag_free() <= 0:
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
        if self.phase == "trade":
            stock = getattr(c, "trade_pages", {}).get(self.npc_id, {})
            if any(CAKE_ID in item_ids for item_ids in stock.values()):
                current = int((c.me().bag_ids or {}).get(CAKE_ID, 0))
                item_table = getattr(c, "items", None)
                record = item_table.get(CAKE_ID) if item_table is not None else None
                if record is None:
                    return self._fail(now, "cake is missing from the item table")
                count = max(0, CAKE_TARGET - current)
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
