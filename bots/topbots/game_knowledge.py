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



# Owner-requested level-50 preparation before level-55 Dark Swamp farming.
LEVEL_50_PREPARATION = {
    "when": "At level 50, before traveling to Dark Swamp",
    "lamon": {
        "npc": "Lamon (the shop dialogue calls him Lamon)",
        "purpose": "Buy the matching Evanescence class chest and the best missing level-50 ring/necklace pieces.",
        "price_gold": 1,
        "class_chest_ids": {
            "Crusader": 3410, "Champion": 3411, "Sharpshooter": 3412,
            "Cleric": 3413, "Seal Master": 3414, "Voyager": 3415,
        },
        "chest_contents": {
            "Crusader": [1930, 1937, 1941, 3800, 3800],
            "Champion": [1933, 4287, 4284, 3803],
            "Sharpshooter": [1945, 1949, 1953, 3807],
            "Cleric": [1960, 1967, 1974, 3814],
            "Seal Master": [1957, 1964, 1971, 3811],
            "Voyager": [1978, 1982, 1986, 3818],
        },
        "ring_ids": [334, 346, 347, 348, 349],
        "necklace_ids": [462, 463],
        "inventory_rule": (
            "Check the bag and worn slots first. Buy only the class chest if its reward set is not "
            "already owned; open it only with enough free slots. Use the item table and gear score "
            "to choose accessories that fit the character and improve its current gear."
        ),
    },
    "appearance": {
        "npc": "Use the matching body-type Apparel Seller and the single Weapons Seller in Argent.",
        "uniform_armor_family": "Virgo",
        "rule": (
            "Choose the matching body-specific Virgo hat/helm, robe, gloves and shoes so all four "
            "body types wear the same set family. Buy only missing pieces, check inventory and worn "
            "slots, and do not accumulate duplicate appearance armor. At the Weapons Seller choose "
            "one weapon-apparel style compatible with the current class and weapon type."
        ),
        "weapon_apparel_ids": {
            "Crusader": 5087, "Champion": 5090, "Sharpshooter": 5095,
            "Cleric": 5091, "Seal Master": 5091, "Voyager": 5089,
        },
        "cost_gold": 0,
    },
}


# Owner-provided equipment priorities for level-55 Dark Swamp gem farming.
# These are build priorities, not verified claims that every server item accepts each gem.
DARK_SWAMP_GEMMING = {
    "Champion": {
        "Greatsword": {
            "start_with": ["Furious", "Lustrious", "Gem of Rage"],
            "upgrade_later": ["Gem of Rage → Great Gem of Rage → Azrael's Glare"],
        },
        "Armor": {
            "start_with": ["Gem of Colossus", "Shining", "Glowing"],
            "upgrade_later": ["Gem of Colossus → Great Gem of Colossus → Undead Azrael"],
        },
        "Gloves": {
            "start_with": ["Lustrious", "Gem of Striking"],
            "upgrade_later": ["Lustrious → Great Gem of Striking → Azrael's Aggregation"],
        },
        "Boots": {
            "start_with": ["Gem of the Wind", "Shadow"],
            "upgrade_later": ["Gem of the Wind → Great Gem of Wind → Azrael's Dance"],
        },
    },
    "Crusader": {
        "Each sword": {
            "start_with": ["Fiery", "Lustrious", "Gem of Rage"],
            "upgrade_later": ["Gem of Rage → Great Gem of Rage → Azrael's Glare"],
        },
        "Armor": {
            "start_with": ["Gem of Colossus", "Shining", "Glowing"],
            "upgrade_later": ["Gem of Colossus → Great Gem of Colossus → Undead Azrael"],
        },
        "Gloves": {
            "start_with": ["Lustrious", "Gem of Striking"],
            "upgrade_later": ["Lustrious → Great Gem of Striking → Azrael's Aggregation"],
        },
        "Boots": {
            "start_with": ["Gem of the Wind", "Shadow"],
            "upgrade_later": ["Gem of the Wind → Great Gem of Wind → Azrael's Dance"],
        },
    },
    "Sharpshooter": {
        "Gun": {
            "start_with": ["Explosive", "Lustrious", "Gem of Striking"],
            "upgrade_later": ["Gem of Striking → Great Gem of Striking → Azrael's Aggregation"],
        },
        "Armor": {
            "start_with": ["Gem of Colossus", "Shining", "Glowing"],
            "upgrade_later": ["Gem of Colossus → Great Gem of Colossus → Undead Azrael"],
        },
        "Gloves": {
            "start_with": ["Gem of Striking", "Lustrious"],
            "upgrade_later": ["Gem of Striking → Great Gem of Striking → Azrael's Aggregation"],
        },
        "Boots": {
            "start_with": ["Gem of the Wind", "Shadow"],
            "upgrade_later": ["Gem of the Wind → Great Gem of Wind → Azrael's Dance"],
        },
    },
    "Cleric": {
        "Staff": {
            "start_with": ["Gem of Soul", "Spirit", "Shadow"],
            "upgrade_later": [
                "Gem of Soul → Great Gem of Soul",
                "Azrael's Light only if the live server permits it in staffs",
            ],
        },
        "Armor": {
            "start_with": ["Gem of Colossus", "Shining", "Glowing"],
            "upgrade_later": [
                "Glowing → Azrael's Light",
                "Gem of Colossus → Great Gem of Colossus",
            ],
        },
        "Boots": {
            "start_with": ["Spirit", "Shadow"],
            "upgrade_later": ["No better upgrade from these four gem types"],
        },
    },
    "Seal Master": {
        "Staff": {
            "start_with": ["Gem of Soul", "Spirit", "Shadow"],
            "upgrade_later": ["Gem of Soul → Great Gem of Soul → Azrael's Light"],
        },
        "Armor": {
            "start_with": ["Gem of Colossus", "Shining", "Glowing"],
            "upgrade_later": ["Gem of Colossus → Great Gem of Colossus → Undead Azrael"],
        },
        "Boots": {
            "start_with": ["Spirit", "Shadow"],
            "upgrade_later": ["No better upgrade from these four gem types"],
        },
    },
    "Voyager": {
        "Dagger": {
            "start_with": ["Gem of Soul", "Spirit", "Shadow"],
            "upgrade_later": ["Gem of Soul → Great Gem of Soul → Azrael's Light / Great Gem of Soul"],
        },
        "Armor": {
            "start_with": ["Gem of Colossus", "Shining", "Glowing"],
            "upgrade_later": ["Gem of Colossus → Great Gem of Colossus → Undead Azrael"],
        },
        "Boots": {
            "start_with": ["Spirit", "Shadow"],
            "upgrade_later": ["No better upgrade from these four gem types"],
        },
    },
}


