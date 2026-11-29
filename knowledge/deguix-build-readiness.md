# Deguix Corsairs Online: build and first-login readiness

Checked 2026-11-29. Candidate: [deguix/corsairs-online-public](https://gitlab.com/deguix/corsairs-online-public), branch `master`, checked commit `9ff336fa`. The preserved source copy and a longer local dissection are recorded in the project workspace.

## Current conclusion

**This copy is not ready to build or log in yet.** The repository has source and game data, but no compiled server executables and no playable `client/system/Game.exe`. The current Codex environment also has no Visual Studio, MSBuild, C++ compiler, or SQL Server engine. No build, database script, or login has been run.

## What the source says

- The upstream README calls the server “Base 1.38,” but the checked-in client uses `g_sClientVer = 136`, and `server/GateServer.cfg` sets `Version = 136`. The client login packet and GateServer check therefore agree at 136. “Base 1.38” may describe the source lineage, rather than the login handshake.
- The upstream README asks for Visual Studio 2003 for the client and Visual Studio 2013 Update 5 for the server; the server projects use toolset `v120`. It recommends SQL Server 2019.
- `server/runall.bat` tries to start AccountServer, GroupServer, GateServer, and `GameServer.exe GameServer.cfg`. This checkout has no server executables and no singular `GameServer.cfg`; it has `GameServer00.cfg` through `GameServer03.cfg`. The batch file does **not** start the client.
- The upstream client launch scripts cannot start gameplay without the missing `Game.exe`.
- The `build_db.bat` banner says it handles AccountServer, GameDB, and TradeServer, but its active command does not run a TradeServer schema script. The checked-in `sql_scripts/` directory has no `Tradedb.sql` or `CrystalTrade.sql`; those names appear only in commented-out commands. Trading support is not established by this database recipe.
- The SQL reset script drops named databases and logins. The README and SQL seed include sample game credentials. Review and adapt the scripts on a fresh, disposable SQL instance only; replace every sample credential before launch. Some GameServer configs use the SQL `sa` account, sample hosts/ports disagree, and multiple configs reuse a BaseID.
- AccountServer and GroupServer sample listeners bind to all interfaces. Keep the server isolated and expose only the client-facing port after checking every bind and firewall rule.

## Tools present in this Codex environment

Present: `sqlcmd.exe`, `dotnet.exe`, Git. Missing: `devenv.exe`, `msbuild.exe`, `cl.exe`, `sqlservr.exe`. SQLCMD is a database client, not the SQL Server engine. This is a check of the current Codex environment, not the owner’s homelab.

## Verified installation and support references

- Microsoft lists Visual Studio 2013 as out of support since April 2024: [lifecycle](https://learn.microsoft.com/en-us/lifecycle/products/visual-studio-2013).
- Microsoft's Visual Studio 2013 requirements list supported Windows versions through Windows 8.1 and Windows Server 2012 R2: [system requirements](https://learn.microsoft.com/en-us/visualstudio/releases/2013/vs2013-sysrequirements-vs).
- Microsoft's older-download page requires an eligible Visual Studio subscription for older releases: [older Visual Studio downloads](https://visualstudio.microsoft.com/vs/older-downloads/). The upstream README points to a Google Drive download for VS2003; its provenance, integrity, and license are not verified here. Microsoft lists VS .NET 2003 as out of support since 2013: [lifecycle](https://learn.microsoft.com/en-us/lifecycle/products/microsoft-visual-studio-net-2003).
- Microsoft's current SQL Server compatibility matrix lists SQL Server 2019 as supported on Windows Server 2025: [compatibility matrix](https://learn.microsoft.com/en-us/troubleshoot/sql/database-engine/install/windows/use-sql-server-in-windows).
- SQL Server 2019 Express is available through the [Microsoft Download Center](https://www.microsoft.com/en-us/download/details.aspx?id=101064). Microsoft's page lists a 10 GB per-database limit for Express.

Use an isolated, disposable build environment for the legacy compiler and untrusted source. Confirm legitimate compiler installation media first. Prepare a separate disposable SQL instance, because the reset batch file is destructive.

## What must happen before a first login

1. Confirm the legal source and trusted installation media for both compiler versions.
2. Prepare a snapshot-backed, isolated Windows build VM and install the required client/server toolchains there.
3. Prepare a dedicated SQL Server instance, inspect the full scripts, then create new databases with replaced credentials.
4. Build the client and server from this pinned source; capture all compiler errors and outputs. A successful build has not been demonstrated.
5. Resolve the absent GameServer launch config, reconcile the selected GameServer's Gate port, database endpoint, BaseID, version, bind addresses, and debug settings.
6. Start services under a reviewed process sequence, inspect logs, and try one manual login using the matching client. Only then is the server ready for bots.

No compiler or SQL installation, download of legacy installers, build, database modification, or executable launch was performed as part of this research.

## Related Corsairs references

- The project's broader context and security notes are in [tales-of-pirates.md](tales-of-pirates.md).
- The 2026 alexxst PKO thread is a separate source family that says it began from Tales of Pirate 2022 DX9; its “CorsairsNet” name is a networking-layer name, not the deguix Corsairs Online source: [PKO Dev thread](https://pkodev.com/threads/tales-of-pirate-2026-x64-dx9-by-alexxst-st.162/).
