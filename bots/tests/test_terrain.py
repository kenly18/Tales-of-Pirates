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
        for offset in range(8, len(area), 3):
            struct.pack_into("<H", area, offset, AREA_LAND)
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

    def test_astar_routes_around_obstacle_and_string_pulls_waypoints(self):
        route = self.terrain.find_path(75, 175, 275, 175)
        self.assertIsNotNone(route)
        self.assertEqual(route[0], (75, 175))
        self.assertEqual(route[-1], (275, 175))
        self.assertGreater(len(route), 2)
        for start, end in zip(route, route[1:]):
            start_cell = (start[0] // 50, start[1] // 50)
            end_cell = (end[0] // 50, end[1] // 50)
            self.assertTrue(self.terrain._line_walkable(start_cell, end_cell))

    def test_path_avoids_dangerous_monster_cells(self):
        safe = lambda x, y: (x, y) not in {(3, 3), (4, 3)}
        route = self.terrain.find_path(75, 175, 275, 175, safe_cell=safe)
        self.assertIsNotNone(route)
        self.assertEqual(route[-1], (275, 175))
        for start, end in zip(route, route[1:]):
            self.assertTrue(self.terrain._line_walkable(
                (start[0] // 50, start[1] // 50),
                (end[0] // 50, end[1] // 50), safe))

    def test_path_rejects_corner_cutting_and_unbounded_routes(self):
        route = self.terrain.find_path(75, 175, 275, 175, max_points=2)
        self.assertIsNone(route)
        self.assertIsNone(self.terrain.find_path(75, 175, 275, 175, max_expansions=1))
        self.assertIsNone(self.terrain.find_path(125, 175, 275, 175))

    def test_land_paths_do_not_cross_sea_and_respect_diagonal_corners(self):
        area = bytearray((self.map_dir / "garner.atr").read_bytes())
        struct.pack_into("<H", area, 8 + (0 * self.terrain.area_width + 1) * 3, 0)
        (self.map_dir / "garner.atr").write_bytes(area)
        terrain = TerrainMap.load(self.root, "garner")
        self.assertFalse(terrain.walkable(150, 25))

        block = bytearray((self.map_dir / "garner.blk").read_bytes())
        for x, y in ((2, 1), (1, 2)):
            offset = 8 + y * (self.terrain.width // 8) + x // 8
            block[offset] |= 1 << (7 - x % 8)
        (self.map_dir / "garner.blk").write_bytes(block)
        terrain = TerrainMap.load(self.root, "garner")
        self.assertFalse(terrain._line_walkable((1, 1), (2, 2)))
        route = terrain.find_path(75, 75, 125, 125)
        self.assertIsNotNone(route)
        self.assertGreater(len(route), 2)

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

    # ---------------- review fixes (Claude, 2026-11-29) ----------------
    def test_connections_share_one_cached_copy_per_map(self):
        first = TerrainMap.cached(self.root, "garner")
        self.assertIs(first, TerrainMap.cached(self.root, "garner"))

    def test_long_trips_are_walked_in_safe_legs(self):
        """A search that runs out of budget returns a leg toward the goal, not None."""
        size = 256
        block = bytearray(8 + size // 8 * size)
        struct.pack_into("<ii", block, 0, size, size)
        for y in range(8, size):                             # a long wall, open only at the top
            block[8 + y * (size // 8) + 16] = 0xFF           # cells 128-135 blocked
        area = bytearray(8 + (size // 2) ** 2 * 3)
        struct.pack_into("<II", area, 0, size // 2, size // 2)
        for i in range((size // 2) ** 2):
            struct.pack_into("<HB", area, 8 + i * 3, AREA_LAND, 1)
        d = Path(self.root) / "maze"
        d.mkdir()
        (d / "maze.blk").write_bytes(block)
        (d / "maze.atr").write_bytes(area)
        t = TerrainMap.load(self.root, "maze")
        start, goal = (60 * 50 + 25, 200 * 50 + 25), (200 * 50 + 25, 200 * 50 + 25)
        self.assertIsNone(t.find_path(*start, *goal, max_expansions=500))
        leg = t.find_path(*start, *goal, max_expansions=500, partial=True)
        self.assertIsNotNone(leg)
        self.assertGreater(len(leg), 1)
        self.assertLessEqual(len(leg), 32)
        for (x0, y0), (x1, y1) in zip(leg, leg[1:]):         # every step of the leg is walkable
            for k in range(21):
                self.assertTrue(t.walkable(x0 + (x1 - x0) * k / 20, y0 + (y1 - y0) * k / 20))
        full = t.find_path(*start, *goal)
        self.assertIsNotNone(full)                           # with the full budget it gets there
        self.assertLessEqual(len(full), 32)

if __name__ == "__main__":
    unittest.main()
