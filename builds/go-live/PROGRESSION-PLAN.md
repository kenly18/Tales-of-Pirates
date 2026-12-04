# Go-Live progression plan: levels 1–100

**Updated:** 2026-11-29  
**Build:** Mothanna DX9, pinned at `35d9e8fd9e526e659d2249a2670e9b5b175fb448`  
**Purpose:** A staged cap and content plan for the separate Go-Live build. This is a design/research document; it does not change the running server.

For the itemized map drops, gem tiers/combining, and XP/drop-rate comparisons, see [DROPS-GEMS-AND-RATES.md](DROPS-GEMS-AND-RATES.md).

## Recommendation

Launch with a hard level-45 cap and Forsaken City as the endgame maze. Raise the cap to 55 with Dark Swamp, then to 65 with Demonic World. Keep later increases behind content gates: 75, 85, 90, then 100. The Mothanna data supports most of that ladder, but it does **not** currently provide a complete 90–99 leveling route, and several named maps have empty spawn scripts. Fill those gaps before opening level 100.

A cap alone does not lock a map. Each phase needs both a server-side level ceiling and an entry/quest gate for later maps. Do not treat hiding a portal or editing the client table as enforcement.

## What the source package supports

The Go-Live resource tables contain a 100-level experience table. The map names and monster levels below were checked against `server/GameServer/resource/mapinfo.txt`, `CharacterInfo.txt`, and each map’s `*monster_conf.lua`; the client map artwork alone was not counted as playable server content.

| Content | Loaded monster range | Progression role |
|---|---:|---|
| Ascaron / main world (`garner`) | 1–53 | Starter and quest leveling; keep the level-45 cap meaningful by gating higher content and managing XP at cap. |
| Magical Ocean (`magicsea`) | 1–58 | Sailing and the northern pirate route, with monsters around 55–58. |
| Deep Blue (`darkblue`) | 1–68 | Existing bridge content through level 68; useful after Demonic World. |
| Forsaken City floors 1–3 (`abandonedcity*`) | 31–45 | Launch maze and level-45 capstone. |
| Dark Swamp (`darkswamp`) | up to 55 | Second capstone; swamp materials and group boss. |
| Demonic World 1–2 (`puzzleworld*`) | 50–65 | Third capstone; gear and rune progression through level 65. |
| Shaitan, Icicle, Thundoria Mirage (`shalan2`, `binglang2`, `leiting2`) | 72–85 | The strongest complete open-field band found in this build. |
| Pirate Hideout (`jialebi`) | up to 90 | Optional high-level sea/boss content; not a substitute for a broad 90–99 leveling route. |
| Drown (`hell2`), Purgatory (`hell`) | level-70 and level-80 encounters | Mid/late group challenges and bounty targets. |
| Abaddon Eternal (`hell5`) | level-100 monsters | Level-100 capstone encounter; it does not by itself provide safe progression from 90 to 100. |

The server resource also lists Hades (`hell3`), Gate of Despair (`hell4`), Lone Tower, and Aurora/Dark area map IDs, but the relevant Mothanna spawn/config files are empty or absent. Summer Island appears in client art and in outside leveling guides, but it is not a wired map in the current Go-Live server `mapinfo.txt`. Treat those as import/implementation candidates, not available content, until server-side map, entry, NPC, and spawn data are verified.

Mothanna has three Mirage maps for levels 72–85 that are absent from the Deguix server resource set we compared. That makes Mothanna the stronger current base for the middle-to-high leveling route; it still needs late-game content work.

## Staged cap and unlock plan

