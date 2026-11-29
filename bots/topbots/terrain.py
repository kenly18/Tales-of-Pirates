"""Mothanna DX9 map obstacle and area attributes.

The formats are read from the pinned source:
- ``MapRes.cpp`` loads ``<map>/<map>.blk`` and ``<map>/<map>.atr``.
- ``Libraries/Util/include/util2.h`` stores obstacle bits MSB-first.
- ``Libraries/common/include/TerrainAttrib.h`` stores a two-uint header,
  followed by three-byte attribute/island records.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path


BLOCK_UNIT_WIDTH = 50
BLOCK_UNIT_HEIGHT = 50
AREA_UNIT_WIDTH = 100
AREA_UNIT_HEIGHT = 100

AREA_LAND = 0x0001
AREA_NOT_FIGHT = 0x0002
AREA_PK = 0x0004
AREA_BRIDGE = 0x0008
AREA_NO_MONSTER = 0x0010
AREA_MINE = 0x0020
AREA_FIGHT_ASK = 0x0040


@dataclass(frozen=True)
class AreaInfo:
    mask: int
    island: int

    @property
    def land(self) -> bool:
        return bool(self.mask & (AREA_LAND | AREA_BRIDGE))

    @property
    def sea(self) -> bool:
        return not bool(self.mask & (AREA_LAND | AREA_BRIDGE))

    @property
    def safe(self) -> bool:
        return bool(self.mask & AREA_NOT_FIGHT)

    @property
    def pk(self) -> bool:
        return bool(self.mask & AREA_PK)

    @property
    def has_monsters(self) -> bool:
        return not bool(self.mask & AREA_NO_MONSTER)


class TerrainMap:
    """Read one Mothanna map's block and area files."""

    def __init__(self, block_path: str | Path, area_path: str | Path):
        self.block_path = Path(block_path)
        self.area_path = Path(area_path)
        self.width, self.height, self._blocks = self._load_block(self.block_path)
        self.area_width, self.area_height, self._areas = self._load_area(self.area_path)

    @classmethod
    def load(cls, resource_dir: str | Path, map_name: str) -> "TerrainMap":
        root = Path(resource_dir)
        map_dir = root / map_name
        return cls(map_dir / f"{map_name}.blk", map_dir / f"{map_name}.atr")

    @staticmethod
    def _load_block(path: Path) -> tuple[int, int, bytes]:
        data = path.read_bytes()
        if len(data) < 8:
            raise ValueError(f"{path.name}: block file is shorter than its header")
        width, height = struct.unpack_from("<ii", data, 0)
        if width <= 0 or height <= 0 or width % 8:
            raise ValueError(f"{path.name}: invalid block dimensions {width}x{height}")
        packed_width = width // 8
        expected = 8 + packed_width * height
        if len(data) != expected:
            raise ValueError(f"{path.name}: expected {expected} bytes, found {len(data)}")
        return width, height, data[8:]

    @staticmethod
    def _load_area(path: Path) -> tuple[int, int, bytes]:
        data = path.read_bytes()
        if len(data) < 8:
            raise ValueError(f"{path.name}: area file is shorter than its header")
        width, height = struct.unpack_from("<II", data, 0)
        if width <= 0 or height <= 0:
            raise ValueError(f"{path.name}: invalid area dimensions {width}x{height}")
        expected = 8 + width * height * 3
        if len(data) != expected:
            raise ValueError(f"{path.name}: expected {expected} bytes, found {len(data)}")
        return width, height, data[8:]

    def walkable(self, x: float, y: float) -> bool:
        block_x = int(x // BLOCK_UNIT_WIDTH)
        block_y = int(y // BLOCK_UNIT_HEIGHT)
        if block_x < 0 or block_y < 0 or block_x >= self.width or block_y >= self.height:
            return False
        byte_index = block_y * (self.width // 8) + block_x // 8
        mask = 1 << (7 - block_x % 8)
        return not bool(self._blocks[byte_index] & mask)

    def area(self, x: float, y: float) -> int:
        area_x = int(x // AREA_UNIT_WIDTH)
        area_y = int(y // AREA_UNIT_HEIGHT)
        if area_x < 0 or area_y < 0 or area_x >= self.area_width or area_y >= self.area_height:
            return 0
        offset = (area_y * self.area_width + area_x) * 3
        mask, = struct.unpack_from("<H", self._areas, offset)
        return mask

    def island(self, x: float, y: float) -> int:
        area_x = int(x // AREA_UNIT_WIDTH)
        area_y = int(y // AREA_UNIT_HEIGHT)
        if area_x < 0 or area_y < 0 or area_x >= self.area_width or area_y >= self.area_height:
            return 0
        offset = (area_y * self.area_width + area_x) * 3
        return self._areas[offset + 2]

    def area_info(self, x: float, y: float) -> AreaInfo:
        return AreaInfo(mask=self.area(x, y), island=self.island(x, y))

    def block_size(self) -> tuple[int, int]:
        return BLOCK_UNIT_WIDTH, BLOCK_UNIT_HEIGHT

    def area_size(self) -> tuple[int, int]:
        return AREA_UNIT_WIDTH, AREA_UNIT_HEIGHT

    @property
    def world_width(self) -> int:
        return self.width * BLOCK_UNIT_WIDTH

    @property
    def world_height(self) -> int:
        return self.height * BLOCK_UNIT_HEIGHT


TerrainReader = TerrainMap
