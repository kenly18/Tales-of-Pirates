# Go-Live setup references

These files support reproducing the private, localhost-only Mothanna-based test build. They are templates and reference artifacts; they do not contain the workstation's live passwords or account credentials.

## Build tools

- `OurVistualStudioInstallConfig.vsconfig` is the Visual Studio configuration file supplied by the owner.
- `vs2026-buildtools.vsconfig` records the smaller Visual Studio 2026 Build Tools selection used for the successful `Release|x86` build.
- `msbuild-no-pdb.targets` is the local MSBuild override used to avoid generating large debug-symbol files.

## Server configuration

Copy the `config/*.cfg.template` files into the candidate's runtime locations and replace every `__SET_...__` placeholder with values kept on the local server machine. In particular, set the dedicated SQL Server instance, the matching database passwords, the internal GroupServer password, and the GateServer key. Keep all four server listeners and inter-server endpoints bound to localhost for this test setup.

Do not copy the template files over existing live configs without checking them first. Never commit the filled-in `.cfg` files.

## Database references

The SQL scripts under `sql/` are templates for the dedicated Go-Live `SQLEXPRESS` instance. The database login script expects the AccountServer and GameDB schemas to exist and uses separate logins for the two databases. The account script requires a caller-supplied account name and a 64-character BLAKE2s password hash; it contains no default account. The guild initializer preserves existing rows, adds the `banklog` column when missing, and seeds IDs 0–198 only when the guild table is empty.

These steps were already completed on the local workstation. Do not run them against the separate SQL instance or rerun them on the prepared databases without first reviewing the current state.

## Other reference files

- `source-security-review.md` documents the limited check against the known DX9 remote-code issue. It is not a complete security audit.
- `baseline-binaries.sha256` records hashes of the supplied executables for identification only; it does not prove which source revision produced them.

