# Go-Live drop, gem, and rate catalog

**Updated:** 2026-11-29  
**Build:** Mothanna DX9, pinned at `35d9e8fd9e526e659d2249a2670e9b5b175fb448`  
**Companion:** [PROGRESSION-PLAN.md](PROGRESSION-PLAN.md)  
**Status:** Research and design suggestions only. No drop table, gem rule, or live rate has been changed.

## Decisions this catalog recommends

1. Keep the **45 → 55 → 65 → 75 → 85 → 90 → 100** cap phases in the progression plan.
2. Start with a **1× global item drop rate**, then add a small number of map-specific materials and reliable boss-clear rewards. Speed the early game through XP, starter gear, and quests rather than multiplying every drop.
3. Give every maze a distinct purpose: Forsaken City supplies early Jade and level-35/40 equipment; Dark Swamp supplies Broken gems and swamp materials; Demonic World supplies level-50/65 chests, runestones, and the first higher-grade gem sources; Mirages supply level-75 materials and special gems; later maps supply Black Dragon/Abaddon progression.
4. Use map tokens or a token-to-chest exchange to make gear progress predictable. Keep rare gems and high-level gear off ordinary monster tables.
5. Treat all percentages below as **reference values or starting targets**, not the Mothanna server's verified live rates.

## Evidence labels

- **Go-Live file check:** Mothanna server/client files in the workspace. The server `resource` tables include `StoneInfo.txt`, `ItemRefineInfo.txt`, `ItemRefineEffectInfo.txt`, `forgeitem.txt`, `CharacterInfo.txt`, and map-specific Lua spawn configurations.
- **Database reference:** Mordo.Info's PKO 2.4 database. Its monster, map, and chest data are useful comparison points, but item IDs and probabilities must be checked against our Mothanna build.
- **Other server:** Rules and drops published by a private server. These are examples of designs that server has chosen, not official IGG rates and not our verified drops.
- **Proposal:** A Go-Live idea to balance against our own party size, gold supply, and play time.

## Candidate loot by map

### Starter world and the three city routes — levels 1–30

**Use for:** fast onboarding, class quests, basic equipment, consumables, and gathering.

**Candidate drops:** starter weapon/armor replacements, healing and spirit potions, low-tier food, class-quest components, common wood/ore/herb/fish materials, and small gold rewards. Keep this band generous with equipment but simple: no Great, Black Dragon, or high-level gems.

**Suggested tuning:** a starter equipment box every five levels, earned in game; 20–40% common quest/crafting materials on the appropriate monsters; no valuable gem drops. Keep Argent, Shaitan, and Icicle useful as travel, quest, profession, and vendor hubs. Apparel stays with the planned Argent sellers.

### Ascaron late zones, Silver Mines, and main-world routes — levels 30–55

The loaded `garner` resource has monsters through level 53, so the level cap alone does not make this a level-45-only world. Add portal/quest gates for later content and stop XP at the active cap.

**Candidate drops:** quest carcasses and materials, basic forge ingredients, Nal/Sol and other low runestones, repair/cooking supplies, and map-specific fragments. Keep regular monster gear below the next maze's class chest.

**Existing progression hook:** the local NPC scripts describe level-30 Skeletar equipment from Forsaken City and level-40 Incantation equipment using runestones. Use those as the first gear milestones rather than adding unrelated sets.

### Magical Ocean, Deep Blue, and sea routes — up to levels 58–68

**Use for:** sailing, ship upgrades, sea-monster bounties, and a bridge between the 65 cap and Mirage maps.

**Candidate drops:** ship repair and upgrade materials; common fish, wood, and ore; class-quest items; low runestones; small chance at ordinary gems or a refining-gem fragment. Put ship progression here so the sea remains useful after players outlevel ordinary land monsters.

Another private server's 2026 patch adds level-62+ class and life-skill quest targets across Isle of Fortune and the Spring, Autumn, and Summer Seas. Treat those islands as imports to verify; they are not all wired into our Mothanna `mapinfo.txt`.

### Forsaken City — cap 45

**Go-Live monsters:** Forsaken City 1–3 (`abandonedcity*`) cover roughly levels 31–45, ending with the Death Knight. The PKO 2.4 map database lists levels 31–40 on its base map. A Black Pearl Online guide treats FC as a level-30–45 maze and makes Jade gems its signature reward.

**Observed elsewhere:** Mordo's PKO 2.4 database shows the Death Knight dropping a Chest of Forsaken City at 100%; its chest contains level-35 sealed equipment options. Black Pearl describes low-chance Jade from the four first-floor mini-bosses and a stronger Jade chance from the final boss.

