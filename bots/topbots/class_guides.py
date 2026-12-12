"""The owner's class guides (2026-12-10, "Forsaken City class guides"): stat points and skill
points for each class up to the level 35-45 Forsaken City range.

Each build says where the next stat point goes (it can change with level or with how much of a
stat is already there) and the order in which skill points are spent. A first class follows the
second class it is heading for. Where the guide offers a choice the owner picked:
  Champion  - mixed by bot: bold characters take full STR, careful ones the CON tank build
  Seal Master - the battle build (SPR first, the rest CON)
  Voyager   - mixed by bot: bold characters full SPR, careful ones full CON
Skills are learned from books bought in shops; a skill that is not learned yet is skipped and
its points go to the next skill in the order that is (or are kept when none is).
"""
from __future__ import annotations

# ---------------------------------------------------------------- stat points
# Stat names here: str, acc, agi, con, spr (the client's Str, Acc, Agi, Con, Spr).



def stat_weights(build: str, level: int, base: dict[str, int]) -> dict[str, float]:
    """Where the next stat point goes. ``base`` holds the stats as they are now (client names)."""
    if build == "Champion (damage)":
        return {"str": 1}                                          # full STR
    if build == "Champion (tank)":
        return {"con": 3, "str": 1} if level < 40 else {"con": 1}  # 3 CON : 1 STR, all CON from 40
    if build == "Crusader":
        # Owner 2026-12-11: "crus was going to be 4 str to 1 agi" (it was set the other way round).
        return {"str": 4, "agi": 1}
    if build == "Sharpshooter":
        return {"acc": 1}                                          # full ACC (AGI only after 64)
    if build == "Cleric":
        return {"spr": 1}                                          # pure SPR
    if build == "Seal Master":
        return {"spr": 4, "con": 1}                                # battle: SPR first, the rest CON
    if build == "Voyager (SPR)":
        return {"spr": 1}                                          # owner: mixed by bot, full SPR
    if build == "Voyager (CON)":
        return {"con": 1}                                          # or full CON
    return {"con": 1}


# Every stat a build ever uses (points outside these are "misplaced").
BUILD_STATS = {
    "Champion (damage)": {"str"}, "Champion (tank)": {"con", "str"}, "Crusader": {"agi", "str"},
    "Sharpshooter": {"acc"}, "Cleric": {"spr"}, "Seal Master": {"spr", "con"},
    "Voyager (SPR)": {"spr"}, "Voyager (CON)": {"con"},
}

STAT_SUMMARY = {
    "Champion (damage)": "full STR",
    "Champion (tank)": "3 CON : 1 STR until 40, then all CON",
    "Crusader": "4 STR : 1 AGI",
    "Sharpshooter": "full ACC",
    "Cleric": "pure SPR",
    "Seal Master": "SPR first, the rest CON (battle build)",
    "Voyager (SPR)": "full SPR",
    "Voyager (CON)": "full CON",
}

# ---------------------------------------------------------------- skill points
# (skill name, level to reach, from character level). Order matters: points go to the first
# entry not done yet whose skill is learned. Names as in skillinfo.txt.
SKILL_ORDER: dict[str, list[tuple[str, int, int]]] = {
    "Champion (damage)": [
        ("Concentration", 2, 10), ("Sword Mastery", 10, 10), ("Break Armor", 3, 10),
        ("Tiger Roar", 5, 10),
        ("Greatsword Mastery", 10, 40), ("Strengthen", 10, 40),
    ],
    "Champion (tank)": [
        ("Concentration", 2, 10), ("Sword Mastery", 3, 10), ("Break Armor", 4, 10),
        ("Tiger Roar", 5, 10), ("Taunt", 1, 24),
        ("Greatsword Mastery", 5, 40), ("Strengthen", 3, 40),
        ("Blood Bull", 10, 41),                       # needs an Unsealed lv45 Tattoo to learn
        ("Greatsword Mastery", 10, 46), ("Primal Rage", 1, 46),
        ("Primal Rage", 10, 56), ("Illusion Slash", 10, 56),
        ("Berserk", 10, 70), ("Sword Mastery", 10, 70),
    ],
    "Crusader": [
        ("Concentration", 2, 10), ("Sword Mastery", 3, 10), ("Illusion Slash", 4, 10),
        ("Berserk", 5, 10), ("Illusion Slash", 10, 10),
        # 30-39: save every point (Taunt and Will of Steel are a waste)
        ("Dual Sword Mastery", 2, 40), ("Blood Frenzy", 5, 40), ("Deftness", 3, 40),
        ("Stealth", 1, 40), ("Shadow Slash", 5, 40),
    ],
    "Sharpshooter": [
        ("Range Mastery", 10, 10), ("Dual Shot", 2, 10), ("Frozen Arrow", 5, 10),
        ("Firegun Mastery", 10, 40), ("Cripple", 10, 40), ("Enfeeble", 5, 40),
        ("Headshot", 1, 40), ("Windwalk", 10, 40), ("Magma Bullet", 1, 40),
    ],
    # Owner 2026-12-11: "bolt and lightning bolt are the priority skills".
    "Cleric": [
        ("Spiritual Bolt", 10, 10), ("Heal", 1, 10), ("Vigor", 8, 10),
        ("Divine Grace", 2, 40), ("True Sight", 2, 40), ("Energy Shield", 10, 40),
        ("Tornado Swirl", 3, 40),
    ],
    "Seal Master": [
        ("Spiritual Bolt", 10, 10), ("Heal", 1, 10), ("Vigor", 8, 10),
        # then save 12 points for 40
        ("Divine Grace", 2, 40), ("True Sight", 3, 40), ("Cursed Fire", 4, 40),
        ("Shadow Insignia", 3, 40), ("Seal of Elder", 10, 40), ("Abyss Mire", 10, 40),
    ],
    "Voyager (SPR)": [
        ("Diligence", 1, 10),                         # Lightning Bolt needs Diligence Lv 1
        ("Lightning Bolt", 10, 10), ("Diligence", 10, 10), ("Current", 1, 10),
        ("Conch Armor", 5, 10),
        ("Conch Ray", 10, 40), ("Tornado", 10, 40),   # Tornado: worth it for Forsaken City
    ],
}
SKILL_ORDER["Voyager (CON)"] = SKILL_ORDER["Voyager (SPR)"]

