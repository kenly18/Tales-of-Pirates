# Claude handoff: Tales of Pirates Go-Live build

**Updated:** 2026-11-30  
**Project repository:** private `kenly18/Tales-of-Pirates`  
**Build base:** Mothanna DX9, pinned at `35d9e8fd9e526e659d2249a2670e9b5b175fb448`

## Read this first

This is the checkpoint for the separate local Go-Live server build. The original deguix, Alexxst, and Mothanna candidate sources remain distinct. The running Go-Live copy is based on Mothanna because it contained a playable client and server programs; it is not the deguix Corsairs Online source. The pinned source itself remains a submodule under `vendor/candidate-sources/`. This folder records the changes and setup without copying the multi-gigabyte client/server package into the project repository. For bot operations, current live test evidence, and code navigation, see [`bots/INDEX.md`](../../bots/INDEX.md).

See [PROGRESSION-PLAN.md](PROGRESSION-PLAN.md) for the researched level-45 launch cap, later unlocks through level 100, proposed map rewards, pacing, and the map-content gaps that must be filled before the final cap.
See [DROPS-GEMS-AND-RATES.md](DROPS-GEMS-AND-RATES.md) for the larger map-by-map candidate drop catalog, the current gem systems/tables, and drop/XP-rate comparisons across other servers.
See [GM-NEWBIE-BOOTS.md](GM-NEWBIE-BOOTS.md) for item ID 9000 (+1500 movement speed and +5,000 to all six stats), permanent grant behavior, and the GM summon command. Patch 004 put +400 in the actual MSPD field. Patch 005 mistakenly put +1500 in HP Recovery; patch 009 moves it to MSPD in both ItemInfo text tables. The client table binary is rebuilt and the server groups were restarted on 2026-11-30, but the +1500 value has not yet been rechecked on a freshly summoned pair in game.

## What has been completed

- Built the complete Mothanna solution in `Release|x86` with the installed Visual Studio 2026 Build Tools. The local source copy includes compatibility edits for the modern MSVC resource compiler and a shared effects header; the focused patch is in `patches/001-v145-build-fixes.patch`, with the new header in `overlay/`.
- Set up SQL Server 2022 Express on the Windows workstation using the `AccountServer` and `GameDB` databases, Mixed Mode, and separate `pko_account` and `pko_game` service logins scoped to their matching databases. The other SQL instance was left untouched. Guild initialization completed with 199 guild rows and the `banklog` table.
- Corrected the isolated Mothanna configs to match the included schemas and logins (`GameDB`, `pko_account`, and `pko_game`); the candidate defaults did not match those SQL scripts. The client server list was changed to the single localhost gate. The upstream fixed-password login script and default `admin` account script were not run; guilds were initialized with the safe, non-destructive template in `setup/sql/`.
- Created a unique local test account and verified its records in both account databases. Its username and password remain only in an ignored workstation file and are deliberately absent from this repository.
- A previous owner login through AccountServer, GateServer, GroupServer, and GameServer00 was confirmed on loopback. The full patch sequence was later checked against the pinned source; local services and the four GameServer groups were restarted on 2026-11-30. Feature-specific vendor, portal, and boots checks remain open.
- The local AccountServer, GateServer, GroupServer, and GameServer00–03 were restarted on 2026-11-30. The owner had previously confirmed client login; the managed bot test then verified a clean 20-character logout/relogin cycle with no 1104 refusal. Vendor interactions, portal landings, and +1500 boots still need owner in-game confirmation.
- Added five Argent City NPCs around the fountain: Lance, Phyllis, Ami, Carsise, and **one** Weapons Seller. Apparel stock comes from the class-specific sections of the Mall catalog. All stock is free in the server item data; Mall crystal prices are unchanged.

## Vendor design and exact stock

| NPC | Items | Shop categories |
|---|---:|---|
| Lance | 99 | Equip 78, Other 21 |
| Phyllis | 154 | Equip 120, Other 34 |
| Ami | 136 | Equip 102, Other 34 |
| Carsise | 81 | Equip 65, Other 16 |
| Weapons Seller | 115 | Weapon 115 |

There are 585 stock rows representing 529 distinct item IDs because some Mall items are listed for more than one character. Each shop category supports at most 120 items. Phyllis's Other category contains her 28 hair items plus the six body pieces beyond her Equip limit. The exact seller, category, item ID, name, and 0-gold price are in `custom-apparel-vendors/npc-stock.csv`.

