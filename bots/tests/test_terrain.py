import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.terrain import (  # noqa: E402
    AREA_LAND,
    AREA_NOT_FIGHT,
    TerrainMap,
    TerrainReader,
)


class TerrainReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.map_dir = self.root / "garner"
        self.map_dir.mkdir()

        block = bytearray(8 + (16 // 8) * 8)
        struct.pack_into("<ii", block, 0, 16, 8)
        block_x, block_y = 2, 3
        byte_index = 8 + block_y * 2 + block_x // 8
        block[byte_index] |= 1 << (7 - block_x % 8)
        (self.map_dir / "garner.blk").write_bytes(block)

        area_width, area_height = 4, 3
        area = bytearray(8 + area_width * area_height * 3)
        struct.pack_into("<II", area, 0, area_width, area_height)
        offset = (1 * area_width + 1) * 3 + 8
        struct.pack_into("<HB", area, offset, AREA_LAND | AREA_NOT_FIGHT, 7)
        (self.map_dir / "garner.atr").write_bytes(area)

        self.terrain = TerrainMap.load(self.root, "garner")

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_block_bitmap_the_way_the_pinned_source_does(self):
        self.assertTrue(self.terrain.walkable(100, 100))
        self.assertFalse(self.terrain.walkable(125, 175))
        self.assertFalse(self.terrain.walkable(-1, 0))
        self.assertFalse(self.terrain.walkable(800, 400))
        self.assertEqual(self.terrain.block_size(), (50, 50))

    def test_read_area_attribute_and_island_records(self):
        info = self.terrain.area_info(150, 150)
        self.assertEqual(info.mask, AREA_LAND | AREA_NOT_FIGHT)
        self.assertEqual(info.island, 7)
        self.assertTrue(info.land)
        self.assertTrue(info.safe)
        self.assertTrue(info.has_monsters)
        self.assertEqual(self.terrain.area(150, 150), AREA_LAND | AREA_NOT_FIGHT)
        self.assertEqual(self.terrain.area(-1, 0), 0)

    def test_terrain_reader_alias_is_available(self):
        alias = TerrainReader(
            self.map_dir / "garner.blk",
            self.map_dir / "garner.atr",
        )
        self.assertFalse(alias.walkable(125, 175))

    def test_real_garner_dimensions_match_the_live_map_source(self):
        root = HERE.parent / "vendor" / "candidate-sources" / "mothannakhzaleh-talesofpirate-dx9"
        garner = root / "server" / "GameServer" / "resource" / "garner"
        if not garner.is_dir():
            self.skipTest("pinned Mothanna submodule is not initialized")
        real = TerrainMap(garner / "garner.blk", garner / "garner.atr")
        self.assertEqual((real.width, real.height), (8192, 8192))
        self.assertEqual((real.area_width, real.area_height), (4096, 4096))
        self.assertIsInstance(real.walkable(0, 0), bool)


if __name__ == "__main__":
    unittest.main()
