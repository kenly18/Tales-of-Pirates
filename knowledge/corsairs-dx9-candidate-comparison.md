# DX9 Corsairs-named candidates: completeness comparison

Checked 2026-11-29 against the supplied GitHub refs, repository files and PKO Dev thread. This is a static inventory; no binaries were run and no build/login was tested.

## What the links point to

- [PKO Dev thread: Tales of Pirate 2026 x64 DX9](https://pkodev.com/threads/tales-of-pirate-2026-x64-dx9-by-alexxst-st.162/) presents Alexxst's project as originally based on the 2022 DX9 source, then substantially rewritten. The first post describes the `CorsairsNet` networking layer, MessagePack, and .NET Account/Gate/Group servers. `CorsairsNet` is a component name, not a separate “Corsairs Online” game/server family.
- [Alexxst's `draft` branch](https://github.com/alexxstst/TalesOfPirate/tree/draft) is a fork of [Mothanna's `TalesOfPirateDX9`](https://github.com/mothannakhzaleh/TalesOfPirateDX9). In the checked GitHub refs, Alexxst `draft` and `main` are the same commit (`642fe4f`, May 15, 2026); a separate `develop` branch exists and is older.
- The supplied [Google Drive URL](https://drive.google.com/file/d/1GR8GdSNe-UocUNpkvChoHBaqZJaTcuuS/view) is labeled “VS config file” in both project READMEs. I fetched and parsed it, then stored a copy at [`setup/alexxst-vs2026.vsconfig`](../setup/alexxst-vs2026.vsconfig) (SHA-256 `0EAD7A50F2ECBFCD8EA3714D88FB0FD57582E610005D14D6F9E37C0E2C7E9093`). It selects Visual Studio components; it is not an installer or server package. The list doesn't explicitly name the .NET 10 SDK or v145 toolset.
- These sources belong to the Tales of Pirate 2022/DX9 lineage. They are separate from deguix's [Corsairs Online source](https://gitlab.com/deguix/corsairs-online-public), which remains the source closest to the project you originally identified.

## Package comparison

| Candidate | What is present at the checked ref | First-login completeness |
|---|---|---|
| **Mothanna `main`** (`35d9e8f`, Nov 5, 2026) | Client `Game.exe`; AccountServer, GateServer, GroupServer, and GameServer executables; configs and resources; `Connect server.bat`; SQL scripts for AccountServer, GameDB, guilds, SQL login, and a starter account. | **Most complete runtime bundle.** It has the client and all four server programs plus a startup batch and SQL setup files. Still needs a fresh database setup, config/password review, and a successful login test. |
| **Alexxst `draft` / `main`** (`642fe4f`, May 15, 2026) | Larger modernized source tree: C++ client/GameServer, .NET 10 services, admin web project, tests, SQLite game-data files, MSSQL scripts and client/server assets. Its `server/GameServer` folder has resource/config data, but this branch has no playable `Game.exe` or built server EXEs. It includes `build_errors.txt` with 266 compiler-error entries; that log may be stale, but a clean build is not demonstrated. | **More modern source direction, less ready to log in.** It requires a successful client/server build and verification before a manual login. The project README and project files also describe different platform details, so build settings should be checked against the actual solution. |
| **Alexxst `develop`** (`9b88275`, Mar 23, 2026) | An older branch with its own source and bundled server executables; its client system directory does not list `Game.exe`. | Older and incomplete for client login compared with Mothanna `main`. Do not confuse it with the supplied `draft` ref. |

Mothanna's [server folder](https://github.com/mothannakhzaleh/TalesOfPirateDX9/tree/main/server), [client system folder](https://github.com/mothannakhzaleh/TalesOfPirateDX9/tree/main/Client/system) and [MSSQL scripts](https://github.com/mothannakhzaleh/TalesOfPirateDX9/tree/main/mssql) show the launch package contents. Alexxst's [draft server folder](https://github.com/alexxstst/TalesOfPirate/tree/draft/server), [draft client system folder](https://github.com/alexxstst/TalesOfPirate/tree/draft/Client/system) and [build diagnostics](https://github.com/alexxstst/TalesOfPirate/blob/draft/build_errors.txt) show why it needs a build before login.

## Recommendation

For **getting a local test login with the least amount of assembly**, Mothanna `main` is the most complete of these links because it includes `Game.exe`, all four server executables, the SQL scripts, and a server startup batch. That is an inventory-based recommendation, **not a claim that the package boots successfully**.

For **modernizing the source and keeping the Alexxst networking rewrite**, Alexxst `draft` is the more ambitious codebase, but it is a source-build project rather than a ready client/server bundle. The forum thread itself records that the branch was a developer-oriented setup, with database work still in progress and users reporting login/build failures on early snapshots; verify the exact later commit before relying on it.

A PKO Dev security advisory also warns about a Lua-to-OS-command RCE in the shared 2022 DX9 lineage and says an x64 continuation was affected. Treat prebuilt binaries from either family as untrusted until the exact pinned source and binaries have been reviewed and patched; this comparison is not a security audit: [advisory in the PKO Dev 2022 DX9 thread](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-6).

## Bottom line for this project

- If “Corsairs” means the exact **deguix Corsairs Online** project, continue with deguix; these links are separate DX9 forks.
- If choosing only among these linked DX9 candidates for a manual test login, start with Mothanna `main` after reviewing and isolating it.
- Nothing has been launched or tested, so none is confirmed login-ready.