The five NPC records use serials 153–157 in Argent City, arranged left to right as Lance, Carsise, Phyllis, Ami, then Weapons Seller:

| Serial | NPC | Coordinates |
|---:|---|---|
| 153 | Lance's Apparel Seller | `225500,275800` |
| 156 | Carsise's Apparel Seller | `225800,275800` |
| 154 | Phyllis's Apparel Seller | `226100,275800` |
| 155 | Ami's Apparel Seller | `226400,275800` |
| 157 | Weapons Seller - All Weapons | `226700,275800` |

## Item Mall shops and Peter's class upgrades

The reproducible overlay at [`npc-mall-shops/apply-npc-mall-shops.ps1`](npc-mall-shops/apply-npc-mall-shops.ps1) gives Innkeeper Marriam all **42 Fairy** Item Mall items. Newbie Guide Senna gets all **30 Leveling, Forging, and Tickets** items (8 + 9 + 13). The 72 distinct items in those four categories are priced at **1 Gold** in the client and server ItemInfo tables. The runtime resources were synchronized and the client ItemInfo binary was rebuilt.

The 2026-11-30 review found why Peter's class changer failed: the SDK's `InitPage()` creates pages 1–32, while the first overlay generated pages 80–121. The overlay now remaps Peter's first and second job menus into pages 1–31, and fixes block endings so they do not swallow the next NPC dialogue option. The source `ActionsProc` dispatcher supports `SetProfession`; Peter offers seven first-job choices at level 10 or higher and eleven second-job choices at level 40 or higher, gated by the matching current first-job class. The direct promotions skip the original quest items and fees. Senna's 30 trade IDs match the three requested Mall category source files.

Patches 001–012 now pass sequential application to the pinned Mothanna source. This source-stack check does not compile or prove the NPC shop and promotion behavior; live shop/promotion checks remain pending. See [the NPC/Mall review note](npc-mall-shops/review-2026-11-30.md).

## Argent layout and map entries (Patches 006/011)

Patch 007 also clears the 33 blocked client subcells and matching server obstacle cells beneath the removed furniture; those blocked cells are now open.

Three first-floor portals now appear in Argent City:

| Destination | Argent portal coordinates | First-floor spawn from `mapinfo.txt` |
|---|---:|---:|
| Forsaken City (`abandonedcity`) | `2299,2754` | `312,317` beside Seaport Commander |
| Dark Swamp (`darkswamp`) | `2299,2744` | `304,345` beside southeast Seaport Commander |
| Demonic World (`puzzleworld`) | `2174,2804` | `1,1` |

The Forsaken and Dark Swamp entry maps were moved from Magical Ocean to Argent; Demonic World was already assigned to Argent. All 16 map-entry scripts with scheduled portals use an always-open schedule. Patch 011 sets the Forsaken and Dark Swamp effect to `SetMapEntryEntiID(entry, 193, 1)`, matching Demonic World's visible blue portal, and updates the three portal notices to say Argent City. Abaddon cleanup also no longer closes its portal after a copy collapses.

Patches 001–012 apply sequentially to the pinned source; patch 012 uses the source's lowercase `mapinfo.txt` path and context around the two spawn rows. Patch 008 enables GameServer00–03, and the local launcher builds per-instance configs from the local GameServer00 settings. Patch 012 moves both map entry defaults from ocean-corner `(50,50)` to the Seaport Commander shore coordinates. Portal landing, NPC, collision, and shop behavior still need owner in-game review after the server/client restart.

Three weapon styles have unresolved client model/texture files in the reviewed candidate trees: IDs **5080, 5081, and 5083**. They remain in the shop list, but their in-game appearance may be missing. The owner's latest screenshot also shows the apparel sellers at the requested coordinates but with incorrect character models; the black dragon/character-specific seller model changes still need source/client resource verification.

## Direct monster-kill gold experiment

The Go-Live GameServer source now has an experimental **1,000-gold direct reward** for a player who lands the lethal hit on a monster. It calls the existing character `AddMoney` method, so the gold is credited to that player's main character; it does not create or drop a gold item. The event handler calls the killer first and then calls party members, so the `this == pCAtk` guard awards the bonus once to the actual attacker and does not split it with teammates. The shared monster-death path applies the same rule across maps.

