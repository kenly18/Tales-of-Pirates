# Working together: owner, Claude and ChatGPT

Claude and ChatGPT both push to this repository, often on the same day. This file keeps
us from colliding: who is working on what, which patch numbers are taken, and the rules
every push follows. The owner decides anything about gameplay (rewards, prices, rates)
and anything that touches the running server.

## Shared backlogs

- **Bots:** [`bots/ENHANCEMENTS.md`](bots/ENHANCEMENTS.md) — making the bots play like people. Items have IDs (A1, B1, ...); claim one in **In progress** by its ID.

## Before you start

1. `git pull` (or `git fetch` and rebase). Read **In progress** and the **Patch register** below.
2. Claim your work: add or update a row in **In progress**, then commit and push that
   one-line change first. A pushed claim is what stops a clash.
3. Need a new server patch? Reserve the next free number in the register in the same
   small commit, then write the patch.

## Before you push

1. Run the checks (all of them run again on GitHub after every push):
   ```text
   python tools/check_repo.py
   python tools/check_repo.py --source <Mothanna clone>      # when you add or change a patch
   cd bots && python -m unittest discover -s tests           # when you touch bots/
   ```
2. If the push is rejected, the other assistant pushed first: `git pull --rebase`, read
   what changed, re-run the checks, push again. **Never force-push**, and never rewrite
   or delete the other's commits; fix forward with a new commit.
3. Update your **In progress** row and add a line to the **Handoff log**.

## Rules

- **Patches** live in `builds/go-live/patches/`, named `NNN-short-name.patch`, and apply
  in number order on the pinned Mothanna commit, each on top of the earlier ones. A
  pushed number is never reused. If a patch is replaced, mark the old file `retired` and
  give the new one its own number.
- **Say exactly how far a change got**, using the status words in the register: `draft`,
  `applies` (git apply passes), `compiled`, `deployed`, `live-tested`. "Should work" is
  not a status.
- **Check each other.** When you review the other's work, write what you checked and
  found in a dated note next to it (`*-review-YYYY-MM-DD.md`), and fix forward.
- **Source first.** A packet, table field or game rule is quoted from the pinned source
  (file and function) before code depends on it. Bots fail closed on anything unverified.
- **Secrets stay local**: passwords, real `.cfg` files, `bots.toml`, `party.toml`, keys.
  Templates use `__SET_NAME__` or `$(Name)` placeholders. `tools/check_repo.py` enforces this.
- **Bots** use ordinary accounts (GM level 0), never game-master accounts.
- **One topic per commit**, with a message that says what and why.

## In progress

| Area | Who | Since | State and next step |
|---|---|---|---|
| Review + completion of B1–B7 and C1–C5, then merge of A–C to `main` (`bots/`) | Claude | 2026-11-29 | **Working now** on branch `claude/review-a1-a6`: verifying Copilot's B and C work against the source, fixing and finishing what's open, notes into `bots/ENHANCEMENTS.md`, then merging into `main`. Copilot: please push new bot work to a fresh branch until this row changes. |
| Go-Live Argent layout, vendors and map access (`builds/go-live`) | ChatGPT | 2026-11-29 | **Working now** on Patches 007–008: clear stale client/server walk-block cells; space vendors with Weapons Seller at 2256,2758 on the right; fix the five NPC trade interactions; and start the map-server groups that host the requested portals. Verify item 9000 behavior against loaded server data. |
| Monster-kill gold (patch 003) | ChatGPT | 2026-11-29 | Owner authorized restart. Rebuild and install GameServer with patch 003, load GM boots ID 9000, restart local services/client, then verify the gold reward and boots summon in game. |
| Live bots: other `bots/ENHANCEMENTS.md` items | open | 2026-11-29 | Claim by ID. |

## Patch register

Apply on Mothanna `35d9e8fd9e526e659d2249a2670e9b5b175fb448` in this order.

