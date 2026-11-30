"""Curated Tales of Pirates guidance for the optional Llama manager.

This is qualitative strategy context, not a source of live map data. The server's
resource tables, the character's observed state, and the owner's progression policy
always take priority. External guides describe other server versions.
"""
from __future__ import annotations


CLASS_GUIDANCE = {
    "Newbie": "Choose stats for the intended first class; the class path matters more than a generic build.",
    "Swordsman": "STR is the damage stat. AGI can support attack speed/dodge; CON gives durability. Crusader-leaning damage builds commonly emphasize STR/AGI; Carsise tank builds emphasize CON with STR.",
    "Crusader": "Damage style: STR with AGI for speed/dodge. Sturdier style: STR with CON. The right AGI depends on weapon, gear, buffs, and desired attack-speed breakpoints; no universal ratio.",
    "Champion": "Tank style emphasizes CON; damage style emphasizes STR; hybrid balances CON and STR. AGI is a gear/attack-speed choice, not a universal target.",
    "Hunter": "ACC supports ranged hit/damage, AGI supports attack speed/dodge, and CON improves survival. Choose toward the intended Sharpshooter style.",
    "Sharpshooter": "Damage build: ACC/AGI. More durable or boss/PvP support build: ACC/CON. ACC is the ranged accuracy/damage stat; AGI and CON trade attack tempo/dodge against survival. Do not force one ratio.",
    "Herbalist": "SPR supports magic damage, healing, and SP; CON supports survival. Keep points aligned with the planned Cleric (SPR/CON) or Seal Master (CON/SPR) path.",
    "Cleric": "SPR is the main magic damage/healing/SP stat; CON is the defensive alternative or secondary stat. Damage Cleric leans SPR; tank/support Cleric leans CON while retaining useful SPR. Do not allocate ACC/engine-dex to Cleric as a generic build.",
    "Seal Master": "CON is the usual control/support durability focus; SPR can be added for SP and magic contribution. A SPR-heavy battle style exists on some servers but is gear- and server-dependent.",
    "Explorer": "SPR powers magic skills and SP; CON adds survivability. Choose a damage or hybrid direction for Voyager rather than applying ranged-class ACC.",
    "Voyager": "SPR supports magic/coral damage; CON supports tanking and safer AoE. Common styles range from SPR damage through SPR/CON hybrid to CON-heavy tank. Coral availability and gear change the trade-off.",
}

MAP_GUIDANCE = {
    "forsaken": "Forsaken City (FC) is commonly documented around levels 30-45 with three floors. FC1 is the gentler floor and has mini-bosses; FC2 is a transition maze; FC3 has stronger threats and the Death Knight/chest objective. Use only current server-listed areas and avoid boss pulls unless the character/party is ready.",
    "dark_swamp": "Dark Swamp (DS) is commonly documented around levels 40-55 with three floors. DS1 begins at the landing shore; DS2 is larger and has a safer rest area; DS3 contains the dangerous Huge Mud Monster and a disabling/slow effect in some versions. Do not treat a test-open portal as permission to progress there.",
    "demonic": "Demonic World (DW) is commonly documented from level 50+: DW1 snow-doll mobs and Wandering Soul (about 55); DW2 stronger mobs roughly 59-65 and Snowman Warlord. Portal locations, access, and exact mob tables vary by server. Treat it as a later progression stage.",
    "chaos": "Chaos Argent (CA) is commonly a free-for-all, wave-based PvP/reward maze, not a normal leveling camp. Some variants require solo entry and use timed waves. Do not recommend entering or hunting there without explicit owner direction and current server rules.",
}

PROJECT_STAGE = (
    "Go-Live owner plan: launch phase is capped at level 45 with Forsaken City as the upper target; "
    "Dark Swamp and later Demonic World are planned future progression stages. This is a design plan, "
    "not proof that a server-side cap or portal gate is enforced."
)

GLOBAL_GAME_GUIDANCE = {
    "authority_and_learning": (
        "Use this Go-Live server's loaded resource tables as facts. Use observed experience, "
        "deaths, inventory and party results to learn what works for this character. The "
        "outside guides below describe other server versions and are advice, not this server's rules."
    ),
    "game_stats": (
        "The five player-facing stats are STR, ACC (Accuracy), AGI, CON and SPR (Spirit). "
        "The adapter's old internal names dex and sta mean ACC and SPR; they are not extra "
        "stats. Never recommend ACC/dex for a Cleric. LUK is not a recommended spend."
    ),
    "class_paths": (
        "Common paths: Lance can become Swordsman, Hunter or Explorer; Carsise, Swordsman; "
        "Phyllis, Hunter, Herbalist, Explorer or Swordsman; Ami, Herbalist or Explorer. "
        "Common second jobs: Swordsman to Crusader or Champion, Hunter to Sharpshooter, "
        "Herbalist to Cleric or Seal Master, Explorer to Voyager. The live promotion tables "
        "and this character's body type decide what is actually legal."
    ),
    "class_builds": CLASS_GUIDANCE,
    "map_progression": MAP_GUIDANCE,
    "owner_progression": PROJECT_STAGE,
    "progression_rules": (
        "Launch progression is capped at level 45 with Forsaken City as the upper target. "
        "Dark Swamp and Demonic World are later phases, even if their test portals are open. "
        "Use only maps and areas in the live server index; don't invent routes, drops, coordinates, "
        "portal schedules, access rules or build ratios."
    ),
}


def _map_note(map_name: object) -> str:
    name = str(map_name or "").casefold().replace("_", " ").replace("-", " ")
    if "forsaken" in name or "abandonedcity" in name or "abandoned city" in name:
        return MAP_GUIDANCE["forsaken"]
    if "swamp" in name or "darkswamp" in name:
        return MAP_GUIDANCE["dark_swamp"]
    if "demonic" in name or "puzzleworld" in name:
        return MAP_GUIDANCE["demonic"]
    if "chaos argent" in name or "chaosargent" in name:
        return MAP_GUIDANCE["chaos"]
    return "No external map advice matched; use only the live server's areas_here list."


def planning_guide_context(job: object, map_name: object, level: object) -> dict:
    """Full curated class/map knowledge plus a compact current-character focus."""
    job_name = str(job or "Newbie")
    # Be tolerant of minor job-name formatting differences from resource tables.
    normalized = " ".join(job_name.casefold().replace("_", " ").split())
    match = next((name for name in CLASS_GUIDANCE if name.casefold() == normalized), None)
    class_note = CLASS_GUIDANCE.get(match or job_name, "Use the role shown by the live server; no build note is available for this job.")
    return GLOBAL_GAME_GUIDANCE | {
        "current_character_focus": {
            "job": job_name,
            "observed_level": level,
            "class_build": class_note,
            "current_map_tactics": _map_note(map_name),
        }
    }