> **Claude's review (2026-11-29):** the first version of this patch could never pay out. It tested `pCDead->IsMonster()`, but `Entity::IsMonster()` is not overridden anywhere in this source and always returns 0. Patch 003 replaces it: it recognises monsters by control type (`ATTR_CHATYPE == enumCHACTRL_MONS`, the same value `CharBoat.cpp` sets), so players, pets, NPCs, trees, ore and fishing spots pay nothing, and it skips the reward when it would take a character past 2,000,000,000 gold (the ceiling `CharStall.cpp` uses). The killer-only rule is unchanged.

The source change is in `patches/003-monster-kill-gold.patch`, and it applies cleanly to the pinned Mothanna source. The patched GameServer compiled successfully as `Release|Win32` with Visual Studio 2026 using a temporary project copy with precompiled headers and debug data disabled to bypass C1902. Build SHA-256: `B4CC13E5284973E0BF0B94DFE7715B331BA248AD27ACD894F3B0F2B92CAECD71`. That exact build is installed in the local runtime, with a timestamped rollback copy of the prior executable saved. The owner later confirmed the solo test: killing a Mystic Shrub displayed the direct 1,000-gold reward and the inventory showed 1,000.

The solo check passed. Still verify: (1) when a party member lands the final hit, only that character gains the gold; (2) no gold item appears from this bonus; and (3) the existing gold cap is respected before enabling this on a long-running server.

## Files in this handoff

- `custom-apparel-vendors/apply-vendors.ps1`: reproducible PowerShell overlay generator. It reads the apparel catalog, creates the five NPC records and Lua stock lists, sets the listed client/server text-table prices to 0, and replaces the client server list with one localhost entry. By default it targets the pinned Mothanna submodule; see the usage below.
- `custom-apparel-vendors/npc-stock.csv`: exact stock manifest.
- `npc-mall-shops/apply-npc-mall-shops.ps1`: reproducible 1-Gold Fairy/Leveling/Forging/Tickets stock and Peter class-upgrade overlay.
- `patches/010-argent-vendor-red-zone.patch`: moves the five apparel/weapon sellers into the coordinates marked in the owner's screenshot.
- `apparel-selection/catalog.csv`: 749-row Mall apparel catalog used to prepare the selected class and weapon lists. The visual contact sheets and icon selector remain in the local working folder; they are not part of this source overlay.
- `patches/001-v145-build-fixes.patch` and `overlay/sources/Engine/include/MPEffectTypes.h`: focused source edits that allowed the local Release|x86 build.
- `patches/002-lua-no-os.patch`: Claude's Lua hardening (no `os.execute`, `io.popen` and friends).
- `patches/003-monster-kill-gold.patch`: experimental direct 1,000-gold monster-kill reward.
- `patches/005-gm-boots-speed-and-permanent-make.patch`: permanent zero-duration `/make` behavior; its intended +1500 row was mistakenly written to HP Recovery and is corrected by patch 009.
- `patches/006-argent-city-layout-and-open-portals.patch`: removes the Argent table and three seats, places the three first-floor portals, and opens scheduled map entries continuously for testing.
- `patches/012-map-boat-landing-spawns.patch`: sets Forsaken City and Dark Swamp entry and return positions beside their Seaport Commanders.
- `patches/007-argent-walkability-and-vendor-spacing.patch`: clears the 33 blocked cells left by the furniture and spaces the five vendors, with short callback names.
- `patches/008-start-all-map-servers.patch` and `start-local.ps1`: enables the four GameServer map groups and starts them with safe local configs.
- `patches/009-gm-boots-correct-mspd-field.patch`: moves ID 9000's +1500,1500 into the actual MSPD field in server and client ItemInfo.
- `patches/016-shaitan-langa-percent-crash.patch`: GameServer01 (Shaitan City and jialebi) crashed at every start because Langa's text "100% success" reached the server's log as a printf format; the text now says "100 percent". Keep `%` out of NPC and quest text.
- `patches/017-argent-gear-vendors.patch`: Argent copies of the Icicle and Shaitan gear sellers (Blacksmith Bash, Blacksmith Smithy, Tailor Hannah, Tailor Moya) with the same stock, shop only; the originals and their quests stay in Icicle and Shaitan.
- `setup/`: the Visual Studio component configuration, safe config/SQL templates, source-security review, and original executable hash list. It contains no live credentials.
- `STATUS.md`: current runtime and verification state.

## Apply the apparel changes to a clean candidate checkout

