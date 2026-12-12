"""Town errands and the fairy (owner 2026-12-10).

"bots buying their class skill books; bots buying Constitution Recovery Vials and SP Holy Water
from Senna in place of cakes" ... "Grocery Jimberry has all the skills" ... "have each character
go and buy a Mordo Jr egg, open it and equip it" with three standard pet skills, "buy great auto
ration to keep them alive" and "the great fruits for the stats".

One trip to Argent visits every vendor that has something on the character's list, nearest
first (Senna, Jimberry and Marriam stand within a few thousand units of each other):

* Senna (BT_NewUser001): Constitution Recovery Vials (800 HP) and SP Holy Water (150 SP).
* Jimberry (r_talk07): the class skill books the owner's guide orders, once each.
* Marriam (r_talk09): the Egg of Mordo Junior, the three standard pet skills for the build,
  Great Auto Rations and the build's Great fruit.
No cakes (owner 2026-12-11: "no need to have cakes anymore if using the new vials"). Vials and
water are refused at 0 SP (ItemMedKit), so SP is kept above it: no skill below 10% SP
(live_kit.FOOD_SP_FLOOR) and SP Holy Water from 30%.

Gear (owner 2026-12-11: "it would be good for them to buy those equipment the better, so they get
stronger"; chest gear "usually has better stats so that needs to be taken into account"): the
seven Argent gear vendors (Goldie, Granny Nila, Bebe, and Bash, Smithy, Hannah and Moya from
patch 017) are read from the server scripts. A shop copy's stats are known before buying (the
range minimums, topbots/gear.py), so the character buys the best piece it can wear now for a
slot only when that clearly beats what it wears and holds (its chest gear counts with its real
rolled stats); a Crusader also buys a second sword. At a gear vendor it sells what it has
outgrown: gear it can wear that scores below what it wears in that slot. Gear it can't wear yet
(future chest upgrades), other classes' gear and the owner's "keep" items are never sold.
Nothing else is sold (pickups are off).

LiveFairy then opens the egg (two free slots), puts Mordo Junior in the fairy slot (16), reads
the pet skill books and feeds a fruit whenever the fairy's growth is full (the server refuses a
fruit before that, without using it up). The server feeds Great Auto Rations by itself when the
fairy's stamina is at half (functions.lua FairyAF).
"""
from __future__ import annotations

import math

from . import gear as G
from .class_guides import SKILL_ORDER
from .live_kit import HP_VIAL, SP_HOLY_WATER

SENNA, JIMBERRY, MARRIAM, DITTO = "bt_newuser001", "r_talk07", "r_talk09", "r_talk03"
# Argent gear vendors: Goldie, Granny Nila, Bebe; then patch 017's Bash, Smithy, Hannah, Moya.
LAMON = "r_talk221"
GEAR_VENDORS = ("r_trade01", "bt_npcsale001", "r_talk222",
                "gl_bash_gear", "gl_smithy_gear", "gl_hannah_gear", "gl_moya_gear", LAMON)
APPAREL_VENDOR_BY_BODY = {
    1: "gl_lance_shop", 2: "gl_cars_shop", 3: "gl_phyl_shop", 4: "gl_ami_shop",
}
WEAPONS_APPAREL_VENDOR = "gl_weap_shop"
EVANESCENCE_CHEST = {
    "Crusader": 3410, "Champion": 3411, "Sharpshooter": 3412,
    "Cleric": 3413, "Seal Master": 3414, "Voyager": 3415,
}
EVANESCENCE_REWARDS = {
    3410: (1930, 1937, 1941, 3800, 3800), 3411: (1933, 4287, 4284, 3803),
    3412: (1945, 1949, 1953, 3807), 3413: (1960, 1967, 1974, 3814),
    3414: (1957, 1964, 1971, 3811), 3415: (1978, 1982, 1986, 3818),
}
LEVEL50_JEWELRY = frozenset({334, 346, 347, 348, 349, 462, 463})
VIRGO_APPAREL_BY_BODY = {
    1: (8536, 8537, 8538, 8539), 2: (8540, 8541, 8542, 8543),
    3: (8544, 8545, 8546, 8547), 4: (8548, 8549, 8550, 8551),
}
APPAREL_WEAPON_BY_JOB = {
    "Swordsman": 5087, "Crusader": 5087, "Hunter": 5088,
    "Champion": 5090, "Sharpshooter": 5095, "Herbalist": 5091,
    "Cleric": 5091, "Seal Master": 5091, "Explorer": 5089, "Voyager": 5089,
}
WEAPON_APPAREL_IDS = frozenset({5087, 5088, 5089, 5090, 5091, 5092, 5094, 5095, 5096, 5097, 5098})
GEAR_RESERVE = 20_000       # gold kept back for vials and water when buying gear
EGG_OF_MORDO, MORDO_JUNIOR, GREAT_AUTO_RATION = 910, 681, 6842
STANDARD_RECOVER, STANDARD_MEDITATION, STANDARD_MAGIC, STANDARD_BERSERK = 253, 260, 250, 247
FAIRY_SLOT, FAIRY_TYPE = 16, 59
CASTER_BUILDS = ("Cleric", "Seal Master", "Voyager (SPR)", "Voyager (CON)")
# Owner: Cleric, Seal Master, Voyager: Recover, Meditation, Magic; the fighters: Recover, Magic, Berserk.
PET_SKILLS = {build: (STANDARD_RECOVER, STANDARD_MEDITATION, STANDARD_MAGIC) for build in CASTER_BUILDS}
PET_SKILLS.update({build: (STANDARD_RECOVER, STANDARD_MAGIC, STANDARD_BERSERK)
                   for build in ("Crusader", "Champion (tank)", "Champion (damage)", "Sharpshooter")})
