# Claude handoff: Tales of Pirates Go-Live build

**Updated:** 2026-11-29  
**Project repository:** private `kenly18/Tales-of-Pirates`  
**Build base:** Mothanna DX9, pinned at `35d9e8fd9e526e659d2249a2670e9b5b175fb448`

## Read this first

This is the checkpoint for the separate local Go-Live server build. The original deguix, Alexxst, and Mothanna candidate sources remain distinct. The running Go-Live copy is based on Mothanna because it contained a playable client and server programs; it is not the deguix Corsairs Online source. The pinned source itself remains a submodule under `vendor/candidate-sources/`. This folder records the changes and setup without copying the multi-gigabyte client/server package into the project repository.

See [PROGRESSION-PLAN.md](PROGRESSION-PLAN.md) for the researched level-45 launch cap, later unlocks through level 100, proposed map rewards, pacing, and the map-content gaps that must be filled before the final cap.
See [DROPS-GEMS-AND-RATES.md](DROPS-GEMS-AND-RATES.md) for the larger map-by-map candidate drop catalog, the current gem systems/tables, and drop/XP-rate comparisons across other servers.
See [GM-NEWBIE-BOOTS.md](GM-NEWBIE-BOOTS.md) for item ID 9000 (+1500 movement speed and +5,000 to all six stats), the corrected ItemInfo field, permanent grant behavior, and the GM summon command. Patch 005 corrects the earlier +400 value, which had been placed in physical defense. The client `iteminfo.bin` was rebuilt and the owner confirmed the saved boots equip; the live speed still needs a GameServer ItemInfo reload/restart and client restart.

## What has been completed

- Built the complete Mothanna solution in `Release|x86` with the installed Visual Studio 2026 Build Tools. The local source copy includes compatibility edits for the modern MSVC resource compiler and a shared effects header; the focused patch is in `patches/001-v145-build-fixes.patch`, with the new header in `overlay/`.
- Set up SQL Server 2022 Express on the Windows workstation using the `AccountServer` and `GameDB` databases, Mixed Mode, and separate `pko_account` and `pko_game` service logins scoped to their matching databases. The other SQL instance was left untouched. Guild initialization completed with 199 guild rows and the `banklog` table.
- Corrected the isolated Mothanna configs to match the included schemas and logins (`GameDB`, `pko_account`, and `pko_game`); the candidate defaults did not match those SQL scripts. The client server list was changed to the single localhost gate. The upstream fixed-password login script and default `admin` account script were not run; guilds were initialized with the safe, non-destructive template in `setup/sql/`.
- Created a unique local test account and verified its records in both account databases. Its username and password remain only in an ignored workstation file and are deliberately absent from this repository.
- Started AccountServer, GateServer, GroupServer, and GameServer00. After the latest restart, all four processes were running, the expected ports (1971, 1973, 1975, 1978) listened only on `127.0.0.1`, and the internal services had loopback connections.
- The owner confirmed a successful local login before the latest vendor restart. The client was relaunched after the restart, but the login screen and vendor interactions were not visually checked. The Windows desktop-control bridge denied access to the game window.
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
| 153 | Lance's Apparel Seller | `225600,275800` |
| 156 | Carsise's Apparel Seller | `225700,275800` |
| 154 | Phyllis's Apparel Seller | `225800,275800` |
| 155 | Ami's Apparel Seller | `225900,275800` |
| 157 | Weapons Seller - All Weapons | `226000,275800` |

## Argent layout and map entries (Patch 006)

The Argent static-object file `Client/map/garner.obj` no longer places the table at `(2265.40,2760.60)` or the three nearby Small Bench 01 objects at `(2265.40,2759.20)`, `(2266.50,2760.40)`, and `(2264.70,2761.80)`. These are the four object placements nearest the requested `(2265,2758)` point. Only their visual placement records were removed; terrain/collision files were left unchanged.

Three first-floor portals now appear in Argent City:

| Destination | Argent portal coordinates | First-floor spawn from `MapInfo.txt` |
|---|---:|---:|
| Forsaken City (`abandonedcity`) | `2299,2754` | `50,50` |
| Dark Swamp (`darkswamp`) | `2299,2744` | `50,50` |
| Demonic World (`puzzleworld`) | `2174,2804` | `1,1` |

The Forsaken and Dark Swamp entry maps were moved from Magical Ocean to Argent; Demonic World was already assigned to Argent. All 16 map-entry scripts with scheduled portals now use an always-open schedule and allow entry at any time. The Abaddon-map cleanup scripts also no longer close their portals when an instance copy collapses, so those entries stay available for testing.

Patch 006 contains the server/client source changes and applies after patches 001–005 on the pinned Mothanna commit. The repository checker passed all six patches in sequence. These resource changes have not yet been reloaded in GameServer or visually checked in the client; restart the local server and client before reviewing them in-game.

Three weapon styles have unresolved client model/texture files in the reviewed candidate trees: IDs **5080, 5081, and 5083**. They remain in the shop list, but their in-game appearance may be missing.

## Direct monster-kill gold experiment

