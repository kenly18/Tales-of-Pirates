"""What the bots know about the game: items, monsters, places, skills, classes, quests.

A real player learns these by playing; the bots read them. With your server this file
gets built from its data tables (ItemInfo.txt, CharacterInfo.txt, SkillInfo.txt), its
map coordinates and its quest scripts (MisScript). Until then it holds simulator data.

What's real and what's made up:
  REAL (from the game and its guides): the four characters and which classes each can
    take; the class levels (10 and 40); the trainers; the monsters and the items the
    job-change quests ask for (Cashmere, Bottle, Medicated Grass, Poisoned Fruit,
    Warrior Certificate, Old Quiver, Ninja Mask, Great Bear Tooth, Solid Rock, Panacea,
    Fancy Petal, Heart of Purity); the reward items (Short Sword, Short Bow, Mystic
    Branch, Dagger) and skills (Concentration, Range Mastery, Heal, Diligence);
    Fairy Box; the smallest bag (24 slots).
  MADE UP for the simulator: every number (levels, prices, damage, drop chances), map
    positions, the other skill and item names, and simplified quest requirements.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# ---------------- characters and classes ----------------
MODELS = ("Lance", "Carsise", "Phyllis", "Ami")
LEGAL_JOBS = {
    "Lance": {"Newbie", "Swordsman", "Hunter", "Explorer", "Crusader", "Sharpshooter", "Voyager"},
    "Carsise": {"Newbie", "Swordsman", "Champion"},
    "Phyllis": {"Newbie", "Hunter", "Herbalist", "Explorer", "Sharpshooter", "Cleric", "Seal Master", "Voyager"},
    "Ami": {"Newbie", "Herbalist", "Explorer", "Cleric", "Seal Master", "Voyager"},
}
FIRST_CLASS_LEVEL, SECOND_CLASS_LEVEL = 10, 40
BASE_OF = {"Crusader": "Swordsman", "Champion": "Swordsman", "Sharpshooter": "Hunter",
           "Cleric": "Herbalist", "Seal Master": "Herbalist", "Voyager": "Explorer"}
ROLE_OF_JOB = {"Newbie": "melee", "Swordsman": "melee", "Crusader": "melee", "Champion": "tank",
               "Hunter": "ranged", "Sharpshooter": "ranged", "Explorer": "caster", "Voyager": "caster",
               "Herbalist": "healer", "Cleric": "healer", "Seal Master": "support"}
# Where stat points go, as shares (Strength, Accuracy, Agility, Constitution, Spirit).
BUILDS = {
    "Newbie": {"str": .4, "con": .4, "agi": .2},
    "Swordsman": {"str": .5, "agi": .3, "con": .2}, "Crusader": {"str": .5, "agi": .3, "con": .2},
    "Champion": {"con": .5, "str": .4, "acc": .1},
    "Hunter": {"acc": .6, "agi": .2, "con": .2}, "Sharpshooter": {"acc": .6, "agi": .2, "con": .2},
    "Herbalist": {"spr": .7, "con": .3}, "Cleric": {"spr": .7, "con": .3}, "Seal Master": {"spr": .7, "con": .3},
    "Explorer": {"spr": .6, "con": .3, "agi": .1}, "Voyager": {"spr": .6, "con": .3, "agi": .1},
}
MAIN_STAT = {"Newbie": "str", "Swordsman": "str", "Crusader": "str", "Champion": "str",
             "Hunter": "acc", "Sharpshooter": "acc"}            # everyone else: Spirit
WEAPONS_OK = {
    "Newbie": {"sword", "dagger", "staff", "bow"},
    "Swordsman": {"sword", "greatsword"}, "Crusader": {"sword"}, "Champion": {"greatsword"},
    "Hunter": {"bow"}, "Sharpshooter": {"bow", "gun"},
    "Herbalist": {"staff"}, "Cleric": {"staff"}, "Seal Master": {"staff"},
    "Explorer": {"dagger"}, "Voyager": {"dagger"},
}
REACH = {"sword": 1.8, "greatsword": 1.8, "dagger": 1.8, "bow": 8.0, "gun": 8.0, "staff": 6.0}


def check_character(model: str, path: list[str]) -> str | None:
    """None if this character can follow this class path (e.g. ["Herbalist", "Cleric"])."""
    if model not in LEGAL_JOBS:
        return f"unknown character {model!r} (use Lance, Carsise, Phyllis or Ami)"
    for job in path:
        if job not in LEGAL_JOBS[model]:
            return f"{model} can't be a {job}; {model} can be: {', '.join(sorted(LEGAL_JOBS[model] - {'Newbie'}))}"
    if len(path) == 2 and BASE_OF.get(path[1]) != path[0]:
        return f"{path[1]} doesn't come from {path[0]}"
    return None


def can_wield(job: str, item: "ItemType") -> bool:
    return item.kind == "armor" or (item.kind == "weapon" and item.wtype in WEAPONS_OK.get(job, set()))


# ---------------- skills ----------------
@dataclass(frozen=True)
class Skill:
    name: str
    kind: str          # damage, aoe, heal, party_heal, buff_atk, buff_def, debuff, taunt, passive
    power: float = 1.0
    sp: int = 0
    cooldown: float = 0.0
    reach: float = 0.0  # 0: the weapon's reach
    lasts: float = 0.0  # buffs and debuffs
    magic: bool = False
    party: bool = False  # buffs: the whole party, not only the caster
    effect: str = ""     # debuffs: seal (they hit softer), curse (they take more), cripple (they attack slower)


SKILLS = {s.name: s for s in [
    Skill("Basic Strike", "damage", 1.5, 4, 6),
    Skill("Power Slash", "damage", 1.9, 8, 6),
    Skill("Concentration", "buff_atk", sp=8, cooldown=40, lasts=30),                 # real name
    Skill("Taunt", "taunt", sp=6, cooldown=8, reach=7),
    Skill("Guard", "buff_def", sp=10, cooldown=30, lasts=20),
    Skill("Whirlwind", "aoe", 1.2, 14, 10),
    Skill("Aimed Shot", "damage", 1.9, 7, 6),
    Skill("Range Mastery", "passive", 1.15),                                         # real name
    Skill("Crippling Shot", "debuff", 1.0, 8, 12, lasts=10, effect="cripple"),
    Skill("Rapid Fire", "damage", 2.6, 14, 10),
    Skill("Heal", "heal", 1.6, 10, 3, reach=7, magic=True),                          # real name
    Skill("Spirit Bolt", "damage", 1.6, 7, 4, reach=7, magic=True),
    Skill("Blessing", "buff_def", sp=15, cooldown=45, reach=8, lasts=40, party=True),
    Skill("Group Heal", "party_heal", 1.1, 22, 8, reach=8, magic=True),
    Skill("Holy Might", "buff_atk", sp=18, cooldown=45, reach=8, lasts=40, party=True),
    Skill("Seal", "debuff", sp=10, cooldown=10, reach=7, lasts=10, effect="seal"),
    Skill("Curse", "debuff", sp=10, cooldown=12, reach=7, lasts=10, effect="curse"),
    Skill("Coral Bolt", "damage", 1.8, 8, 5, reach=7, magic=True),
    Skill("Diligence", "passive", 1.2),                                              # real name
    Skill("Sea Storm", "aoe", 1.3, 16, 10, reach=7, magic=True),
    Skill("Fair Wind", "buff_atk", sp=15, cooldown=45, reach=8, lasts=40, party=True),
]}
# class -> [(level learned, skill)]; an advanced class keeps its base class's skills
KITS = {
    "Newbie": [(1, "Basic Strike")],
    "Swordsman": [(1, "Basic Strike"), (10, "Power Slash"), (10, "Concentration"), (12, "Taunt")],
    "Crusader": [(40, "Whirlwind")],
    "Champion": [(40, "Guard")],
    "Hunter": [(1, "Basic Strike"), (10, "Aimed Shot"), (10, "Range Mastery"), (18, "Crippling Shot")],
    "Sharpshooter": [(40, "Rapid Fire")],
    "Herbalist": [(1, "Basic Strike"), (10, "Heal"), (10, "Spirit Bolt"), (15, "Blessing")],
    "Cleric": [(40, "Group Heal"), (40, "Holy Might")],
    "Seal Master": [(40, "Seal"), (40, "Curse")],
    "Explorer": [(1, "Basic Strike"), (10, "Coral Bolt"), (10, "Diligence")],
    "Voyager": [(40, "Sea Storm"), (40, "Fair Wind")],
}


def skills_for(job: str, level: int) -> list[str]:
    jobs = [BASE_OF[job], job] if job in BASE_OF else [job]
    return [s for j in jobs for lvl, s in KITS.get(j, []) if level >= lvl]


# ---------------- items ----------------
@dataclass(frozen=True)
class ItemType:
    name: str
    kind: str            # weapon, armor, potion, material, quest, gem, rare, junk
    level: int = 0       # level needed to use it
    value: int = 1       # what a shop pays
    wtype: str = ""      # weapons: sword, greatsword, bow, gun, staff, dagger
    power: int = 0       # weapons: attack; armor: defence
    stack: int = 99      # how many fit in one bag slot
    tier: int = 0


TIER_LEVELS = [1, 8, 15, 22, 30, 38]
WEAPON_POWER = [6, 12, 20, 30, 42, 56]
ARMOR_POWER = [3, 7, 12, 18, 25, 33]
WEAPON_NAMES = {
    "sword": ["Short Sword", "Iron Sword", "Steel Sword", "Fine Sword", "Knight Sword", "Hero Sword"],
    "greatsword": ["Wooden Greatsword", "Iron Greatsword", "Steel Greatsword", "Fine Greatsword", "Knight Greatsword", "Hero Greatsword"],
    "bow": ["Short Bow", "Hunting Bow", "Composite Bow", "Fine Bow", "Ranger Bow", "Hero Bow"],
    "gun": ["Old Musket", "Iron Musket", "Steel Musket", "Fine Musket", "Ranger Musket", "Hero Musket"],
    "staff": ["Mystic Branch", "Oak Staff", "Crystal Staff", "Fine Staff", "Sage Staff", "Hero Staff"],
    "dagger": ["Dagger", "Iron Dagger", "Steel Dagger", "Fine Dagger", "Shadow Dagger", "Hero Dagger"],
}
ARMOR_NAMES = ["Cloth Tunic", "Leather Vest", "Chain Coat", "Scale Armor", "Plate Armor", "Hero Armor"]

ITEMS: dict[str, ItemType] = {}
for _wt, _names in WEAPON_NAMES.items():
    for _t, _n in enumerate(_names):
        ITEMS[_n] = ItemType(_n, "weapon", TIER_LEVELS[_t], 15 * (_t + 1) ** 2, _wt, WEAPON_POWER[_t], 1, _t)
for _t, _n in enumerate(ARMOR_NAMES):
    ITEMS[_n] = ItemType(_n, "armor", TIER_LEVELS[_t], 15 * (_t + 1) ** 2, "", ARMOR_POWER[_t], 1, _t)
for _it in [
    ItemType("Health Potion", "potion", value=4), ItemType("Spirit Potion", "potion", value=5),
    ItemType("Animal Hide", "material", value=3), ItemType("Cactus Needle", "material", value=6),
    ItemType("Broken Bone", "junk", value=2), ItemType("Torn Cloth", "junk", value=1),
    ItemType("Attack Gem", "gem", value=400, stack=20), ItemType("Defence Gem", "gem", value=400, stack=20),
    ItemType("Fairy Box", "rare", value=2000, stack=1),
]:
    ITEMS[_it.name] = _it
QUEST_ITEMS = ["Cashmere", "Bottle", "Medicated Grass", "Poisoned Fruit", "Fancy Petal", "Panacea",
               "Warrior Certificate", "Old Quiver", "Ninja Mask", "Broken Ninja Sword",
               "Great Bear Tooth", "Heart of Purity", "Solid Rock"]
for _n in QUEST_ITEMS:
    ITEMS[_n] = ItemType(_n, "quest", value=5)

SHOP = {n: ITEMS[n].value * 3 for n in ITEMS
        if ITEMS[n].kind in ("weapon", "armor") and ITEMS[n].tier <= 2}
SHOP.update({"Health Potion": 12, "Spirit Potion": 15})
BAG_SIZE, STORAGE_SIZE = 24, 48


# ---------------- monsters and places ----------------
@dataclass(frozen=True)
class MonsterType:
    name: str
    lo: int
    hi: int
    drops: tuple = ()     # (item, chance)


MONSTERS = {m.name: m for m in [
    MonsterType("Piglet", 1, 4, (("Animal Hide", .3),)),
    MonsterType("Cuddly Lamb", 3, 7, (("Cashmere", .35),)),
    MonsterType("Sleepy Snail", 3, 7, (("Fancy Petal", .3),)),
    MonsterType("Little White Deer", 5, 9, (("Animal Hide", .3),)),
    MonsterType("Snowy Piglet", 5, 9, (("Bottle", .35),)),
    MonsterType("Marsh Spirit", 7, 12, (("Poisoned Fruit", .35),)),
    MonsterType("Hopping Lizard", 7, 12, (("Medicated Grass", .35),)),
    MonsterType("Mud Monster", 7, 12, (("Panacea", .3),)),
    MonsterType("Killer Cactus", 9, 14, (("Cactus Needle", .3),)),
    MonsterType("Skeletal Warrior", 15, 22, (("Warrior Certificate", .3),)),
    MonsterType("Skeletal Archer", 15, 22, (("Old Quiver", .3),)),
    MonsterType("Ninja Mole", 22, 30, (("Ninja Mask", .15), ("Broken Ninja Sword", .3))),
    MonsterType("Polar Bear", 28, 36, (("Great Bear Tooth", .3),)),
    MonsterType("Snow Spirit", 28, 36, (("Heart of Purity", .35),)),
    MonsterType("Rock Golem", 34, 42, (("Solid Rock", .35),)),
]}
COMMON_DROPS = (("Broken Bone", .10), ("Torn Cloth", .06), ("Health Potion", .03), ("Spirit Potion", .02),
                ("Attack Gem", .006), ("Defence Gem", .006), ("Fairy Box", .001))
GEAR_DROP_CHANCE = 0.04

TOWN = ("Argent City", 60.0, 60.0, 8.0)
# name: (x, y, radius, monsters)
AREAS = {
    "Belmont Plains": (100.0, 60.0, 15.0, ("Piglet",)),
    "Lamb Meadow": (60.0, 110.0, 15.0, ("Cuddly Lamb", "Sleepy Snail")),
    "Snowfield": (20.0, 140.0, 15.0, ("Little White Deer", "Snowy Piglet")),
    "Marsh": (130.0, 120.0, 15.0, ("Marsh Spirit", "Hopping Lizard", "Mud Monster")),
    "Cactus Dunes": (180.0, 70.0, 15.0, ("Killer Cactus",)),
    "Skeleton Ruins": (170.0, 180.0, 16.0, ("Skeletal Warrior", "Skeletal Archer")),
    "Abandoned Mine": (240.0, 120.0, 15.0, ("Ninja Mole",)),
    "Icicle Ridge": (40.0, 230.0, 16.0, ("Polar Bear", "Snow Spirit")),
    "Solace Quarry": (240.0, 240.0, 16.0, ("Rock Golem",)),
}


def area_levels(area: str) -> tuple[int, int]:
    ms = [MONSTERS[m] for m in AREAS[area][3]]
    return min(m.lo for m in ms), max(m.hi for m in ms)


def where_dropped(item: str) -> list[str]:
    """The areas where some monster drops this item."""
    return [a for a, (_, _, _, ms) in AREAS.items()
            if any(item == d for m in ms for d, _ in MONSTERS[m].drops)]


def where_lives(monster: str) -> list[str]:
    return [a for a, (_, _, _, ms) in AREAS.items() if monster in ms]


# ---------------- job-change quests (simplified from the real ones) ----------------
@dataclass(frozen=True)
class Quest:
    job: str
    trainer: str
    kills: dict = field(default_factory=dict)
    items: dict = field(default_factory=dict)
    reward: str = ""


QUESTS = {q.job: q for q in [
    Quest("Swordsman", "Castle Guard Peter", {"Piglet": 12}, {"Cashmere": 3}, "Short Sword"),
    Quest("Hunter", "Icicle Swordsman Ray", {"Little White Deer": 12}, {"Bottle": 3}, "Short Bow"),
    Quest("Herbalist", "High Priest Gannon", {"Killer Cactus": 2}, {"Medicated Grass": 3}, "Mystic Branch"),
    Quest("Explorer", "Little Daniel", {"Piglet": 12}, {"Poisoned Fruit": 2}, "Dagger"),
    Quest("Crusader", "Castle Guard Peter", {"Skeletal Warrior": 10}, {"Warrior Certificate": 3}),
    Quest("Champion", "Castle Guard Peter", {}, {"Ninja Mask": 1, "Great Bear Tooth": 5, "Solid Rock": 5}),
    Quest("Sharpshooter", "Icicle Swordsman Ray", {"Skeletal Archer": 10, "Ninja Mole": 10},
          {"Old Quiver": 5, "Broken Ninja Sword": 5}),
    Quest("Cleric", "High Priest Gannon", {}, {"Panacea": 4, "Fancy Petal": 2}),
    Quest("Seal Master", "High Priest Gannon", {}, {"Heart of Purity": 10}),
    Quest("Voyager", "Little Daniel", {"Polar Bear": 10}, {"Great Bear Tooth": 3}),  # real one: deliveries to 4 islands
]}


def items_needed_for(path: list[str]) -> dict[str, int]:
    """Every quest item a class path will ever ask for."""
    need: dict[str, int] = {}
    for job in path:
        for item, n in QUESTS[job].items.items():
            need[item] = need.get(item, 0) + n
    return need
