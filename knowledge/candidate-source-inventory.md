# Source files and candidate inventory

Checked 2026-11-29. This page records the exact candidate repositories and the files/components present at the pinned commits. The complete tracked trees are linked as Git submodules under `vendor/candidate-sources/`; they are not flattened into this project’s own Git history.

To fetch all three pinned source trees when cloning this project:

```sh
git clone --recurse-submodules https://github.com/kenly18/Tales-of-Pirates.git
```

For an existing clone:

```sh
git submodule update --init --recursive
```

These submodules fetch the upstream Git history and all files tracked at the pinned commits. Untracked data, Google Drive attachments, and later upstream changes are not included. Verify hashes and review the exact versions before running any executable.

## Pinned repositories

| Candidate | Remote and pinned revision | Key tracked contents | Build/login status |
|---|---|---|---|
| **Corsairs Online (deguix)** | [GitLab source](https://gitlab.com/deguix/corsairs-online-public) · `9ff336fa59ad4b263513fe08fb3fb38b9e43635d` | `source/Client.sln`, `source/Server.sln`, client/server data and resources, `sql_scripts/`, translation utilities. | Direct match for the project called Corsairs Online. Source copy is preserved in the workspace, but this commit lacks the playable `Game.exe` and server executables. Its batch file expects a missing `GameServer.cfg`; SQL setup needs review. |
| **Alexxst 2026 DX9 fork** | [GitHub `draft`](https://github.com/alexxstst/TalesOfPirate/tree/draft) · `642fe4fd05842dcb247506592ff5762deaa2131b` | `sources/talesofpirates.sln`, C++ client/GameServer, .NET 10 services and admin site, tests, SQLite data, MSSQL scripts, resources, and build logs. `main` points to the same commit. | Modernized source path, but no playable `Game.exe` or built server EXEs in this ref. Included `build_errors.txt` contains many compiler errors; successful build/login is not demonstrated. |
| **Mothanna TalesOfPirateDX9** | [GitHub `main`](https://github.com/mothannakhzaleh/TalesOfPirateDX9/tree/main) · `35d9e8fd9e526e659d2249a2670e9b5b175fb448` | `Client/system/Game.exe`; AccountServer, GateServer, GroupServer and GameServer programs; configs; resources; `server/Connect server.bat`; `mssql/` schema, SQL-login and account scripts; C++ source. | Most complete runtime package and selected base for the separate Go-Live build. Locally compiled as Release|x86; SQL Server Express was configured, all four local services were launched, and the owner confirmed a login before the latest vendor edits. Vendor display and a free purchase remain unverified. See [the Go-Live handoff](../builds/go-live/README.md). |
| **Alexxst `develop` branch** | [GitHub branch](https://github.com/alexxstst/TalesOfPirate/tree/develop) · `9b88275f4258f97cfcc5d5343ce73a2d16edff1e` | An older branch in the same fork, with its own source and server executables. The client system listing lacks `Game.exe`. | Older than the supplied `draft`; retained here as a reference, not the recommended login candidate. |

## Other supplied reference

The [Google Drive file](https://drive.google.com/file/d/1GR8GdSNe-UocUNpkvChoHBaqZJaTcuuS/view) is labeled “VS config file” in both Alexxst and Mothanna READMEs. I downloaded and parsed it as a 3,774-byte Visual Studio configuration and committed a copy at [`setup/alexxst-vs2026.vsconfig`](../setup/alexxst-vs2026.vsconfig). SHA-256: `0EAD7A50F2ECBFCD8EA3714D88FB0FD57582E610005D14D6F9E37C0E2C7E9093`. This selects Visual Studio components; it is not an installer or a server package. It names .NET 6/7/8 runtimes and general C++ x86/x64 tools but does not explicitly name the .NET 10 SDK or v145 toolset, so check installed components against the Alexxst project before building.

The [PKO Dev Alexxst thread](https://pkodev.com/threads/tales-of-pirate-2026-x64-dx9-by-alexxst-st.162/) describes Alexxst’s project as originally based on the 2022 DX9 source, with a rewritten `CorsairsNet` MessagePack networking layer and .NET account/gate/group services. `CorsairsNet` is a component name; it is distinct from deguix Corsairs Online.

## Selection and safety notes

- For the specifically named **Corsairs Online** codebase, deguix is still the direct match.
- Among the linked DX9 packages, Mothanna `main` has the most complete runtime files for a manual-login attempt.
- PKO Dev published an RCE advisory for the 2022 DX9 lineage and reported that an x64 continuation was affected. Treat the pinned binaries as untrusted until the exact revision is audited and patched: [security advisory](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-6).
- Keep all builds and binaries inside the isolated GAME lab. A separate local Mothanna Go-Live copy was compiled and launched after this candidate inventory was first written; that does not establish that the deguix or Alexxst candidates build or run. The exact steps and remaining checks are in the [Go-Live handoff](../builds/go-live/README.md).