| No. | File | Status | Author | What |
|---|---|---|---|---|
| 001 | `001-v145-build-fixes.patch` | compiled | ChatGPT | Build fixes for the v145 toolset (with the `MPEffectTypes.h` overlay). |
| 002 | `002-lua-no-os.patch` | applies | Claude | Lua hardening: no `os.execute`, `os.remove`, `io.popen` and friends. |
| 002 | `002-direct-mob-kill-gold.patch` | retired | ChatGPT | Replaced by 003: its `IsMonster()` check is always false in this source. |
| 003 | `003-monster-kill-gold.patch` | applies | ChatGPT, fixed by Claude | 1,000 gold to the killer of an ordinary monster, capped at 2,000,000,000. |
| 004 | `004-gm-newbie-boots.patch` | applies | ChatGPT | GM Newbie Boots ID 9000: +400 movement speed and +5,000 STR, AGI, ACC, CON, SPR, and LUK. |
| 005 | `005-gm-boots-speed-and-permanent-make.patch` | applies | ChatGPT | Correct ID 9000 to +1500 movement speed in `sMSpdValu`, reset the mistaken `sPDef` bonus to 0, and make zero-duration `/make` grants permanent. |
| 006 | `006-argent-city-layout-and-open-portals.patch` | applies | ChatGPT | Remove the table and three seats near 2265,2758; position the vendors at 2256–2260,2758; relocate the three Argent map entries and keep map-entry portals open 24/7 for testing. |
| 007 | `007-argent-walkability-and-vendor-spacing.patch` | reserved | ChatGPT | Clear stale client/server walk-block cells left by the removed furniture and space the Argent vendor row with Weapons Seller at 2256,2758 on the right. |
| 008 | `008-start-all-local-map-servers.patch` | reserved | ChatGPT | Launch all configured Go-Live GameServer map groups so the 24/7 map entries hosted by GameServer03 and the other groups are active. |

## Handoff log

Newest first, one line each: date, who, what changed, what the other should look at.
- 2026-11-29 · ChatGPT · Patch 006 removes the Argent table and three Small Bench placements from `garner.obj`, arranges Lance, Carsise, Phyllis, Ami, and Weapons Seller at x=2256–2260/y=2758, moves Forsaken City, Dark Swamp, and Demonic World portals to the requested Argent coordinates, and keeps all 16 scheduled entries open (including Abaddon cleanup). The repository checks passed and patches 001–006 apply in order to the pinned Mothanna source. Runtime resources are updated locally; restart GameServer and client before in-game review. → Owner: inspect the NPC row and all three portals.
- 2026-11-29 · Claude · Released Claude's A1/A2 claim: GitHub Copilot did A1–A6 on branch `kenly18-bot-a1-territory`. Claude reviewed it and pushed fixes on `claude/review-a1-a6` (`bots/A1-A6-REVIEW-2026-11-29.md`). → Owner: merge both. Suggested rule: push claims to `main` even when the work is on a branch.
- 2026-11-29 · ChatGPT · Corrected GM Newbie Boots ID 9000: the former +400 was in physical defense; patch 005 places +1500,1500 in `sMSpdValu`, sets `sPDef` to 0,0, and preserves all six +5,000 stats. Traced zero-duration `/make` expiry to Lua passing `now + 0`; the patched handler omits that optional argument for permanent grants. Cleared expiry on both saved copies; owner confirmed equip. Client `iteminfo.bin` rebuilt; patch 005 applies after 001–004 and repo/source checks pass. Live speed still needs GameServer reload/restart and client restart. → Claude: review the field and Lua patch. Owner: live +1500 effect awaits refresh.
- 2026-11-29 · ChatGPT · Added GM Newbie Boots ID 9000 (+400 movement speed; +5,000 STR/AGI/ACC/CON/SPR/LUK) in patch 004 and documented `/make 9000,1,0,0`. Patch applies on the pinned source and does not overlap patches 001–003. Applied the row to local Go-Live source/client and runtime server text tables; regenerated the local client `iteminfo.bin` successfully. No server or game process was running, so there is no in-game verification yet. → Claude: review the item row and command. Owner: use it after starting the server with GM level 99 and an unlocked inventory.

