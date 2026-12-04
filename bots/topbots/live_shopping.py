"""Small source-backed shop routine for early-game party supplies.

It only shops in Argent while the character is near the city, chooses options and
stock reported by the live server, and never assumes a client-only shop list.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from .knowledge import GameKnowledge, JOBS
from .npc_progression import eligible_class_books, npc_shop_stock
from .selfcare import SelfCare

@lru_cache(maxsize=4)
def shop_knowledge(root):
    return GameKnowledge.load(root), npc_shop_stock(root)

def planned_jobs(body, job):
    # Retain the profession of existing characters when resuming their progress.
    first, second = {1: (1, 9), 2: (1, 8), 3: (2, 12), 4: (5, 13)}.get(body, (0, 0))
    if job in (1, 2, 4, 5):
        return job, {1: 8 if body == 2 else 9, 2: 12, 4: 16, 5: 13}[job]
    return first, second



DITTO_SCRIPT = "r_talk03"
SENNA_SCRIPT = "bt_newuser001"
CAKE_ID = 10000  # unique 1-Gold Ditto Cake; standard 1849 remains unchanged elsewhere
HEAVENS_BERRY_ID = 3844
PARTY_EXP_FRUIT_ID = 849
CAKE_TOP_UP_AT = 5
CAKE_TARGET = 20
CITY_CENTER = (223_700, 277_700)
CITY_RADIUS = 20_000
TALK_RADIUS = 500


@dataclass(frozen=True)
class SupplyGoal:
    script: str
    item_id: int
    target: int
    label: str


class LiveSupplyBuyer:
    """Buy cakes and XP items from the actual Argent NPC shops when needed."""

    def __init__(self, conn, log=print, *, solo=False):
        self.conn, self.log = conn, log
        self.solo = solo
        self.phase = "idle"
        self.goal: SupplyGoal | None = None
        self.vendor = None
        self.npc_id: int | None = None
        self.dialogue_mark = 0
        self.before_count = 0
        self.wait_until = 0.0
        self.next_action_at = 0.0
        self.move_attempts = 0
        self.vendor_distance = math.inf
        self.talk_attempts = 0
        root = getattr(conn, "resource_dir", None)
        self.knowledge, self.stock = shop_knowledge(root) if root else (None, {})
        self.care = SelfCare(conn, self.knowledge)
        self.failed_until: dict[tuple[int, str], float] = {}

    def _reset(self) -> None:
        self.phase = "idle"
        self.goal = None
        self.vendor = None
        self.npc_id = None
        self.move_attempts = 0
        self.vendor_distance = math.inf
        self.talk_attempts = 0

    def _goals(self, me, is_leader: bool, now: float, *, berry_needed=True, has_party=True) -> list[SupplyGoal]:
        bag = dict(getattr(me, "bag_ids", None) or {})
        goals = []
        if self.knowledge and hasattr(self.conn, "body"):
            job = self.conn.job_id()
            first, second = planned_jobs(self.conn.body(), job)
            target = first if job == 0 and me.level >= 10 else second if job == first and me.level >= 40 else 0
            if target:
                goals.append(SupplyGoal("r_talk86", -target, target, JOBS[target]))
            for book in eligible_class_books(self.knowledge, job, me.level, self.conn.skill_levels(), bag):
                if book.item_id in self.stock.get("r_talk07", ()) and book.price <= me.gold:
                    goals.append(SupplyGoal("r_talk07", book.item_id, 1, book.name))
        if bag.get(CAKE_ID, 0) < CAKE_TOP_UP_AT and me.gold > 0:
            goals.append(SupplyGoal(DITTO_SCRIPT, CAKE_ID, CAKE_TARGET, "Cake"))
        if berry_needed and bag.get(HEAVENS_BERRY_ID, 0) < 1 and me.gold > 0:
            goals.append(SupplyGoal(SENNA_SCRIPT, HEAVENS_BERRY_ID, 1, "Heaven's Berry"))
        # Party EXP Fruit only benefits a party when its leader consumes it.
        if has_party and is_leader and bag.get(PARTY_EXP_FRUIT_ID, 0) < 1 and me.gold > 0:
            goals.append(SupplyGoal(SENNA_SCRIPT, PARTY_EXP_FRUIT_ID, 1, "Party EXP Fruit"))
        if hasattr(self.conn, "combine_inputs") and self.conn.combine_inputs():
            goals.insert(0, SupplyGoal("r_trade01", -100, 0, "gem combination"))
        if me.level >= 40 and not bag.get(886) and self.stock:
            for npc in self.conn.world_catalog.npcs_for_map("garner"):
                script = npc.dialog_script.casefold()
                if 886 in self.stock.get(script, ()) and math.hypot(npc.x-CITY_CENTER[0], npc.y-CITY_CENTER[1]) < CITY_RADIUS:
                    record = self.conn.items.get(886)
                    if record and record.price <= me.gold:
                        goals.append(SupplyGoal(script, 886, 1, "Gem Composition Scroll"))
                    break
        if self.stock and me.gold > 1:
            worn = self.conn.equipped()
            choices = {}
            for item_id in self.stock.get("r_trade01", ()):
                rec = self.conn.items.get(item_id)
                if not rec or rec.kind not in ("weapon", "armor") or not rec.slots or not self.conn.can_wear(item_id):
                    continue
                if rec.price <= 0 or rec.price > me.gold - 1 or bag.get(item_id):
                    continue
                slot = rec.slots[0]
                current = self.conn.items.get(worn.get(slot, 0))
                if current and current.level >= rec.level:
                    continue
                if any((held := self.conn.items.get(i)) and held.slots and held.slots[0] == slot
                       and held.level >= rec.level and self.conn.can_wear(i) for i in bag):
                    continue
                if slot not in choices or (rec.level, -rec.price) > (choices[slot].level, -choices[slot].price):
                    choices[slot] = rec
            goals.extend(SupplyGoal("r_trade01", rec.id, 1, rec.name) for rec in choices.values())
        return [g for g in goals if now >= self.failed_until.get((g.item_id, g.script), 0.0)
                and (g.item_id < 0 or not self.stock or g.item_id in self.stock.get(g.script, ()))]

    def _vendor_for(self, script: str):
        catalog = getattr(self.conn, "world_catalog", None)
        if catalog is None:
            return None
        npcs = catalog.npcs_for_map(getattr(self.conn, "map_name", ""))
        return next((npc for npc in npcs if npc.dialog_script.casefold() == script), None)

    def _visible_npc(self, vendor):
        try:
            nearby = self.conn.nearby(1_500)
        except (AttributeError, RuntimeError):
            return None
        matches = [entity for entity in nearby if entity.kind == "npc"
                   and entity.name.casefold() == vendor.name.casefold()
                   and math.hypot(entity.x - vendor.x, entity.y - vendor.y) <= 1_000]
        return min(matches, key=lambda e: math.hypot(e.x - vendor.x, e.y - vendor.y), default=None)

    def _fail(self, now: float, reason: str) -> bool:
        goal = self.goal
        if goal is not None:
            # A full bag is repaired locally by the safe discard path, so retry the
            # purchase shortly instead of leaving the bot without supplies for minutes.
            retry_after = 12 if reason == "bag full" else 300
            self.failed_until[(goal.item_id, goal.script)] = now + retry_after
            self.log(f"{self.conn.me().name}: couldn't buy {goal.label}; {reason}; will retry later")
        self._reset()
        return False

    def interrupt(self) -> None:
        self._reset()

    def recover(self, now: float) -> bool:
        return self.step(now, is_leader=False, recovery=True)

    def step(self, now: float, *, is_leader: bool, in_fight: bool = False,
             berry_needed: bool = True, has_party: bool = True, recovery: bool = False) -> bool:
        """Advance one safe shop action; True means the shop routine owns this tick."""
        care = self.care.step(now, busy=in_fight or self.phase != "idle")
        if care:
            self.log(f"{self.conn.me().name}: {care}")
            return True
        if in_fight:
            if self.phase != "idle":
                stop = getattr(self.conn, "stop_action", None)
                if stop is not None:
                    stop()
                self._reset()
            return False
        if getattr(self.conn, "map_name", "").casefold() != "garner":
            if self.phase != "idle":
                self._reset()
            return False

        me = self.conn.me()
        if not getattr(me, "bag_known", True):
            return False
        if self.phase == "idle":
            goals = self._goals(me, is_leader, now, berry_needed=berry_needed, has_party=has_party)
            if recovery:
                goals = [g for g in goals if g.item_id == CAKE_ID]
            elif self.solo and math.hypot(me.x - CITY_CENTER[0], me.y - CITY_CENTER[1]) > CITY_RADIUS:
                # Save long trips for basic survival and the mandatory promotions.
                goals = [g for g in goals if g.script == "r_talk86" or (
                    g.item_id == CAKE_ID and not (me.bag_ids or {}).get(CAKE_ID) and me.gold >= 20)]
            if not goals:
                return False
            x, y = CITY_CENTER
            if not self.solo and goals[0].item_id > 0 and math.hypot(me.x - x, me.y - y) > CITY_RADIUS:
                return False
            self.goal = goals[0]  # cake first, then personal XP and party XP
            self.vendor = self._vendor_for(self.goal.script)
            if self.vendor is None:
                self.failed_until[(self.goal.item_id, self.goal.script)] = now + 300
                self._reset()
                return False
            self.phase = "approach"
            self.wait_until = now + 45

        if now < self.next_action_at:
            return True
        goal, vendor = self.goal, self.vendor
        if goal is None or vendor is None:
            self._reset()
            return False

        if self.phase == "approach":
            me = self.conn.me()
            distance = math.hypot(me.x - vendor.x, me.y - vendor.y)
            npc = self._visible_npc(vendor)
            npc_distance = math.hypot(npc.x - me.x, npc.y - me.y) if npc is not None else math.inf
            if distance > TALK_RADIUS or (npc is not None and npc_distance > TALK_RADIUS):
                if distance < self.vendor_distance - 100:
                    self.move_attempts = 0
                self.vendor_distance = distance
                if self.move_attempts >= 3:
                    return self._fail(now, "the vendor couldn't be reached")
                # The NPC can occupy a blocked tile. Stop beside it.
                candidates = [(vendor.x + dx, vendor.y + dy)
                              for dx, dy in ((0, 0), (200, 0), (0, 200), (-200, 0), (0, -200))]
                spot = next((xy for xy in sorted(candidates, key=lambda xy: math.hypot(xy[0]-me.x, xy[1]-me.y))
                             if not hasattr(self.conn, "walkable") or self.conn.walkable(*xy)), None)
                if spot is None or not self.conn.move_to(*spot):
                    self.move_attempts += 1
                    self.next_action_at = now + 3
                    return True
                self.move_attempts += 1
                self.next_action_at = now + 8
                return True
            if npc is None:
                if now >= self.wait_until:
                    return self._fail(now, "the vendor was not visible near its location")
                self.next_action_at = now + 1
                return True
            self.npc_id = npc.id
            self.dialogue_mark = self.conn.dialogues[-1] if self.conn.dialogues else None
            try:
                self.conn.request_talk(npc.id)
            except (AttributeError, ValueError, RuntimeError):
                self.talk_attempts += 1
                if self.talk_attempts >= 3:
                    return self._fail(now, "the vendor did not accept the talk request")
                self.next_action_at = now + 1
                return True
            self.talk_attempts = 0
            self.phase = "menu"
            self.wait_until = now + 6
            self.next_action_at = now + 0.5
            return True

        if self.phase == "menu":
            npc_id = self.npc_id
            menus = []
            for dialogue in reversed(self.conn.dialogues):
                if dialogue is self.dialogue_mark:
                    break
                if dialogue.npc_id == npc_id and dialogue.options:
                    menus.insert(0, dialogue)
            if menus:
                menu = menus[-1]
                if goal.item_id == -100:
                    choice = next((i for i, v in enumerate(menu.options) if v.casefold() == "combine"), None)
                    if choice is None:
                        return self._fail(now, "Combine option missing")
                    self.conn.combine_open = False
                    self.conn.select_talk_option(npc_id, menu.page, choice)
                    self.phase, self.wait_until = "combine", now + 6
                    return True
                if goal.item_id < 0:
                    job = self.conn.job_id()
                    first = job == 0
                    labels = {1: "job class upgrades", 2: "choose a first job" if first else "choose a second job",
                              3: goal.label, 4: JOBS.get(job, "")}
                    label = labels.get(menu.page, goal.label if 5 <= menu.page <= 11 else
                                       "confirm first-job upgrade" if first else "confirm second-job upgrade")
                    choice = next((i for i, text in enumerate(menu.options) if text.casefold() == label.casefold()), None)
                    if choice is None:
                        return self._fail(now, "expected promotion option missing")
                    self.dialogue_mark = menu
                    self.conn.select_talk_option(npc_id, menu.page, choice)
                    if label.startswith("confirm"):
                        self.phase = "promotion"
                    self.wait_until = now + 6
                    return True
                option = next((index for index, label in enumerate(menu.options)
                               if any(word in label.casefold() for word in ("trade", "mall", "buy"))), None)
                if option is None:
                    return self._fail(now, "the NPC did not offer a shop option")
                try:
                    self.conn.trade_pages.pop(npc_id, None)
                    self.conn.select_talk_option(npc_id, menu.page, option)
                except (AttributeError, ValueError, RuntimeError):
                    return self._fail(now, "the server rejected the shop menu selection")
                self.phase = "trade"
                self.wait_until = now + 6
                self.next_action_at = now + 0.5
                return True
            if now >= self.wait_until:
                return self._fail(now, "no NPC shop menu arrived")
            self.next_action_at = now + 0.5
            return True

        if self.phase in ("combine", "quote", "result"):
            if self.phase == "combine" and self.conn.combine_open:
                self.inputs = self.conn.combine_inputs()
                if not self.inputs or not self.conn.request_gem_combine(self.inputs):
                    return self._fail(now, "gem slots changed")
                self.phase, self.wait_until = "quote", now + 6
            elif self.phase == "quote" and self.conn.combine_quote is not None:
                if not self.conn.confirm_gem_combine(self.inputs):
                    return self._fail(now, "quote or ingredients changed")
                self.phase, self.wait_until = "result", now + 8
            elif self.phase == "result" and self.conn.combine_result is not None:
                self.log(f"{me.name}: gem combination returned server result {self.conn.combine_result}")
                self.failed_until[(-100, goal.script)] = now + 15
                self._reset()
            elif now >= self.wait_until:
                return self._fail(now, "no forge response")
            return True
        if self.phase == "promotion":
            if self.conn.job_id() == goal.target:
                self.log(f"{me.name}: Peter confirmed promotion to {goal.label}")
                self._reset()
            elif now >= self.wait_until:
                return self._fail(now, "profession did not change")
            return True

        if self.phase == "trade":
            stock = getattr(self.conn, "trade_pages", {}).get(self.npc_id, {})
            if any(goal.item_id in item_ids for item_ids in stock.values()):
                current = int((self.conn.me().bag_ids or {}).get(goal.item_id, 0))
                record = self.conn.items.get(goal.item_id)
                price = max(0, record.price) if record else 0
                count = max(1, goal.target - current)
                if price:
                    count = min(count, self.conn.me().gold // price)
                if count < 1:
                    return self._fail(now, "insufficient gold")
                if not self.conn.buy_from_npc(self.npc_id, goal.item_id, count):
                    if self.conn.me().bag_free() <= 0:
                        return self._fail(now, "bag full")
                    return self._fail(now, "the server rejected the purchase request")
                self.before_count = current
                self.wait_until = now + 5
                self.phase = "purchase"
                self.next_action_at = now + 0.5
                return True
            if now >= self.wait_until:
                return self._fail(now, "the server did not send the expected stock")
            self.next_action_at = now + 0.5
            return True

        if self.phase == "purchase":
            current = int((self.conn.me().bag_ids or {}).get(goal.item_id, 0))
            if current > self.before_count:
                self.log(f"{self.conn.me().name}: bought {current - self.before_count} {goal.label} from {vendor.name}")
                self._reset()
                return True
            if now >= self.wait_until:
                return self._fail(now, "the bag did not confirm the purchase")
            self.next_action_at = now + 0.5
            return True

        self._reset()
        return False
