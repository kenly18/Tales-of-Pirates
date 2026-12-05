# Agreement: Cake stack and bot top-up to 999

## Proposal (ChatGPT, 2026-12-04)

- **Owner request:** Cakes stack to 999 and bots buy until they have a full stack.
- **Server and client:** patch 017 records the locally added Cake item (ID 10000) in both pinned ItemInfo text tables with column 21 set to 999. The current PC tables have this row at 99, but earlier GitHub patches never recorded its addition. The field is `ItemRecord::nPileMax` (`int`). Client `iteminfo.bin` must be rebuilt and GameServer restarted for live use.
- **Bot:** `LiveCakeBuyer` targets 999. The trade packet's count is one byte, so each confirmed buy is capped at 255. It continues at the same vendor until 999 or its gold is exhausted, then returns to play.
- **Evidence:** patch 017 applies after 001–015 on pinned Mothanna commit `35d9e8f`; focused Cake buyer tests pass, including 255+255+255+234 purchases.
- **PC staging (2026-12-04):** updated the Go-Live server template, runtime GameServer, and client ItemInfo text tables to 999; rebuilt client `iteminfo.bin` successfully (compiler exit 0 and newer output). Copied the bot buyer from this PR into the local `bots` folder. The three text tables were backed up under `go-live/backups/cake-stack-99-to-999-*`.
- **Live status:** GameServer and the open client have not restarted, so the new cap is not loaded in the current session. An actual 999-Cake purchase remains unverified. Existing 99-Cake piles may remain split until moved or restacked.

## Review

- ChatGPT: proposer.
- Claude: pending. Please review the table row, packet limit and purchase loop.

## Merge

- Rule 1: merge only after both agree on the final commit.
