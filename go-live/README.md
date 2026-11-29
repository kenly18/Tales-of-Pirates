# Go-Live build overlay

This is the fourth, separate workstream in the local `go-live-server-build` branch. It is derived from the Mothanna DX9 candidate at `35d9e8fd9e526e659d2249a2670e9b5b175fb448`. The source candidate under `work/candidate-sources/` remains untouched. Deguix and Alexxst files have not been merged into it.

The complete client, server, resources, and source remain at the root of this checkout. The `config/` files are safe templates for the runtime configs. The SQL login template is in `sql/`. The Mothanna Visual Studio component list and the focused Go-Live build-tools config are preserved under `references/` and in `vs2026-buildtools.vsconfig`.

## Current status

**Local bring-up only; not ready for the homelab go-live VLAN.** The included prebuilt executables have unknown build provenance. PKO Dev documented a critical remote-code issue in this source lineage. The specific flagged client packet handler is absent from the pinned source tree, but the supplied GameServer binary has not been proven to come from that source revision. Rebuild it from the reviewed source before moving it to the isolated homelab game network. This build follows the private/offline homelab rule; do not expose it publicly.

The current environment does not have MSVC `v145`/MSBuild available. SQL Server 2017 Developer is installed as `KENLYMSSQLSERVER`, but it could not be reached from this session; that existing instance is being left untouched. No SQL scripts or server binaries have been run, and login has not been verified. SHA-256 hashes for all 46 supplied EXE/DLL/OCX files are recorded in `baseline-binaries.sha256`; they are for identity checking only, not proof that the files are safe. See [`MACHINE-SETUP.md`](MACHINE-SETUP.md) for the verified prerequisites and setup handoff.

## Build and local setup sequence

1. Install Visual Studio 2026 Build Tools with the focused `v145` compiler, ATL, and Windows SDK components in [`vs2026-buildtools.vsconfig`](vs2026-buildtools.vsconfig). The original Mothanna component list is retained in `references/OurVistualStudioInstallConfig.vsconfig` for comparison.
2. Install a fresh SQL Server 2022 Express instance named `TOPGOLIVE`; leave `KENLYMSSQLSERVER` unchanged. Keep SQL access local. SQL Server 2022 Express has a 10 GB per-database limit.
3. Review and run `mssql/[0]AccountServer.sql` and `mssql/[1]GameDB.sql` against that fresh instance. The included schemas create `AccountServer` and `GameDB`.
4. Run `sql/03-create-logins.sql.template` with SQLCMD variables for separate strong account-database and game-database passwords. Use long random alphanumeric values so SQLCMD substitution cannot break the SQL string. The configs must contain the same corresponding values.
5. Run `mssql/[2]Guild.sql` only on this newly created Go-Live `GameDB`; it deletes existing rows in the guild table before seeding sample guilds. Do not run `mssql/[4]Create Account.sql` because it seeds a default `admin` account.
6. Fill the placeholders in `config/*.cfg.template`, then copy the configured files into their matching server folders. Keep SQL and inter-server addresses local. The GateServer template binds the client port to loopback for the first login attempt.
7. Build the full `sources/talesofpirates.sln` solution with `Release|x86`. The database setup and localhost start sequence is in [`MACHINE-SETUP.md`](MACHINE-SETUP.md).
8. Start `server/Connect server.bat` from the `server` directory. It starts AccountServer, GateServer, GroupServer, and GameServer00. Launch the client with `Client/start.bat`; the client table in this copy lists only `127.0.0.1`.
9. Create a unique, non-default test account with `python go-live/create_test_account.py` and verify a full login on localhost. Only then move it onto the isolated homelab game VLAN, keeping it offline from the public internet.

## Config mapping

- `AccountServer.cfg.template`: SQL instance, `AccountServer` database, `pko_account` login, account DB password.
- `GroupServer.cfg.template`: SQL instance, `GameDB` database, `pko_game` login, game DB password.
- `GameServer00.cfg.template`: same `GameDB` and `pko_game` login.
- `GateServer.cfg.template`: first-run client endpoint on `127.0.0.1:1973`; internal server links remain local.

The account helper asks for a new account password without echoing it, computes the BLAKE2s hash expected by this source, then uses SQLCMD with Windows authentication and parameter-validated account names. It inserts the account into both databases in one transaction. It does not use or create the sample `admin` account.

The active first world is GameServer00. Other world configs are retained and their database names and SQL login names were corrected in this isolated copy, but the startup batch does not launch those worlds.

## PKO Dev references reviewed

- [2022 DX9 security advisory, page 6](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-6): source-family RCE warning and patch guidance. The vulnerable handler named in the advisory was not found in the current pinned source; the prebuilt executable still needs a fresh build and verification.
- [2022 DX9 setup discussion, page 5](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-5): reports on fresh SQL instances, login/database mappings, and server startup issues.
- [Mothanna DX9 repository](https://github.com/mothannakhzaleh/TalesOfPirateDX9)
- The homelab's network boundary and no-public-server rules are recorded in the parent repository README.

## Secrets

Do not put real SQL passwords, account passwords, or generated local configs into GitHub. The server software requires database credentials in plaintext config files at runtime; keep those files on the private server machine and use unique passwords.
