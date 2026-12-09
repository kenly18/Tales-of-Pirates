"""Live run 2026-12-09: bots stood still with monsters in view (owner's screenshots).

The character only knew the scripted one-off spawn points of its map (623 of ~10,400 monsters on
Ascaron) and every look around was capped at 1,200 units, under half of what the game shows.
"""
import math
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.game import Entity  # noqa: E402
from topbots.live_character import LiveCharacter, hunting_areas  # noqa: E402
from topbots.live_party import PartySettings  # noqa: E402


class FakeConn:
    def __init__(self, entities):
        self.entities, self.moves = entities, []
        self.me_ = SimpleNamespace(x=0.0, y=0.0, level=10)

    def me(self):
        return self.me_

    def nearby(self, radius):
        return [e for e in self.entities if math.hypot(e.x, e.y) <= radius]

    def move_to(self, x, y):
        self.moves.append((x, y))
        return True

    def walkable(self, x, y):
        return True


def _character(entities):
    ch = LiveCharacter.__new__(LiveCharacter)
    ch.conn = FakeConn(entities)
    ch.s = PartySettings()
    ch.state = SimpleNamespace(last_move=-100.0, gone={}, timer_intervals={})
    return ch


class SeeingTheField(unittest.TestCase):
    def test_the_default_view_reaches_about_a_screen(self):
        self.assertGreaterEqual(PartySettings().perception_radius, 2500)

    def test_with_nothing_in_reach_it_walks_to_a_monster_it_can_see(self):
        piglet = Entity(1, "monster", "Piglet", 2500.0, 0.0, level=10, hp=100, max_hp=100)
        ch = _character([piglet])
        ch._wander((0.0, 0.0), now=10.0)
        self.assertEqual(ch.conn.moves, [(2500.0, 0.0)], "it wandered at random instead")

    def test_it_still_ignores_monsters_off_screen_and_far_too_strong(self):
        far = Entity(1, "monster", "Piglet", 9000.0, 0.0, level=10, hp=100, max_hp=100)
        strong = Entity(2, "monster", "Bear", 1500.0, 0.0, level=40, hp=100, max_hp=100)
        ch = _character([far, strong])
        ch._wander((0.0, 0.0), now=10.0)
        self.assertTrue(ch.conn.moves)
        self.assertNotIn((9000.0, 0.0), ch.conn.moves)
        self.assertNotIn((1500.0, 0.0), ch.conn.moves)


class KnowingTheMap(unittest.TestCase):
    def test_spawn_regions_become_hunting_areas_on_walkable_ground(self):
        # A ChaSpn field whose middle is water: the area stands on a walkable grid point.
        spot = SimpleNamespace(key="garner - Piglet @Argent 5A", monster_id=237, monster_name="Piglet",
                               level=10, x=195000, y=256300, spawn_count=8,
                               spawn_points=((195000, 256300), (191000, 253000), (199000, 259000)))
        sea = SimpleNamespace(key="garner - Sea Jelly @Sea", monster_id=300, monster_name="Sea Jelly",
                              level=26, x=10000, y=10000, spawn_count=40, spawn_points=((10000, 10000),))
        catalog = SimpleNamespace(spots_for_map=lambda m: (spot, sea), monsters_by_id={})
        areas = hunting_areas(catalog, "garner", walkable=lambda x, y: (x, y) == (191000, 253000))
        self.assertEqual([(a["monster"], a["x"], a["y"], a["spawns"]) for a in areas],
                         [("Piglet", 191000.0, 253000.0, 8)])


class SpawnRegionFile(unittest.TestCase):
    """<map>/<map>ChaSpn.txt rows become hunting spots, big rectangles cut into cells."""

    def _resources(self, chaspn: str) -> str:
        import tempfile
        from topbots.live_catalog import MONSTER_LOGIC_TYPE
        d = Path(tempfile.mkdtemp())
        (d / "garner").mkdir()
        (d / "mapinfo.txt").write_text("//ID\tFile\tName\n1\tgarner\tAscaron\t1\n", encoding="cp1252")
        rows = []
        for monster_id, name, level in ((237, "Piglet", 10), (119, "Mini Bee", 5)):
            f = [""] * 70
            f[0], f[1], f[4], f[60], f[61] = str(monster_id), name, str(MONSTER_LOGIC_TYPE), str(level), "100"
            rows.append("\t".join(f))
        (d / "CharacterInfo.txt").write_text("\n".join(rows) + "\n", encoding="cp1252")
        (d / "ItemInfo.txt").write_text("1\tNewbie Sword\n", encoding="cp1252")
        (d / "skillinfo.txt").write_text("", encoding="cp1252")
        (d / "garner" / "garnerChaSpn.txt").write_text(chaspn, encoding="cp1252")
        return str(d)

    def test_a_region_becomes_cells_with_their_share_of_the_monsters(self):
        from topbots.live_catalog import LiveWorldCatalog
        text = ("//spawnid\tstartpos\tendpos\tdirection\tmonsterID\tcount\tRfprobability\tRFTime\t"
                "commotion\tnote\tRegion ID\n"
                "15\t190000,251600\t200000,261000\t-1\t237\t31\t100\t10\t40\t0\tArgent 5A\n"
                "14\t157500,251600\t202200,261000\t-1\t119,237\t9,9\t100,100\t10,10\t40\t0\tArgent 5\n")
        cat = LiveWorldCatalog.load(self._resources(text))
        spots = cat.spots_for_map("garner")
        piglets = [s for s in spots if "Argent 5A" in s.key]
        self.assertEqual(len(piglets), 4, "a 100x94-tile field is cut into 2x2 cells")
        self.assertEqual(sum(s.spawn_count for s in piglets), 32)          # 31 spread, rounded per cell
        self.assertTrue(all(s.monster_name == "Piglet" and s.level == 10 for s in piglets))
        self.assertTrue(all(len(s.spawn_points) == 9 and s.spawn_points[0] == (s.x, s.y) for s in piglets),
                        "the middle first, then the rest of a 3x3 grid")
        self.assertFalse([s for s in spots if "Argent 5 " in s.key or s.key.endswith("Argent 5")],
                         "9 monsters scattered over 447 tiles is not a hunting field")



@unittest.skipUnless((Path("/tmp/srv/resource/garner/garnerChaSpn.txt")).is_file(),
                     "the server's resource folder is not here")
class RealAscaron(unittest.TestCase):
    def test_the_real_map_knows_the_fields(self):
        from topbots.live_catalog import LiveWorldCatalog
        cat = LiveWorldCatalog.load("/tmp/srv/resource")
        names = {s.monster_name for s in cat.spots_for_map("garner")}
        for monster in ("Piglet", "Cuddly Lamb", "Bear Cub", "Angelic Panda", "Killer Shroom"):
            self.assertIn(monster, names)
        # 623 before (monster_conf.lua only); the thin scatters stay out (MIN_CELL_MONSTERS).
        self.assertGreater(sum(s.spawn_count for s in cat.spots_for_map("garner")), 10 * 623)


if __name__ == "__main__":
    unittest.main()