| Release | Character cap | Open content | Gate and exit target |
|---|---:|---|---|
| **Launch** | **45** | Level 1–45 world route; class advancement at 40; Forsaken City floors 1–3 for levels 30–45 (players; the bots enter only at level 45, owner decision 2026-12-04, because at 30 they die too fast). | Block Dark Swamp and Demonic World. Cap all characters at 45 on the server. FC should be the first group endgame, not a required solo grind. |
| **Phase 2** | **55** | Dark Swamp, levels 40–55. | Open after the 45 phase has a stable gear and quest route. Add a swamp story chain and a group boss objective. |
| **Phase 3** | **65** | Demonic World 1–2, with monsters through 65. | Unlock the level-50+ maze after the Dark Swamp phase. Make level-65 gear the next clear equipment rung. |
| **Phase 4** | **75** | Deep Blue through 68, then a verified 69–75 route; Drown’s level-70 encounter; Mirage from level 72. | The current source has a gap between Deep Blue and Mirage. Validate a Summer Island import or add a small quest/field route before raising above 65. |
| **Phase 5** | **85** | All three Mirage maps, levels 72–85; Purgatory’s level-80 encounter. | Add class and life-skill quests that send players through all three regions, so one map does not become the only viable grind. |
| **Phase 6** | **90** | Pirate Hideout, levels 85–90; sea/boss objectives. | Make ship preparation and party play part of the unlock. The map should add nautical materials, not just another source of character XP. |
| **Phase 7** | **100** | A verified 90–99 route plus Abaddon Eternal and the completed Hell map sequence. | Do not raise to 100 until ordinary 90–99 monsters/quests are available and Hades/Gate of Despair have real server spawns. Then position Abaddon as the final group challenge. |

The phase numbers are recommended milestones, not historical official cap values. If the server population is small, keep the same milestones and add more daily entry windows rather than making the early maze rewards abundant.

## Reward design

The goal is to make each map useful for one level band and one kind of progression. Keep monster drops at the base rate initially and speed leveling through the experience curve, quests, and catch-up tools. Do not copy another server’s percentages directly: its item prices, population, and gold sources differ from ours.

| Map / phase | Regular monsters | Bosses, chests, or exchange | Economy guard |
|---|---|---|---|
| **Forsaken City / 45** | Low-value runestone/forge materials and a modest chance at a maze token; retain ordinary consumables. | Give each successful run a reliable FC token or chest. Exchange for class-appropriate level-30/40 gear or a chosen upgrade material. Use existing Skeletar/Incantation gear progression as a reference. | Do not make every mob drop full gear or high-value gems. Keep the five Argent apparel/weapon vendors as the cosmetic source. |
| **Dark Swamp / 55** | Swamp materials such as Mud Chunk, Swamp Wood, Old Paper, and a low-rate rune material. | Boss reward should guarantee a Swamp mark/chest; add a rare blueprint or class gear choice. Let common materials feed crafting or an NPC exchange. | Avoid making the boss a guaranteed source of several high-value sale items at once. |
| **Demonic World / 65** | Runestone and crafting materials; occasional lower-tier gear chest. | Put level-55/65 sealed class gear, blueprints, and the better rune/gem rewards behind bosses or clear objectives. A token can protect against a long bad-luck streak. | Do not copy the other server’s 1,000,000-gold vendorable treasure item. Prefer an exchange token or a non-vendored reward. |
| **Deep Blue / Mirage / 75–85** | Level-appropriate field materials and class/life-skill quest items. Give each Mirage a different material emphasis so all three matter. | Weekly bounty or regional quest rewards for killing elites across the three regions; upgrades should be a step above DW, not a replacement for level-65 gear immediately. | Avoid one-map monopolies by spreading quest targets and crafting nodes. |
| **Pirate Hideout / 90** | Sea/crafting materials and ship-related supplies. | Boss bounty and a level-90 equipment/blueprint choice; give a reason to sail with a party. | Keep ship rewards separate from character gear so both systems progress. |
| **Drown / Purgatory / Hell sequence** | Use these as planned encounter content, not as a blanket high-XP farm. | Bounties, progression tokens, and appropriately tiered gear from completed/validated maps. Abaddon can hold the final level-100 reward. | Hades and Gate of Despair must have spawns and drops before their rewards are advertised. |

These are proposed drops, not a claim about current local drop tables. The Mothanna text resource has per-monster drop group IDs, but the readable Go-Live package does not expose a complete, auditable item-and-rate mapping for every group. Before editing drops, resolve the groups against the server’s actual runtime data and verify the resulting `ItemInfo` IDs.

The local NPC script already describes a level-30 Skeletar set from Forsaken City and a level-40 Incantation set using runestones. Keep those as the first equipment ladder, then make the maze tokens fill gaps by class rather than showering all classes with random set pieces.

## Faster pacing without skipping the build-up

