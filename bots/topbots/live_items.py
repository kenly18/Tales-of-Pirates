"""The server's own item table, and a careful appraiser for the live game.

Everything here comes from the pinned Mothanna source:

* ``ItemInfo.txt`` is read the way ``CRawDataSet::_LoadRawDataInfo_Txt`` and
  ``CItemRecordSet::_ReadRawDataInfo`` read it: tab-separated, ``//`` starts a comment,
  column 0 is the ID and column 1 the name. The other columns used here:
  10 type, 16 tradable, 17 pickable, 20 stack size, 22 shop price, 24 level needed.
* Item type numbers are ``EItemType`` in ``ItemRecord.h``. Type 43 (a ship deed)
  matters to the protocol: its bag entry carries one extra 32-bit field.
* Job numbers are ``JOB_TYPE_*`` in ``JobType.h``.

The live appraiser uses the same verdict words as the simulator's ``items.Appraiser``,
but only what the table really says. It never says ``drop``, keeps anything it can't
place, and keeps every quest item: the simulator's quest lists are invented, and the
real ones are in the server's Lua scripts, which are not read yet.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .items import Verdict

JOB_NAMES = {
    0: "Newbie", 1: "Swordsman", 2: "Hunter", 3: "Sailor", 4: "Explorer", 5: "Herbalist",
    6: "Artisan", 7: "Merchant", 8: "Champion", 9: "Crusader", 10: "Sword and Shield",
    11: "Beast Tamer", 12: "Sharpshooter", 13: "Cleric", 14: "Seal Master", 15: "Captain",
    16: "Voyager", 17: "Upstart", 18: "Engineer",
}

TYPE_BOAT = 43
WEAPON_TYPES = set(range(1, 11))                 # sword, greatsword, bow, gun, blade, fist, dagger, moneybag, staff, hammer
ARMOR_TYPES = {11, 22, 23, 24}                   # shield, clothing, gloves, boots
TOOL_TYPES = {19}                                # pickaxes (all 5 type-19 items; right hand, no attack)
ACCESSORY_TYPES = {25, 26, 27}                   # necklace, ring, tattoo
AMMO_TYPES = {12, 13}                            # arrows, ammunition
KEEP_TYPES = {42: "quest item", 43: "ship deed", 44: "wings", 45: "trade certificate",
              46: "bravery certificate", 59: "guardian pet", 32: "sea egg",
              51: "ship part", 52: "ship part", 53: "ship part", 54: "ship part",
              55: "ship part", 56: "ship part"}
POTION_TYPES = {31}
SCROLL_TYPES = {36}
GENERAL_TYPES = {41}

# What each first-class quest asks the character to bring (Go-Live MissionScript01.lua):
# Swordsman (job 1) 3 Cashmere from Cuddly Lambs, Hunter (2) 3 Bottles from Snowy Piglets,
# Explorer (4) 2 Poisoned Fruits from Marsh Spirits, Herbalist (5) 3 Medicated Grass from
# Hopping Lizards. A character keeps this many of its own class's item and sells the rest.
CLASS_QUEST_ITEMS: dict[int, dict[int, int]] = {1: {1678: 3}, 2: {1779: 3}, 4: {1595: 2}, 5: {3129: 3}}

# General materials whose names say they are more than monster junk: keys, exchange tokens,
# promotion manuals and the like. They are kept even though the table calls them materials.
KEEP_NAME_WORDS = frozenset({
    "manual", "ticket", "certificate", "letter", "compass", "blueprint", "recipe", "gem", "crystal",
    "voucher", "token", "coin", "medal", "card", "fairy", "book", "chest", "scroll", "core",
    "runestone", "rune", "map", "heart", "pass", "license", "badge", "seal", "sealed", "key"})


# Owner 2026-12-11: "items from the chest that they are supposed to delete if they won't use
# them". The newbie chests (ItemEffect.lua NewbieChest, items 436-443) fill a bag with things
# no bot uses; the safe-to-trash rules protected them (manuals, tickets, consumables), bags sat
# at 20-23 of 24 and the Researching Chest (6 free slots) waited from level 20 to 35, so the
# later chests' class gear never came. These are deleted whenever they turn up.
CHEST_LEFTOVERS: dict[int, str] = {
    444: "a manual (text only)", 445: "a manual (text only)", 446: "a manual (text only)",
    447: "a manual (text only)", 448: "a manual (text only)", 449: "a manual (text only)",
    450: "a manual (text only)", 451: "a manual (text only)",
    4264: "fireworks", 3351: "fireworks", 3352: "fireworks", 3353: "fireworks",
    3845: "double drops, and the bots pick nothing up",           # Charmed Berry
    3844: "an Amplifier of Strive does the same for twice as long",  # Heaven's Berry (owner)
    4603: "the bots travel only by Ticket to Argent",             # Ticket to Shaitan
    4604: "the bots travel only by Ticket to Argent",             # Ticket to Icicle
    3847: "the bots travel only by Ticket to Argent",             # Ticket to Abandon Mine 1
}
# Never trashed, whatever the bag (and nothing uses them on its own).
KEEP_ITEMS: dict[int, str] = {
    9621: "owner 2026-12-11: they will need it later",            # Null Experience Stone
}
# Starter gear (Newbie and Novice pieces): deleted from the bag once the character has its class.
# A piece still worn stays on until the gear system replaces it.
STARTER_GEAR = frozenset({8, 9, 289, 465, 641, 4308, 4309, 4310})


def sellable_material(item) -> bool:
    """Monster junk a player sells to any shop: a cheap, tradable general material.

    Live run 2026-12-09: every drop whose item ID appeared anywhere in a mission script (as any
    number: coordinates, NPC and mission IDs) was kept, so Octopus Ink, Animal Sweat, Squidy
    Caps and Conches were never sold and 27 of 50 bags were full. The quest items a character
    actually needs are kept by CLASS_QUEST_ITEMS instead.
    """
    if item is None or item.type not in GENERAL_TYPES or not item.tradable:
        return False
    if not 1 <= item.price < 500:
        return False
    words = set(re.findall(r"[a-z]+", item.name.casefold()))
    return not words & KEEP_NAME_WORDS

COL_TYPE, COL_TRADE, COL_PICK, COL_DELETE, COL_STACK, COL_PRICE, COL_LEVEL = 10, 16, 17, 19, 20, 22, 24
# CItemRecord column order (ItemRecord.cpp): price, body types, level, jobs, title, fame,
# equip slots (szAbleLink), slots it also takes (szNeedLink). Jobs "-1" means any job.
COL_BODY, COL_JOBS, COL_SLOTS, COL_NEED = 23, 25, 28, 29
# Stats (ItemRecord.cpp, the order CItemAttr::Init copies them): columns 31-51 are the
# percentage bonuses (ITEMATTR_COE_STR = 1 .. COE_COL = 21), 52-73 the flat bonuses as
# "min,max" (ITEMATTR_VAL_STR = 26 .. VAL_PDEF = 47). An item starts at the minimum
# (CItemAttr::Init reads [0]); its own rolled values arrive as instance attributes.
COL_COE_FIRST, COL_COE_LAST, COL_VAL_FIRST, COL_VAL_LAST, COL_LHAND = 31, 51, 52, 73, 74


@dataclass(frozen=True)
class LiveItem:
    id: int
    name: str
    type: int
    pickable: bool = True
    tradable: bool = True
    stack: int = 1
    price: int = 0
    level: int = 0
    bodies: tuple = ()             # character models (1-4) that can wear it
    jobs: tuple = ()               # job IDs; (-1,) is any job
    slots: tuple = ()              # equipment slots it can go in (enumEQUIP_*)
    deletable: bool = False         # ItemInfo column 19; server permits whole-stack deletion
    need: tuple = ()               # other slots it occupies (two-handed weapons: 9 and 6)
    base: tuple = ()               # ((ITEMATTR id, minimum value), ...) for nonzero stats
    top: tuple = ()                # ((ITEMATTR id, maximum value), ...)
    lhand: int = 0                 # sLHandValu: 1 when it can be an off-hand weapon

    def base_stats(self) -> dict[int, int]:
        """The stats every copy starts with (a shop item keeps exactly these)."""
        return dict(self.base)

    def wearable_by(self, job: int, body: int, level: int) -> bool:
        """Mirror of CCharacter::CanEquipItem: body type, then level, then job."""
        if self.bodies and body not in self.bodies:
            return False
        if level < self.level:
            return False
        return not self.jobs or -1 in self.jobs or job in self.jobs

    @property
    def kind(self) -> str:
        t = self.type
        if t in WEAPON_TYPES:
            return "weapon"
        if t in TOOL_TYPES:
            return "tool"             # never worn as gear: holding one leaves no basic attack
        if t in ARMOR_TYPES or t in ACCESSORY_TYPES:
            return "armor"
        if t in POTION_TYPES:
            return "potion"
        if t in AMMO_TYPES or t in SCROLL_TYPES:
            return "supply"
        if t in KEEP_TYPES:
            return "keep"
        if t in GENERAL_TYPES:
            return "material"
        return "unknown"


def _ints(fields: list[str], i: int) -> tuple:
    if i >= len(fields):
        return ()
    out = []
    for part in fields[i].split(","):
        try:
            out.append(int(part.strip()))
        except ValueError:
            pass
    return tuple(out)


def _int(fields: list[str], i: int, default: int = 0) -> int:
    try:
        return int(fields[i].strip()) if i < len(fields) and fields[i].strip() else default
    except ValueError:
        return default


def _stat_pairs(fields: list[str], which: int) -> tuple:
    """((ITEMATTR id, value), ...) from the stat columns; which=0 the minimum, 1 the maximum.
    A coefficient column holds one number used for both."""
    out = []
    for col in range(COL_COE_FIRST, min(COL_VAL_LAST, len(fields) - 1) + 1):
        parts = _ints(fields, col)
        if not parts:
            continue
        value = parts[min(which, len(parts) - 1)] if col >= COL_VAL_FIRST else parts[0]
        if value:
            attr = col - 30 if col <= COL_COE_LAST else col - 26
            out.append((attr, value))
    return tuple(out)


class ItemTable:
    def __init__(self, items: dict[int, LiveItem] | None = None):
        self.items = items or {}

    @classmethod
    def load(cls, path: str | Path) -> "ItemTable":
        items: dict[int, LiveItem] = {}
        for raw in Path(path).read_text(encoding="cp1252", errors="replace").splitlines():
            line = raw.split("//", 1)[0]
            fields = line.split("\t")
            if len(fields) < 2:
                continue
            try:
                item_id = int(fields[0].strip())
            except ValueError:
                continue
            items[item_id] = LiveItem(
                id=item_id, name=fields[1].strip() or f"item#{item_id}",
                type=_int(fields, COL_TYPE), tradable=_int(fields, COL_TRADE, 1) == 1,
                pickable=_int(fields, COL_PICK, 1) == 1, stack=max(1, _int(fields, COL_STACK, 1)),
                price=_int(fields, COL_PRICE), level=_int(fields, COL_LEVEL),
                bodies=tuple(b for b in _ints(fields, COL_BODY) if b > 0),
                jobs=_ints(fields, COL_JOBS), slots=tuple(x for x in _ints(fields, COL_SLOTS) if x >= 0),
                deletable=_int(fields, COL_DELETE) == 1,
                need=tuple(x for x in _ints(fields, COL_NEED) if x >= 0),
                base=_stat_pairs(fields, 0), top=_stat_pairs(fields, 1),
                lhand=_int(fields, COL_LHAND))
        return cls(items)

    def get(self, item_id: int) -> LiveItem | None:
        return self.items.get(item_id)

    def name(self, item_id: int) -> str:
        item = self.items.get(item_id)
        return item.name if item else f"item#{item_id}"

    def get_by_name(self, name: str):
        needle = name.casefold()
        return next((item for item in self.items.values()
                     if item.name.casefold() == needle), None)

    def is_boat(self, item_id: int) -> bool | None:
        """True or False from the table; None when the item is not in it."""
        item = self.items.get(item_id)
        return None if item is None else item.type == TYPE_BOAT

    def __len__(self) -> int:
        return len(self.items)


class LiveAppraiser:
    """What a careful player would do with each item, from the real table only."""

    def __init__(self, table: ItemTable, potion_goal: int = 10, stall_price: int = 500,
                 has_stall: bool = True, resource_dir: str | Path | None = None):
        self.table, self.potion_goal = table, potion_goal
        self.stall_price, self.has_stall = stall_price, has_stall
        self._script_refs_known = False
        self._script_item_refs: frozenset[int] = frozenset()
        if resource_dir is not None:
            self._script_item_refs, self._script_refs_known = _script_item_references(
                table, Path(resource_dir) / "script")

    def use_script_references(self, refs: tuple) -> None:
        """Take the mission-script item references already read for another connection."""
        self._script_item_refs, self._script_refs_known = refs

    def safe_to_discard(self, item_id: int, job: int | None = None) -> bool:
        """Only delete cheap, explicitly deletable general drops unused by mission scripts,
        chest leftovers, starter gear once the character has a class (job), or anything
        deletable the owner marked as junk (never what the owner said to keep)."""
        item = self.table.get(int(item_id))
        rules = getattr(self, "owner_rules", None)
        rule = rules.item_rule(item_id) if rules is not None else None
        if item is None or rule == "keep" or int(item_id) in KEEP_ITEMS:
            return False
        if rule == "junk":
            return bool(item.deletable)
        if int(item_id) in CHEST_LEFTOVERS:
            return bool(item.deletable)
        if int(item_id) in STARTER_GEAR:
            return bool(item.deletable) and bool(job)
        # Owner 2026-12-09: junk may simply be trashed, which saves a trip to Ditto. The
        # character's own class-quest item (keep_items) is never trashed.
        if int(item_id) in (getattr(self, "keep_items", None) or {}):
            return False
        if item.deletable and sellable_material(item):
            return True
        if not self._script_refs_known:
            return False
        if item.type not in GENERAL_TYPES or not item.deletable or not (1 <= item.price <= 50):
            return False
        if item.id in self._script_item_refs:
            return False
        protected_terms = ("recipe", "gem", "voucher", "crystal", "catalyst", "stabiliz", "strengthen",
                           "forge", "fairy", "ticket", "berry", "fruit", "cake", "book", "chest",
                           "apparel", "fashion", "scroll", "potion", "card", "coin", "token",
                           "medal", "statue", "event", "rare", "lucky", "mystic", "demonic",
                           "mine", "crab", "wing", "mushroom", "heart", "wood", "ore")
        name = item.name.casefold()
        return not any(term in name for term in protected_terms)

    def leftover_candidate(self, bag_slots: dict[int, tuple[int, int]], job: int | None = None,
                           worn_slots=None, blocked=()):
        """A chest leftover or outgrown starter piece in the bag (grid, item, count, name), or
        None. A starter piece goes only when something is already worn where it would go.
        ``blocked``: items not to try now (the server refused to delete them)."""
        blocked_ids = set(blocked)
        for grid, (item_id, count) in sorted(bag_slots.items()):
            if count <= 0 or not (item_id in CHEST_LEFTOVERS or item_id in STARTER_GEAR):
                continue
            if item_id in blocked_ids:
                continue
            if item_id in STARTER_GEAR and worn_slots is not None:
                item = self.table.get(item_id)
                if item is None or not any(slot in worn_slots for slot in item.slots):
                    continue
            if self.safe_to_discard(item_id, job):
                return int(grid), item_id, count, self.table.name(item_id)
        return None

    def discard_candidate(self, bag_slots: dict[int, tuple[int, int]], blocked=(), job: int | None = None):
        """Return the lowest-value safe stack first, or None."""
        blocked_ids = set(blocked)
        candidates = []
        for grid, (item_id, count) in bag_slots.items():
            item = self.table.get(item_id)
            if count > 0 and item_id not in blocked_ids and self.safe_to_discard(item_id, job):
                candidates.append((item.price, -count, int(grid), item_id, count, item.name))
        if not candidates:
            return None
        _price, _count, grid, item_id, count, name = min(candidates)
        return grid, item_id, count, name

    def judge(self, item_id: int, me) -> Verdict:
        item = self.table.get(item_id)
        if item is None or item.kind == "unknown":
            return Verdict("later", "not in the item table as a known type, so I'm keeping it", 50)
        held = sum(q for i, q in getattr(me, "bag_ids", {}).items() if i == item_id)
        to_players = "stall" if self.has_stall and item.tradable else "store"
        if item.kind == "keep":
            return Verdict("quest" if item.type == 42 else "store", f"{KEEP_TYPES[item.type]}: always kept", 180)
        if item.kind == "potion":
            if held > 2 * self.potion_goal + 5:
                return Verdict("sell" if item.tradable else "use", "more than I need", item.price)
            return Verdict("use", "for fights", 30)
        if item.kind == "supply":
            return Verdict("use", "ammunition and scrolls are used up", 25)
        if item.kind in ("weapon", "armor"):
            if item.level > me.level + 6:
                return Verdict(to_players, f"needs level {item.level}; worth more to other players",
                               item.price * 2)
            if item.price >= self.stall_price:
                return Verdict("later", "might be an upgrade; gear stats are not read yet", 120)
            return Verdict("sell", "cheap gear", item.price)
        if not item.tradable:
            return Verdict("store", "can't be traded, so it isn't sold", 40)
        if item.price >= self.stall_price:
            return Verdict(to_players, "valuable: never sold to a shop", item.price)
        return Verdict("sell", "basic stuff for the shop", item.price)

    def worth_picking(self, item_id: int, me) -> bool:
        item = self.table.get(item_id)
        if item is not None and not item.pickable:
            return False                      # the server refuses it (enumITEMOPT_ERROR_UNPICKUP)
        return me.bag_free() > 0


_SCRIPT_REFERENCE_CACHE: dict[str, tuple[frozenset[int], bool]] = {}


def _script_item_references(table: ItemTable, script_dir: Path) -> tuple[frozenset[int], bool]:
    """Fail closed unless mission scripts were read; conservatively protect referenced items."""
    key = str(script_dir.resolve()).casefold()
    cached = _SCRIPT_REFERENCE_CACHE.get(key)
    if cached is not None:
        return cached
    if not script_dir.is_dir():
        result = (frozenset(), False)
        _SCRIPT_REFERENCE_CACHE[key] = result
        return result

    item_ids = set(table.items)
    used: set[int] = set()
    names_to_ids: dict[str, set[int]] = {}
    for item in table.items.values():
        if item.type in GENERAL_TYPES and 1 <= item.price <= 50 and item.name:
            names_to_ids.setdefault(item.name.casefold(), set()).add(item.id)
    number_pattern = re.compile(r"(?<!\d)\d{1,6}(?!\d)")
    string_patterns = (
        re.compile(r'"((?:\\.|[^"\\])*)"'),
        re.compile(r"'((?:\\.|[^'\\])*)'"),
    )
    mission_scripts = [
        path for path in script_dir.rglob("*.lua")
        if path.relative_to(script_dir).parts
        and path.relative_to(script_dir).parts[0].casefold() == "misscript"
    ]
    if not mission_scripts:
        result = (frozenset(), False)
        _SCRIPT_REFERENCE_CACHE[key] = result
        return result
    files_seen = 0
    for path in mission_scripts:
        try:
            script = path.read_text(encoding="cp1252", errors="replace")
        except OSError:
            continue
        files_seen += 1
        for match in number_pattern.finditer(script):
            value = int(match.group())
            if value in item_ids:
                used.add(value)
        for string_pattern in string_patterns:
            for match in string_pattern.finditer(script):
                used.update(names_to_ids.get(match.group(1).casefold(), ()))
    result = (frozenset(used), files_seen == len(mission_scripts))
    _SCRIPT_REFERENCE_CACHE[key] = result
    return result
