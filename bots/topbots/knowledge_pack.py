"""Small, source-labelled retrieval pack for one character's current situation."""
from __future__ import annotations

from pathlib import Path

from .grounds import distance_to


def _name(table, item_id: int) -> str:
    try:
        return str(table.name(item_id))
    except (AttributeError, KeyError, TypeError, ValueError):
        return f"item#{item_id}"


def build_knowledge_pack(conn, executor, knowledge=None, references: Path | None = None,
                         max_grounds: int = 20) -> dict:
    me = conn.me()
    try:
        job_id = int(conn.job_id()) if hasattr(conn, "job_id") else 0
    except (OSError, RuntimeError, TypeError, ValueError):
        job_id = 0
    try:
        body_id = int(conn.body()) if hasattr(conn, "body") else 0
    except (OSError, RuntimeError, TypeError, ValueError):
        body_id = 0
    try:
        known_skills = dict(conn.skill_levels() or {}) if hasattr(conn, "skill_levels") else {}
    except (OSError, RuntimeError, TypeError, ValueError):
        known_skills = {}
    areas = list(executor.areas_fn())
    for area in areas:
        try:
            area["distance"] = float(area.get("distance", distance_to(area, me.x, me.y)))
        except (TypeError, ValueError, KeyError):
            area["distance"] = 0.0
    areas.sort(key=lambda a: (a["distance"], a.get("key", "")))
    grounds = []
    for area in areas[:max_grounds]:
        monsters = area.get("monsters") or [{"name": area.get("monster", ""), "level": area.get("level", 0)}]
        grounds.append({"key": area.get("key"), "distance": round(area["distance"]),
                        "monsters": [{"name": m.get("name"), "level": m.get("level"),
                                      "spawns": m.get("spawns")} for m in monsters[:8] if isinstance(m, dict)],
                        "level_min": area.get("level_min", area.get("level")),
                        "level_max": area.get("level_max", area.get("level"))})
    bag = []
    for item_id, count in sorted((getattr(me, "bag_ids", None) or {}).items()):
        name = _name(getattr(conn, "items", None), int(item_id))
        row = {"id": int(item_id), "name": name, "count": int(count)}
        restores = getattr(conn, "restores", None)
        restore = restores.get(int(item_id)) if restores is not None and hasattr(restores, "get") else None
        if restore is not None:
            row["restore"] = {"hp": getattr(restore, "hp", 0), "sp": getattr(restore, "sp", 0),
                               "cooldown": getattr(restore, "cooldown", 0), "source": "RestoreTable",
                               "verified": True}
        if knowledge is not None and int(item_id) in getattr(knowledge, "books", {}):
            book = knowledge.books[int(item_id)]
            skill = getattr(knowledge, "skills", {}).get(book.skill_id)
            row["book"] = {"skill_id": book.skill_id, "skill": getattr(skill, "name", f"skill#{book.skill_id}"),
                "min_level": book.min_level, "max_level": book.max_level,
                "usable": knowledge.book_usable(int(item_id), int(job_id),
                                                  int(me.level), known_skills)[0],
                "source": "server skill book tables", "verified": True}
        if knowledge is not None and int(item_id) in getattr(knowledge, "chests", {}):
            chest = knowledge.chests[int(item_id)]
            free_slots = me.bag_free() if hasattr(me, "bag_free") else 0
            usable, why = knowledge.chest_openable(int(item_id), job_id, int(me.level), free_slots)
            row["newbie_chest"] = {"min_level": chest.min_level, "needs_class": chest.needs_class,
                                   "free_slots": chest.free_slots, "usable": usable, "why": why,
                                   "source": "server ItemEffect.lua", "verified": True}
        item_table = getattr(conn, "items", None)
        item = item_table.get(int(item_id)) if item_table is not None and hasattr(item_table, "get") else None
        if item is not None and hasattr(item, "wearable_by"):
            row["wearable"] = bool(item.wearable_by(job_id, body_id, int(me.level)))
            row["wearable_source"] = "server ItemInfo table"
        bag.append(row)
    nearby = [{"id": e.id, "kind": e.kind, "name": e.name, "level": e.level,
               "hp_pct": round(e.hp_pct(), 1) if e.max_hp else None,
               "x": int(e.x), "y": int(e.y), "distance": round(((e.x - me.x) ** 2 + (e.y - me.y) ** 2) ** 0.5),
               "target_id": e.target_id}
              for e in conn.nearby(1500)[:25]]
    skills = []
    skill_levels = known_skills
    skill_table = getattr(conn, "skills", None)
    for sid, level in sorted((skill_levels or {}).items(), key=lambda x: int(x[0])):
        try:
            sid_i = int(sid)
        except (ValueError, TypeError):
            continue
        skill = getattr(skill_table, "skills", {}).get(sid_i)
        if skill is None and game_knowledge is not None:
            skill = getattr(game_knowledge, "skills", {}).get(sid_i)
        skills.append({"id": sid_i, "name": getattr(skill, "name", f"skill#{sid_i}"),
                       "level": level})
    catalog = getattr(conn, "world_catalog", None)
    for ground in grounds:
        for monster in ground["monsters"]:
            name = monster.get("name")
            monster_row = getattr(catalog, "monsters", {}).get(name) if catalog is not None else None
            drops = getattr(monster_row, "drops", ()) if monster_row is not None else ()
            monster["drops"] = [{"item": item, "chance_percent": round(float(chance) * 100, 2)}
                                for item, chance in sorted(drops, key=lambda d: -float(d[1]))[:4]]
            if drops:
                monster["drops_source"] = "server CharacterInfo/ItemInfo tables"
                monster["drops_verified"] = True

    nearby_npcs = []
    npc_by_map = getattr(catalog, "npcs_by_map", {}) if catalog is not None else {}
    map_key = next((key for key in npc_by_map
                    if str(key).casefold() == str(getattr(conn, "map_name", "")).casefold()), None)
    if map_key is not None:
        for npc in npc_by_map.get(map_key, ()):
            distance = ((npc.x - me.x) ** 2 + (npc.y - me.y) ** 2) ** 0.5
            if distance <= 5000:
                nearby_npcs.append({"id": npc.id, "name": npc.name, "x": npc.x, "y": npc.y,
                                    "distance": round(distance), "source": "server NPC table",
                                    "verified": True})
        nearby_npcs.sort(key=lambda n: (n["distance"], n["name"]))
    promotions = []
    if knowledge is not None and hasattr(knowledge, "classes_for"):
        for promotion in knowledge.classes_for(body_id, job_id)[:8]:
            promotions.append({"job_id": promotion.job, "name": promotion.name,
                               "minimum_level": promotion.min_level, "from_job": promotion.from_job,
                               "steps": list(promotion.steps), "source": "server mission scripts",
                               "verified": True})
    facts = [
        {"text": "Hunting targets must be listed in the chosen ground and stay within the validated level gap.",
         "source": "live order validator", "verified": True},
        {"text": "Ticket return has an HP and SP requirement; walking remains the supported fallback.",
         "source": "server source notes", "verified": True},
        {"text": "Vendor inventories and prices are not loaded into this build yet.",
         "source": "current knowledge-pack coverage", "verified": True},
    ]
    if references and Path(references).is_file():
        try:
            text = Path(references).read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        terms = {str(getattr(conn, "map_name", "")).casefold(), str(me.job).casefold()}
        terms.update(str(m.get("name", "")).casefold() for a in grounds[:6] for m in a["monsters"])
        paragraphs = [" ".join(p.split()) for p in text.split("\n\n") if p.strip()]
        matches = [p for p in paragraphs if any(term and term in p.casefold() for term in terms)]
        for p in matches[:4]:
            facts.append({"text": p[:500], "source": "knowledge/GAME-REFERENCE.md", "verified": False})
    return {"grounds": grounds, "nearby": nearby, "nearby_npcs": nearby_npcs,
            "next_class_promotions": promotions, "bag": bag, "skills": skills, "facts": facts}

