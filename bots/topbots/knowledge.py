"""What a character can know about the game, read from the server's own files.

Everything here comes from the Go-Live resource folder the GameServer loads, so it is this
server's truth, not a guide's:

* **Skills** (`skillinfo.txt`, read like Libraries/common/src/SkillRecord.cpp): which jobs
  may learn each skill and up to what skill level, the level demand, prerequisites and the
  skill-point cost. `can_learn` mirrors `CCharacter::CanLearnSkill`
  (Server/GameServer/src/Character.cpp).
* **Skill books** (`script/calculate/variable.lua`, `Server.Player.Skill[book] = {Skill,
  MinLevel, MaxLevel}`): using a book runs `AddPlayerSkill` (`script/calculate/ItemEffect.lua`),
  which refuses a known skill or a level outside MinLevel..MaxLevel, then learns it with
  the CanLearnSkill checks. Book item 6050 teaches Newbie Strike (skill 475) at Lv 1-10.
* **Newbie chests** (`NewbieChest` in ItemEffect.lua): item 436 opens at Lv 5 with 4 free
  slots and gives the Newbie Strike book and the next chest (437, Lv 10 and a class), and so
  on every few levels.
* **Class promotions** (`script/MisScript/MissionScript*.lua`): the quest chains that end in
  `SetProfession(job)`, with their start conditions (level, current job, body type) and the
  step descriptions players see.
* **NPCs** (`npclist.txt`): name, map and position, for example "Newbie Guide - Senna".

Game guides (knowledge/GAME-REFERENCE.md) only add opinions on top (builds, map phases);
they never override these facts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

JOBS = {0: "Newbie", 1: "Swordsman", 2: "Hunter", 3: "Sailor", 4: "Explorer", 5: "Herbalist",
        6: "Artisan", 7: "Merchant", 8: "Champion", 9: "Crusader", 10: "White Knight",
        11: "Animal Tamer", 12: "Sharpshooter", 13: "Cleric", 14: "Seal Master", 15: "Captain",
        16: "Voyager", 17: "Upstart", 18: "Engineer"}          # script/calculate/JobType.lua
JOB_IDS = {v.casefold(): k for k, v in JOBS.items()}
BODIES = {1: "Lance", 2: "Carsise", 3: "Phyllis", 4: "Ami"}
NEWBIE_STRIKE_BOOK, NEWBIE_STRIKE = 6050, 475
NO_VALUE = -1


def _read(path: Path) -> str:
    return Path(path).read_text(encoding="cp1252", errors="replace")


def _int(text: str, default: int = NO_VALUE) -> int:
    try:
        return int(str(text).strip())
    except ValueError:
        return default


def _pairs(text: str) -> tuple[tuple[int, int], ...]:
    """'8,10;9,10' -> ((8, 10), (9, 10)), as Util_ResolveTextLine splits it."""
    out = []
    for part in str(text).split(";"):
        bits = part.split(",")
        if len(bits) >= 2 and bits[0].strip():
            out.append((_int(bits[0]), _int(bits[1])))
        elif len(bits) == 1 and bits[0].strip():
            out.append((_int(bits[0]), NO_VALUE))
    return tuple(out)


@dataclass(frozen=True)
class SkillInfo:
    id: int
    name: str
    jobs: tuple            # ((job or -1 for any, highest skill level), ...)
    level_demand: int      # sLevelDemand (-1: none)
    prereqs: tuple         # ((skill id, level), ...)
    point_cost: int        # chPointExpend: skill points per level

    def job_allows(self, job: int, to_level: int = 1) -> bool:
        for j, top in self.jobs:
            if j == NO_VALUE or j == job:
                return to_level <= top
        return False


@dataclass(frozen=True)
class Book:
    item_id: int
    name: str
    skill_id: int
    min_level: int | None
    max_level: int | None
    price: int = 0
    note: str = ""          # the item's description, e.g. "Class: Herbalist Level Requirement: Lv 8"

    @property
    def advised_class(self) -> int | None:
        """The class the book's description names ("Class: Swordsman ..."), if any."""
        m = re.search(r"Class:\s*([A-Za-z ]+?)\s+Level Requirement", self.note)
        return JOB_IDS.get(m.group(1).strip().casefold()) if m else None

    @property
    def advised_level(self) -> int:
        m = re.search(r"Level Requirement:\s*Lv\s*(\d+)", self.note)
        return int(m.group(1)) if m else 0