# Great fruits (ItemInfo 276-280: Snow Dragon Fruit STR, Icespire Plum AGI, Zephyr Fish Floss ACC,
# Argent Mango CON, Shaitan Biscuit SPR; +2 each). Owner: Crusader and Champion STR, Sharpshooter
# ACC, Cleric and Seal Master SPR; Voyagers their build's stat, SPR or CON (owner 2026-12-11).
GREAT_FRUIT = {"str": 276, "agi": 277, "acc": 278, "con": 279, "spr": 280}
FRUIT_BY_BUILD = {"Crusader": "str", "Champion (tank)": "str", "Champion (damage)": "str",
                  "Sharpshooter": "acc", "Cleric": "spr", "Seal Master": "spr",
                  "Voyager (SPR)": "spr", "Voyager (CON)": "con"}

# Owner 2026-12-11: buy Amplifiers of Strive from Senna and use them; Heaven's Berry is trash.
# Addons/amplifiers.lua: Amplifier of Strive (3094) doubles experience for 1800 s at any level;
# Hi-Amplifier of Strive (3095) gives 2.5 times for 1800 s from level 60; Heaven's Berry (3844)
# doubles it for only 900 s. All share one state (STATE_SBJYGZ): another is refused while one
# lasts. Senna sells each for 1 gold (ItemInfo price).
AMPLIFIER_OF_STRIVE, HI_AMPLIFIER_OF_STRIVE = 3094, 3095
HI_AMPLIFIER_LEVEL = 60
AMPLIFIER_SECONDS = 1800


def amplifier_for(level: int) -> int:
    return HI_AMPLIFIER_OF_STRIVE if int(level or 0) >= HI_AMPLIFIER_LEVEL else AMPLIFIER_OF_STRIVE


# item -> (go shopping below this, buy up to this)
VIALS = (20, 99)
AMPLIFIERS = (2, 20)       # 20 is ten hours of hunting
SP_WATER_CASTER, SP_WATER_FIGHTER = (20, 99), (10, 40)
RATIONS = (3, 20)
# Owner 2026-12-11: Clerics revive fallen party members. Revival takes one Revival Clover (3,000 g,
# Ditto in Garner; Skill_Fh_Begin) per cast.
REVIVAL_CLOVER, REVIVAL_SKILL = 3143, 124
REBIRTH_SKILLS = frozenset({453, 454, 455, 456, 457, 458})   # only after a rebirth
# Owner 2026-12-12: "the pet seller also now sells Standard possesion, can you have them all learn
# it, it give extra EXp, stat of what the pet has, and drop rate" ... "will use every time it runs
# out while hunting" ... "possesion is a player skill not fairy". Standard Fairy Possession (608,
# 5,000 g, Marriam) is read by the character (AddFairyBody: Fairy body, skill 280, level 2). The
# skill (Skill_JLFT_*) costs 20 SP and some fairy stamina (refused under 100), cools down 180 s and
# lasts 190 - 10 x level s as state 174 (Mordo Jr: the fairy's STR, CON, AGI, ACC and SPR).
FAIRY_POSSESSION, FAIRY_BODY, POSSESSION_LEVEL, POSSESSION_STATE = 608, 280, 2, 174
CLOVERS = (3, 10)
FRUITS = (3, 20)
MIN_GOLD = 1_000           # not worth a trip with less
TRIP_EVERY = 300.0          # at most one ordinary trip in this long (vials nearly out: any time)
TALK_RADIUS = 500.0
TICKET_FROM = 8_000.0
STOP_TIMEOUT = 150.0
FRUIT_TRY_EVERY = 300.0
FAIRY_RETRY_MAX = 1800.0   # a refused fairy step is asked again after at most this long


def pet_skills_for(build: str | None) -> tuple[int, ...]:
    return PET_SKILLS.get(build or "", ())


def fruit_for(build: str | None) -> int | None:
    stat = FRUIT_BY_BUILD.get(build or "")
    return GREAT_FRUIT.get(stat) if stat else None


