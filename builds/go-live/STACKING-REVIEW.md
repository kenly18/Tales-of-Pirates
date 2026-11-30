# Stackable item review

**Reviewed:** 2026-11-30  
**Go-Live base:** Mothanna DX9  
**Corsairs comparison:** Deguix Corsairs Online ItemInfo tables

## Current Go-Live settings

The `stackable` field is column 21 (zero-based field 20) in `ItemInfo.txt` and the client `iteminfo.txt`. The server loads the text table with `g_bBinaryTable = FALSE`; the client reads the compiled `Client/scripts/table/iteminfo.bin`.

All 108 applicable Go-Live item rows are set to stack to 99 in the server, runtime, and client text tables:

| Group | Rows | Current cap |
|---|---:|---:|
| Gem, refining gem, jade, and related type 49/50 materials | 55 | 99 |
| Items named as Gem Vouchers | 28 | 99 |
| Egg items stacked in the Deguix Corsairs table | 18 | 99 |
| Fusion/strengthening/equipment forging catalysts and stabilizers | 6 | 99 |
| Baby Black Dragon Mount (ID 9500) | 1 | 99 |

The six upgrade materials are Fusion Catalyst (0454), Strengthening Scroll (0455), Strengthening Crystal (0456), Equipment Stabilizer (0890), Equipment Catalyst (0891), and Great Fusion Catalyst (6946). The named items requested by the owner now stack; the unrelated equipment/boat categories were not changed by type-wide edits.

## Comparison with the other server tables

The local Deguix server ItemInfo was compared against Mothanna's server ItemInfo. Deguix raises the stack cap on 51 shared records: 18 Eggs, gem-related materials, and Baby Black Dragon Mount (9500). All of those supported increases are already represented at 99 in Go-Live. The local Alexxst candidate does not contain a comparable `ItemInfo.txt` in its reviewed checkout, so no third-server stack comparison is claimed.

Deguix also lowers these Mothanna limits: Level Pushing Machine (3039), Golden Apple (3291), Intelligence fruit (3290), and the dumpling/food items 3037 and 3040–3045 from 99 to 1; Old Paper (4081) goes from 99 to 10. These appear to be server-balance choices, not additional stacking recommendations, so Go-Live keeps its existing caps for them pending a separate progression decision.

There is no item named `Ticket to Argent Bar` in the reviewed Go-Live item table; no such item was modified.

## Verification and restart

- The server source text table, runtime server text table, and client text table contain the same 99 stack caps for the 108 listed target records.
- The client `iteminfo.bin` was rebuilt after the stack-table edits.
- Existing item piles may not merge automatically. Check with newly summoned or acquired items after restarting the GameServer and reopening the client.
- The local launcher restarted AccountServer, GateServer, GroupServer, and GameServer00–03 at approximately 02:22 on 2026-11-30. Startup logs were written for all four GameServer groups. In-game stacking has not yet been rechecked; reopen the client to load its rebuilt binary and check with newly summoned/acquired items.

To repeat the item-table update, run [`patches/014-stack-gems-vouchers-upgrades.ps1`](patches/014-stack-gems-vouchers-upgrades.ps1) with `-CandidateRoot` set to the Go-Live folder and `-RuntimeResourceRoot` set to `go-live/runtime-local/GameServer/resource`, then rebuild the client table with `Client/compiler_table.bat`.