def _is_dark_swamp(map_name: object) -> bool:
    name = str(map_name or "").casefold().replace("_", " ").replace("-", " ")
    return "swamp" in name or "darkswamp" in name


def dark_swamp_gemming_plan(job: object) -> dict:
    """Owner's class-by-slot gem priorities, shown as advice at level 55 in Dark Swamp."""
    job_name = str(job or "Newbie")
    normalized = " ".join(job_name.casefold().replace("_", " ").split())
    match = next((name for name in CLASS_GUIDANCE if name.casefold() == normalized), None)
    plan = DARK_SWAMP_GEMMING.get(match or job_name)
    return {
        "job": match or job_name,
        "slots": plan or {},
        "source": "Owner-provided gemming guide",
        "caution": (
            "Before socketing, confirm from this server's live item and gem data that the gem fits "
            "the equipment slot. Do not risk valuable equipment when compatibility or success is unknown."
        ),
    }

MAP_GUIDANCE = {
    "forsaken": "Forsaken City (FC) is commonly documented around levels 30-45 with three floors. FC1 is the gentler floor and has mini-bosses; FC2 is a transition maze; FC3 has stronger threats and the Death Knight/chest objective. Use only current server-listed areas and avoid boss pulls unless the character/party is ready.",
    "dark_swamp": "Dark Swamp (DS) is the owner's level-55 gem-farming destination. DS1 begins at the landing shore; DS2 is larger and has a safer rest area; DS3 contains dangerous encounters in some versions. Use the live map, monster, item and gem data for this server; external guides describe other versions.",
    "demonic": "Demonic World (DW) is commonly documented from level 50+: DW1 snow-doll mobs and Wandering Soul (about 55); DW2 stronger mobs roughly 59-65 and Snowman Warlord. Portal locations, access, and exact mob tables vary by server. Treat it as a later progression stage.",
    "chaos": "Chaos Argent (CA) is commonly a free-for-all, wave-based PvP/reward maze, not a normal leveling camp. Some variants require solo entry and use timed waves. Do not recommend entering or hunting there without explicit owner direction and current server rules.",
}

PROJECT_STAGE = (
    "The owner's current character-level target is 55, with Dark Swamp as the level-55 gem-farming "
    "destination. The Dark Swamp class-by-slot gem priorities are owner-provided guidance. Confirm "
    "drops, socket compatibility and safe routes from this server's live data and observed results."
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
        "The owner's current character-level target is 55; Dark Swamp is the level-55 gem-farming "
        "destination. Use only maps and areas in the live server index. Do not infer routes, drops, "
        "coordinates, socket compatibility, portal restrictions or gem recipes from another server."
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
    focus = {
        "job": job_name,
        "observed_level": level,
        "class_build": class_note,
        "current_map_tactics": _map_note(map_name),
    }
    try:
        current_level = int(level)
    except (TypeError, ValueError):
        current_level = 0
    if current_level >= 50:
        focus["level_50_equipment_preparation"] = LEVEL_50_PREPARATION
    if current_level >= 55 and _is_dark_swamp(map_name):
        focus["dark_swamp_gemming"] = dark_swamp_gemming_plan(match or job_name)
    return GLOBAL_GAME_GUIDANCE | {"current_character_focus": focus}

