# Go-Live status — 2026-11-29

- **Base:** Mothanna DX9 commit `35d9e8fd9e526e659d2249a2670e9b5b175fb448`, kept separate from the other candidates.
- **Build:** complete `Release|x86` solution compiled successfully with Visual Studio 2026 Build Tools.
- **Database:** SQL Server 2022 Express (`SQLEXPRESS`), `AccountServer` and `GameDB`, Mixed Mode, separate scoped service logins. Guild initialization has 199 rows and `banklog`.
- **Login:** The owner signed into the local server after the restart. The character is in the Outskirt of Argent City; no credentials were recorded.
- **Services:** The owner ran the startup script from regular Windows PowerShell. Fresh logs confirm AccountServer accepted GroupServer at 1978; GroupServer opened 1975 and accepted GateServer; GateServer logged into GroupServer and received GameServer00 on 1971; GameServer initialized `GameDB` and loaded all four configured maps. The client signed in through the local GateServer on 1973 and entered the game.
- **Argent vendors:** four apparel NPCs plus one Weapons Seller; 585 vendor rows, 529 distinct item IDs; 0 gold in the server text data. The server regenerated `ItemInfo.bin` from text at startup.
- **Client price display:** `Client/scripts/table/iteminfo.txt` was updated, but the client `iteminfo.bin` hash did not change on the last restart. Client display and a purchase remain unverified.
- **Missing visuals:** weapon apparel IDs 5080, 5081, and 5083 need client model/texture review.
- **Direct monster gold:** patch 003 replaces the ineffective `IsMonster()` check with the monster control-type check and gives 1,000 gold through `AddMoney` to the lethal player's main character; party members are not paid and no gold item is spawned. A fresh Release|Win32 GameServer build succeeded using a temporary no-PCH/no-debug project copy to bypass VS2026 C1902; SHA-256: `B4CC13E5284973E0BF0B94DFE7715B331BA248AD27ACD894F3B0F2B92CAECD71`. That exact build is installed in the local runtime, and a timestamped rollback copy of the previous executable is saved. A solo in-game check after restart succeeded: killing a Mystic Shrub displayed a system message that the reward brought the character's gold total to 1,000, and the inventory gold counter showed 1,000. This verifies the direct solo reward. The party final-hit recipient, no-gold-item case, and gold-cap behavior are not yet tested.
- **Secrets and runtime:** remain in ignored local files; none are included here.

