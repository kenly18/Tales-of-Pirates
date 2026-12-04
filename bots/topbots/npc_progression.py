"""Source-backed first-job and class-book choices through the server's NPC menus."""
from __future__ import annotations

import re
from pathlib import Path

from .knowledge import JOBS


CITY_BY_MAP = {
    "garner": "Argent City",
    "magicsea": "Shaitan City",
    "darkblue": "Icicle Castle",
}


def npc_shop_stock(resource_dir: str | Path) -> dict[str, frozenset[int]]:
    """Read each NPC Lua function's actual `Other(item_id)` shop stock."""
    scripts = Path(resource_dir) / "script" / "MisScript"
    stock: dict[str, frozenset[int]] = {}
    declaration = re.compile(r"^\s*function\s+(\w+)\s*\(", re.M)
    for path in sorted(scripts.glob("NpcScript*.lua")):
        text = path.read_text(encoding="cp1252", errors="replace")
        text = re.sub(r"--[^\r\n]*", "", text)
        starts = list(declaration.finditer(text))
        for index, match in enumerate(starts):
            end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
            body = text[match.end():end]
            ids = frozenset(int(item) for item in re.findall(r"\b(?:Other|Weapon|Defence)\s*\(\s*(\d+)\s*\)", body))
            if ids:
                stock[match.group(1).casefold()] = ids
    return stock


def book_vendors(resource_dir: str | Path, catalog, book_ids) -> dict[int, list[dict]]:
    """Match book item IDs to placed NPCs whose server scripts actually sell them."""
    wanted = {int(item_id) for item_id in book_ids}
    script_stock = npc_shop_stock(resource_dir)
    found: dict[int, list[dict]] = {item_id: [] for item_id in wanted}
    if catalog is None:
        return found
    for map_name, placements in catalog.npcs_by_map.items():
        for npc in placements:
            script = str(npc.dialog_script).casefold()
            for item_id in wanted.intersection(script_stock.get(script, ())):
                found[item_id].append({
                    "map": str(map_name), "city": CITY_BY_MAP.get(str(map_name).casefold()),
                    "npc": npc,
                })
    return found


def teleport_option(page: int, options: tuple[str, ...], city: str) -> int | None:
    """Choose a teleporter option only from the labels the live server provided."""
    target = f"teleport: {city}".casefold()
    return next((index for index, option in enumerate(options)
                 if option.strip().casefold() == target), None)


def peter_menu_option(page: int, options: tuple[str, ...], first_job: int) -> int | None:
    """Return the server-supplied option index for Peter's first-job route."""
    if page == 1:
        needle = "job class upgrades"
    elif page == 2:
        needle = "choose a first job"
    elif page == 3:
        needle = JOBS.get(first_job, "").casefold()
    elif 12 <= page <= 18:
        needle = "confirm first-job upgrade"
    else:
        return None
    needle = needle.casefold()
    return next((index for index, option in enumerate(options)
                 if needle and needle in option.casefold()), None)


def eligible_class_books(knowledge, job: int, level: int, skills: dict[int, int],
                         bag: dict[int, int]) -> list:
    """Books this character can learn now, excluding already learned or held copies."""
    books = []
    for book in knowledge.books_for(job):
        if book.advised_class not in (None, job):
            continue
        if skills.get(book.skill_id, 0) or bag.get(book.item_id, 0):
            continue
        if knowledge.book_usable(book.item_id, job, level, skills)[0]:
            books.append(book)
    return sorted(books, key=lambda item: (item.advised_level, item.price, item.item_id))
