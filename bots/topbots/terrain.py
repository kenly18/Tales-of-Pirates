"""Mothanna DX9 map obstacle and area attributes.

The formats are read from the pinned source:
- ``MapRes.cpp`` loads ``<map>/<map>.blk`` and ``<map>/<map>.atr``.
- ``Libraries/Util/include/util2.h`` stores obstacle bits MSB-first.
- ``Libraries/common/include/TerrainAttrib.h`` stores a two-uint header,
  followed by three-byte attribute/island records.
"""
from __future__ import annotations

import heapq
import math
import struct
import time
from array import array
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

_CACHE: dict[tuple[str, int, int], "TerrainMap"] = {}
_CACHE_LOCK = Lock()
_RUNS_LOCK = Lock()

# Route searches done since the runner last read them (runner_timing reports them each minute):
# how many, how long in all, and how many ended with no way there.
SEARCH_STATS = {"long": 0, "long_ms": 0.0, "no_way": 0, "short": 0, "short_ms": 0.0}


def take_search_stats() -> dict:
    """The counts since the last call, and start counting again."""
    out = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in SEARCH_STATS.items()}
    for k in SEARCH_STATS:
        SEARCH_STATS[k] = 0.0 if isinstance(SEARCH_STATS[k], float) else 0
    return out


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
MAX_MOVE_POINTS = 32
MAX_PATH_EXPANSIONS = 250_000
# Whole-trip routes (long_route): live run 2026-12-10, a third of the bots stood for minutes at a
# dead end on the way to spots 30,000-60,000 units off, because a short search walks toward the
# straight-line goal and stops behind the first lake or cliff.
# Live run 2026-12-11: the cell-by-cell search behind them took 1-4 s on the real Garner (a trip
# round the hills west of Argent: 44 turns for 11,759 units) and up to 30 s on the owner's PC,
# where it shares the CPU with the game servers; one with no way at all spent its whole budget
# first. Every bot waited each time. Routes are now searched over the map's walkable stretches
# (one per run of open cells in a block row, ~140,000 on Garner instead of 67 million cells):
# 10-120 ms for the same trips, and a trip to another island or lake shore is known to have no
# way at once (each stretch carries the number of the walkable region it belongs to).
LONG_ROUTE_BUDGET = 400_000    # stretches a whole-trip search may look at (more than Garner has)
LONG_ROUTE_WEIGHT = 1.5
LONG_ROUTE_LEG = 64            # cells a route's straight leg may cover (keeps the checks cheap)
STRAIGHTEN_AHEAD = 6           # a route's later turning points tried for a straight walk
# A walk the server stops at an obstacle ends on the very edge of the blocked cell (live run
# 2026-12-11: 5 of 50 bots stood on such an edge for hours, x or y a whole multiple of 50 or one
# short of it, and every route from there failed at once: 2,758 "no route" in 80 minutes). A start
# this many cells or fewer from open ground is walked off onto it first.
EDGE_CELLS = 4