**Candidate pool:** Abandoned Chest 1/2; class-appropriate level-35 sealed gear; level-30/40 Skeletar and Incantation progression; Nal/Sol runestones; Jade Gem or Jade Gem Voucher; normal low-tier gems; refining-gem fragments; undead quest materials.

**Go-Live proposal:**

- Ordinary undead: consumables, quest materials, and a low chance (start around **0.25–0.6%**) at a basic gem or Jade fragment. No level-45+ sealed gear from every mob.
- Four mini-bosses: a small Jade reward chance (start around **1–3% per mini-boss**) and a reliable FC token for the group's run.
- Death Knight: 100% FC token/chest; a class-appropriate level-35 chest can start near the comparison chest's **8–13% per item option**, or players can exchange several tokens for a chosen piece. Keep high-level unique gems out of this boss.
- Abandoned chests: low-value forge materials and consumables; let them reward exploration without replacing the Death Knight.

### Dark Swamp — cap 55

**Go-Live monsters:** the map's loaded monsters reach level 55. It has three floors and is reached by sailing in the reference guides.

**Observed elsewhere:** one current private server's guide lists Mud Chunk (60%), Swamp Wood (30%), Mud (10%), Mud Slice (about 65%), Old Paper (50%), Ja Runestone (about 15%), and 0.1% Refining Gem drops on ordinary swamp monsters. Its Huge Mud Monster has a guaranteed Earthen Core, Old Sheepskin Scroll, and Chest of Dark Swamp, with a 7% Great Runestone chance. Another server makes Broken gems the maze's identity and gives its mini-bosses and main boss chances to drop them. Mordo's database shows its Dark Swamp chest as level-45 sealed gear options, at about 8.33% per listed option.

**Candidate pool:** Mud Chunk, Mud, Mud Slice, Swamp Wood, Rotten Roots, Old Paper, Old/Old Sheepskin Scroll, Ja/Tef/Lum Runestones, Earthen Core, Chest of Dark Swamp, level-45/50 class chests, Broken Gem or Broken Gem Voucher, Refining Gem, Great Runestone.

**Go-Live proposal:**

- Swamp trash: common materials at **20–50%**, a low runestone chance, and no full Broken/Unique gem on every kill.
- Mini-bosses: Broken Gem fragments or a Broken Gem chest at **1–3%**; give each boss a different material so all floors matter.
- Huge Mud Monster: 100% Swamp token or chest; about **5–10%** chance at one Broken Gem reward; 5–10% Great Runestone or blueprint as the rare chase. Make the token exchange guarantee level-45/50 class gear after a few runs.
- Do not stack a guaranteed chest, refining gem, great rune, rare gem, and high-vendor-price item on the same boss. A later server patch removed Refining Gem from two maze bosses and replaced some rewards with reputation scrolls, showing how easy it is to overfeed a boss table.

### Demonic World 1–2 — cap 65

**Go-Live monsters:** the first loaded map reaches level 57 and the second reaches 65. Use the first floor to teach the maze and the second for the top cap reward.

**Observed elsewhere:** private-server guides list Fel/Ja/Tef/Kal/Ter/Fa runestones, Refining Gems, Invocation Blueprints, Great Runestones, Jade Gem Chests, and sealed weapon/armor chests. Mordo's Demonic World 1 chest lists Evanescence class chests and a Kal Runestone; its Demonic World 2 chest is the high-tier chest route for Enigma gear. Another server lists a level-65 armor chest, 40% Demonic World Treasure that sells to an NPC for one million gold, and later changes the direct Great Runestone Shard drop into a Chest of Pirates split 75% Shard / 25% Pirate Runestone.

**Candidate pool:** Ja/Tef/Kal/Ter/Fa/Fel Runestones; Great Runestone and shards; Invocation Blueprint; Refining Gem; Jade Gem Chest or voucher; Unique Gem voucher; Beautiful Chest; Evanescence and level-65 Enigma/sealed class chests; Crystal of Nimbleness; Crystal of Enchantment; Heart of Sorrow/Misery; Naiad Stone; demonic weapon drops; wood logs and mining eoliths.

**Go-Live proposal:**

- DW1: common rune and gathering materials; class-gear chest and Kal progression behind exploration/chests or boss activity; Unique/Jade voucher as the map's rare gem identity.
- DW2: stronger level-65 class chest, Great/Pirate Runestone progression, and one boss token.
- Make a chest/token guarantee the gear step. Keep a high-grade gem as the rare bonus, not a guaranteed bundle alongside all high-value runes.
- Do **not** copy the 40% one-million-gold vendor item. Use a non-vendored exchange reward or a bound progression token if the source supports item binding.
- If using a chest with multiple class outcomes, expose its pool and per-item odds in the in-game description.

