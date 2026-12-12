"""Source-backed world catalog for the Mothanna DX9 live adapter.

Monster placements are read from ``<map>/<map>monster_conf.lua`` and NPC
placements from ``<map>/<map>npc.txt``. Character, item, skill, and map fields
follow the pinned source's raw table readers. The live catalog exposes the
simulator's ``MonsterType`` and ``(x, y, radius, monsters)`` area shapes without
replacing the simulator's intentionally separate sample data.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .catalog import MonsterType
from .live_items import ItemTable
from .live_kit import RestoreTable, SkillTable

MONSTER_LOGIC_TYPE = 5
NEVER_DROPS = {453}
DEFAULT_CLUSTER_DISTANCE = 5_000
# A map's regular monster fields come from <map>/<map>ChaSpn.txt (CChaSpawn: id, start "x,y",
# end "x,y", direction, monster IDs, counts, refresh %, refresh seconds, ..., region name).
# Big rectangles are cut into cells about this wide so characters spread over a field.
REGION_CELL = 6_000
MIN_CELL_MONSTERS = 1.0          # a cell with fewer expected monsters than this is not a hunting area
SPAWN = re.compile(
    r"\bCreateCha\s*\(\s*(\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*-?\d+\s*,\s*(-?\d+)\s*\)"
)


# An NPC shop: its script function and the item lines in it (NpcSdk.lua Weapon/Defence/Other).
SHOP_FUNCTION = re.compile(r"^(?:local\s+)?function\s+(\w+)\s*\(\s*\)[ \t]*\r?$(.*?)^end\b", re.S | re.M)
SHOP_LINE = re.compile(r"^\s*(?:Weapon|Defence|Other)\s*\(\s*(\d+)\s*\)", re.M)
# The Go-Live apparel sellers (NpcScript08.lua) keep their stock in a table and list it in a loop:
#   lance_equip = { 5427, ... },   for _, id in ipairs(go_live_vendor_stock.lance_equip) do Defence(id) end
# and the NPC's own function only calls the one that does: function gl_lance_shop() go_live_lance_apparel() end
SHOP_TABLE = re.compile(r"(\w+)\s*=\s*\{([\d,\s]+)\}")
SHOP_LOOP = re.compile(r"ipairs\(\s*\w+\.(\w+)\s*\)\s*do\s+(?:Weapon|Defence|Other)\s*\(\s*id\s*\)")
SHOP_DELEGATE = re.compile(r"^function\s+(\w+)\s*\(\s*\)\s*(\w+)\s*\(\s*\)\s*end\b", re.M)


@dataclass(frozen=True)
class LiveNpc:
    id: int
    name: str
    kind: int
    character_id: int
    x: int
    y: int
    target_x: int
    target_y: int
    region: str
    region_id: int
    dialog_script: str
    mission_script: str


@dataclass(frozen=True)
class LiveMonster:
    id: int
    name: str
    level: int
    hp: int
    catalog_type: MonsterType
    attack: int = 0                    # CharacterInfo column 66: the top of its damage range


@dataclass(frozen=True)
class HuntingSpot:
    key: str
    map_key: str
    map_name: str
    monster_id: int
    monster_name: str
    level: int
    x: int
    y: int
    radius: float
    spawn_count: int
    spawn_points: tuple[tuple[int, int], ...]


def _read_rows(path: Path) -> list[list[str]]:
    rows = []
    for raw in path.read_text(encoding="cp1252", errors="replace").splitlines():
        fields = raw.split("//", 1)[0].split("\t")
        if fields and fields[0].strip().lstrip("-").isdigit():
            rows.append(fields)
    return rows


def _integer(fields: list[str], index: int, default: int = 0) -> int:
    try:
        return int(fields[index].strip())
    except (IndexError, ValueError):
        return default


def _integer_list(value: str) -> list[int]:
    result = []
    for part in value.split(","):
        try:
            result.append(int(part.strip()))
        except ValueError:
            continue
    return result


def _coordinate(value: str) -> tuple[int, int] | None:
    values = value.split(",")
    if len(values) != 2:
        return None
    try:
        return int(values[0].strip()), int(values[1].strip())
    except ValueError:
        return None


def _cluster_points(
    points: list[tuple[int, int]],
    max_distance: int,
) -> list[tuple[tuple[int, int], ...]]:
    """Return deterministic local clusters without transitive chains across a map."""
    if not points:
        return []
    coords = sorted(set(points))
    coord_index = {coord: index for index, coord in enumerate(coords)}
    grid_size = max_distance
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, (x, y) in enumerate(coords):
        grid[(x // grid_size, y // grid_size)].append(index)

    max_distance_sq = max_distance * max_distance
    unassigned = set(range(len(coords)))
    clusters = []
    while unassigned:
        seed = min(unassigned)
        x, y = coords[seed]
        cell_x, cell_y = x // grid_size, y // grid_size
        nearby = []
        for offset_x in (-1, 0, 1):
            for offset_y in (-1, 0, 1):
                nearby.extend(grid.get((cell_x + offset_x, cell_y + offset_y), ()))
        members = tuple(
            coords[index] for index in sorted(nearby)
            if index in unassigned
            and (coords[index][0] - x) ** 2 + (coords[index][1] - y) ** 2 <= max_distance_sq
        )
        unassigned.difference_update(coord_index[point] for point in members)
        clusters.append(members)
    return clusters


class LiveWorldCatalog:
    """Mothanna map/monster/NPC data plus the already-loaded live item/skill tables."""

    def __init__(
        self,
        resource_dir: str | Path,
        items: ItemTable,
        skills: SkillTable,
        restores: RestoreTable,
        monsters: dict[str, MonsterType],
        monster_ids: dict[str, int],
        monsters_by_id: dict[int, LiveMonster],
        maps: dict[str, str],
        areas: dict[str, tuple[float, float, float, tuple[str, ...]]],
        spots: dict[str, HuntingSpot],
        spots_by_map: dict[str, tuple[HuntingSpot, ...]],
        npcs_by_map: dict[str, tuple[LiveNpc, ...]],
        warnings: tuple[str, ...],
    ):
        self.resource_dir = Path(resource_dir)
        self.items = items
        self.skills = skills
        self.restores = restores
        self.monsters = monsters
        self.monster_ids = monster_ids
        self.monsters_by_id = monsters_by_id
        self.maps = maps
        self.areas = areas
        self.spots = spots
        self.spots_by_map = spots_by_map
        self.npcs_by_map = npcs_by_map
        self.warnings = warnings

    @classmethod
    def load(
        cls,
        resource_dir: str | Path,
        items: ItemTable | None = None,
        skills: SkillTable | None = None,
        restores: RestoreTable | None = None,
        cluster_distance: int = DEFAULT_CLUSTER_DISTANCE,
    ) -> "LiveWorldCatalog":
        root = Path(resource_dir)
        if cluster_distance <= 0:
            raise ValueError("cluster_distance must be positive")
        required = ("mapinfo.txt", "CharacterInfo.txt", "ItemInfo.txt", "skillinfo.txt")
        missing = [name for name in required if not (root / name).is_file()]
        if missing:
            raise FileNotFoundError(f"resource folder is missing: {', '.join(missing)}")

        maps: dict[str, str] = {}
        for fields in _read_rows(root / "mapinfo.txt"):
            if len(fields) >= 3:
                map_key = fields[1].strip()
                if map_key:
                    maps[map_key] = fields[2].strip() or map_key
        map_keys = {key.casefold(): key for key in maps}

        item_table = items or ItemTable.load(root / "ItemInfo.txt")
        skill_table = skills or SkillTable.load(root)
        restore_table = restores or RestoreTable.load(root)
        warnings: list[str] = []

        character_rows: dict[int, dict] = {}
        for fields in _read_rows(root / "CharacterInfo.txt"):
            if len(fields) <= 61:
                warnings.append(f"CharacterInfo row {_integer(fields, 0)} is missing required columns")
                continue
            char_id = _integer(fields, 0, -1)
            if char_id < 0:
                continue
            character_rows[char_id] = {
                "name": fields[1].strip() or f"character#{char_id}",
                "logic_type": _integer(fields, 4),
                "drop_ids": _integer_list(fields[46]),
                "drop_rates": _integer_list(fields[47]),
                "quest_ids": _integer_list(fields[51]),
                "level": _integer(fields, 60),
                "hp": _integer(fields, 61),
                "attack": _integer(fields, 66),
            }

        spawned: dict[str, Counter] = {}
        spawn_points: dict[tuple[str, int], list[tuple[int, int]]] = defaultdict(list)
        for path in sorted(root.glob("*/*monster_conf.lua")):
            map_key = map_keys.get(path.parent.name.casefold(), path.parent.name)
            counts: Counter = Counter()
            for line_number, raw in enumerate(
                path.read_text(encoding="cp1252", errors="replace").splitlines(), 1
            ):
                code = raw.split("--", 1)[0]
                match = SPAWN.search(code)
                if not match:
                    continue
                monster_id, x, y = map(int, match.group(1, 2, 3))
                counts[monster_id] += 1
                spawn_points[(map_key, monster_id)].append((x, y))
            spawned.setdefault(map_key, Counter()).update(counts)

        # Live run 2026-12-09: only monster_conf.lua (the scripted one-off spawns) was read, so the
        # bots knew 623 of the ~10,400 monsters on garner: no Piglets, Lambs, Bear Cubs, Pandas,
        # Shrooms, Bees or Owlies at all. Five characters shared each one-monster point and stood
        # idle while fields of monsters stood nearby. The spawn regions are the real map.
        region_spawns: list[tuple[str, int, int, int, int, int, int, str]] = []
        for path in sorted(root.glob("*/*ChaSpn.txt")):
            map_key = map_keys.get(path.parent.name.casefold(), path.parent.name)
            counts = spawned.setdefault(map_key, Counter())
            for fields in _read_rows(path):
                if len(fields) < 6:
                    continue
                start, end = _coordinate(fields[1]), _coordinate(fields[2])
                ids, numbers = _integer_list(fields[4]), _integer_list(fields[5])
                if start is None or end is None or not ids or len(ids) != len(numbers):
                    warnings.append(f"{path.name}: spawn region {fields[0].strip()} is malformed")
                    continue
                region = (fields[10].strip() if len(fields) > 10 else "") or f"region {fields[0].strip()}"
                for monster_id, number in zip(ids, numbers):
                    if monster_id > 0 and number > 0:
                        counts[monster_id] += number
                        region_spawns.append((map_key, monster_id, *start, *end, number, region))

        spawned_ids = {monster_id for counts in spawned.values() for monster_id in counts}
        monster_labels: dict[int, str] = {}
        for monster_id in sorted(spawned_ids):
            row = character_rows.get(monster_id)
            if row is None:
                warnings.append(f"spawned character ID {monster_id} is absent from CharacterInfo.txt")
                continue
            if row["logic_type"] == MONSTER_LOGIC_TYPE:
                monster_labels[monster_id] = row["name"]

        label_counts = Counter(monster_labels.values())
        monsters: dict[str, MonsterType] = {}
        monster_ids: dict[str, int] = {}
        monsters_by_id: dict[int, LiveMonster] = {}
        item_names = {item_id: item.name for item_id, item in item_table.items.items()}
        for monster_id, name in sorted(monster_labels.items()):
            row = character_rows[monster_id]
            label = f"{name} [#{monster_id}]" if label_counts[name] > 1 else name
            if len(row["drop_ids"]) != len(row["drop_rates"]):
                warnings.append(
                    f"{monster_id} {name}: {len(row['drop_ids'])} drop IDs but "
                    f"{len(row['drop_rates'])} drop rates"
                )
            drops = []
            rates = row["drop_rates"]
            if len(rates) > 15:
                warnings.append(f"{monster_id} {name}: more than 15 drop rates; source drops nothing")
                rates = []
            for item_id, rate in zip(row["drop_ids"], rates):
                if item_id <= 0 or item_id in NEVER_DROPS or rate < 100:
                    continue
                item_name = item_names.get(item_id)
                if item_name is None:
                    warnings.append(f"{monster_id} {name}: drop item {item_id} is absent from ItemInfo.txt")
                    continue
                drops.append((item_name, min(1.0, 100 / rate)))
            monster_type = MonsterType(label, row["level"], row["level"], tuple(drops))
            monsters[label] = monster_type
            monster_ids[label] = monster_id
            monsters_by_id[monster_id] = LiveMonster(
                monster_id, name, row["level"], row["hp"], monster_type, row["attack"]
            )

        areas: dict[str, tuple[float, float, float, tuple[str, ...]]] = {}
        spots: dict[str, HuntingSpot] = {}
        map_spots: dict[str, list[HuntingSpot]] = defaultdict(list)
        for (map_key, monster_id), points in sorted(spawn_points.items()):
            monster = monsters_by_id.get(monster_id)
            if monster is None or monster.level <= 0:
                continue
            clusters = _cluster_points(points, cluster_distance)
            weights = Counter(points)
            for cluster_index, cluster in enumerate(clusters, 1):
                cluster_count = sum(weights[point] for point in cluster)
                mean_x = sum(x * weights[(x, y)] for x, y in cluster) / cluster_count
                mean_y = sum(y * weights[(x, y)] for x, y in cluster) / cluster_count
                # Choose a real spawn coordinate nearest the weighted center.
                x, y = min(cluster, key=lambda p: ((p[0] - mean_x) ** 2 + (p[1] - mean_y) ** 2, p))
                radius = max(math.hypot(px - x, py - y) for px, py in cluster)
                map_name = maps.get(map_key, map_key)
                key = f"{map_name} - {monster.catalog_type.name} #{cluster_index}"
                spot = HuntingSpot(
                    key=key, map_key=map_key, map_name=map_name, monster_id=monster_id,
                    monster_name=monster.catalog_type.name, level=monster.level, x=x, y=y,
                    radius=radius, spawn_count=cluster_count, spawn_points=cluster,
                )
                spots[key] = spot
                map_spots[map_key].append(spot)
                areas[key] = (float(x), float(y), radius, (monster.catalog_type.name,))

        for map_key, monster_id, x1, y1, x2, y2, number, region in region_spawns:
            monster = monsters_by_id.get(monster_id)
            if monster is None or monster.level <= 0:
                continue
            map_name = maps.get(map_key, map_key)
            left, right = sorted((x1, x2))
            top, bottom = sorted((y1, y2))
            columns = max(1, math.ceil((right - left) / REGION_CELL))
            rows = max(1, math.ceil((bottom - top) / REGION_CELL))
            per_cell = number / (columns * rows)
            if per_cell < MIN_CELL_MONSTERS:
                continue                              # a thin scatter over a huge area: not a field
            for column in range(columns):
                for row in range(rows):
                    cx0 = left + (right - left) * column / columns
                    cx1 = left + (right - left) * (column + 1) / columns
                    cy0 = top + (bottom - top) * row / rows
                    cy1 = top + (bottom - top) * (row + 1) / rows
                    x, y = int((cx0 + cx1) / 2), int((cy0 + cy1) / 2)
                    # The middle first, then a 3x3 grid: hunting_areas stands on the first
                    # walkable one (a field's centre can be a rock or a pond).
                    grid = [(int(cx0 + (cx1 - cx0) * (a + 0.5) / 3), int(cy0 + (cy1 - cy0) * (b + 0.5) / 3))
                            for a in range(3) for b in range(3)]
                    points = tuple(dict.fromkeys([(x, y)] + grid))
                    cell = f" {column + 1}.{row + 1}" if columns * rows > 1 else ""
                    key = f"{map_name} - {monster.catalog_type.name} @{region}{cell}"
                    spot = HuntingSpot(
                        key=key, map_key=map_key, map_name=map_name, monster_id=monster_id,
                        monster_name=monster.catalog_type.name, level=monster.level, x=x, y=y,
                        radius=math.hypot(cx1 - cx0, cy1 - cy0) / 2,
                        spawn_count=max(1, round(per_cell)), spawn_points=points,
                    )
                    spots[key] = spot
                    map_spots[map_key].append(spot)
                    areas[key] = (float(x), float(y), spot.radius, (monster.catalog_type.name,))

        npcs_by_map: dict[str, tuple[LiveNpc, ...]] = {}
        for path in sorted(root.glob("*/*npc.txt")):
            map_key = map_keys.get(path.parent.name.casefold(), path.parent.name)
            npcs = []
            for fields in _read_rows(path):
                if len(fields) < 13:
                    warnings.append(f"{path.name}: NPC row {_integer(fields, 0)} has fewer than 13 columns")
                    continue
                start = _coordinate(fields[5])
                target = _coordinate(fields[6])
                if start is None or target is None:
                    warnings.append(f"{path.name}: NPC row {_integer(fields, 0)} has invalid coordinates")
                    continue
                npcs.append(LiveNpc(
                    id=_integer(fields, 0), name=fields[1].strip(),
                    kind=_integer(fields, 2), character_id=_integer(fields, 3),
                    x=start[0], y=start[1], target_x=target[0], target_y=target[1],
                    region=fields[8].strip(), region_id=_integer(fields, 9),
                    dialog_script=fields[11].strip(), mission_script=fields[12].strip(),
                ))
            npcs_by_map[map_key] = tuple(npcs)

        return cls(
            root, item_table, skill_table, restore_table, monsters, monster_ids,
            monsters_by_id, maps, areas, spots,
            {key: tuple(value) for key, value in map_spots.items()},
            npcs_by_map, tuple(warnings),
        )

    def monster_name(self, monster_id: int) -> str | None:
        monster = self.monsters_by_id.get(int(monster_id))
        return monster.name if monster is not None else None

    def spots_for_map(self, map_name: str) -> tuple[HuntingSpot, ...]:
        key = next((name for name in self.spots_by_map if name.casefold() == map_name.casefold()), None)
        return self.spots_by_map.get(key, ()) if key is not None else ()

    @property
    def map_starts(self) -> dict[str, tuple[int, int]]:
        """A town point per map: the NPC with the most other NPCs within 3000 (the town square).

        The hurt watchdog's walk to town and the emergency return read this. It did not exist
        before 2026-12-04, so both silently did nothing (live run: no character ever walked to town).
        An NPC stands on walkable ground, so its own position is used, not a centroid.
        """
        cached = getattr(self, "_map_starts", None)
        if cached is not None:
            return cached
        out: dict[str, tuple[int, int]] = {}
        for name in {str(key).casefold() for key in self.npcs_by_map}:
            npcs = self.npcs_for_map(name)
            if not npcs:
                continue
            best = max(npcs, key=lambda a: (sum(1 for b in npcs if math.hypot(a.x - b.x, a.y - b.y) <= 3000),
                                            -a.x, -a.y))
            out[name] = (int(best.x), int(best.y))
        self._map_starts = out
        return out

    def shop_stock(self, script: str) -> tuple[int, ...]:
        """Items an NPC's shop sells: its script function's Weapon(), Defence() and Other()
        lines in script/MisScript/NpcScript*.lua (read once, then cached)."""
        stock = getattr(self, "_shop_stock", None)
        if stock is None:
            stock = {}
            folder = self.resource_dir / "script" / "MisScript"
            delegates = []
            for path in sorted(folder.glob("NpcScript*.lua")) if folder.is_dir() else ():
                text = path.read_text(encoding="cp1252", errors="replace")
                tables = {m.group(1): tuple(int(i) for i in re.findall(r"\d+", m.group(2)))
                          for m in SHOP_TABLE.finditer(text)}
                for match in SHOP_FUNCTION.finditer(text):
                    body = match.group(2)
                    ids = [int(i) for i in SHOP_LINE.findall(body)]
                    for key in SHOP_LOOP.findall(body):
                        ids.extend(tables.get(key, ()))
                    if ids:
                        stock.setdefault(match.group(1).casefold(), tuple(ids))
                delegates.extend(SHOP_DELEGATE.findall(text))
            for name, target in delegates:
                if target.casefold() in stock:
                    stock.setdefault(name.casefold(), stock[target.casefold()])
            self._shop_stock = stock
        return stock.get(str(script).casefold(), ())

    def npcs_for_map(self, map_name: str) -> tuple[LiveNpc, ...]:
        key = next((name for name in self.npcs_by_map if name.casefold() == map_name.casefold()), None)
        return self.npcs_by_map.get(key, ()) if key is not None else ()