_NEIGHBORS = (
    (-1, -1, math.sqrt(2)), (0, -1, 1.0), (1, -1, math.sqrt(2)),
    (-1, 0, 1.0), (1, 0, 1.0),
    (-1, 1, math.sqrt(2)), (0, 1, 1.0), (1, 1, math.sqrt(2)),
)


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
        # What each block cell's walkability turned out to be: 0 not looked at yet, 1 no, 2 yes.
        # Route searches look at the same cells again and again (live run 2026-12-10: long
        # trips took about half a second each and every bot waited for them).
        self._walk = bytearray(self.width * self.height)

    @classmethod
    def load(cls, resource_dir: str | Path, map_name: str) -> "TerrainMap":
        root = Path(resource_dir)
        map_dir = root / map_name
        return cls(map_dir / f"{map_name}.blk", map_dir / f"{map_name}.atr")

    @classmethod
    def cached(cls, resource_dir: str | Path, map_name: str) -> "TerrainMap":
        """Like ``load``, but every connection in the process shares one read-only copy
        per map (Ascaron's two files are about 58 MB). A changed file is reloaded."""
        map_dir = Path(resource_dir) / map_name
        block, area = map_dir / f"{map_name}.blk", map_dir / f"{map_name}.atr"
        key = (str(block.resolve()), block.stat().st_mtime_ns, area.stat().st_mtime_ns)
        with _CACHE_LOCK:
            terrain = _CACHE.get(key)
            if terrain is None:
                for old in [k for k in _CACHE if k[0] == key[0]]:
                    del _CACHE[old]
                terrain = _CACHE[key] = cls(block, area)
            return terrain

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
        return self._path_cell_walkable(block_x, block_y)

    def _cell_walkable(self, block_x: int, block_y: int) -> bool:
        byte_index = block_y * (self.width // 8) + block_x // 8
        mask = 1 << (7 - block_x % 8)
        return not bool(self._blocks[byte_index] & mask)

    def _path_cell_walkable(self, block_x: int, block_y: int) -> bool:
        if block_x < 0 or block_y < 0 or block_x >= self.width or block_y >= self.height:
            return False
        index = block_y * self.width + block_x
        known = self._walk[index]
        if known:
            return known == 2
        ok = self._cell_walkable(block_x, block_y)
        if ok:
            x = block_x * BLOCK_UNIT_WIDTH + BLOCK_UNIT_WIDTH // 2
            y = block_y * BLOCK_UNIT_HEIGHT + BLOCK_UNIT_HEIGHT // 2
            ok = bool(self.area(x, y) & (AREA_LAND | AREA_BRIDGE))
        self._walk[index] = 2 if ok else 1
        return ok

    # ---------------- walkable stretches and regions ----------------
    def _walk_runs(self) -> "_WalkRuns":
        """Every block row's walkable stretches, each with the number of its walkable region.
        Built on first use and shared by every bot on the map (about half a second for Garner)."""
        runs = self.__dict__.get("_runs")
        if runs is None:
            with _RUNS_LOCK:
                runs = self.__dict__.get("_runs")
                if runs is None:
                    runs = self._runs = _WalkRuns.build(self)
        return runs

    def _cell_run(self, block_x: int, block_y: int) -> int:
        """The index of the walkable stretch holding this cell, or -1 when it is not walkable."""
        if block_x < 0 or block_y < 0 or block_x >= self.width or block_y >= self.height:
            return -1
        runs = self._walk_runs()
        starts = runs.row_starts[block_y]
        k = bisect_right(starts, block_x) - 1
        if k < 0 or runs.row_ends[block_y][k] < block_x:
            return -1
        return runs.row_first[block_y] + k

    def region(self, x: float, y: float) -> int | None:
        """The walkable region a world point is in (None on rock, water or off the map).
        Two points are connected by a walk exactly when their regions are the same."""
        i = self._cell_run(int(x // BLOCK_UNIT_WIDTH), int(y // BLOCK_UNIT_HEIGHT))
        return None if i < 0 else self._walk_runs().region[i]

    def same_region(self, ax: float, ay: float, bx: float, by: float) -> bool | None:
        """True when a walk joins the two points, False when none does, None when either
        point is not on walkable ground (then nobody can tell from the map alone). A point on
        the edge of a blocked cell counts as the open ground it steps onto (EDGE_CELLS)."""
        a, b = self.region_near(ax, ay), self.region_near(bx, by)
        if a is None or b is None:
            return None
        return a == b

    def region_near(self, x: float, y: float) -> int | None:
        """region(x, y), or for a point just inside a blocked cell the region of the open
        ground next to it."""
        found = self.region(x, y)
        if found is None:
            near = self.open_point_near(x, y)
            if near is not None:
                found = self.region(*near)
        return found

    def open_point_near(self, x: float, y: float, cells: int = EDGE_CELLS,
                        toward: tuple[float, float] | None = None) -> tuple[int, int] | None:
        """The centre of the nearest walkable cell at most ``cells`` cells away (ring by ring;
        the nearest by straight distance within the first ring that has one, and of those
        the one nearest ``toward``), or None."""
        bx, by = int(x // BLOCK_UNIT_WIDTH), int(y // BLOCK_UNIT_HEIGHT)
        if self._path_cell_walkable(bx, by):
            return (bx * BLOCK_UNIT_WIDTH + BLOCK_UNIT_WIDTH // 2,
                    by * BLOCK_UNIT_HEIGHT + BLOCK_UNIT_HEIGHT // 2)
        for ring in range(1, cells + 1):
            best = None
            for dx in range(-ring, ring + 1):
                for dy in ((-ring, ring) if abs(dx) != ring else range(-ring, ring + 1)):
                    if not self._path_cell_walkable(bx + dx, by + dy):
                        continue
                    cx = (bx + dx) * BLOCK_UNIT_WIDTH + BLOCK_UNIT_WIDTH // 2
                    cy = (by + dy) * BLOCK_UNIT_HEIGHT + BLOCK_UNIT_HEIGHT // 2
                    gap = (round((cx - x) ** 2 + (cy - y) ** 2),
                           (cx - toward[0]) ** 2 + (cy - toward[1]) ** 2 if toward else 0)
                    if best is None or gap < best[0]:
                        best = (gap, cx, cy)
            if best is not None:
                return best[1], best[2]
        return None

    def _line_walkable(self, start: tuple[int, int], end: tuple[int, int]) -> bool:
        """Supercover traversal: reject blocked cells, including diagonal corner cuts."""
        x, y = start
        end_x, end_y = end
        dx, dy = end_x - x, end_y - y
        nx, ny = abs(dx), abs(dy)
        sx = 1 if dx > 0 else -1
        sy = 1 if dy > 0 else -1
        ix = iy = 0
        if not self._path_cell_walkable(x, y):
            return False
        while ix < nx or iy < ny:
            decision = (1 + 2 * ix) * ny - (1 + 2 * iy) * nx
            if decision == 0:
                if (ix < nx and not self._path_cell_walkable(x + sx, y)
                        or iy < ny and not self._path_cell_walkable(x, y + sy)):
                    return False
                x, y = x + sx, y + sy
                ix, iy = ix + 1, iy + 1
            elif decision < 0:
                x, ix = x + sx, ix + 1
            else:
                y, iy = y + sy, iy + 1
            if not self._path_cell_walkable(x, y):
                return False
        return True

    def _segment_walkable(self, start: tuple[int, int], end: tuple[int, int]) -> bool:
        """Every quarter cell along a straight world-space segment is walkable, and the
        cells it crosses don't squeeze diagonally between two blocks."""
        cell = lambda p: (int(p[0] // BLOCK_UNIT_WIDTH), int(p[1] // BLOCK_UNIT_HEIGHT))  # noqa: E731
        if not self._line_walkable(cell(start), cell(end)):
            return False
        distance = math.hypot(end[0] - start[0], end[1] - start[1])
        steps = max(1, math.ceil(distance / (BLOCK_UNIT_WIDTH / 4)))
        return all(self.walkable(start[0] + (end[0] - start[0]) * i / steps,
                                 start[1] + (end[1] - start[1]) * i / steps) for i in range(steps + 1))

    def _smooth(self, points: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Drop waypoints that a straight walk can skip. Review fix (2026-11-29): routes
        went from the exact start to its cell centre and from the last cell centre back
        to the exact target, a small zig-zag at both ends that also left the character
        facing backwards after the walk."""
        out = [points[0]]
        i = 0
        while i < len(points) - 1:
            j = len(points) - 1
            while j > i + 1 and not self._segment_walkable(points[i], points[j]):
                j -= 1
            out.append(points[j])
            i = j
        return out

    def _curve_waypoints(self, points: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Round safe route corners with short quadratic curves."""
        curved = [points[0]]
        for previous, corner, following in zip(points, points[1:], points[2:]):
            incoming = (corner[0] - previous[0], corner[1] - previous[1])
            outgoing = (following[0] - corner[0], following[1] - corner[1])
            in_length, out_length = math.hypot(*incoming), math.hypot(*outgoing)
            cross = incoming[0] * outgoing[1] - incoming[1] * outgoing[0]
            if (in_length < BLOCK_UNIT_WIDTH or out_length < BLOCK_UNIT_WIDTH
                    or abs(cross) < 1):
                curved.append(corner)
                continue
            radius = min(BLOCK_UNIT_WIDTH * 0.25, in_length * 0.2, out_length * 0.2)
            entry = (corner[0] - incoming[0] / in_length * radius,
                     corner[1] - incoming[1] / in_length * radius)
            exit = (corner[0] + outgoing[0] / out_length * radius,
                    corner[1] + outgoing[1] / out_length * radius)
            for step in (1, 2, 3):
                t = step / 4
                inverse = 1 - t
                point = (round(inverse * inverse * entry[0] + 2 * inverse * t * corner[0]
                               + t * t * exit[0]),
                         round(inverse * inverse * entry[1] + 2 * inverse * t * corner[1]
                               + t * t * exit[1]))
                if point != curved[-1]:
                    curved.append(point)
        if points[-1] != curved[-1]:
            curved.append(points[-1])

        if len(curved) > MAX_MOVE_POINTS:
            return points
        for start, end in zip(curved, curved[1:]):
            distance = math.hypot(end[0] - start[0], end[1] - start[1])
            steps = max(1, math.ceil(distance / (BLOCK_UNIT_WIDTH / 4)))
            for step in range(steps + 1):
                t = step / steps
                if not self.walkable(start[0] + (end[0] - start[0]) * t,
                                     start[1] + (end[1] - start[1]) * t):
                    return points
        return curved

    def find_path(
        self,
        start_x: float,
        start_y: float,
        end_x: float,
        end_y: float,
        max_points: int = MAX_MOVE_POINTS,
        max_expansions: int = MAX_PATH_EXPANSIONS,
        partial: bool = False,
    ) -> list[tuple[int, int]] | None:
        """Find a bounded, string-pulled route; return None if it cannot be sent safely.

        Points include the current position and destination, matching the client
        protocol's 32-position array. Diagonal A* steps cannot squeeze between blocks.
        With ``partial``, a search that runs out of budget, or a route that needs more
        than ``max_points``, returns the first safe leg toward the destination instead
        of None, so a long trip is walked in legs and re-planned on the way.
        """
        if max_points < 2 or max_expansions < 1:
            raise ValueError("path limits must allow at least two points and one expansion")
        if not self.walkable(end_x, end_y):
            return None
        if not self.walkable(start_x, start_y):
            near = (self.open_point_near(start_x, start_y, toward=(end_x, end_y))
                    if max_points > 2 else None)
            if near is None:
                return None
            rest = self.find_path(near[0], near[1], end_x, end_y, max_points - 1, max_expansions, partial)
            return None if rest is None else [(int(start_x), int(start_y))] + rest
        # Another region (an island, the far shore of a lake): no search gets there, and a failed
        # one spends its whole budget first. A partial walk still goes as near as it can.
        if not partial and self.same_region(start_x, start_y, end_x, end_y) is False:
            SEARCH_STATS["no_way"] += 1
            return None
        # The same request comes again and again (a bot re-ordering a walk it cannot finish,
        # bots of one party heading for one spot): reuse the answer for the same cells.
        key = (int(start_x // BLOCK_UNIT_WIDTH), int(start_y // BLOCK_UNIT_HEIGHT),
               int(end_x // BLOCK_UNIT_WIDTH), int(end_y // BLOCK_UNIT_HEIGHT),
               max_points, max_expansions, partial)
        routes = self.__dict__.setdefault("_routes", {})
        if key in routes:
            route = routes.pop(key)
            routes[key] = route
            if route is None:
                return None
            # Same cells, so the same walk; it starts from where I actually stand.
            return [(int(start_x), int(start_y))] + route[1:]
        started = time.perf_counter()
        route = self._find_path(start_x, start_y, end_x, end_y, max_points, max_expansions, partial)
        SEARCH_STATS["short"] += 1
        SEARCH_STATS["short_ms"] += 1000 * (time.perf_counter() - started)
        routes[key] = route
        if len(routes) > 4096:
            routes.pop(next(iter(routes)))
        return route

    def _find_path(self, start_x, start_y, end_x, end_y, max_points, max_expansions, partial):

        start = (int(start_x // BLOCK_UNIT_WIDTH), int(start_y // BLOCK_UNIT_HEIGHT))
        goal = (int(end_x // BLOCK_UNIT_WIDTH), int(end_y // BLOCK_UNIT_HEIGHT))
        if start == goal:
            return [(int(start_x), int(start_y)), (int(end_x), int(end_y))]
        # Open ground: a straight line needs no search (most moves in a hunting field).
        if self._segment_walkable((start_x, start_y), (end_x, end_y)):
            return [(int(start_x), int(start_y)), (int(end_x), int(end_y))]

        def heuristic(cell: tuple[int, int]) -> float:
            dx, dy = abs(goal[0] - cell[0]), abs(goal[1] - cell[1])
            return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)

        frontier = [(heuristic(start), 0.0, start)]
        came_from: dict[tuple[int, int], tuple[int, int]] = {}
        costs = {start: 0.0}
        visited: set[tuple[int, int]] = set()
        expansions = 0
        closest, closest_h = start, heuristic(start)
        while frontier and expansions < max_expansions:
            _, cost, current = heapq.heappop(frontier)
            if current in visited or cost != costs.get(current):
                continue
            if current == goal:
                break
            visited.add(current)
            expansions += 1
            h = heuristic(current)
            if h < closest_h:
                closest, closest_h = current, h
            for dx, dy, step_cost in _NEIGHBORS:
                neighbor = (current[0] + dx, current[1] + dy)
                nx, ny = neighbor
                if not self._path_cell_walkable(nx, ny):
                    continue
                if dx and dy and (
                    not self._path_cell_walkable(current[0] + dx, current[1])
                    or not self._path_cell_walkable(current[0], current[1] + dy)
                ):
                    continue
                next_cost = cost + step_cost
                if next_cost >= costs.get(neighbor, math.inf):
                    continue
                costs[neighbor] = next_cost
                came_from[neighbor] = current
                heapq.heappush(frontier, (next_cost + heuristic(neighbor), next_cost, neighbor))
        else:
            if not partial or closest == start:
                return None
            goal = closest                       # walk the best leg found; re-plan from there
            end_x = goal[0] * BLOCK_UNIT_WIDTH + BLOCK_UNIT_WIDTH // 2
            end_y = goal[1] * BLOCK_UNIT_HEIGHT + BLOCK_UNIT_HEIGHT // 2

        cells = [goal]
        while cells[-1] != start:
            previous = came_from.get(cells[-1])
            if previous is None:
                return None
            cells.append(previous)
        cells.reverse()

        # String-pull to visible turning points while keeping every traversed cell safe.
        pulled = [0]
        current_index = 0
        while current_index < len(cells) - 1:
            next_index = len(cells) - 1
            while next_index > current_index + 1 and not self._line_walkable(
                cells[current_index], cells[next_index]
            ):
                next_index -= 1
            pulled.append(next_index)
            current_index = next_index

        start_center = (start[0] * BLOCK_UNIT_WIDTH + BLOCK_UNIT_WIDTH // 2,
                        start[1] * BLOCK_UNIT_HEIGHT + BLOCK_UNIT_HEIGHT // 2)
        points = [(int(start_x), int(start_y))]
        if start_center != points[-1]:
            points.append(start_center)
        for index in pulled[1:-1]:
            cell_x, cell_y = cells[index]
            point = (cell_x * BLOCK_UNIT_WIDTH + BLOCK_UNIT_WIDTH // 2,
                     cell_y * BLOCK_UNIT_HEIGHT + BLOCK_UNIT_HEIGHT // 2)
            if point != points[-1]:
                points.append(point)
        goal_center = (goal[0] * BLOCK_UNIT_WIDTH + BLOCK_UNIT_WIDTH // 2,
                       goal[1] * BLOCK_UNIT_HEIGHT + BLOCK_UNIT_HEIGHT // 2)
        if goal_center != points[-1]:
            points.append(goal_center)
        endpoint = (int(end_x), int(end_y))
        if endpoint != points[-1]:
            points.append(endpoint)
        points = self._smooth(points)
        if len(points) > max_points:
            if not partial:
                return None
            points = points[:max_points]         # the first leg; every segment was checked
        curved = self._curve_waypoints(points)
        return curved if len(curved) <= max_points else points

    def long_route(self, start_x: float, start_y: float, end_x: float, end_y: float,
                   max_expansions: int = LONG_ROUTE_BUDGET) -> list[tuple[int, int]] | None:
        """The whole way to a far point as turning points (any number of them), or None when
        there is no way there within the budget. The first point is where I stand.

        Every leg between two points is a straight walk over walkable cells (the same checks
        as find_path), so a character can be sent along up to 31 of them in one move order.
        Answers are kept per (start area, goal cell): party members walking from the same
        place to the same spot share one search."""
        if not self.walkable(end_x, end_y):
            return None
        if not self.walkable(start_x, start_y):
            near = self.open_point_near(start_x, start_y, toward=(end_x, end_y))
            if near is None:
                return None
            rest = self.long_route(near[0], near[1], end_x, end_y, max_expansions)
            return None if rest is None else [(int(start_x), int(start_y))] + rest
        start = (int(start_x // BLOCK_UNIT_WIDTH), int(start_y // BLOCK_UNIT_HEIGHT))
        goal = (int(end_x // BLOCK_UNIT_WIDTH), int(end_y // BLOCK_UNIT_HEIGHT))
        here, there = (int(start_x), int(start_y)), (int(end_x), int(end_y))
        if start == goal or self._segment_walkable(here, there):
            return [here, there]
        key = ("long", start[0] // 8, start[1] // 8, goal, max_expansions)
        routes = self.__dict__.setdefault("_routes", {})
        if key in routes:
            route = routes.pop(key)
            routes[key] = route
            if route is None:
                return None
            # Same start area: join the stored route from where I actually stand.
            return self._join(here, route)
        started = time.perf_counter()
        cells = self._run_route(start, goal, max_expansions)
        route = None
        if cells is not None:
            turns = self._straighten(self._pull_long(cells))
            centres = [(c[0] * BLOCK_UNIT_WIDTH + BLOCK_UNIT_WIDTH // 2,
                        c[1] * BLOCK_UNIT_HEIGHT + BLOCK_UNIT_HEIGHT // 2) for c in turns]
            # The turns were checked cell centre to cell centre. Where I stand (or the goal) is
            # off centre, and that first (or last) leg can clip the corner of a blocked cell:
            # then step to my own cell's centre (the goal cell's) first.
            route = [here]
            if not self._segment_walkable(here, centres[1] if len(centres) > 2 else there):
                route.append(centres[0])
            route.extend(centres[1:-1])
            if not self._segment_walkable(route[-1], there):
                route.append(centres[-1])
            route.append(there)
            route = [p for i, p in enumerate(route) if i == 0 or p != route[i - 1]]
        SEARCH_STATS["long"] += 1
        SEARCH_STATS["long_ms"] += 1000 * (time.perf_counter() - started)
        if route is None:
            SEARCH_STATS["no_way"] += 1
        routes[key] = route
        if len(routes) > 4096:
            routes.pop(next(iter(routes)))
        return list(route) if route is not None else None

    def _join(self, here: tuple[int, int], route: list[tuple[int, int]]) -> list[tuple[int, int]] | None:
        """A stored route, entered at the furthest of its first points I can walk to straight."""
        for i in range(min(len(route) - 1, 6), 0, -1):
            if self._segment_walkable(here, route[i]):
                return [here] + route[i:]
        lead = self.find_path(here[0], here[1], route[1][0], route[1][1], max_expansions=3_000)
        if lead is None:
            return None
        return lead[:-1] + route[1:]

    def _run_route(self, start: tuple[int, int], goal: tuple[int, int],
                   max_expansions: int = LONG_ROUTE_BUDGET) -> list[tuple[int, int]] | None:
        """A walk from one cell to another as a list of cells, each one a straight walk along a
        row or a single step to the next row from the one before, or None when there is none.

        The search moves between the walkable stretches of neighbouring block rows that overlap
        (a step up or down is only taken where both cells are open, so it never squeezes past a
        corner) instead of from cell to cell. Each stretch is entered once, at the column nearest
        to where it was reached from, or nearer the goal when that is better."""
        runs = self._walk_runs()
        first = self._cell_run(*start)
        last = self._cell_run(*goal)
        if first < 0 or last < 0 or runs.region[first] != runs.region[last]:
            return None
        row_starts, row_ends, row_first = runs.row_starts, runs.row_ends, runs.row_first
        run_y, run_s, run_e = runs.run_y, runs.run_s, runs.run_e
        height = self.height
        weight = LONG_ROUTE_WEIGHT
        gx, gy = goal
        diagonal = math.sqrt(2) - 1

        def heuristic(x, y):
            dx, dy = abs(gx - x), abs(gy - y)
            return dx + diagonal * dy if dx > dy else dy + diagonal * dx

        entry = {first: start[0]}
        costs = {first: 0.0}
        came_from: dict[int, int] = {}
        frontier = [(weight * heuristic(*start), 0.0, first)]
        closed: set[int] = set()
        expansions = 0
        while frontier and expansions < max_expansions:
            _, cost, run = heapq.heappop(frontier)
            if run in closed:
                continue
            if run == last:
                break
            closed.add(run)
            expansions += 1
            y, x, lo_run, hi_run = run_y[run], entry[run], run_s[run], run_e[run]
            for ny in (y - 1, y + 1):
                if ny < 0 or ny >= height:
                    continue
                starts, ends, base = row_starts[ny], row_ends[ny], row_first[ny]
                k = bisect_right(starts, hi_run) - 1
                while k >= 0 and ends[k] >= lo_run:          # the stretches overlapping mine
                    other = base + k
                    if other not in closed:
                        lo, hi = max(lo_run, starts[k]), min(hi_run, ends[k])
                        near = lo if x < lo else hi if x > hi else x
                        toward = lo if gx < lo else hi if gx > hi else gx
                        if toward != near and (abs(toward - x) + weight * heuristic(toward, ny)
                                               < abs(near - x) + weight * heuristic(near, ny)):
                            near = toward
                        step = cost + abs(near - x) + 1.0
                        if step < costs.get(other, math.inf):
                            costs[other], entry[other], came_from[other] = step, near, run
                            heapq.heappush(frontier, (step + weight * heuristic(near, ny), step, other))
                    k -= 1
        else:
            return None
        chain = [last]
        while chain[-1] != first:
            chain.append(came_from[chain[-1]])
        chain.reverse()
        cells = [start]
        for before, after in zip(chain, chain[1:]):
            column = entry[after]
            for cell in ((column, run_y[before]), (column, run_y[after])):
                if cell != cells[-1]:
                    cells.append(cell)
        if goal != cells[-1]:
            cells.append(goal)
        return cells

    def _straighten(self, turns: list) -> list:
        """Drop turning points a straight walk can skip (a second, wider pass after _pull_long)."""
        out = [turns[0]]
        i, last = 0, len(turns) - 1
        while i < last:
            j = min(last, i + STRAIGHTEN_AHEAD)
            while j > i + 1 and not self._line_walkable(turns[i], turns[j]):
                j -= 1
            out.append(turns[j])
            i = j
        return out

    def _pull_long(self, cells: list) -> list:
        """Turning points of a long cell path: from each one, gallop to the furthest cell (up to
        LONG_ROUTE_LEG away) a straight walk reaches, then narrow it down."""
        out = [cells[0]]
        i, last = 0, len(cells) - 1
        while i < last:
            good, step = i + 1, 2
            bad = None
            while True:
                j = min(i + step, last, i + LONG_ROUTE_LEG)
                if self._line_walkable(cells[i], cells[j]):
                    good = j
                    if j >= last or j >= i + LONG_ROUTE_LEG:
                        break
                    step *= 2
                else:
                    bad = j
                    break
            if bad is not None:
                while bad - good > 1:
                    mid = (good + bad) // 2
                    if self._line_walkable(cells[i], cells[mid]):
                        good = mid
                    else:
                        bad = mid
            out.append(cells[good])
            i = good
        return out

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


# One area cell (AREA_UNIT) covers two block cells each way, so a block cell's area is
# (x // 2, y // 2), exactly what _path_cell_walkable reads at the block's centre.
assert AREA_UNIT_WIDTH == 2 * BLOCK_UNIT_WIDTH and AREA_UNIT_HEIGHT == 2 * BLOCK_UNIT_HEIGHT
_LAND_DIGITS = bytes(0x31 if b & (AREA_LAND | AREA_BRIDGE) else 0x30 for b in range(256))


class _WalkRuns:
    """The walkable cells of a map as stretches along each block row, and their regions.

    A cell is walkable exactly as in TerrainMap._path_cell_walkable: no obstacle bit, and land
    or bridge in its area. Row by row the obstacle bits and the land bits are read as one big
    integer each, so a 8192-cell row costs a handful of integer operations. Stretches of
    neighbouring rows that overlap are joined (a walk can step between them); the regions are
    what stays joined. Walking moves never cut a corner, so they connect cells exactly as
    these up/down/left/right steps do."""

    __slots__ = ("row_starts", "row_ends", "row_first", "run_y", "run_s", "run_e", "region")

    @classmethod
    def build(cls, terrain: TerrainMap) -> "_WalkRuns":
        width, height = terrain.width, terrain.height
        area_width, area_height = terrain.area_width, terrain.area_height
        blocks, areas = terrain._blocks, terrain._areas
        packed = width // 8
        full = (1 << width) - 1
        runs = cls()
        runs.row_starts, runs.row_ends = [], []
        runs.row_first = array("i")
        runs.run_y, runs.run_s, runs.run_e = array("i"), array("i"), array("i")
        parent = array("i")

        def find(i: int) -> int:
            root = i
            while parent[root] != root:
                root = parent[root]
            while parent[i] != root:
                parent[i], i = root, parent[i]
            return root

        land_row, land = -1, 0
        previous: tuple | None = None
        count = 0
        for y in range(height):
            ay = y >> 1
            if ay != land_row:
                land_row, land = ay, 0
                if ay < area_height:
                    # The low byte of each 3-byte area record holds the land and bridge bits.
                    low = areas[ay * area_width * 3:(ay + 1) * area_width * 3:3]
                    digits = low.translate(_LAND_DIGITS).replace(b"0", b"00").replace(b"1", b"11")
                    digits = digits[:width].ljust(width, b"0")
                    land = int(digits, 2)
            # Obstacle bits are stored most significant first: cell x is bit (width - 1 - x).
            walk = land & ~int.from_bytes(blocks[y * packed:(y + 1) * packed], "big") & full
            starts, ends = array("i"), array("i")
            while walk:
                top = walk.bit_length() - 1                       # the open cell furthest left
                stop = (~walk & ((1 << (top + 1)) - 1)).bit_length()  # just right of the stretch
                starts.append(width - 1 - top)
                ends.append(width - 1 - stop)
                walk &= (1 << stop) - 1
            n = len(starts)
            runs.row_first.append(count)
            runs.row_starts.append(starts)
            runs.row_ends.append(ends)
            runs.run_y.extend(array("i", [y]) * n)
            runs.run_s.extend(starts)
            runs.run_e.extend(ends)
            parent.extend(range(count, count + n))
            if previous is not None and n and len(previous[0]):
                above_s, above_e, above_first = previous
                i = j = 0
                while i < n and j < len(above_s):
                    if starts[i] <= above_e[j] and above_s[j] <= ends[i]:
                        a, b = find(count + i), find(above_first + j)
                        if a != b:
                            parent[a] = b
                    if ends[i] < above_e[j]:
                        i += 1
                    else:
                        j += 1
            previous = (starts, ends, count)
            count += n
        runs.region = array("i", (find(i) for i in range(count)))
        return runs


TerrainReader = TerrainMap
