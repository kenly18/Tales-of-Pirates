"""The player economy: stalls run by the bots' alt characters, and what things cost.

Each bot owns an alt character (a second character on its account) that stands in town
with a stall ("Set Stall" is a real life skill). The bot hands its alt whatever it
doesn't need but is worth more to players than to a shop: gear for other classes,
spare quest items, gems, rare finds. The alt prices them, sells to other bots and to
you, and keeps the gold until its owner comes to collect.

Prices work the way players price things:
  - never below what a shop pays (plus a little), so selling at a stall is worth it
  - start from what it sold for recently, or from the shop value if it never sold
  - higher when many players need it (class quests, gear upgrades)
  - a little under the cheapest competing stall
  - lower the longer it sits unsold

Buyers (bots, or you) check the stalls for what they need and pay up to what it's
worth to them: a quest item they're missing, or an upgrade they can wear.
"""
from __future__ import annotations

import math
import statistics
from collections import Counter

from . import catalog as K


class Market:
    """What every bot has seen sell, shared the way players share prices in chat."""

    def __init__(self):
        self.sold: dict[str, list[tuple[float, int]]] = {}

    def record(self, t, item, unit_price):
        self.sold.setdefault(item, []).append((t, unit_price))

    def recent_price(self, item, t, window=7200) -> int | None:
        prices = [p for st, p in self.sold.get(item, []) if t - st <= window]
        return int(statistics.median(prices)) if prices else None

    def floor(self, item) -> int:
        return int(K.ITEMS[item].value * 1.2) + 1 if item in K.ITEMS else 1

    def ask_price(self, item, t, demand=0, competitors=(), listed_for=0.0) -> int:
        it = K.ITEMS.get(item)
        shop = it.value if it else 10
        base = self.recent_price(item, t) or shop * (3 if it and it.kind in ("gem", "rare") else 2)
        price = base * (1 + 0.25 * min(demand, 4))
        if competitors:
            price = min(price, min(competitors) * 0.95)
        price *= 0.9 ** int(listed_for // 900)               # 10% cheaper every 15 minutes unsold
        return max(self.floor(item), int(price))


def worth_to_buyer(item, me, quest_need: int, upgrade: bool) -> int:
    """The most a player would pay for one of these."""
    it = K.ITEMS.get(item)
    if it is None:
        return 0
    if quest_need > 0:
        return 40 + 8 * me.level                             # saves a lot of hunting
    if upgrade:
        return K.SHOP.get(item, it.value * 4)                # what a shop would charge, or more for rare tiers
    return 0


class Merchant:
    """A bot's alt: stands at its spot in town, keeps the stall priced, holds the takings."""

    def __init__(self, owner, conn, market: Market, spot, log=None):
        self.owner, self.conn, self.market, self.spot = owner, conn, market, spot
        self.log = log or (lambda t, s: None)
        self.listed_at: dict[str, float] = {}
        self.next_price = 0.0
        self.seen_sales = -1.0
        self.earned = 0

    @property
    def id(self):
        return self.conn.me().id

    def step(self, t, demand: Counter):
        me = self.conn.me()
        for st, item, qty, price, buyer in self.conn.stall_sales_since(self.seen_sales):
            self.seen_sales = st
            self.market.record(st, item, price)
            self.earned += qty * price
            self.log(st, f"{me.name} (alt of {self.owner.name}) sold {qty} {item} to {buyer} for {qty * price} gold")
        if math.hypot(me.x - self.spot[0], me.y - self.spot[1]) > 1.0:
            self.conn.move_to(*self.spot)
            return "walking to its stall spot"
        if t < self.next_price:
            return "minding the stall"
        self.next_price = t + 120
        others = Counter()
        cheapest: dict[str, list[int]] = {}
        for stall in self.conn.stalls().values():
            for item, (qty, price) in stall["items"].items():
                cheapest.setdefault(item, []).append(price)
        listings = {}
        for item, qty in list(me.bag.items()):
            unsold_for = t - self.listed_at.get(item, t)
            if unsold_for > 3600 and demand.get(item, 0) == 0 and K.ITEMS.get(item) \
                    and K.ITEMS[item].kind not in ("gem", "rare"):
                if self.conn.sell(item, qty):                 # an hour unsold, nobody needs it: the shop takes it
                    self.listed_at.pop(item, None)
                    continue
            if item not in self.listed_at:
                self.listed_at[item] = t
            listings[item] = (qty, self.market.ask_price(item, t, demand.get(item, 0), cheapest.get(item, ()),
                                                         t - self.listed_at[item]))
        for item in list(self.listed_at):
            if item not in me.bag:
                del self.listed_at[item]
        self.conn.set_stall(listings)
        return f"stall with {len(listings)} kinds of item"