### Deep Blue, the three Mirage maps, and levels 65–85

**Go-Live monsters:** Deep Blue reaches level 68. Shaitan, Icicle, and Thundoria Mirage each have loaded monsters from level 72 through 85.

**Candidate pool:** region-specific life-skill materials; Invocation Blueprints; class/life-skill quest items; ordinary runestones; Eye of Death and Heart of Death for level-75 equipment; special gems such as Shark's Strengthening; and a regional bounty token.

A Black Pearl Online guide assigns distinct level-75 Death materials and special gems to the three Mirage bosses, with only one of the three bosses spawning for a given opening. Its rules also assign its “Advance” gem tier to Mirage maps, up to level 3. This is a useful way to make all three maps matter, but these gem labels and drop tables must be mapped to our local item IDs before use.

**Go-Live proposal:** give each Mirage one exclusive material and one boss reward; rotate the featured boss or bounty so the server's population is not split across three empty maps. Keep common mobs focused on XP and quest components; use the bosses for materials that build one next-tier weapon/armor set and the special-gem source.

**Bridge gap:** current Mothanna data does not show a normal level-69–71 field route. Deep Blue ends at 68, and the level-70 Drown entry is an encounter, not a complete leveling field. Validate/import a Summer Island or other 69–72 zone before opening the 75 cap.

### Pirate Hideout (`jialebi`) — cap 90

The map's loaded monsters reach level 90. Treat this as a sea/boss destination and a second leveling option, not the only way to gain levels.

**Candidate pool:** ship-part materials; nautical crafting resources; treasure-map/blueprint fragments; high-level sea-monster quest items; level-85/90 equipment chest; and a Pirate Hideout boss token. Give its best loot to a group boss or map objective. Keep ordinary sea monsters on materials, quest supplies, and modest gold.

### Drown, Purgatory, Hades, Gate of Despair, and Abaddon Eternal

The Mothanna map table lists these Hell maps. The loaded scripts include a level-70 encounter in Drown, a level-80 encounter in Purgatory, and level-100 monsters in Abaddon Eternal. Hades and Gate of Despair have empty monster configurations in this source; they need server spawn and drop data before they can be content.

**Candidate pool:** boss contracts, level-80/90 sealed gear or materials, runestone pieces, forge protection or repair supplies (only if the corresponding item exists), and a weekly boss token. Abaddon Eternal can be the level-100 capstone with the final blueprint/upgrade material and a reliable completion token. Do not use it as the only XP source for levels 90–99.

### Future special-map imports: Chaos Argent, Black Dragon Lair, Lone Tower

These names appear in Mothanna's map table, but `garner2` (Chaos Argent), `heilong` (Black Dragon Lai), and `lonetower` have empty monster spawn configurations in the checked Go-Live package. Client art or a map-table row is not enough to enable them.

- **Chaos Argent:** later PvP event. Other private servers use survival-tier chests with Refining Gems, fairy growth, blueprints, cracked Chaos Gems, Black Dragon pieces, and exchangeable gem rewards. Give this map cosmetic/competitive currency and a small gem-chest chance; keep guaranteed level gear in PvE so players who avoid PvP can progress.
- **Black Dragon Lair:** reserve Black Dragon Gem Pieces, Black Dragon equipment materials, a key/entry item, and the highest gem tier for a verified multi-floor group route. Another server says Black Dragon gems mainly come from the Lair or very rarely from Chaos Argent Black Dragon monsters.
- **Lone Tower:** do not attach promised drops until its floor scripts are populated and the imported candidate's monster/item IDs have been compared with Mothanna.

## Gemming: separate the three systems

The local Mothanna tables show gem compatibility/effects, but they do not by themselves set the cap or the map that supplies a gem. `StoneInfo.txt` contains 44 gem records, including:

- **Attribute/defense:** Fiery, Furious, Explosive, Lustrious, Glowing, Shining, Shadow, Spirit.
- **Unique/stat:** Gem of Wind, Striking, Colossus, Rage, Soul; plus Broken, Cracked, and Chipped variants for several stats.
- **Jade:** Yellow, Red, and Green Jade.
- **Black Dragon:** Eye, Soul, and Heart of Black Dragon.
- **Great:** Great Rage, Soul, Striking, Colossus, and Wind.
- **Special effects:** Chiatan's Aura, Locke's Hitting, Bing's Dodging, Feng's Defense, and Shark's Strengthening.

