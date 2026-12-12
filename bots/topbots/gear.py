"""How good a piece of gear is for one character, from its real stats.

Owner 2026-12-11: bots should buy the better equipment so they get stronger, and keep chest
gear, which usually rolls better stats, until something really beats it. Swordsmen and
Crusaders hold two swords.

What this rests on (pinned Mothanna source and the Go-Live server scripts):

* Every copy of an item starts at the minimum of each stat range in ItemInfo.txt
  (CItemAttr::Init reads ``sXxxValu[0]``). Its own rolled values are instance attributes
  (SItemGrid::sInstAttr) that override those, and the bag and look packets carry them.
* A shop item is rolled with quality 0 and no extra stats (AttrCalculate.lua: SetItemQua
  gives 0 for NPC_SALE, CreatItemAttr returns at once for NPC_SALE), so before buying, its
  stats are exactly the range minimums. Chest and quest items roll a quality bonus and up
  to five extra stats (equips.lua for Lv30+), which is why they are usually better.
* An off-hand sword gives ``ATTR_LHAND_ITEMV`` percent of its stats (CCharacter::ChangeItem,
  sLHandValu 1): 0 normally, +8 per level of Crusader's Dual Sword Mastery (Skill_Fsz_Use).
  It matters anyway: Backstab, Shadow Slash, Numb, Blood Frenzy, Poison Dart and Stealth
  need a sword in each hand (skillinfo.txt left-hand requirement 1,1).
* Weapon kinds the class skills need (skillinfo.txt hand requirements): Champion's Mighty
  Strike, Primal Rage and Howl a greatsword; Sharpshooter's bow skills a bow, its gun skills
  a gun (a bow and a gun each take both hands); Spiritual Bolt a staff.
"""
from __future__ import annotations

# ITEMATTR ids (ItemAttrType.h): coefficients 1-22, flat values 26-47.
COE_DEF, COE_MXHP, COE_MXSP = 11, 12, 13
STR, AGI, ACC, CON, SPR, LUK, ASPD = 26, 27, 28, 29, 30, 31, 32
MNATK, MXATK, DEF, MXHP, MXSP, FLEE, HIT, CRT = 34, 35, 36, 37, 38, 39, 40, 41
HREC, SREC, MSPD, PDEF = 43, 44, 45, 47

SWORD, GREATSWORD, BOW, GUN, DAGGER, STAFF = 1, 2, 3, 4, 7, 9
MAIN_HAND, OFF_HAND = 9, 6
ARMOR_SLOTS = (2, 3, 4, 0)          # body, gloves, shoes, head
ACCESSORY_SLOTS = (5, 7, 8)         # necklace, ring 1, ring 2
APPAREL_FIRST_SLOT = 19             # appearance slots (ItemInfo: Virgo Helm 19 ... weapon looks 26-32)
FIREGUN_MASTERY = 78
DUAL_SWORD_MASTERY = 109

WEAPON_JOBS = frozenset({"Newbie", "Swordsman", "Hunter", "Champion", "Crusader", "Sharpshooter"})
CASTER_JOBS = frozenset({"Explorer", "Herbalist", "Cleric", "Seal Master", "Voyager"})
STAT_ATTR = {"str": STR, "agi": AGI, "acc": ACC, "con": CON, "spr": SPR}
UPGRADE_MARGIN = 1.03                 # a new item must beat the old by 3% (and 0.5 points)
UPGRADE_FLOOR = 0.5


def item_stats(rec, rolled: dict | None = None) -> dict[int, int]:
    """The item's stats: its range minimums, with its own rolled values on top."""
    stats = dict(rec.base_stats()) if rec is not None else {}
    stats.update(rolled or {})
    return stats


def shop_stats(rec) -> dict[int, int]:
    """What a copy bought from an NPC will have (quality 0: the minimums)."""
    return item_stats(rec, None)


