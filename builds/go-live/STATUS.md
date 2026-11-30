# Go-Live status — 2026-11-29

- **Base:** Mothanna DX9 commit `35d9e8fd9e526e659d2249a2670e9b5b175fb448`, kept separate from the other candidates.
- **Build:** complete `Release|x86` solution compiled successfully with Visual Studio 2026 Build Tools.
- **Database:** SQL Server 2022 Express (`SQLEXPRESS`), `AccountServer` and `GameDB`, Mixed Mode, separate scoped service logins. Guild initialization has 199 rows and `banklog`.
- **Login:** the owner confirmed a local client login before the latest vendor restart. The game client was relaunched after the restart; no visual login or vendor check was completed because desktop-control access to the game was denied.
- **Services:** AccountServer, GateServer, GroupServer, and GameServer00 restarted and remained running. Ports 1971, 1973, 1975, and 1978 listen on `127.0.0.1`; internal service connections are loopback.
- **Argent vendors:** four apparel NPCs plus one Weapons Seller; 585 vendor rows, 529 distinct item IDs; 0 gold in the server text data. The server regenerated `ItemInfo.bin` from text at startup.
- **Mall NPC overlay:** `npc-mall-shops/apply-npc-mall-shops.ps1` is fixture-verified for 42 Fairy items at Marriam, 30 Leveling/Forging/Tickets items at Senna, and 72 distinct items priced at 1 gold. Peter's 18 job-promotion choices retain level/current-job gates but bypass the source quests, fees, and character-type checks. The overlay has not been applied to runtime resources or tested in-game.
- **Client price display:** `Client/scripts/table/iteminfo.txt` was updated, but the client `iteminfo.bin` hash did not change on the last restart. Client display and a purchase remain unverified.
- **Missing visuals:** weapon apparel IDs 5080, 5081, and 5083 need client model/texture review.
- **Direct monster gold:** patch 003 (corrected 2026-11-29: the first version's `IsMonster()` check is always false in this source, so it never paid) adds a source-level 1,000-gold reward to the lethal player's main character via `AddMoney`; teammates do not share it and no gold item is spawned. The earlier version built as `Release|Win32`; patch 003 applies to the clean pinned source and needs a rebuild. The active server/client still use the old executable; no restart was done while the client is open, so live solo/party kill checks remain pending.
- **Secrets and runtime:** remain in ignored local files; none are included here.

