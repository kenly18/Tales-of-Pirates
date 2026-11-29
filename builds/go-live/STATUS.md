# Go-Live status — 2026-11-29

- **Base:** Mothanna DX9 commit `35d9e8fd9e526e659d2249a2670e9b5b175fb448`, kept separate from the other candidates.
- **Build:** complete `Release|x86` solution compiled successfully with Visual Studio 2026 Build Tools.
- **Database:** SQL Server 2022 Express (`SQLEXPRESS`), `AccountServer` and `GameDB`, Mixed Mode, separate scoped service logins. Guild initialization has 199 rows and `banklog`.
- **Login:** the owner confirmed a local client login earlier. The Tales of Pirates client is currently open; no current login or vendor state was visually verified.
- **Services:** The prior full loopback restart and ports 1971, 1973, 1975, and 1978 were verified earlier. The requested restart for the gold fix is still pending. Task Manager currently shows AccountServer running; other service processes must be checked after the blocked restart.
- **Argent vendors:** four apparel NPCs plus one Weapons Seller; 585 vendor rows, 529 distinct item IDs; 0 gold in the server text data. The server regenerated `ItemInfo.bin` from text at startup.
- **Client price display:** `Client/scripts/table/iteminfo.txt` was updated, but the client `iteminfo.bin` hash did not change on the last restart. Client display and a purchase remain unverified.
- **Missing visuals:** weapon apparel IDs 5080, 5081, and 5083 need client model/texture review.
- **Direct monster gold:** patch 003 replaces the ineffective `IsMonster()` check with the monster control-type check and gives 1,000 gold through `AddMoney` to the lethal player's main character; party members are not paid and no gold item is spawned. A fresh Release|Win32 GameServer build succeeded using a temporary no-PCH/no-debug project copy to bypass VS2026 C1902; SHA-256: `B4CC13E5284973E0BF0B94DFE7715B331BA248AD27ACD894F3B0F2B92CAECD71`. The new executable is not installed yet because Windows reports the runtime GameServer.exe is in use. After stopping the local services and client, install it, restart the stack, and verify solo/party kill rewards in-game.
- **Secrets and runtime:** remain in ignored local files; none are included here.