`ItemRefineInfo.txt` and `ItemRefineEffectInfo.txt` describe equipment/gem compatibility and effects. Keep all drop candidates matched to those IDs so a player cannot receive a gem that cannot be used by the intended weapon or armor.

### 1) Socketing and inserting gems

A gem goes into a compatible equipment socket. One current private-server rule set uses three sockets and permits Unique and Broken gems together on one piece. That can create build variety, but it is not proof that this Go-Live build has the same socket count or compatibility rules. Confirm the local client and server behavior first. If extraction pliers remain Item-Mall-only in this build, add a gold/token way to earn them so swapping class gear does not require premium currency.

### 2) Combining gem levels

A PKO community guide describes two same-type, same-level gems plus a Gem Composition Scroll and 50,000 gold to make one gem level higher. Its guide states that a failed combine consumes both gems, the scroll, and the gold; the listed success rate falls from 90% for the attempt to level 2 to 60% for level 5. Another server guide describes a different cap. **Use those as reference rules only until the Mothanna combine script/packet is verified.**

For a faster-paced Go-Live design, consider guaranteed combines through level 2, then a declining rate at higher levels with a map-token or duplicate-gem exchange as a safety route. Avoid a failure rule that deletes a week of progress with no recovery path.

### 3) Equipment forging (+N)

This is separate from combining gems. The local `forgeitem.txt` specifies 50,000 gold per attempt and success rates of +1–3: 100%, +4: 85%, +5: 75%, +6: 65%, +7: 50%, +8: 45%, +9: 40%, +10: 35%, +11: 33%, and +12: 30%. Confirm the failure-level behavior in the client/server before changing it.

Boss tokens can supply forge materials, low-tier gems, and (if already present and not premium-only) protection supplies. Keep the high forging steps as a long-term goal, but do not make map progression depend on repeated high-risk failures.

## Proposed gem unlock ladder

These are initial **design caps** by phase; the Mothanna source has not been changed to enforce them.

| Character phase | Gem availability proposal | Main source |
|---|---|---|
| **45 / Forsaken City** | Normal gems up to Lv2; Jade up to Lv1. Keep Unique, Great, and Black Dragon locked. | Basic world drops; FC mini-boss and Death Knight Jade fragments/vouchers. |
| **55 / Dark Swamp** | Normal up to Lv3; Broken up to Lv1; Jade up to Lv2. | DS mini-bosses/main boss for Broken; FC remains a steady low-level Jade source. |
| **65 / Demonic World** | Normal, Jade, Broken up to Lv3; Unique up to Lv2. | DW boss/voucher for first Unique gems; chests and runestones support gear. |
| **75–85 / Mirages** | Unique and the verified Mirage-special gem family up to Lv3. | Mirage bosses and regional crafting materials. |
| **90 / Pirate Hideout** | Add Great gems only if these maps have matching gear and the items are in the verified source. | High-level boss tokens and a Great-gem chest, not common mobs. |
| **100 / Black Dragon or Abaddon, after maps are wired** | Raise Great/Jade toward Lv4 and Black Dragon toward Lv3 only if endgame power tests support it. | Black Dragon Lair/Abaddon boss pieces and token exchange. |

If item binding is unsupported, keep the high-tier gems in boss chests or a level-gated exchange so a level-45 character cannot bypass the cap by buying/trading a level-100 gem.

## XP, item, and gold rates

| Comparison | Published example | Design lesson |
|---|---|---|
| Rainbow Island | 5–8× XP through 55; 2–5× at 56–60; about 1× at 61–65; increasingly difficult above 65; 1× drops. | Fast early leveling can coexist with controlled drops and a long upper curve. |
| Black Pearl Online | 1× solo/party XP and drops; half XP from 65–70; map-sourced gem types; level-45/55/65 unseals. | Keep drops at 1× and define each maze's gear/gem identity. |
| Tales of Pirates Online | Per-item rates on map guides; later patches remove or reduce over-supplied gems and replace direct shard drops with a 75/25 reward chest. | Tune targeted item sources after observing supply; chests can preserve rewards while controlling variance. |
| Unchained Pirates (fan-wiki description) | 5× drops and random gems from mazes. | This is a faster, more volatile model; it can make drops feel frequent but risks flooding gems and weakening map identity. |
| Chaos Pirates (PKO Dev thread; not open when checked) | 1× drops with a custom XP curve and weekly elite/bounty content spanning levels 30–100. | Use quests/bounties and XP progression to make play less vanilla without making every monster table richer. |

