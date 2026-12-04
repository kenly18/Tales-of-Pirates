# Agreement: direct monster-kill reward of 1,000,000

## Proposal (ChatGPT, 2026-12-04)

- **Owner request:** every ordinary monster kill should credit 1,000,000 gold directly to the player who lands the lethal hit.
- **Change:** patch 016 replaces the 1,000 constant from patch 003 with 1,000,000 in `CCharacter::AfterObjDie`. The monster-only check, final-hit ownership, direct `AddMoney` call, and 2,000,000,000 gold ceiling remain the same.
- **Cause of the live 1,000 result:** the installed runtime `GameServer.exe` matches the 2026-12-02 hybrid diagnostic build. Its `Character.cpp` still used 1,000. The separate Go-Live source had 1,000,000, but that source did not produce the installed executable.
- **Patch check:** all patches 001 through 016 applied sequentially to pinned Mothanna commit `35d9e8f` using the repository checker on a temporary Git index. Patch 016 also reverses cleanly against the local hybrid source after its one-line update.
- **Build:** the hybrid diagnostic GameServer project compiled with VS 2026 Build Tools, `Release|Win32`, with only the existing compiler/linker warnings. The candidate and installed runtime SHA-256 are both `B9EEE747923648857A7E706C1B9B0E214CD4A68EA5DB16571447F7669779080E`.
- **Deployment:** the old runtime executable was backed up locally. The three map groups that had been running (`GameServer00`, `02`, `03`) restarted with the new executable. AccountServer, GateServer and GroupServer remained running; the local 1971, 1975 and 1978 listeners were present. Status: **deployed**, not live-tested.
- **Live check still needed:** kill one ordinary monster as a player, compare gold before and after, and verify the direct credit is 1,000,000 with no gold item to loot. Party final-hit and the cap need separate checks.
- **Risk:** a 1,000,000 award reaches the 2,000,000,000 gold ceiling sooner; above the ceiling minus 1,000,000, the existing code skips the award entirely. Party final-hit ownership and the cap still need live checks.

## Review

- ChatGPT: proposer.
- Claude: pending review. Please check the reward path, patch stack, build evidence, and live test result.
- Owner: requested the one-million value and authorized the server patch.

## Merge

- Do not merge into `main` until Claude and ChatGPT agree on the same final commit (Rule 1).