From a clone of this repository with submodules initialized, run:

```powershell
git submodule update --init --recursive
powershell -NoProfile -ExecutionPolicy Bypass -File builds/go-live/custom-apparel-vendors/apply-vendors.ps1
```

The script modifies only the candidate submodule's text/source resources. It removes the upstream public gate entry from the client server-list text. If the submodule is at another location, pass `-CandidateRoot <path>`. To also sync a separate local runtime resource folder, pass `-RuntimeResourceRoot <path>`.

To install the Item Mall NPC stock and Peter's job-upgrade menu, run `powershell -NoProfile -ExecutionPolicy Bypass -File builds/go-live/npc-mall-shops/apply-npc-mall-shops.ps1`. Pass `-CandidateRoot <path>` or `-RuntimeResourceRoot <path>` when using non-default folders. The overlay edits the server and client ItemInfo text tables plus `NpcScript01.lua`; run `Client\compiler_table.bat` after changing the client table. It sets all 72 selected Item Mall items to 1 Gold. Restart the GameServer groups and reopen the client before checking the displayed price or making a purchase.

The server loads item records from `GameServer/resource/ItemInfo.txt` when each GameServer starts. The corrected ID 9000 row is in the server and runtime text tables; the client `iteminfo.txt` and compiled `iteminfo.bin` are also rebuilt. Restart the server groups to load the server row, and close/reopen the client to load its binary. The client vendor price display and a purchase remain unverified.

To reproduce the source build compatibility change, copy `overlay/sources/Engine/include/MPEffectTypes.h` into the matching Mothanna submodule path, then apply `patches/001-v145-build-fixes.patch` from the submodule root. The patch is based on the pinned Mothanna commit above. Apply `patches/003-monster-kill-gold.patch` from the same submodule root to include the direct kill reward experiment.

## Security and files that stay local

This remains a private, local test server. The known 2022 DX9 remote-code issue was checked against the pinned Mothanna source and the flagged handler was absent, but the full security review is not complete. Keep the services bound to localhost and do not expose or move this build onto a public or homelab production network.

Actual `.cfg` files, database passwords, the local test account credentials, database files, server/client executables, runtime folders, and live logs are intentionally excluded. Their templates are in `setup/`; the working machine stores secrets in ignored local files. Never put the local passwords or test-account password into this repository or the Claude handoff.

## PKO Dev references used

- [2022 DX9 setup reports and common SQL/login issues, page 5](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-5)
- [2022 DX9 security advisory and guild initialization discussion, page 6](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-6)
- [2022 DX9 SQL permissions and login troubleshooting, page 7](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-7)

Use these PKO Dev discussions as references when a new source/build/runtime blocker appears; their setup reports may contain fixes for issues in this server family.

## Next checks

1. Close and reopen the client, then verify that newly summoned or acquired gems, vouchers, and upgrade materials stack; existing piles may not merge automatically.
2. Close and reopen Tales of Pirates from the desktop shortcut. Verify the five sellers appear at `(2255,2758)`, `(2258,2758)`, `(2261,2758)`, `(2264,2758)`, `(2267,2758)` in the requested order, and that Forsaken City arrivals appear beside the Seaport Commander at `(312,317)` and Dark Swamp arrivals land beside the southeast Seaport Commander at `(304,345)`.
3. As a GM, run `/make 9000,1,0,0` after the restart. A new pair should show +1500 movement speed; old copies do not prove the updated template loaded.
4. Check the custom apparel and weapon sellers, then confirm Marriam's Fairy shop and Senna's Mall categories display and charge 1 Gold; verify Peter's level/class gates.
5. Verify the 1,000-gold party final-hit rule, no gold item drop, and gold cap before wider deployment.


## Stackable items — 2026-11-30

The Go-Live server/runtime/client tables set 108 rows to a stack cap of 99: all gem and refining-material types, all Gem Vouchers, the Corsairs egg items, the requested strengthening/equipment-forging materials, and Baby Black Dragon Mount (ID 9500). The client `iteminfo.bin` was rebuilt after the table edits. The server was restarted at approximately 02:22 on 2026-11-30; close/reopen the client and verify newly summoned or acquired items. Existing piles may not merge automatically. See [STACKING-REVIEW.md](STACKING-REVIEW.md) for the Deguix/Mothanna comparison, exact counts, items Deguix intentionally limits, and the repeatable update script.