@dataclass(frozen=True)
class Chest:
    item_id: int
    name: str
    min_level: int
    needs_class: bool
    free_slots: int
    gives: tuple            # item IDs the block gives (some only to certain classes)
    next_chest: int | None
    gold: int


@dataclass(frozen=True)
class Promotion:
    job: int
    name: str                       # "Swordsman Promotion"
    min_level: int                  # LvCheck ">" n means level n+1
    from_job: int | None            # PfEqual
    bodies: tuple                   # CTypeCheck
    steps: tuple                    # what the quest log says, in order


@dataclass(frozen=True)
class Npc:
    id: int
    name: str
    map: str
    x: int
    y: int


@dataclass
class GameKnowledge:
    skills: dict = field(default_factory=dict)        # id -> SkillInfo
    books: dict = field(default_factory=dict)         # item id -> Book
    chests: dict = field(default_factory=dict)        # item id -> Chest
    promotions: dict = field(default_factory=dict)    # job id -> Promotion
    npcs: list = field(default_factory=list)
    item_names: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, resource_dir: str | Path) -> "GameKnowledge":
        root = Path(resource_dir)
        k = cls()
        items = _item_rows(root / "ItemInfo.txt")
        k.item_names = {i: row[1].strip() for i, row in items.items()}
        k.skills = _skills(root / "skillinfo.txt")
        script = root / "script"
        k.books = _books(script / "calculate" / "variable.lua", items)
        k.chests = _chests(script / "calculate" / "ItemEffect.lua", items)
        k.promotions = _promotions(sorted((script / "MisScript").glob("MissionScript*.lua")))
        k.npcs = _npcs(root / "npclist.txt")
        return k

    # ------------------------------------------------------------------ questions
    def can_learn(self, skill_id: int, job: int, level: int, known: dict) -> tuple[bool, str]:
        """CCharacter::CanLearnSkill for learning level 1 of a skill."""
        s = self.skills.get(skill_id)
        if s is None:
            return False, f"skill {skill_id} is not in skillinfo"
        if known.get(skill_id, 0) > 0:
            return False, f"already know {s.name}"
        if not s.job_allows(job, 1):
            return False, f"{s.name} is not for a {JOBS.get(job, job)}"
        if s.level_demand > level:
            return False, f"{s.name} needs level {s.level_demand}"
        for pre, lv in s.prereqs:
            if pre == NO_VALUE:
                break
            if known.get(pre, 0) < lv:
                name = self.skills[pre].name if pre in self.skills else f"skill {pre}"
                return False, f"{s.name} needs {name} Lv {lv}"
        return True, "ok"

    def book_usable(self, item_id: int, job: int, level: int, known: dict,
                    follow_advice: bool = True) -> tuple[bool, str]:
        """Would AddPlayerSkill teach this book's skill now? With follow_advice, also what the
        book's description recommends (class and level); without it, only what the server
        checks. Live run 2026-12-11: the Spiritual Bolt book says "Class: Seal Master Level
        Requirement: Lv 40", but the server (skillinfo jobs 5, 13, 14 from level 10; variable.lua
        no level limit for book 3208) teaches it to a Herbalist at 10 and the owner's guide wants
        it then; following the description left every Herbalist without an attack at level 32."""
        b = self.books.get(item_id)
        if b is None:
            return False, "not a skill book"
        if b.min_level is not None and level < b.min_level:
            return False, f"{b.name} needs level {b.min_level}"
        if b.max_level is not None and level > b.max_level:
            return False, f"{b.name} is only up to level {b.max_level}"
        ok, why = self.can_learn(b.skill_id, job, level, known)
        if not ok:
            return ok, why
        # What the book itself says: a player reads it and follows it, even where the
        # server would be laxer (most skills have no level demand in skillinfo). Not for the
        # skills the owner's guide orders (follow_advice=False): the guide wins there.
        if not follow_advice:
            return True, "ok"
        if b.advised_class is not None and b.advised_class != job:
            return False, f"{b.name} is a {JOBS.get(b.advised_class)} book"
        if level < b.advised_level:
            return False, f"{b.name} says level {b.advised_level}"
        return True, "ok"

    def chest_openable(self, item_id: int, job: int, level: int, free_slots: int) -> tuple[bool, str]:
        c = self.chests.get(item_id)
        if c is None:
            return False, "not a newbie chest"
        if level < c.min_level:
            return False, f"{c.name} opens at level {c.min_level}"
        if c.needs_class and job == 0:
            return False, f"{c.name} needs a class first"
        if free_slots < c.free_slots:
            return False, f"{c.name} needs {c.free_slots} free bag slots"
        return True, "ok"

    def classes_for(self, body: int, job: int = 0) -> list[Promotion]:
        """Promotions this character could start from its current job (body type allowed)."""
        return [p for p in self.promotions.values()
                if (p.from_job is None or p.from_job == job) and (not p.bodies or body in p.bodies)]

    def books_for(self, job: int) -> list[Book]:
        """Every book whose skill this job can learn (to shop for)."""
        return [b for b in self.books.values()
                if b.skill_id in self.skills and self.skills[b.skill_id].job_allows(job, 1)]

    def npc(self, name_part: str, map_hint: str | None = None) -> Npc | None:
        want = name_part.casefold()
        found = [n for n in self.npcs if want in n.name.casefold()]
        if map_hint:
            found = [n for n in found if map_hint.casefold() in n.map.casefold()] or found
        return found[0] if found else None