class LiveShopper:
    """One character's trips to the Argent vendors; step() is True while it has the character."""

    def __init__(self, conn, *, build=lambda: None, knowledge=None, career=None, log=print, event=None,
                 progress=lambda: None):
        self.conn, self.build, self.k, self.career = conn, build, knowledge, career
        self.progress = progress                     # the character's LiveProgress (gear scoring)
        self.selling = None                          # (grid, item, count before, sent at)
        self.sold_here = False
        self.log, self.event = log, event
        self.stops: list[tuple[str, list]] = []    # (vendor script, [(item, count)]) still to visit
        self.phase = "idle"
        self.npc_id = None
        self.vendor = None
        self.dialogue_mark = None
        self.buying = None                           # (item, count before, sent at)
        self.wait_until = 0.0
        self.next_action_at = 0.0
        self.last_trip = -1e9
        self.failed_until = 0.0
        self.ticket_tried = False
        self.move_attempts = 0
        self.vendor_distance = math.inf
        self.bought: list[str] = []
        self.pending_class_chest = None     # (chest item, count before, sent at)
        self.class_chest_retry_at = 0.0

    # ---------------- what to buy ----------------
    def _count(self, me, item: int) -> int:
        return int((getattr(me, "bag_ids", None) or {}).get(item, 0))

    def _has_fairy(self) -> bool:
        equipped = getattr(self.conn, "equipped", None)
        worn = equipped() if callable(equipped) else {}
        table = getattr(self.conn, "items", None)
        rec = table.get(worn.get(FAIRY_SLOT)) if table is not None and worn.get(FAIRY_SLOT) else None
        return rec is not None and getattr(rec, "type", None) == FAIRY_TYPE

    def wanted(self, me) -> dict[str, list[tuple[int, int]]]:
        """vendor script -> [(item, how many)] this character should buy now."""
        build = self.build()
        out: dict[str, list] = {}

        def top_up(vendor, item, rule):
            low, high = rule
            have = self._count(me, item)
            if have < low:
                out.setdefault(vendor, []).append((item, high - have))

        top_up(SENNA, HP_VIAL, VIALS)
        top_up(SENNA, SP_HOLY_WATER, SP_WATER_CASTER if build in CASTER_BUILDS else SP_WATER_FIGHTER)
        top_up(SENNA, amplifier_for(getattr(me, "level", 1)), AMPLIFIERS)
        fairy = self._has_fairy() or self._count(me, MORDO_JUNIOR) > 0
        if not fairy and self._count(me, EGG_OF_MORDO) == 0:
            out.setdefault(MARRIAM, []).append((EGG_OF_MORDO, 1))
        learned = set(getattr(self.career, "fairy_skills", []) or [])
        for book in pet_skills_for(build):
            if book not in learned and self._count(me, book) == 0:
                out.setdefault(MARRIAM, []).append((book, 1))
        top_up(MARRIAM, GREAT_AUTO_RATION, RATIONS)
        if getattr(self.conn, "skill_levels", lambda: {})().get(REVIVAL_SKILL, 0) > 0:
            top_up(DITTO, REVIVAL_CLOVER, CLOVERS)
        if (getattr(self.conn, "skill_levels", lambda: {})().get(FAIRY_BODY, 0) < POSSESSION_LEVEL
                and self._count(me, FAIRY_POSSESSION) == 0 and self._sells(MARRIAM, FAIRY_POSSESSION)):
            out.setdefault(MARRIAM, []).append((FAIRY_POSSESSION, 1))
        fruit = fruit_for(build)
        if fruit is not None:
            top_up(MARRIAM, fruit, FRUITS)
        for book in self.class_books(me, build):
            out.setdefault(JIMBERRY, []).append((book, 1))
        for vendor, item in self.level50_wants(me):
            out.setdefault(vendor, []).append((item, 1))
        for vendor, item in self.appearance_wants(me):
            out.setdefault(vendor, []).append((item, 1))
        for vendor, item in self.gear_wants(me):
            out.setdefault(vendor, []).append((item, 1))
        return out

    # ---------------- gear ----------------
    def _gear_context(self):
        p, c = self.progress(), self.conn
        items = getattr(c, "items", None)
        if p is None or items is None or not len(items) or getattr(c, "world_catalog", None) is None:
            return None
        rolled = c.worn_attrs() if hasattr(c, "worn_attrs") else {}
        return p, items, c.equipped(), rolled, p._bag_entries(), p.gear_profile()

    def _main_weapon(self, items, worn):
        def real(slot):
            item = worn.get(slot)
            return items.get(item) if item and item != 9999 else None
        right, left = real(G.MAIN_HAND), real(G.OFF_HAND)
        if right is not None and right.kind == "weapon":
            return right, G.MAIN_HAND
        if left is not None and left.type == G.BOW:
            return left, G.OFF_HAND
        return None, None

    @staticmethod
    def _job_key(job) -> str | None:
        value = " ".join(str(job or "").casefold().replace("_", " ").split())
        return next((name for name in EVANESCENCE_CHEST if value == name.casefold()), None)

    def level50_wants(self, me) -> list[tuple[str, int]]:
        """Lamon's level-50 class chest, once, with enough space for every reward."""
        if int(getattr(me, "level", 0) or 0) < 50:
            return []
        c = self.conn
        job = self._job_key(getattr(me, "job", ""))
        chest = EVANESCENCE_CHEST.get(job)
        catalog = getattr(c, "world_catalog", None)
        if chest is None or catalog is None or chest not in catalog.shop_stock(LAMON):
            return []
        if getattr(self.career, "class_chest_opened", 0):
            return []                   # once: its gear is later outgrown and sold, not re-bought
        rewards = EVANESCENCE_REWARDS[chest]
        owned = set((getattr(me, "bag_ids", None) or {}).keys())
        owned.update((getattr(c, "equipped", lambda: {})() or {}).values())
        if chest in owned or any(item in owned for item in rewards):
            return []
        # The script checks for one open bag grid per reward; leave one more to receive the chest.
        if int(getattr(me, "bag_free", lambda: 0)()) < len(rewards) + 1:
            return []
        return [(LAMON, chest)]

    def appearance_wants(self, me) -> list[tuple[str, int]]:
        """Buy one shared Virgo armor look and one class-compatible weapon look, without dupes."""
        if int(getattr(me, "level", 0) or 0) < 50:
            return []
        c = self.conn
        catalog = getattr(c, "world_catalog", None)
        items = getattr(c, "items", None)
        if catalog is None or items is None:
            return []
        body = int(getattr(c, "body", lambda: 0)() or 0)
        seller = APPAREL_VENDOR_BY_BODY.get(body)
        set_ids = VIRGO_APPAREL_BY_BODY.get(body)
        if seller is None or set_ids is None:
            return []
        owned = set((getattr(me, "bag_ids", None) or {}).keys())
        owned.update((getattr(c, "equipped", lambda: {})() or {}).values())
        all_armor_looks = set()
        for script in APPAREL_VENDOR_BY_BODY.values():
            all_armor_looks.update(catalog.shop_stock(script))
        owned_look_by_type = {}
        for item_id in owned & all_armor_looks:
            rec = items.get(item_id)
            if rec is not None and rec.type in (20, 22, 23, 24):
                owned_look_by_type.setdefault(rec.type, set()).add(item_id)
        # ItemInfo types: head 20, armor 22, gloves 23, shoes 24.
        selected_types = (20, 22, 23, 24)
        out = []
        for item_id, item_type in zip(set_ids, selected_types):
            if item_id in owned:
                continue
            already = owned_look_by_type.get(item_type, set())
            if already and not all("virgo" in items.get(i).name.casefold() for i in already):
                continue
            if item_id in catalog.shop_stock(seller) and c.can_wear(item_id):
                out.append((seller, item_id))
        job = self._job_key(getattr(me, "job", ""))
        weapon_look = APPAREL_WEAPON_BY_JOB.get(job)
        weapon_stock = set(catalog.shop_stock(WEAPONS_APPAREL_VENDOR))
        if weapon_look is not None and weapon_look in weapon_stock and weapon_look not in owned:
            weapon_type = items.get(weapon_look).type if items.get(weapon_look) else None
            owned_same_type = any(
                i in WEAPON_APPAREL_IDS and items.get(i) is not None
                and items.get(i).type == weapon_type for i in owned
            )
            if not owned_same_type and c.can_wear(weapon_look):
                out.append((WEAPONS_APPAREL_VENDOR, weapon_look))
        return out

    def gear_wants(self, me) -> list[tuple[str, int]]:
        """(vendor script, item) for the gear upgrades worth buying now."""
        ctx = self._gear_context()
        if ctx is None:
            return []
        p, items, worn, rolled, entries, profile = ctx
        c = self.conn
        budget = int(getattr(me, "gold", 0) or 0) - GEAR_RESERVE
        if budget <= 0:
            return []
        offers: dict[int, str] = {}
        for script in GEAR_VENDORS:
            if self._vendor(script) is None:
                continue
            for item in c.world_catalog.shop_stock(script):
                rec = items.get(item)
                if (rec is None or rec.kind not in ("weapon", "armor") or item in offers
                        or int(rec.price or 0) > budget or not c.can_wear(item)):
                    continue
                offers[item] = script
        if not offers:
            return []
        out: list[tuple[str, int]] = []
        held = [(i, a) for _g, i, _n, a in entries
                if items.get(i) is not None and c.can_wear(i) and not G.is_apparel(items.get(i))]
        # Armor: per slot, the best shop piece against the best worn or held piece.
        for slot in G.ARMOR_SLOTS:
            have = [p.gear_score(profile, items.get(i), a) for i, a in held
                    if items.get(i).kind == "armor" and G.main_slot(items.get(i)) == slot]
            if worn.get(slot) and items.get(worn[slot]) is not None:
                have.append(p.gear_score(profile, items.get(worn[slot]), rolled.get(slot)))
            shop = [(p.gear_score(profile, items.get(i), None), i) for i in offers
                    if items.get(i).kind == "armor" and G.main_slot(items.get(i)) == slot]
            if shop:
                score, item = max(shop)
                if G.better(score, max(have) if have else None):
                    out.append((offers[item], item))
        # Lamon's level-50 jewelry: score by the character's actual build and each worn slot.
        for slot in (5, 7, 8):             # necklace, ring 1, ring 2
            have = [p.gear_score(profile, items.get(i), attrs) for i, attrs in held
                    if i in LEVEL50_JEWELRY and items.get(i).type in (25, 26)
                    and slot in items.get(i).slots]
            worn_id = worn.get(slot)
            if worn_id and items.get(worn_id) is not None:
                rec = items.get(worn_id)
                if rec.type in (25, 26) and slot in rec.slots:
                    have.append(p.gear_score(profile, rec, rolled.get(slot)))
            shop = [(p.gear_score(profile, items.get(i), None), i) for i in offers
                    if i in LEVEL50_JEWELRY and items.get(i).type in (25, 26)
                    and slot in items.get(i).slots]
            if shop:
                score, item = max(shop)
                if G.better(score, max(have) if have else None):
                    out.append((offers[item], item))
        # Weapons: the kind the class's skills need, then the best of that kind.
        job = str(getattr(me, "job", "") or "")
        learned = dict(c.skill_levels()) if hasattr(c, "skill_levels") else {}
        kinds, dual = G.weapon_plan(job, p.build_name(), learned)
        if not kinds:
            return out
        rank = lambda rec: kinds.index(rec.type) if rec.type in kinds else len(kinds)  # noqa: E731
        main, main_slot = self._main_weapon(items, worn)
        have = [(rank(items.get(i)), -p.gear_score(profile, items.get(i), a)) for i, a in held
                if items.get(i).kind == "weapon" and items.get(i).type in kinds]
        if main is not None:
            have.append((rank(main), -p.gear_score(profile, main, rolled.get(main_slot))))
        best_have = min(have) if have else None
        shop = [(rank(items.get(i)), -p.gear_score(profile, items.get(i), None), i) for i in offers
                if items.get(i).kind == "weapon" and items.get(i).type in kinds]
        buying_main = False
        if shop:
            r, neg, item = min(shop)
            if best_have is None or r < best_have[0] or (r == best_have[0] and G.better(-neg, -best_have[1])):
                out.append((offers[item], item))
                buying_main = True
        if dual and not buying_main:
            swords = [i for i, _a in held if G.can_be_offhand(items.get(i))]
            left = worn.get(G.OFF_HAND)
            left_rec = items.get(left) if left and left != 9999 else None
            has_second = bool(swords) or (left_rec is not None and left_rec.type == G.SWORD)
            if not has_second and main is not None and main.type == G.SWORD:
                spare = [(p.gear_score(profile, items.get(i), None), i) for i in offers
                         if G.can_be_offhand(items.get(i))]
                if spare:
                    out.append((offers[max(spare)[1]], max(spare)[1]))
        return out

    def outgrown(self, me) -> list[tuple[int, int, int]]:
        """(grid, item, count) of gear this character can wear but has clearly outgrown."""
        ctx = self._gear_context()
        if ctx is None:
            return []
        p, items, worn, rolled, entries, profile = ctx
        c = self.conn
        rules = getattr(c, "owner_rules", None)
        job = str(getattr(me, "job", "") or "")
        learned = dict(c.skill_levels()) if hasattr(c, "skill_levels") else {}
        kinds, dual = G.weapon_plan(job, p.build_name(), learned)
        main, main_slot = self._main_weapon(items, worn)
        left = worn.get(G.OFF_HAND)
        left_rec = items.get(left) if left and left != 9999 else None
        out = []
        for grid, item, count, attrs in entries:
            rec = items.get(item)
            if (rec is None or rec.kind not in ("weapon", "armor") or not c.can_wear(item)
                    or (rules is not None and rules.keep(item)) or G.is_apparel(rec)):
                continue                      # (an appearance item has no stats: never "outgrown")
            score = p.gear_score(profile, rec, attrs)
            if rec.kind == "armor":
                slot = G.main_slot(rec)
                cur = items.get(worn.get(slot, 0)) if worn.get(slot) else None
                if cur is not None and G.better(p.gear_score(profile, cur, rolled.get(slot)), score):
                    out.append((grid, item, count))
                continue
            if main is None or rec.type != main.type:
                continue                      # another weapon kind: it may be needed later
            if not G.better(p.gear_score(profile, main, rolled.get(main_slot)), score):
                continue
            if dual and G.can_be_offhand(rec):
                if left_rec is None or left_rec.type != G.SWORD:
                    continue                  # the second sword still to put on
                if not G.better(p.gear_score(profile, left_rec, rolled.get(G.OFF_HAND)), score):
                    continue
            out.append((grid, item, count))
        return out

    def _sells(self, vendor: str, item: int) -> bool:
        """The vendor's shop script lists the item (a new item is only asked for where it is
        known to be sold, or every trip would be another for nothing)."""
        stock = getattr(getattr(self.conn, "world_catalog", None), "shop_stock", None)
        if not callable(stock):
            return False
        try:
            return item in stock(vendor)
        except Exception:
            return False

    def class_books(self, me, build) -> list[int]:
        """Jimberry's books this character can read now and doesn't know: the guide's skills
        first (in the guide's order), then every other class skill (owner 2026-12-11, 200
        skill points: max them all), those as their book's text advises."""
        k = self.k
        if k is None or not build:
            return []
        known = getattr(self.conn, "skill_levels", lambda: {})()
        job = getattr(self.conn, "job_id", lambda: 0)()
        level = int(getattr(me, "level", 1) or 1)
        order = [name.casefold() for name, _target, _from in SKILL_ORDER.get(build, [])]
        catalog = getattr(self.conn, "world_catalog", None)
        sold = set(catalog.shop_stock(JIMBERRY)) if catalog is not None else None

        def rank(entry):
            item, book = entry
            name = str(getattr(k.skills.get(book.skill_id), "name", "")).casefold()
            return (order.index(name) if name in order else len(order), item)
        out = []
        for item, book in sorted(k.books.items(), key=rank):
            skill = k.skills.get(book.skill_id)
            if skill is None or known.get(book.skill_id, 0) > 0 or book.skill_id in REBIRTH_SKILLS:
                continue
            if sold is not None and sold and item not in sold:
                continue                                  # not on Jimberry's shelf
            if self._count(me, item) > 0 or book.skill_id in {k.books[i].skill_id for i in out}:
                continue
            in_guide = skill.name.casefold() in order
            ok, why = k.book_usable(item, job, level, known, follow_advice=not in_guide)
            if ok:
                out.append(item)
        return out

    def _worth_a_trip(self, me, wanted: dict, now: float) -> bool:
        if not wanted or int(getattr(me, "gold", 0) or 0) < MIN_GOLD:
            return False
        vials_out = self._count(me, HP_VIAL) < 5
        return vials_out or now - self.last_trip >= TRIP_EVERY

    # ---------------- the trip ----------------
    def step(self, now: float, *, in_fight: bool = False) -> bool:
        c = self.conn
        if in_fight or str(getattr(c, "map_name", "")).casefold() != "garner":
            if self.phase != "idle":
                self._reset()
            return False
        me = c.me()
        if getattr(me, "dead", False) or not getattr(me, "bag_known", True):
            return False
        if self.phase == "idle":
            if self._open_level50_chest(now, me):
                return True
            if now < self.failed_until:
                return False
            wanted = self.wanted(me)
            if not self._worth_a_trip(me, wanted, now):
                return False
            self.stops = self._order(me, wanted)
            if not self.stops:
                return False
            self.last_trip = now
            self.bought = []
            self.ticket_tried = False
            self._next_stop(now)
            if self.event is not None:
                self.event("shopping", stops=[s for s, _ in self.stops],
                           items=sum(len(items) for _, items in self.stops))
        if now < self.next_action_at:
            return True
        if self.vendor is None:
            return self._finish(now)
        handler = {"approach": self._approach, "menu": self._menu, "trade": self._trade,
                   "buying": self._check_buy, "selling": self._check_sell}.get(self.phase)
        return handler(now) if handler else self._finish(now)

    def _open_level50_chest(self, now: float, me) -> bool:
        """Open the purchased class chest in Argent only, after verifying free space."""
        c = self.conn
        if int(getattr(me, "level", 0) or 0) < 50:
            return False
        if self.pending_class_chest is not None:
            item, before, sent = self.pending_class_chest
            if self._count(me, item) < before:
                self.pending_class_chest = None
                self.class_chest_retry_at = now + 1
                if self.career is not None:
                    self.career.class_chest_opened = item
                if self.event is not None:
                    self.event("class_gear_chest_opened", item=item, rewards=list(EVANESCENCE_REWARDS[item]))
                return True
            if now - sent < 5:
                return True
            self.pending_class_chest = None
            self.class_chest_retry_at = now + 300
            if self.event is not None:
                self.event("class_gear_chest_refused", item=item)
            return False
        if now < self.class_chest_retry_at:
            return False
        chest = EVANESCENCE_CHEST.get(self._job_key(getattr(me, "job", "")))
        if chest is None or self._count(me, chest) <= 0:
            return False
        if me.bag_free() < len(EVANESCENCE_REWARDS[chest]):
            return False
        before = self._count(me, chest)               # (read before sending: the bag may update at once)
        if not c.use_item(chest):
            self.class_chest_retry_at = now + 60
            return False
        self.pending_class_chest = (chest, before, now)
        return True

    def _vendor(self, script: str):
        catalog = getattr(self.conn, "world_catalog", None)
        if catalog is None:
            return None
        return next((npc for npc in catalog.npcs_for_map("garner")
                     if str(npc.dialog_script).casefold() == script), None)

    def _order(self, me, wanted: dict) -> list:
        stops = []
        for script, items in wanted.items():
            npc = self._vendor(script)
            if npc is not None:
                stops.append((script, items, npc))
        ordered, x, y = [], me.x, me.y
        while stops:
            nxt = min(stops, key=lambda s: math.hypot(s[2].x - x, s[2].y - y))
            stops.remove(nxt)
            ordered.append(nxt)
            x, y = nxt[2].x, nxt[2].y
        return [(script, items) for script, items, _npc in ordered]

    def _next_stop(self, now: float) -> None:
        self.sold_here = False
        while self.stops:
            script, items = self.stops[0]
            self.vendor = self._vendor(script)
            if self.vendor is not None and items:
                self.phase = "approach"
                self.wait_until = now + STOP_TIMEOUT
                self.move_attempts = 0
                self.vendor_distance = math.inf
                self.npc_id = None
                return
            self.stops.pop(0)
        self.vendor = None

    def _skip_stop(self, now: float, why: str) -> bool:
        script = self.stops[0][0] if self.stops else "?"
        self.log(f"{self.conn.me().name}: skipping {self.vendor.name if self.vendor else script}: {why}")
        if self.event is not None:
            self.event("shopping_skipped", vendor=self.vendor.name if self.vendor else script, reason=why)
        if self.stops:
            self.stops.pop(0)
        self._next_stop(now)
        self.next_action_at = now + 0.5
        return True

    def _visible_npc(self):
        try:
            nearby = self.conn.nearby(1_500)
        except (AttributeError, RuntimeError):
            return None
        v = self.vendor
        return min((e for e in nearby if e.kind == "npc" and e.name.casefold() == v.name.casefold()
                    and math.hypot(e.x - v.x, e.y - v.y) <= 1_000),
                   key=lambda e: math.hypot(e.x - v.x, e.y - v.y), default=None)

    def _approach(self, now: float) -> bool:
        c, me, v = self.conn, self.conn.me(), self.vendor
        distance = math.hypot(me.x - v.x, me.y - v.y)
        if distance > TICKET_FROM and not self.ticket_tried:
            self.ticket_tried = True
            go = getattr(c, "go_to_town", None)
            if callable(go) and go():
                if self.event is not None:
                    self.event("town_ticket", distance=int(distance), why="shopping")
                self.next_action_at = now + 4
                return True
        npc = self._visible_npc()
        if distance > TALK_RADIUS or npc is None or math.hypot(npc.x - me.x, npc.y - me.y) > TALK_RADIUS:
            if now >= self.wait_until:
                return self._skip_stop(now, "could not reach the vendor")
            if distance < self.vendor_distance - 100:
                self.move_attempts = 0
            self.vendor_distance = min(self.vendor_distance, distance)
            if self.move_attempts >= 8:
                return self._skip_stop(now, "could not reach the vendor")
            self.move_attempts += 1
            target = next(((v.x + dx, v.y + dy) for dx, dy in ((0, 0), (200, 0), (0, 200), (-200, 0), (0, -200))
                           if not hasattr(c, "walkable") or c.walkable(v.x + dx, v.y + dy)), (v.x, v.y))
            long_route, along = getattr(c, "long_route", None), getattr(c, "move_along", None)
            if distance > 2_500 and callable(long_route) and callable(along):
                route = long_route(*target)
                moved = bool(route) and along(route[1:13])
            else:
                moved = c.move_to(*target)
            self.next_action_at = now + (3 if moved else 6)
            return True
        self.npc_id = npc.id
        self.dialogue_mark = c.dialogues[-1] if c.dialogues else None
        try:
            c.request_talk(npc.id)
        except (AttributeError, ValueError, RuntimeError):
            return self._skip_stop(now, "the server refused the talk")
        self.phase = "menu"
        self.wait_until = now + 8
        self.next_action_at = now + 0.5
        return True

    def _new_menu(self):
        menus = []
        for dialogue in reversed(self.conn.dialogues):
            if dialogue is self.dialogue_mark:
                break
            if dialogue.npc_id == self.npc_id and dialogue.options:
                menus.insert(0, dialogue)
        return menus[-1] if menus else None

    def _menu(self, now: float) -> bool:
        c = self.conn
        menu = self._new_menu()
        if menu is None:
            if now >= self.wait_until:
                return self._skip_stop(now, "no menu arrived")
            self.next_action_at = now + 0.5
            return True
        # "Trade" (Jimberry, Ditto); "... Item Mall goods (1 Gold)" (Senna, Marriam)
        option = next((i for i, label in enumerate(menu.options)
                       if any(w in label.casefold() for w in ("trade", "shop", "buy", "goods", "mall"))), None)
        if option is None:
            return self._skip_stop(now, "no shop in the menu")
        try:
            c.trade_pages.pop(self.npc_id, None)
            c.select_talk_option(self.npc_id, menu.page, option)
        except (AttributeError, ValueError, RuntimeError):
            return self._skip_stop(now, "the server refused the shop option")
        self.phase = "trade"
        self.wait_until = now + 8
        self.next_action_at = now + 0.5
        return True

    def _trade(self, now: float) -> bool:
        c, me = self.conn, self.conn.me()
        stock = getattr(c, "trade_pages", {}).get(self.npc_id)
        if stock is None:
            if now >= self.wait_until:
                return self._skip_stop(now, "the shop list did not arrive")
            self.next_action_at = now + 0.5
            return True
        if (not self.sold_here and self.stops and self.stops[0][0] in GEAR_VENDORS
                and hasattr(c, "sell_to_npc")):
            for grid, item, count in self.outgrown(me):
                before = self._count(me, item)
                if c.sell_to_npc(self.npc_id, grid, count):
                    self.selling = (grid, item, before, now)
                    self.phase = "selling"
                    self.wait_until = now + 5
                    self.next_action_at = now + 0.6
                    return True
            self.sold_here = True
        listed = {i for ids in stock.values() for i in ids}
        items = self.stops[0][1] if self.stops else []
        while items:
            item, count = items[0]
            if item not in listed:
                items.pop(0)
                continue
            table = getattr(c, "items", None)
            rec = table.get(item) if table is not None else None
            price = max(0, int(getattr(rec, "price", 0) or 0))
            if price:
                count = min(count, int(me.gold) // price)
            stack = max(1, int(getattr(rec, "stack", 1) or 1))
            count = min(count, stack)
            needs_slot = self._count(me, item) == 0
            if count < 1 or (needs_slot and me.bag_free() < (3 if item == EGG_OF_MORDO else 1)):
                items.pop(0)                         # no gold or no room for it: next thing
                continue
            before = self._count(me, item)           # before sending: the bag can update at once
            if not c.buy_from_npc(self.npc_id, item, count):
                items.pop(0)
                continue
            self.buying = (item, before, now)
            self.phase = "buying"
            self.wait_until = now + 6
            self.next_action_at = now + 0.5
            return True
        if self.stops:
            self.stops.pop(0)
        self._next_stop(now)
        self.next_action_at = now + 0.5
        return True

    def _check_buy(self, now: float) -> bool:
        c = self.conn
        item, before, _sent = self.buying
        have = self._count(c.me(), item)
        if have > before or now >= self.wait_until:
            if have > before:
                table = getattr(c, "items", None)
                name = getattr(table.get(item), "name", str(item)) if table is not None else str(item)
                self.bought.append(f"{have - before} {name}")
            if self.stops and self.stops[0][1]:
                self.stops[0][1].pop(0)
            self.buying = None
            self.phase = "trade"
            self.next_action_at = now + 0.4
            return True
        self.next_action_at = now + 0.4
        return True

    def _check_sell(self, now: float) -> bool:
        c = self.conn
        _grid, item, before, _sent = self.selling
        have = self._count(c.me(), item)
        if have < before or now >= self.wait_until:
            if have < before:
                table = getattr(c, "items", None)
                name = getattr(table.get(item), "name", str(item)) if table is not None else str(item)
                self.bought.append(f"sold {name}")
            else:
                self.sold_here = True         # refused: don't try the rest here
            self.selling = None
            self.phase = "trade"
            self.next_action_at = now + 0.4
            return True
        self.next_action_at = now + 0.4
        return True

    def _finish(self, now: float) -> bool:
        if self.bought:
            self.log(f"{self.conn.me().name}: bought {', '.join(self.bought)}")
            if self.event is not None:
                self.event("shopped", items=self.bought[:20])
        self._reset()
        return False

    def _reset(self) -> None:
        self.phase = "idle"
        self.stops = []
        self.vendor = None
        self.npc_id = None
        self.buying = None
        self.selling = None
        self.bought = []


class LiveBooster:
    """Keep an Amplifier of Strive running while hunting (owner 2026-12-11)."""

    def __init__(self, conn, *, log=print, event=None):
        self.conn, self.log = conn, log
        self.event = event or (lambda kind, **fields: None)
        self.pending = None              # (item, count before, sent at)
        self.next_at = 0.0
        self.map_name = None
        self.possess_at = 0.0            # next look at Fairy body (the possession skill)

    def _count(self, me, item: int) -> int:
        return int((getattr(me, "bag_ids", None) or {}).get(item, 0))

    def _choice(self, me) -> int | None:
        level = int(getattr(me, "level", 1) or 1)
        for item in ((HI_AMPLIFIER_OF_STRIVE, AMPLIFIER_OF_STRIVE) if level >= HI_AMPLIFIER_LEVEL
                     else (AMPLIFIER_OF_STRIVE,)):
            if self._count(me, item) > 0:
                return item
        return None

    def reset(self) -> None:
        """After a relog the effect may be gone: try again (the server refuses a second one)."""
        self.pending, self.next_at, self.possess_at = None, 0.0, 0.0

    def _possess(self, me, now: float) -> bool:
        """Fairy body again whenever its effect has run out, with a fairy worn."""
        c = self.conn
        level = getattr(c, "skill_levels", lambda: {})().get(FAIRY_BODY, 0)
        if level <= 0 or now < self.possess_at or not callable(getattr(c, "cast", None)):
            return False
        worn = c.equipped() if callable(getattr(c, "equipped", None)) else {}
        if not worn.get(FAIRY_SLOT):
            return False
        states = None
        if callable(getattr(c, "states", None)):
            try:
                states = frozenset(c.states(me.id))
            except Exception:
                states = None
        if states is not None and POSSESSION_STATE in states:
            self.possess_at = now + 10.0                 # still on: look again soon
            return False
        if not c.skill_ready(FAIRY_BODY):
            return False
        if not c.cast(FAIRY_BODY, None):
            self.possess_at = now + 30.0
            return False
        lasts = max(10.0, 190.0 - 10.0 * level)
        # With my states in view the end shows itself; without, wait out its time.
        self.possess_at = now + (10.0 if states is not None else lasts + 2.0)
        self.log(f"{getattr(me, 'name', '')}: Fairy Possession")
        self.event("possession", level=level, seconds=int(lasts))
        return True

    def step(self, now: float, *, hunting: bool) -> bool:
        c = self.conn
        me = c.me()
        if getattr(me, "dead", False) or not getattr(me, "bag_known", True):
            return False
        here = str(getattr(c, "map_name", "") or "")
        if here != self.map_name:
            self.map_name = here
            self.next_at = min(self.next_at, now)       # a map change may end the effect
        if self.pending is not None:
            item, before, sent = self.pending
            if self._count(me, item) < before:
                self.pending = None
                self.next_at = now + AMPLIFIER_SECONDS + 5
                self.event("booster", item=item, seconds=AMPLIFIER_SECONDS)
            elif now - sent > 5:
                self.pending = None
                self.next_at = now + 300                # refused: one is still running
            return False
        if hunting and self._possess(me, now):
            return True
        if not hunting or now < self.next_at:
            return False
        item = self._choice(me)
        if item is None:
            return False
        before = self._count(me, item)
        if not c.use_item(item):
            self.next_at = now + 60
            return False
        self.pending = (item, before, now)
        self.log(f"{getattr(me, 'name', '')}: using {c.items.name(item) if getattr(c, 'items', None) is not None else item}")
        return True


class LiveFairy:
    """Open the egg, wear the fairy, teach it its skills, feed it fruits."""

    def __init__(self, conn, *, build=lambda: None, career=None, log=print, event=None):
        self.conn, self.build, self.career, self.log, self.event = conn, build, career, log, event
        self.pending = None              # (kind, item, count before, sent at)
        self.next_at = 0.0
        self.next_fruit = 0.0
        self.refusals: dict[tuple[str, int], int] = {}   # (kind, item) -> refusals in a row
        self.level_seen = None

    def _count(self, me, item: int) -> int:
        return int((getattr(me, "bag_ids", None) or {}).get(item, 0))

    def _fairy_worn(self) -> bool:
        worn = self.conn.equipped() if callable(getattr(self.conn, "equipped", None)) else {}
        table = getattr(self.conn, "items", None)
        item = worn.get(FAIRY_SLOT)
        rec = table.get(item) if table is not None and item else None
        return rec is not None and getattr(rec, "type", None) == FAIRY_TYPE

    def step(self, now: float, *, in_fight: bool = False) -> bool:
        c = self.conn
        if in_fight or now < self.next_at:
            return False
        me = c.me()
        if getattr(me, "dead", False) or not getattr(me, "bag_known", True):
            return False
        level = getattr(me, "level", None)
        if level != self.level_seen:
            self.level_seen = level
            self.refusals.clear()                    # a new level may be what it was waiting for
        if self.pending is not None:
            kind, item, before, sent = self.pending
            used = self._count(me, item) < before
            if used or now - sent > 5:
                self.pending = None
                if used:
                    self.refusals.pop((kind, item), None)
                    self._done(kind, item)
                elif kind != "fruit":
                    # Refused: wait 1 minute, then 2, 4 ... up to 30 (live run 2026-12-11: five
                    # bots asked to wear Mordo Junior every minute for an hour, 175 refusals).
                    times = self.refusals.get((kind, item), 0) + 1
                    self.refusals[(kind, item)] = times
                    wait = min(FAIRY_RETRY_MAX, 60.0 * 2 ** (times - 1))
                    self.next_at = now + wait
                    if self.event is not None:
                        self.event("fairy_refused", what=kind, item=item, reason=self._refusal(sent),
                                   retry_in=int(wait), times=times)
                    return False
            else:
                return True
        if not self._fairy_worn():
            fairy = next((i for i, n in (me.bag_ids or {}).items() if n > 0 and self._is_fairy(i)), None)
            if fairy is not None and callable(getattr(c, "equip_fairy", None)):
                return self._use("equip", fairy, now, lambda: c.equip_fairy(fairy))
            if self._count(me, EGG_OF_MORDO) and me.bag_free() >= 2:
                return self._use("egg", EGG_OF_MORDO, now, lambda: c.use_item(EGG_OF_MORDO))
            return False
        if (self._count(me, FAIRY_POSSESSION)
                and getattr(c, "skill_levels", lambda: {})().get(FAIRY_BODY, 0) < POSSESSION_LEVEL):
            return self._use("possession", FAIRY_POSSESSION, now, lambda: c.use_item(FAIRY_POSSESSION))
        learned = set(getattr(self.career, "fairy_skills", []) or [])
        for book in pet_skills_for(self.build()):
            if book not in learned and self._count(me, book):
                return self._use("skill", book, now, lambda b=book: c.use_item(b))
        fruit = fruit_for(self.build())
        if fruit is not None and self._count(me, fruit) and now >= self.next_fruit:
            # The server refuses a fruit until the fairy's growth is full, without using it up.
            self.next_fruit = now + FRUIT_TRY_EVERY
            return self._use("fruit", fruit, now, lambda: c.use_item(fruit))
        return False

    def _refusal(self, sent: float) -> str | None:
        """The server's own reason, when it gave one (an item failure after the request)."""
        failures = getattr(self.conn, "item_failures", None) or []
        return next((reason for t, _item, reason in reversed(failures) if t >= sent - 0.5), None)

    def _is_fairy(self, item: int) -> bool:
        table = getattr(self.conn, "items", None)
        rec = table.get(item) if table is not None else None
        return rec is not None and getattr(rec, "type", None) == FAIRY_TYPE

    def _use(self, kind: str, item: int, now: float, send) -> bool:
        before = self._count(self.conn.me(), item)
        if not send():
            self.next_at = now + 30
            return False
        self.pending = (kind, item, before, now)
        self.next_at = now + 1.0
        return True

    def _done(self, kind: str, item: int) -> None:
        name = {"egg": "opened the Egg of Mordo Junior", "equip": "put on Mordo Junior",
                "skill": f"taught the fairy {item}", "fruit": "fed the fairy a Great fruit",
                "possession": "learned Fairy Possession (Standard)"}[kind]
        if kind == "skill" and self.career is not None:
            skills = list(getattr(self.career, "fairy_skills", []) or [])
            if item not in skills:
                skills.append(item)
                self.career.fairy_skills = skills
        self.log(f"{self.conn.me().name}: {name}")
        if self.event is not None:
            self.event("fairy", what=kind, item=item)
