# Tales of Pirates Bot Game Reference

Research snapshot: 2026-11-30; owner progression update: 2026-12-12. This reference gives the bot manager tactical and build context; it does not replace Go-Live resource data.

## Authority order

1. **Go-Live server tables and observed character state** determine current job names, monster levels, maps, coordinates, item drops, portal access, and what is safe to hunt. The live adapter supplies current `areas_here` from server resources.
2. **Owner progression decisions** determine which phase is allowed. The current character-level target is 55; level 50 is gear preparation in Argent, then Dark Swamp is the level-55 gem-farming destination. This owner instruction supersedes the earlier level-45 first-phase plan. It is a gameplay plan, not proof of a binary-enforced level cap.
3. **External guides** are useful for class roles, broad level ranges, and map mechanics. The guides below describe other server versions, so their exact coordinates, portals, schedules, entry requirements, drop rates, equipment, and build ratios are not Go-Live facts.

The bot must pick only an area key that exists in its current `areas_here` list. It cannot use an external guide to invent an area, route, drop, or portal action. Portal openness does not establish a safe route; the owner has designated Dark Swamp for level-55 farming. Chaos Argent is opt-in and must not be suggested as ordinary leveling.

## Base stats and naming

The readable Pirate King Online stat guide describes five spendable stats: **STR** (melee attack), **AGI** (attack speed and dodge), **SPR** (SP and magic damage/healing), **CON** (HP, recovery, defense), and **ACC** (hit rate and ranged attack). It does not list Dexterity as a separate guide-facing build stat. See [PKO Stats](https://piratekings.online/guide/stats.3725/).

The Go-Live protocol/source uses legacy internal attribute names: the adapter calls the accuracy field `dex` and the spirit field `sta`; the game-facing guide vocabulary used by this bot is **ACC** and **SPR**. The bot must not confuse internal labels with a general RPG stat system. **Never tell a Cleric to add ACC/dex as a build stat.** Luck is excluded from recommended allocation. See `topbots/adapter_top.py` for the wire field IDs and `sources/Client/src/UIStateForm.cpp` for the client attribute controls.

Build names below describe emphasis, not mandatory numeric ratios. Exact points depend on level, weapon, equipment, gems, buffs, activity (leveling, bossing, PvP), and the server's formulas. The Llama planner cannot spend or respec points; live point spending is handled by `topbots/live_progress.py`.

## Class paths and build choices

Legal class paths vary by character model. The source/server's class tables are authoritative; the guide's usual paths are Lance: Swordsman, Hunter, Explorer; Carsise: Swordsman; Phyllis: Hunter, Herbalist, Explorer or Swordsman; Ami: Herbalist or Explorer. At second promotion, the familiar branches are Swordsman→Crusader (Lance/Phyllis) or Champion (Carsise), Hunter→Sharpshooter (Lance/Phyllis), Herbalist→Cleric or Seal Master (Ami/Phyllis), and Explorer→Voyager (Lance/Phyllis/Ami). See [Class Advancement](https://piratekings.online/guide/class-advancement.3468/).

| Class | Common build directions | Practical use |
|---|---|---|
| Swordsman | STR/AGI damage; STR/CON sturdier | For Lance/Phyllis, supports a Crusader direction. Carsise commonly values CON more for tanking. |
| Crusader | STR/AGI damage; STR/CON sturdier | AGI targets depend on weapon speed, gear, and buffs; do not hard-code a universal breakpoint. The Luis RLZ index specifically lists a high-level Crusader guide and a separate Dark Swamp Crusader guide. |
| Champion | CON tank; STR damage; CON/STR hybrid | The chosen role can change with bosses, PvP, gear, and fairy. Some players use AGI for speed thresholds, but the threshold is gear-specific. |
| Hunter | ACC/AGI damage; ACC/CON safer | ACC supports ranged hit/damage; AGI helps attack speed/dodge; CON adds survival. |
| Sharpshooter | **ACC/AGI damage**; **ACC/CON tankier/support** | Both are established directions. A tank Sharpshooter trades some damage for survival/control support. Do not collapse all SS builds into one ratio. |
| Herbalist | SPR/CON | SPR supports magic and healing; CON keeps the character alive. Allocate with the intended Cleric or Seal Master role in mind. |
| Cleric | SPR-focused damage/healing; SPR/CON hybrid; CON-heavier tank/support | SPR raises magical skill damage and supports SP; CON improves HP/defense. **No ACC/dexterity build for Cleric.** |
| Seal Master | CON control/tank; CON/SPR hybrid | CON helps survive while sealing/stunning; some variants add SPR for SP and magic contribution. SPR-heavy battle builds are server- and gear-specific. |
| Explorer | SPR damage; SPR/CON hybrid or CON-heavy | Choose based on the Voyager role and survival needs, not a ranged-class ACC template. |
| Voyager | SPR damage; SPR/CON hybrid; CON-heavy tank | Coral skills use energy; the role may be ranged AoE damage, hybrid, or tank. Gear and coral setup change the balance. |

Cross-checks: [Crusader](https://piratekings.online/guide/crusader.5735/), [Champion](https://piratekings.online/guide/champion.5836/), [Sharpshooter](https://piratekings.online/guide/sharpshooter.5697/), [Cleric](https://piratekings.online/guide/cleric.5871/), [Seal Master](https://piratekings.online/guide/seal-master.5863/), and [Voyager](https://piratekings.online/guide/voyager.5736/). The guides agree on class roles but show that tank, damage, and hybrid preferences differ by server and equipment. Ratios in any single guide should not be treated as universal.

### Luis RLZ Productions guide index

The [Tales of Pirates guide index](https://www.luisarlzproductions.com/guides/guides-main.html) is a useful archive of class and reference guides. It lists “Crusader” (high-level build), “DS Crusader” (Crusader for Dark Swamp), “Sharp Shooter” (high-level), “Sea Voyager,” “Voyager,” “Buffers,” “Cleric,” “Seal Master,” and “Champions Info,” plus class-picking, monster-list, and EXP-table references. The index says some pages were collected from elsewhere and credit may be incomplete, so treat this as a research directory, not proof of original authorship.

The linked Google Docs exposed their titles but not readable body text in the research browser. Their specific build ratios were therefore **not** copied into the bot rules. Claude or a signed-in human can review those pages directly from the index before any new ratios are adopted.

Direct guide links from that index:

- [Character Classes](https://docs.google.com/document/d/1cTfiflXgcH8lrAz13xCjFc7tfmnmVzfhfh5G5ZyxJxA/edit?usp=sharing)
- [High-level Crusader](https://docs.google.com/document/d/1OPwy-qTPaaLnGmafxhYB2UTWmr1MCcgHScR1BxUyRXs/edit?usp=sharing) and [Crusader for Dark Swamp](https://docs.google.com/document/d/1m4KwoKSbZFAO6_-HjAJHsNQIVY-9zRiApnHAPCfcSoQ/edit?usp=sharing)
- [High-level Sharpshooter](https://docs.google.com/document/d/1SHKSKfF5yLtzc8Aue7KR90wDZBcJZBqCAjguzhfvXAY/edit?usp=sharing)
- [Sea Voyager](https://docs.google.com/document/d/1Vh1LnvuPNvH0TjbSVsCuzJ0_Q3b9VQJYm04F647Jq0g/edit) and [high-level Voyager](https://docs.google.com/document/d/1erU3Cve2kVcuReouY7qavgLJNvEV1krPRgo0DMogLpI/edit?usp=sharing)
- [Buffers](https://docs.google.com/document/d/1SWOrWGJUPNjeuK8ior05r4UgBVw2fDcVO6BYSjnGpOg/edit?usp=sharing), [Cleric](https://docs.google.com/document/d/1xIR6pKgOwX0dG6YA-ldSnUilVsUKwk3zovhaiJPh61E/edit?usp=sharing), [Seal Master](https://docs.google.com/document/d/1qFCPt5bE4LXk5_0kz9V7CBImLml8tV93F6NPggjFLVk/edit?usp=sharing), and [Champion information](https://docs.google.com/document/d/1_AmMNw1dY9pS9EKsnC3a1_C1YbC2AYXCkz3L0o6oIFE/edit?usp=sharing)
- [Monster list](https://docs.google.com/document/d/1tRF-NlrH8GMldWbT_Or0UCkjAdFDPKsgC0Yov6-4Hk0/edit?usp=sharing) and [EXP table](https://docs.google.com/spreadsheets/d/1nfl4TZTV9SGOE7CRLRxjMLEvljw-tLokDKffeJeYWBs/edit?usp=sharing)

## Leveling and map progression

### Broad leveling path

Another private server's [Lv1–80 leveling guide](https://beta.talesofpirates.games/news/28) gives one sample route: beginner mobs through roughly Lv20, mid-level Ascaron/Silver Mine mobs through Lv40, level-appropriate mobs through Lv55, Isle of Chill to about 58, Isle of Fortune to about 65, then Summer Isle, Mirage, or Abandon-area mobs through the 70s. Its exact locations, monster lists, mentor bonuses, and rates belong to that server. The guide's later section is incomplete and does not establish a reliable universal Lv81–100 route. The durable bot rule is to choose safe, current-server areas by the live monster level and recorded XP/death history, and to advance class at the server's actual requirements.

### Forsaken City (FC)

Other-server guides commonly place FC around Lv30–45 and describe three floors. FC1 has comparatively weaker monsters and several mini-bosses; FC2 is a maze/transition; FC3 contains stronger monsters and the Death Knight/chest objective. Boss and floor-transition details vary by resource pack. Use live area keys and current party safety rather than guide coordinates. The Go-Live bots use FC as a level-30–45 transition before level-50 preparation and the level-55 Dark Swamp stage; the PKO guide's exact recommendations are version-specific. See [PKO Forsaken City guide](https://piratekings.online/guide/forsaken-city-lvl-30-45.3489/).

### Dark Swamp (DS)

Common guides describe DS as a three-floor map around Lv40–55. DS1 is the landing/shore floor; DS2 is broader and has a safer rest region; DS3 includes the dangerous Huge Mud Monster, whose debuff/slow mechanics require care. A class-oriented Crusader-for-DS guide is listed by Luis RLZ. For Go-Live bots, the owner designates DS as the level-55 gem-farming destination. Use the server's actual landing point and live areas; external guide portals are often at sea and do not describe the custom Argent entrance. See [PKO Dark Swamp guide](https://piratekings.online/guide/dark-swamp-lv-40-55.3488/).

### Demonic World (DW)

One PKO guide starts DW at Lv50+: DW1 lists snow-doll enemies around Lv50–57 and Wandering Soul around Lv55; DW2 lists enemies around Lv59–65 and Snowman Warlord around Lv65. Other servers may change the entrance, portal behavior, floor content, or drops. This is a later progression step, not current phase-1 leveling. See [PKO Demonic World guide](https://piratekings.online/guide/demonic-world-lv-50.3496/).

### Chaos Argent (CA)

Treat CA as an optional high-risk PvP/reward activity, not a normal leveling camp. A PKO variant describes free-for-all play, solo-entry requirements, five-minute waves, chests and class phantoms, with rewards affected by survivors. Entry conditions, schedule, rewards, and map behavior differ across servers. Bots must not propose entering without explicit owner direction and confirmed Go-Live rules. See [PKO Chaos Argent guide](https://piratekings.online/guide/chaos-argent.3476/).

## Gear shops (owner, 2026-12-11)

The owner named the class-gear vendors; the scripts, positions and stock below were read from the Go-Live server's own NPC lists, `NpcScript01.lua` and `ItemInfo.txt`. Stock levels run Lv1 to Lv55–60 in steps of 5. Positions are server units (x,y).

| Vendor | Map, position | Script | Sells | Items |
|---|---|---|---|---|
| Tailor - Granny Nila | Argent (garner), 226781,270475 | `BT_NpcSale001` | Swordsman, Champion and Crusader armor, gloves and boots, Lv10–60 | 39 |
| Tailor - Bebe | Argent (garner), 226531,270475 | `r_talk222` | Explorer and Voyager armor, gloves and boots, Lv10–55 | 60 |
| Blacksmith - Goldie | Argent (garner), 219312,270612 | `r_trade01` | Swords for Swordsman, Champion and Crusader, and Explorer/Voyager weapons, Lv1–55 | 78 |
| Blacksmith - Bash | Lower Icicle Castle (darkblue), 134423,52988 | `r_talk73` | Bows and guns for Hunter and Sharpshooter, Lv1–55 | 28 |
| Tailor - Hannah | Lower Icicle Castle (darkblue), 134926,53992 | `r_talk83` | Hunter and Sharpshooter armor, gloves and boots, Lv10–55 | 30 |

Herbalist, Cleric and Seal Master gear is not sold by any of these. It is in Shaitan City (magicsea): Tailor - Moya (`r_talk50`, 89463,360213; 84 robes, gloves and boots) and Blacksmith - Smithy (`r_talk53`, 90260,349526; 42 staves). Blacksmith - Wu Xin in Icicle (`b_talk1`) has 6 higher staves.

Since patch 017 (2026-12-11) copies of Bash, Smithy, Hannah and Moya also stand in Argent: `gl_bash_gear` 219562,270612, `gl_smithy_gear` 219812,270612, `gl_hannah_gear` 226781,270900 and `gl_moya_gear` 226531,270900. The gear shopper buys from all seven Argent sellers.

## Attack skills as the server runs them (2026-12-11)

Read from the Go-Live server's `skillinfo.txt`, `skilleffect.lua`, `variable.lua` and `ItemEffect.lua`. Where a book's description and the server disagree, the server decides what happens.

| Skill | Who can learn it | Weapon | Damage | Cooldown and SP at skill level L |
|---|---|---|---|---|
| Spiritual Bolt (99), book 3208 | Herbalist, Cleric, Seal Master, from Lv10 | a staff (right hand, type 9) | (10 + 2 x SPR) x (1 + 0.25 L) x (1 + 0.025 x level gap) x 1.1 | 6.0 - 0.3 L s; 32 + 2 L SP |
| Lightning Bolt (214), book 3231 | Explorer, Voyager, from Lv10 | none, and no coral on this server (conch column -1, no energy use) | 80 + 10 L + 6 x SPR + 3 x character level | 8.4 - 0.4 L s; 25 + 2 L SP |
| Newbie Strike (475), book 6050 | anyone, skill level 1 only | any | a fixed 75 | 10 s |

- The Spiritual Bolt book's description says "Class: Seal Master Level Requirement: Lv 40". The server checks neither: `AddPlayerSkill` applies only the level limits in `variable.lua` (none for book 3208), and skillinfo lets jobs 5, 13 and 14 learn it. The owner's guide wants it at Lv10, so the bots read it then. For books of skills outside the guide they still follow the description.
- Lightning Bolt also stuns briefly (`STATE_MB`). Until 2026-12-11 the bots counted it as a debuff and cast it once per monster.
- Owner 2026-12-11: no Newbie Strike after the first class advancement.

## Experience boosters (2026-12-11)

From `GameServer/Addons/amplifiers.lua` (the same on the owner's PC). Senna (`BT_NewUser001`, Argent) sells all of these for 1 gold.

| Item | Effect | Lasts | Level |
|---|---|---|---|
| Amplifier of Strive (3094) | double experience | 30 min | any |
| Hi-Amplifier of Strive (3095) | 2.5 times experience | 30 min | 60 and up |
| Heaven's Berry (3844) | double experience | 15 min | any |
| Mini Amplifier of Strive (1128) | double experience | 15 min | 40 and below |

All share one state, so a second one is refused while the first lasts. Owner: the bots buy and use Amplifiers of Strive (the Hi one from 60); Heaven's Berry is trash.

## Sources and confidence

- **Class/stat foundations:** Pirate King Online [stats](https://piratekings.online/guide/stats.3725/), [class advancement](https://piratekings.online/guide/class-advancement.3468/), and the linked class guides above. Good for broad role descriptions; specific builds remain opinionated.
- **Map mechanics:** Pirate King Online's [FC](https://piratekings.online/guide/forsaken-city-lvl-30-45.3489/), [DS](https://piratekings.online/guide/dark-swamp-lv-40-55.3488/), [DW](https://piratekings.online/guide/demonic-world-lv-50.3496/), and [CA](https://piratekings.online/guide/chaos-argent.3476/) guides. Their schedule, coordinates, access requirements, drops, and exact monster tables are server-specific.
- **Leveling:** [Tales of Pirates Online Lv1–80](https://beta.talesofpirates.games/news/28), an active custom server guide; useful for route ideas, not authoritative for this Go-Live build.
- **Archive/reference leads:** [Luis RLZ Productions guide index](https://www.luisarlzproductions.com/guides/guides-main.html); [Mordo map database: Forsaken City](https://mordo.info/maps/view/mapid/8/); [Mordo NPC database](https://mordo.info/npc/index/page/9/). Database coordinates and IDs need local verification.
- **Independent community references:** [Sharpshooter ACC/CON build](https://guiatales.blogspot.com/2010/07/mapuzajack-guia-sharpshooter-conacc.html), [Sharpshooter full-ACC/AGI follow-up](https://tophispano.es.tl/%5BGu%EDa%5D-Full-ACC-Sharpshooter.htm), and [Champion CON slasher discussion](https://piratekings.online/threads/champion-con-slasher-build.3515/). Older forum/blog builds are examples, not canonical advice.

Research covered current guide pages, class-specific build writeups, leveling and map guides, game databases, and the supplied archive index. This is a curated review, not a claim that every public post or server variant has been found. Before new map/drop progression is shipped, compare it with this Go-Live resource set and the owner's design plan.

## Owner's current gear and gem stages (2026-12-12)

At level 50, bots should prepare in Argent: buy the matching Evanescence class chest and useful level-50 jewelry from Lamon, then collect one matching Virgo armor appearance set from the four body-type Apparel Sellers and a class-compatible weapon appearance from the Weapons Seller. Check the bag and worn slots first and avoid duplicate appearance armor. At level 55 in Dark Swamp, follow the class/slot gem priorities in [LEVEL-50-GEAR-AND-DARK-SWAMP-GEMS.md](LEVEL-50-GEAR-AND-DARK-SWAMP-GEMS.md). Those gem paths are owner-provided advice; socket only when the live server's item and gem data confirms compatibility.