# ---------------------------------------------------------------------- parsers
ITEM_COL_NAME, ITEM_COL_PRICE, ITEM_COL_USE, ITEM_COL_DESC = 1, 22, 86, 93


def _item_rows(path: Path) -> dict[int, list[str]]:
    rows = {}
    for line in _read(path).splitlines():
        if line.startswith("//"):
            continue
        f = line.split("\t")
        i = _int(f[0]) if f else NO_VALUE
        if i >= 0 and len(f) > 1:
            rows[i] = f
    return rows


def _skills(path: Path) -> dict[int, SkillInfo]:
    """skillinfo.txt in SkillRecord.cpp's column order: id, name, fight type, job select,
    3 hand/body requirements, conch, phase, type, helpful, level demand, prerequisites,
    point cost, ..."""
    out = {}
    for line in _read(path).splitlines():
        if line.startswith("//"):
            continue
        f = line.split("\t")
        if len(f) < 14 or _int(f[0]) < 0:
            continue
        sid = _int(f[0])
        out[sid] = SkillInfo(id=sid, name=f[1].strip(), jobs=_pairs(f[3]), level_demand=_int(f[11]),
                             prereqs=_pairs(f[12]), point_cost=_int(f[13], 1))
    return out


_BOOK = re.compile(r"Server\.Player\.Skill\[(\d+)\]\s*=\s*\{\s*Skill\s*=\s*(\d+)\s*,\s*MinLevel\s*=\s*(\w+)"
                   r"\s*,\s*MaxLevel\s*=\s*(\w+)")


def _books(path: Path, items: dict) -> dict[int, Book]:
    out = {}
    if not path.is_file():
        return out
    for m in _BOOK.finditer(_read(path)):
        item, skill = int(m.group(1)), int(m.group(2))
        lo = None if m.group(3) == "nil" else _int(m.group(3), 0)
        hi = None if m.group(4) == "nil" else _int(m.group(4), 0)
        row = items.get(item, [])
        out[item] = Book(item_id=item, name=row[1].strip() if len(row) > 1 else f"book {item}",
                         skill_id=skill, min_level=lo, max_level=hi,
                         price=_int(row[ITEM_COL_PRICE], 0) if len(row) > ITEM_COL_PRICE else 0,
                         note=row[ITEM_COL_DESC].strip() if len(row) > ITEM_COL_DESC else "")
    return out


def _function_body(text: str, name: str) -> str:
    m = re.search(rf"^function {re.escape(name)}\b.*?$", text, re.M)
    if not m:
        return ""
    nxt = re.search(r"^function ", text[m.end():], re.M)
    return text[m.end(): m.end() + nxt.start()] if nxt else text[m.end():]