class GearProfile:
    """How much each stat is worth to one character."""

    def __init__(self, job: str, build: str | None, stat_shares: dict[str, float]):
        self.job = job or ""
        self.build = build or ""
        caster = self.job in CASTER_JOBS or (self.job in ("", "Newbie") and self.build.startswith(
            ("Cleric", "Seal Master", "Voyager")))
        self.caster = caster
        top = max(stat_shares.values()) if stat_shares else 1.0
        # A point in the build's main stat is worth about two points of attack (STR gives
        # melee 1.5-2 attack a point, ACC gives a Sharpshooter 2); other build stats in
        # proportion, stats outside the build a little (CON always helps).
        self.stat_value = {k: 0.3 for k in STAT_ATTR}
        self.stat_value["con"] = 0.8
        for k, share in stat_shares.items():
            if k in self.stat_value:
                self.stat_value[k] = max(self.stat_value[k], 2.0 * share / top)
        tank = self.build == "Champion (tank)"
        self.weights = {
            MNATK: 0.1 if caster else 0.5, MXATK: 0.1 if caster else 0.5,
            DEF: 1.5 if tank else 1.0, PDEF: 0.5, MXHP: 0.12 if tank else 0.1,
            MXSP: 0.1 if caster else 0.03, HIT: 0.4, FLEE: 0.4, CRT: 0.6,
            HREC: 0.3, SREC: 0.4 if caster else 0.2, MSPD: 0.02, ASPD: 0.3,
            COE_DEF: 1.0, COE_MXHP: 1.0, COE_MXSP: 0.5 if caster else 0.1,
        }

    def score(self, stats: dict[int, int]) -> float:
        total = 0.0
        for attr, value in stats.items():
            if attr in self.weights:
                total += self.weights[attr] * value
        for name, attr in STAT_ATTR.items():
            total += self.stat_value[name] * stats.get(attr, 0)
        return total


def better(new: float, old: float | None) -> bool:
    """Worth changing: clearly higher, so two near-equal items don't swap back and forth."""
    if old is None:
        return True
    return new > old * UPGRADE_MARGIN + UPGRADE_FLOOR if old >= 0 else new > old + UPGRADE_FLOOR


def weapon_plan(job: str, build: str | None, learned: set | frozenset | dict) -> tuple[tuple, bool]:
    """(weapon kinds for the main weapon, best first; whether to hold a second sword)."""
    job = job or ""
    build = build or ""
    if job == "Champion" or (job == "Swordsman" and build.startswith("Champion")):
        return (GREATSWORD, SWORD), False         # a sword until a greatsword can be worn
    if job == "Crusader" or (job == "Swordsman" and build == "Crusader"):
        return (SWORD,), True
    if job == "Swordsman":
        return (SWORD,), False
    if job in ("Hunter", "Sharpshooter"):
        return ((GUN, BOW) if FIREGUN_MASTERY in learned else (BOW, GUN)), False
    if job in ("Herbalist", "Cleric", "Seal Master"):
        return (STAFF,), False
    if job in ("Explorer", "Voyager"):
        return (DAGGER,), False
    return (), False                               # a newbie keeps what it has


def offhand_share(learned: dict) -> float:
    """The part of an off-hand sword's stats that counts (ATTR_LHAND_ITEMV / 100)."""
    return min(1.0, 0.08 * int(learned.get(DUAL_SWORD_MASTERY, 0) or 0))


def can_be_offhand(rec) -> bool:
    return rec is not None and rec.type == SWORD and OFF_HAND in rec.slots and rec.lhand == 1


def is_apparel(rec) -> bool:
    """An appearance item: it only goes in the look slots (19 and up), never a fighting slot.
    Same item types as real gear (a Virgo Robe is type 22, a gun look type 4) but no stats, so
    it must never be worn as gear, sold as outgrown gear or picked as a weapon."""
    slots = [s for s in (getattr(rec, "slots", ()) or ()) if s >= 0]
    return bool(slots) and min(slots) >= APPAREL_FIRST_SLOT


def main_slot(rec) -> int | None:
    slots = [s for s in (rec.slots if rec is not None else ()) if s >= 0]
    return slots[0] if slots else None