SECOND_CLASSES = {"Swordsman": ("Champion", "Crusader"), "Hunter": ("Sharpshooter",),
                  "Herbalist": ("Cleric", "Seal Master"), "Explorer": ("Voyager",)}


def build_for(job: str, planned_first: str | None, planned_second: str | None,
              bold: bool, body: int | None = None) -> str | None:
    """The build a character follows: its class, or the second class it is heading for.
    With the body known, only a second class whose gear that body can wear (a Lance heads
    for Crusader, never Champion)."""
    known = {"newbie", "", *(k.casefold() for k in SECOND_CLASSES),
             *(s.casefold() for v in SECOND_CLASSES.values() for s in v)}
    job = (job or "").strip()
    if job.casefold() in ("newbie", ""):
        job = planned_first or ""
    if job.casefold() not in known or not job:
        return None
    job = next(k for k in [*SECOND_CLASSES, *(s for v in SECOND_CLASSES.values() for s in v)]
               if k.casefold() == job.casefold())
    if job in SECOND_CLASSES:
        seconds = [c for c in SECOND_CLASSES[job] if class_fits_body(c, body)] or list(SECOND_CLASSES[job])
        job = planned_second if planned_second in seconds else seconds[0]
    if job == "Champion":
        return "Champion (damage)" if bold else "Champion (tank)"
    if job == "Voyager":
        return "Voyager (SPR)" if bold else "Voyager (CON)"
    return job


# A build the owner assigns to a character (world config `build = "..."`, owner 2026-12-10:
# "make a new pair for the 50s ... names to match their class type"): its first and second
# class, and the bodies that suit that path. Peter (r_talk86) promotes any body, but gear keeps
# the classic rules: Champion Carsise only (2), Crusader Lance or Phyllis (1, 3), Hunter 1 or 3,
# Herbalist Phyllis or Ami (3, 4), Explorer 1, 3 or 4.
# Owner 2026-12-11: "never allow a lance to be a champ". In ItemInfo every greatsword from
# Lv35 to Lv80 is Carsise-only; a Lance tops out at the three Lv25 ones (nothing again until
# Lv85), and Mighty Strike, Primal Rage and Howl need a greatsword.
BUILD_PLANS: dict[str, tuple[str, str, frozenset]] = {
    "Champion (damage)": ("Swordsman", "Champion", frozenset({2})),
    "Champion (tank)": ("Swordsman", "Champion", frozenset({2})),
    "Crusader": ("Swordsman", "Crusader", frozenset({1, 3})),
    "Sharpshooter": ("Hunter", "Sharpshooter", frozenset({1, 3})),
    "Cleric": ("Herbalist", "Cleric", frozenset({3, 4})),
    "Seal Master": ("Herbalist", "Seal Master", frozenset({3, 4})),
    "Voyager (SPR)": ("Explorer", "Voyager", frozenset({1, 3, 4})),
    "Voyager (CON)": ("Explorer", "Voyager", frozenset({1, 3, 4})),
}
HEALER_CLASSES = frozenset({"Cleric", "Seal Master", "Herbalist"})


def class_fits_body(job: str, body: int | None) -> bool:
    """Whether a body can wear a class's gear (BUILD_PLANS); unknown body or class: yes."""
    if not body:
        return True
    bodies = [b for _first, second, b in BUILD_PLANS.values() if second == job]
    return not bodies or any(int(body) in b for b in bodies)


def build_for_body(build: str | None, body: int | None) -> str | None:
    """The owner's build when the character's real body suits it; otherwise the build with the
    same first class that does (a Lance given a Champion build heads for Crusader)."""
    if build not in BUILD_PLANS or not body or check_build(build, body) is None:
        return build
    first = BUILD_PLANS[build][0]
    return next((name for name, (f, _second, bodies) in BUILD_PLANS.items()
                 if f == first and int(body) in bodies), build)


def check_build(build: str, body: int | None) -> str | None:
    """Why an assigned build can't work (unknown, or the body can't take that class), or None."""
    if build not in BUILD_PLANS:
        return f"unknown build {build!r}; one of {', '.join(BUILD_PLANS)}"
    bodies = BUILD_PLANS[build][2]
    if body is not None and int(body) not in bodies:
        return f"{build} needs body {' or '.join(str(b) for b in sorted(bodies))}, not {body}"
    return None
