# Go-Live workstation prerequisites

This note records what is needed before the Mothanna-derived Go-Live branch can build and start locally. The original Visual Studio component list supplied with the Mothanna files is preserved under `references/OurVistualStudioInstallConfig.vsconfig`.

## What the supplied Mothanna config tells us

It includes C++ x86/x64 tools, ATL, a Windows 11 SDK, and Visual Studio's SQL LocalDB runtime. Its generic C++ component IDs resolve according to the Visual Studio release being installed. The checked-in Mothanna project files explicitly request `PlatformToolset` `v145`; a VS 2022 install would normally provide the earlier `v143` toolset and would not satisfy that project setting. LocalDB is a lightweight per-user engine; the config does not install the separate, service-managed SQL Server Express instance selected for this Go-Live build.

For this branch, use Visual Studio 2026 Build Tools and the focused component list in `vs2026-buildtools.vsconfig`. Microsoft documents that Visual Studio 2026 supplies `v145`, and the exact `v14.50` compiler, ATL, and SDK component IDs are listed in Microsoft's Build Tools component catalog.

## Current machine findings

- The source solution is `sources/talesofpirates.sln`; its build platform is `x86`. Server and shared-library projects target `v145`.
- No `MSBuild.exe` or MSVC compiler was available to this session.
- SQL Server 2017 Developer, version `14.0.1000.169`, is installed as instance `KENLYMSSQLSERVER`. The local SQL probe could not connect, and service-control access is denied in this session. No database names were inspected, and no SQL files or server executables were run.
- We are leaving that existing instance and its databases untouched. Use a separate SQL Server 2022 Express instance named `TOPGOLIVE` for this build.
- This agent session did not receive permission to write into system installation directories, so the Windows installers and services need an Administrator run on the machine.

## Install the C++ build tools

Download the official [Visual Studio Build Tools bootstrapper](https://aka.ms/vs/stable/vs_buildtools.exe). From an Administrator terminal, run it with the focused Go-Live component list:

```powershell
.\vs_BuildTools.exe --wait --passive --norestart --config .\go-live\vs2026-buildtools.vsconfig --installPath "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools"
```

Save the bootstrapper in the repository root first, or replace its path in the command. This installs MSBuild, the x86/x64 `v14.50` (`v145`) toolset, its ATL libraries, and Windows SDK 10.0.26100. The installer and MSVC documentation are linked from Microsoft's [Visual Studio install command-line guide](https://learn.microsoft.com/en-us/visualstudio/install/use-command-line-parameters-to-install-visual-studio) and [MSVC installation guide](https://learn.microsoft.com/en-us/cpp/overview/acquire-msvc).

## Install an isolated SQL instance

Download [SQL Server 2022 Express from Microsoft](https://www.microsoft.com/en-us/download/details.aspx?id=108838). Choose the custom installation path so the instance can be named `TOPGOLIVE`, and install Database Engine Services. Keep the existing `KENLYMSSQLSERVER` instance unchanged.

The ToP services connect through ODBC to the SQL Server name in their config files. For a same-machine first login, use the local instance name `127.0.0.1\\TOPGOLIVE` (or `localhost\\TOPGOLIVE`) in the config templates and in SQLCMD. Enable Mixed Mode because the game services use the separate `pko_account` and `pko_game` SQL logins; keep the SQL instance local and do not add an inbound firewall rule. SQL Server 2022 Express is free for small-server workloads, with a 10 GB limit per database; see the [current Microsoft download page](https://www.microsoft.com/en-us/download/details.aspx?id=108838).

Once both prerequisites are installed and the `TOPGOLIVE` database service is running, the next work is to build the root solution in `Release|x86`, inspect and fix compile issues, then initialize only the two Go-Live databases using the reviewed scripts. After that we can start the rebuilt services and attempt a localhost client login. The prebuilt server executables remain untrusted until replaced by the reviewed build.

## PKO Dev reference

The [ToP 2022 DX9 setup discussion](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-5) contains reports about fresh SQL instances, login/database mappings, and startup issues. It is a compatibility reference; the machine installation above is chosen to keep the three source candidates and the existing SQL installation separate.