A good private-server pattern is to accelerate the early climb, then taper toward the cap. Rainbow Island describes 5–8× leveling through level 55, a slowdown from 56–60, and approximately standard XP at 61–65 while keeping drops at 1×. Another current server guide gives five-level starter boxes and short 2× mentor boosts through level 40. Those are useful comparisons, not rates to copy verbatim.

**Initial curve to test against the Mothanna experience table:**

- Levels 1–30: about 4× the default XP requirement.
- Levels 31–45: about 3×.
- Levels 46–55: about 2×.
- Levels 56–65: about 1.5×.
- Levels 66–85: about 1.25×.
- Levels 86–100: about 1×.

Use a modest starter gear box every five levels and a short mentor boost through level 40. Preserve level-40 class advancement and the FC/DS/DW gear steps. This makes rerolls and new players quicker without making the progression maps irrelevant. These are tuning targets only; check solo and party time-to-level before applying them.

The proposed 1,000-gold direct kill reward is still marked unbuilt/unverified in the Go-Live status. When it is tested, include it in the economy audit before adding more gold drops or high-value vendor items.

## Story and release-history notes

The in-client Forsaken City quest text tells a compact discovery story: an expedition follows an ancient compass, is pulled through a whirlpool to a ruined island, and encounters undead guarding its treasure. The same quest scripts point players to Forsaken City, and Demonic World missions reference a Crystalline Feather and Mysterious Guardian. Use that as the launch narrative thread: **compass and wreck → cursed city → swamp corruption → demonic portal**.

Historical sources document Tales of Pirates’ March 2007 launch period and IGG’s August 14, 2007 version 1.36 “Union War Expansion.” The 1.36 announcement groups several features together: new Life Skills, Mirage Cities, the Star of Unity/Partying System, Chaos Argent, an Abandon Expansion, Furnace of Immortality, Rebirth, and fairy systems. That confirms Mirage Cities and an Abandon expansion were part of a dated historical update, but does not give a complete map-by-map release sequence for Forsaken City, Dark Swamp, Demonic World, and every later map. So this plan follows quest/map progression and level data; it does not label the suggested cap stages as the original official release order.

## Readiness checklist before each cap increase

1. Verify the server cap, XP award clamp, database character-load path, and client level display agree.
2. Add a server-side entry check for every later maze; a client portal restriction is not enough.
3. Confirm the phase’s full level route, class gear, quest rewards, and party-sized boss balance.
4. Resolve item IDs and drop groups from runtime data; set drop rates only after checking gold and item supply.
5. Confirm maps have server map files, NPCs, spawn definitions, and working exits before advertising them.
6. Raise the cap only after the preceding phase is playable from a fresh character.

## Sources checked

### Primary and historical references

- [IGG’s Tales of Pirates open-beta announcement, syndicated by WorthPlaying](https://www.worthplaying.com/article/2007/3/29/news/40902-tales-of-pirates-goes-open-beta/)
- [Version 1.36 — Union War Expansion announcement](https://www.mmorpg.com/tales-of-pirates/news/version-136-union-war-expansion-2000063302)
- [Forsaken City map database: monster levels and spawns](https://mordo.info/maps/view/mapid/8/)
- Go-Live source files: `server/GameServer/resource/mapinfo.txt`, `CharacterInfo.txt`, `character_lvup.txt`, `script/MisScript/MissionScript06.lua`, `script/MisScript/MissionScript02.lua`, and the map-specific monster configuration files.

### Private-server references (comparisons, not official drop authority)

- [Leveling in Tales of Pirates Online (levels 1–80)](https://beta.talesofpirates.games/news/28)
- [Dark Swamp guide and example drop table](https://beta.talesofpirates.games/news/20)
- [Demonic World guide and example drop table](https://beta.talesofpirates.games/news/18)
- [Rainbow Island server overview and XP/drop-rate design](https://talesofpirates.games/news/38)
- [Chaos Pirates design thread on PKO Dev](https://pkodev.com/threads/chaos-pirates.390/) — published as a not-yet-open server when checked; useful for its custom XP curve, weekly bounties, and level-spanning elite content.
- [Game closure background and 2016 end date](https://mmos.com/news/tales-of-pirates-2-is-shutting-down)