The Go-Live GameServer source now has an experimental **1,000-gold direct reward** for a player who lands the lethal hit on a monster. It calls the existing character `AddMoney` method, so the gold is credited to that player's main character; it does not create or drop a gold item. The event handler calls the killer first and then calls party members, so the `this == pCAtk` guard awards the bonus once to the actual attacker and does not split it with teammates. The shared monster-death path applies the same rule across maps.

> **Claude's review (2026-11-29):** the first version of this patch could never pay out. It tested `pCDead->IsMonster()`, but `Entity::IsMonster()` is not overridden anywhere in this source and always returns 0. Patch 003 replaces it: it recognises monsters by control type (`ATTR_CHATYPE == enumCHACTRL_MONS`, the same value `CharBoat.cpp` sets), so players, pets, NPCs, trees, ore and fishing spots pay nothing, and it skips the reward when it would take a character past 2,000,000,000 gold (the ceiling `CharStall.cpp` uses). The killer-only rule is unchanged.

The source change is in `patches/003-monster-kill-gold.patch`, and it applies cleanly to the pinned Mothanna source. The patched GameServer compiled successfully as `Release|Win32` with Visual Studio 2026 using a temporary project copy with precompiled headers and debug data disabled to bypass C1902. Build SHA-256: `B4CC13E5284973E0BF0B94DFE7715B331BA248AD27ACD894F3B0F2B92CAECD71`. That exact build is installed in the local runtime, with a timestamped rollback copy of the prior executable saved. The local startup helper reported launching all four services, but health remains unverified: AccountServer stdout contains “Press any key to continue,” GateServer logs repeated failures to connect to GroupServer, GroupServer logs the start of a database connection, and GameServer initialization stops at “initialization DB...”. SSMS still shows an active `.\SQLEXPRESS` / `GameDB` connection, so the database is reachable in the desktop session. The client is closed and no in-game gold test has been performed. Start or verify the stack from the actual desktop session, confirm the loopback ports, then run the solo/party checks.

The solo check passed. Still verify: (1) when a party member lands the final hit, only that character gains the gold; (2) no gold item appears from this bonus; and (3) the existing gold cap is respected before enabling this on a long-running server.

## Files in this handoff

- `custom-apparel-vendors/apply-vendors.ps1`: reproducible PowerShell overlay generator. It reads the apparel catalog, creates the five NPC records and Lua stock lists, sets the listed client/server text-table prices to 0, and replaces the client server list with one localhost entry. By default it targets the pinned Mothanna submodule; see the usage below.
- `custom-apparel-vendors/npc-stock.csv`: exact stock manifest.
- `apparel-selection/catalog.csv`: 749-row Mall apparel catalog used to prepare the selected class and weapon lists. The visual contact sheets and icon selector remain in the local working folder; they are not part of this source overlay.
- `patches/001-v145-build-fixes.patch` and `overlay/sources/Engine/include/MPEffectTypes.h`: focused source edits that allowed the local Release|x86 build.
- `patches/002-lua-no-os.patch`: Claude's Lua hardening (no `os.execute`, `io.popen` and friends).
- `patches/003-monster-kill-gold.patch`: experimental direct 1,000-gold monster-kill reward.
- `patches/005-gm-boots-speed-and-permanent-make.patch`: ID 9000 +1500 movement speed in `sMSpdValu`, physical defense reset to 0, and zero-duration `/make` grants permanent.
- `patches/006-argent-city-layout-and-open-portals.patch`: removes the Argent table and three seats, arranges the apparel vendors, moves the three first-floor portals, and opens scheduled map entries continuously for testing.
- `setup/`: the Visual Studio component configuration, safe config/SQL templates, source-security review, and original executable hash list. It contains no live credentials.
- `STATUS.md`: current runtime and verification state.

## Apply the apparel changes to a clean candidate checkout

From a clone of this repository with submodules initialized, run:

```powershell
git submodule update --init --recursive
powershell -NoProfile -ExecutionPolicy Bypass -File builds/go-live/custom-apparel-vendors/apply-vendors.ps1
```

The script modifies only the candidate submodule's text/source resources. It removes the upstream public gate entry from the client server-list text. If the submodule is at another location, pass `-CandidateRoot <path>`. To also sync a separate local runtime resource folder, pass `-RuntimeResourceRoot <path>`.

The local GameServer reads the updated `ItemInfo.txt` and regenerated its runtime `ItemInfo.bin` when restarted. The working client `ServerSet.bin` was rebuilt from the single-loopback `serverset.txt` before the owner confirmed login. The overlay writes the text sources only: after applying it to a fresh checkout, regenerate the client `ServerSet.bin`. The client `iteminfo.txt` and `iteminfo.bin` are now rebuilt. The client vendor price display and a purchase remain unverified.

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

1. Inspect or regenerate the client `iteminfo.bin` so the client displays the free price.
2. Sign in to the relaunched client and check the five vendors around the Argent fountain.
3. Check one free purchase and verify that all four apparel sellers have the two intended categories and the weapons seller contains all 115 styles.
4. Rebuild the client item tables and verify vendor prices, then repair or remove the three weapon styles with missing model/texture assets.
5. Test a party kill and the gold-cap boundary, then continue the security review before any broader deployment.