def _chests(path: Path, items: dict) -> dict[int, Chest]:
    """The `NewbieChest` use script: one `if GetItemID(Item) == N then` block per chest."""
    if not path.is_file():
        return {}
    body = _function_body(_read(path), "NewbieChest")
    blocks = re.split(r"\n\s*if GetItemID\(Item\) == (\d+) then", body)
    found = {}
    for i in range(1, len(blocks) - 1, 2):
        cid, block = int(blocks[i]), blocks[i + 1]
        level = re.search(r"Lv\(role\)\s*<\s*(\d+)", block)
        slots = re.search(r"GetChaFreeBagGridNum\(role\)\s*<\s*(\d+)", block)
        needs_class = bool(re.search(r"ATTR_JOB\)\s*==\s*0", block))
        # Items everyone gets are given at the block's top level; class gear sits inside
        # the job branches, between "if GetChaAttr(role, ATTR_JOB)" and its "end".
        flat = re.sub(r"if GetChaAttr\(role, ATTR_JOB\) ==.*?\n\s*end\b", "", block, flags=re.S)
        gives = tuple(int(x) for x in re.findall(r"GiveItem\(role,\s*0,\s*(\d+)", flat))
        gold = sum(int(x) for x in re.findall(r"AddMoney\(role,\s*0,\s*(\d+)\)", block))
        found[cid] = (level, slots, needs_class, gives, gold)
    out = {}
    for cid, (level, slots, needs_class, gives, gold) in found.items():
        nxt = next((g for g in gives if g in found and g != cid), None)
        row = items.get(cid, [])
        out[cid] = Chest(item_id=cid, name=row[1].strip() if len(row) > 1 else f"chest {cid}",
                         min_level=int(level.group(1)) if level else 0, needs_class=needs_class,
                         free_slots=int(slots.group(1)) if slots else 1, gives=gives,
                         next_chest=nxt, gold=gold)
    return out


_MISSION = re.compile(r'DefineMission\(\s*\d+\s*,\s*"([^"]+)"', re.M)


def _promotions(paths: list[Path]) -> dict[int, Promotion]:
    blocks: list[tuple[str, str]] = []
    for path in paths:
        text = _read(path)
        starts = list(_MISSION.finditer(text))
        for n, m in enumerate(starts):
            end = starts[n + 1].start() if n + 1 < len(starts) else len(text)
            blocks.append((m.group(1), text[m.start():end]))
    out = {}
    for name, block in blocks:
        m = re.search(r"MisResultAction\(SetProfession,\s*(\d+)\)", block)
        if not m:
            continue
        job = int(m.group(1))
        chain = [b for n2, b in blocks if n2 == name]
        first = next((b for b in chain if "LvCheck" in b), chain[0])
        lv = re.search(r'MisBeginCondition\(LvCheck,\s*"([<>=]+)",\s*(\d+)\)', first)
        min_level = int(lv.group(2)) + (1 if lv and lv.group(1) == ">" else 0) if lv else 0
        pf = re.search(r"MisBeginCondition\(PfEqual,\s*(\d+)\)", first)
        ct = re.search(r"MisBeginCondition\(CTypeCheck,\s*\{([\d,\s]+)\}\)", first)
        steps = []
        for b in chain:
            for d in re.findall(r'MisNeed\(MIS_NEED_DESP,\s*"([^"]+)"\)', b):
                text = re.sub(r"<[a-z]([^>]*)>", r"\1", d).strip()
                if text not in steps:
                    steps.append(text)
        out[job] = Promotion(job=job, name=name, min_level=min_level,
                             from_job=int(pf.group(1)) if pf else None,
                             bodies=tuple(int(x) for x in ct.group(1).split(",") if x.strip()) if ct else (),
                             steps=tuple(steps))
    return out


def _npcs(path: Path) -> list[Npc]:
    out = []
    if not path.is_file():
        return out
    for line in _read(path).splitlines():
        f = line.split("\t")
        if len(f) < 4 or _int(f[0]) < 0:
            continue
        xy = f[3].split(",")
        out.append(Npc(id=_int(f[0]), name=f[1].strip(), map=f[2].strip(),
                       x=_int(xy[0], 0), y=_int(xy[1], 0) if len(xy) > 1 else 0))
    return out