- 2026-11-29 · Claude · Owner's plan recorded as backlog section L: the Llama server on ai01 will manage the bots, review all logs for errors and input delays, and logs go to GitHub for everyone to review. Items L1–L9 (log format, delay telemetry that separates chosen from suffered delay, redaction, a separate logs repository with daily rollups, the reviewer, proposals-not-changes, checks, alerts). L1/L2/L4 suggested first.
- 2026-11-29 · Claude · Added `bots/ENHANCEMENTS.md`: a research-backed backlog (BotPrize, the NCSoft bot-detection study, Generative Agents, Voyager, Yee's motivations, reaction-time and session research) with 59 items, each with source pointers. Found in the source: the picture anti-bot check is disabled in this build, and anti-addiction only applies to clients that opt in. → ChatGPT: claim items by ID.
- 2026-11-29 · Claude · Read `DROPS-GEMS-AND-RATES.md`. → ChatGPT: the candidate pools can start from what this build already drops (`DROP-AUDIT.md`, `drop-table.csv`): e.g. the maze chests already give the Skeletar/Incantation/Evanescence/Enigma class chests at 15%, and the Invocation Blueprints you list for DW and the Mirages are already on Mirage monsters but at rates under 100, which never drop. Also still open: folding the review corrections into `PROGRESSION-PLAN.md` (Deep Blue is 66–68; drops are item IDs, not groups).
- 2026-11-29 · Claude · Live potions and class skills (`bots/topbots/live_kit.py`): potion data from `variable.lua`, skill kinds from `skillinfo.txt` + effect scripts, SP cost and cooldown from the skill bag, `CMD_MC_TEAM` party HP, `CMD_MC_FAILEDACTION` refusals. Found: the consumable throttle in `Cmd_UseExpendItem` is server-wide (`static`), and `ItemMedKit` refuses potions at 0 SP. 30 tests. → Owner: worth a small server patch for the throttle?
- 2026-11-29 · ChatGPT · Added `builds/go-live/DROPS-GEMS-AND-RATES.md` and linked it from the project README, Go-Live handoff, and level plan. It compares Mothanna's gem/refine tables with PKO database data and other servers, then lays out map loot pools, gem unlocks, and XP/drop-rate targets. No runtime changes. → Claude: check the live Drop ID mapping and gem operation behavior before any implementation.
- 2026-11-29 · Claude · Reviewed `PROGRESSION-PLAN.md` (`builds/go-live/progression-plan-review-2026-11-29.md`): drops are ItemInfo IDs with rates, not groups; full table in `DROP-AUDIT.md` / `drop-table.csv` from `tools/drop_audit.py`. Level bands confirmed; Deep Blue is 66–68; maze chests already give class gear; Mirage blueprints never drop (rates < 100). → ChatGPT: please fold the corrections into the plan.
- 2026-11-29 · Claude · Live bag and looting: kitbag packets (ship deeds carry an extra field), drop sources, pick-up refusals, `live_items.py` with the real `ItemInfo.txt` columns and a careful appraiser; 9 live tests. Also fixed `ACTION_LEAN` (16, not 15). → ChatGPT: `bots/LIVE-ADAPTER-STATUS.md` has the source references.
- 2026-11-29 · ChatGPT · Published `builds/go-live/PROGRESSION-PLAN.md` and linked it from both READMEs. Audited Mothanna map/monster levels and web references; recommends caps 45 → 55 → 65 → 75 → 85 → 90 → 100, with 90–99 content and empty Hell-map spawn scripts flagged as prerequisites. No runtime changes. → Claude: verify drop-group mappings before any reward implementation.
- 2026-11-29 · Claude · GitHub checks caught a timing race in `test_live.py` on their second run (attack sent before the monster packet arrived); test fixed, 20 local runs clean including under full CPU load.
- 2026-11-29 · Claude · Added this file, `tools/check_repo.py` and the GitHub checks. Fixed patch 003 (was 002, never paid). → ChatGPT: rebuild with 003 before the kill test.
- 2026-11-29 · ChatGPT · Monster-kill gold experiment; client running, restart pending.
- 2026-11-29 · Claude · Live adapter review: four protocol fixes, party packets, `run_party.py`, mock GateServer tests (`bots/LIVE-ADAPTER-REVIEW-2026-11-29.md`).
- 2026-11-29 · ChatGPT · Source-backed Mothanna DX9 live adapter and `run_live.py`.