### Recommended first Go-Live curve

Keep the progression plan's draft XP curve: **4× levels 1–30; 3× 31–45; 2× 46–55; 1.5× 56–65; 1.25× 66–85; 1× 86–100.** A modest five-level starter gear box and short mentor boost through level 40 help new characters catch up. These are targets for balancing, not tested settings.

**Drop rate recommendation:** global 1×, with targeted additions by map:

- Common materials: usually 20–50% per appropriate monster; keep stacks small.
- Basic gems: start around 0.25–0.6% on relevant mid-level mobs or scrolls; use boss vouchers as the alternate path.
- Runestones: keep ordinary monster odds low (the comparison server's guide shows examples around 0.1–0.15% on trash) and put the reliable quantity in chests/tokens.
- Final bosses: 100% map token/chest; 5–15% for one rare gem/gear bonus; use repeated tokens to guarantee a chosen piece after several runs.
- Do not put a high-priced vendor item, multiple runestones, a rare gem, and a full gear chest all on the same routine kill.

The planned direct 1,000-gold kill reward remains unbuilt/unverified in the Go-Live status. Once tested, recalculate gold/hour against the 50,000-gold forge/combine examples before adjusting costs or adding vendorable treasure. Keep cosmetics separate: the five Argent vendors already cover the selected apparel and weapon catalog.

## Before implementation

1. Resolve `CharacterInfo.txt` Drop ID/Drop Rate groups against actual GameServer/runtime data; do not guess that a group number is an item ID.
2. Inventory current chest contents and item IDs in the Mothanna `ItemInfo` and server database; compare them with the reference server's IDs.
3. Verify which gem operations (socket, combine, quality upgrade, extraction) actually work in this build and their failure behavior.
4. Confirm map spawn, entry, and exit scripts for each map; leave empty maps closed.
5. Start with one map reward at a time and compare the first week's supply, market price, and player completion rate before moving to the next cap.

## Sources

### Game data and mechanics references

- [Mordo PKO 2.4: Forsaken City chest contents](https://mordo.info/items/view/itemid/3422/)
- [Mordo PKO 2.4: Dark Swamp chest contents](https://mordo.info/items/view/itemid/3423/)
- [Mordo PKO 2.4: Demonic World 1 chest monster and drops](https://mordo.info/monsters/view/charid/715/)
- [Mordo PKO 2.4: Demonic World 2 chest](https://mordo.info/monsters/view/charid/716/)
- [PKO community guide: gem types and equipment compatibility](https://piratekings.online/guide/gems.4822/)
- [PKO community guide: gem combining](https://piratekings.online/guide/gem-combining.3483/)
- [PKO community guide: quality upgrading](https://piratekings.online/guide/gem-upgrade.7753/)

### Private-server systems and drop examples

- [Black Pearl Online: live rates, gem caps, and gem sources](https://wiki.blackpearlonline.com/guides/rates)
- [Black Pearl Online: Forsaken City](https://wiki.blackpearlonline.com/guides/forsaken-city-maze)
- [Black Pearl Online: Dark Swamp](https://wiki.blackpearlonline.com/guides/dark-swamp-maze)
- [Black Pearl Online: Demonic World](https://wiki.blackpearlonline.com/guides/demonic-world-maze)
- [Black Pearl Online: Mirage maps and boss rewards](https://wiki.blackpearlonline.com/guides/mirage-maps)
- [Black Pearl Online: Black Dragon dungeon](https://wiki.blackpearlonline.com/guides/black-dragon-dungeon)
- [Tales of Pirates Online: Dark Swamp drop table](https://beta.talesofpirates.games/news/20)
- [Tales of Pirates Online: Demonic World drop table](https://beta.talesofpirates.games/news/18)
- [Tales of Pirates Online: drop-table balance changes](https://beta.talesofpirates.games/news/41)
- [Tales of Pirates Online: Chaos Argent gem rewards](https://beta.talesofpirates.games/news/16)
- [Rainbow Island XP and drop-rate model](https://talesofpirates.games/news/38)
- [Unchained Pirates drop and gem notes](https://talesofpirates.fandom.com/wiki/Unchained_Pirates_Online) — fan-wiki page; lower confidence.
- [Chaos Pirates design thread](https://pkodev.com/threads/chaos-pirates.390/) — marked not open when checked.
- [Pirate Masters Online map index](https://www.piratemasters.com/index.php?act=gamemaps) — another build's map roster, not Mothanna runtime proof.
