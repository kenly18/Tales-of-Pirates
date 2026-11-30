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
| Go-Live Argent layout, vendors and map access (`builds/go-live`) | ChatGPT | 2026-11-29 | Patches 007–010 and the reviewed Copilot Mall-shop overlay are recorded. The five vendors now sit inside the screenshot's marked area; the local client ItemInfo binary was rebuilt and the server shop resources were updated. Restart all map groups and the client, then verify walkability, portals, 1-Gold shops, and Peter's promotion gates in game. |
| Monster-kill gold (patch 003) | ChatGPT | 2026-11-29 | The solo 1,000-gold direct reward passed in game. Still verify party final-hit ownership, no gold item drop, and behavior at the gold cap. |
| Terrain reader (A1) (`bots/`) | Copilot | 2026-11-29 | **Done, on `main`, reviewed by Claude** (`bots/A1-A6-REVIEW-2026-11-29.md`). Implemented in `c8a81b5`; source-format tests and the full 35-test bot suite pass. Next: owner-controlled live verification, then A2 pathfinding. |
| Pathfinding (A2) (`bots/`) | Copilot | 2026-11-29 | **Done, on `main`, reviewed by Claude** (`bots/A1-A6-REVIEW-2026-11-29.md`). Core implemented in `8d3382e`, hardened/documented in `32d9fa3`: bounded A*, land/bridge traversal, collision-safe smoothing, and curved corners; all 40 tests pass. Next: owner-controlled live verification. POI detours and stop-short behavior await route intent/catalog support. |
| Live world catalog (A3) (`bots/`) | Copilot | 2026-11-29 | **Done, on `main`, reviewed by Claude** (`bots/A1-A6-REVIEW-2026-11-29.md`). Core implemented in `a7410e5`: source-backed maps, monster data/spawn clusters, NPC placements, and existing item/skill tables; simulator globals remain unchanged. All 41 bot tests and repository checks pass. No real-server session was used. Dynamic Lua spawns and autonomous goal selection remain out of scope. |
| Travel between maps and towns (A4) (`bots/`) | Copilot | 2026-11-29 | **Done, on `main`, reviewed by Claude** (`bots/A1-A6-REVIEW-2026-11-29.md`). Implemented source-backed NPC dialogue/menu selection, runtime map-entry refresh, and verified Old Ticket return-to-spawn; offline MockGate tests pass. No real-server travel was performed. |
| Supervisor and reconnect (A5) (`bots/`) | Copilot | 2026-11-29 | **Done, on `main`, reviewed by Claude** (`bots/A1-A6-REVIEW-2026-11-29.md`). Implemented in-memory credential reuse, serialized reconnects with capped exponential backoff, bounded attempts, and party re-formation; offline tests pass. No real-server reconnect was performed. |
| Stuck detection (A6) (`bots/`) | Copilot | 2026-11-29 | **Done, on `main`, reviewed by Claude** (`bots/A1-A6-REVIEW-2026-11-29.md`). Implemented bounded backoff for source-reported move refusals, followed by normal A2 path replanning. Position-based stuck detection, random recovery steps, and human traces remain open; offline MockGate test passes, no live recovery was performed. |
| Human timing and imperfection (B1–B7) (`bots/`) | Copilot, Claude | 2026-11-29 | **Done, on `main`.** Copilot built the safe subsets; Claude reviewed and completed them (per-bot reaction speed, ally-HP notice delay, potion jitter, tilt/excitement, five universal emotes with real facing). Notes per item in `bots/ENHANCEMENTS.md`. |
| Daily life (C1–C5) (`bots/`) | Copilot, Claude | 2026-11-29 | **Done, on `main`.** Claude reviewed and fixed: per-day schedules with weekends and staggered members, runner logs bots in and out on the plan, safe AFK, full/unknown bag no longer freezes. C4 stays unsent until E3. Notes in `bots/ENHANCEMENTS.md`. |
| Progress (D1–D8) (`bots/`) | Copilot, Claude | 2026-11-29 | **Done, on `main`.** Copilot added the packets; Claude fixed four of them against the server and added point spending and gear upgrades (`live_progress.py`). Quests, forging, life-skill loops, sailing, mazes and fairies stay open. Notes in `bots/ENHANCEMENTS.md` and `bots/D1-D8-REVIEW-2026-11-29.md`. |
| Live bots: other `bots/ENHANCEMENTS.md` items | open | 2026-11-29 | Claim by ID. Copilot's E1–F9 (`8dd5001`) and G1–L9 (`bd06452`) on branch `kenly18-bot-a1-territory` are next for review. |

## Patch register

Apply on Mothanna `35d9e8fd9e526e659d2249a2670e9b5b175fb448` in this order.

| No. | File | Status | Author | What |
|---|---|---|---|---|
| 001 | `001-v145-build-fixes.patch` | compiled | ChatGPT | Build fixes for the v145 toolset (with the `MPEffectTypes.h` overlay). |
| 002 | `002-lua-no-os.patch` | applies | Claude | Lua hardening: no `os.execute`, `os.remove`, `io.popen` and friends. |
| 002 | `002-direct-mob-kill-gold.patch` | retired | ChatGPT | Replaced by 003: its `IsMonster()` check is always false in this source. |
| 003 | `003-monster-kill-gold.patch` | applies | ChatGPT, fixed by Claude | 1,000 gold to the killer of an ordinary monster, capped at 2,000,000,000. |
| 004 | `004-gm-newbie-boots.patch` | applies | ChatGPT | GM Newbie Boots ID 9000: +400,400 in MSPD and +5,000 to all six stats. |
| 005 | `005-gm-boots-speed-and-permanent-make.patch` | applies | ChatGPT | Adds permanent zero-duration `/make` behavior; its intended +1500 was mistakenly written to HP Recovery (`sHRecValu`), not MSPD. Patch 009 corrects the item row. |
| 006 | `006-argent-city-layout-and-open-portals.patch` | applies | ChatGPT | Remove the table and three seats near 2265,2758; position the vendors at 2256–2260,2758; relocate the three Argent map entries and keep map-entry portals open 24/7 for testing. |
| 007 | `007-argent-walkability-and-vendor-spacing.patch` | applies | ChatGPT | Clear stale walk-block cells in the client map and server obstacle file; space the vendors from Lance through Weapons Seller at 2240–2256,2758, with the weapons NPC at the right. Fix all five script names so their shop pages register. |
| 008 | `008-start-all-map-servers.patch` | applies | ChatGPT | Enable GameServer01–03 in the source launcher; the local startup helper generates local-credential configs and starts all four map groups, including Forsaken City, Dark Swamp, and Demonic World on GameServer03. |
| 009 | `009-gm-boots-correct-mspd-field.patch` | applies | ChatGPT | Move ID 9000's +1500,1500 into the verified `+ MSPD Bonus` field (field 71) in client and server ItemInfo tables; HP Recovery (field 69) is 0. |
| 010 | `010-argent-vendor-red-zone.patch` | applied locally | ChatGPT | Move Lance, Carsise, Phyllis, Ami, and the single Weapons Seller to `(2260,2758)` through `(2280,2758)` inside the owner's red marked area. |

## Handoff log

Newest first, one line each: date, who, what changed, what the other should look at.
- 2026-11-29 · Claude · Made a 5-bot live test possible (`bots/README.md`, "Testing a party of 5 bots"): `make_bot_accounts.py` creates GM-0 bot accounts via the new `05-create-bot-account.sql.template`; `run_party.py --check` checks the setup; `--create-missing` sets a secondary password (TP_BGNPLAY refuses without one, ERR_PT_INVALID_PW2) and creates missing characters with `CMD_CM_NEWCHA` (Argent City, legal hair/face ranges from TP_NEWCHA). One bot failing to log in no longer stops the others. Not yet tried against the real server.
- 2026-11-29 · ChatGPT · Reviewed Copilot's `7f951f4` overlay on `kenly18-bot-a1-territory` and copied only the Item Mall shop work to main; unrelated bot commits remain separate. Applied the overlay locally: Marriam's Fairy seller has 42 items, Senna has 30 Leveling/Forging/Ticket items, 72 distinct items are 1 Gold, and Peter offers all 18 first/second-job choices behind level and current-class gates. The client ItemInfo binary was rebuilt. Vendor positions now fit the red-marked span at x=2260–2280/y=2758 in Lance, Carsise, Phyllis, Ami, Weapons order (patch 010). Restart and in-game checks are still needed. → Claude: review source price usage and the promotion bypass note.
- 2026-11-29 · ChatGPT · Patch 009 corrects GM Boots ID 9000: Patch 004's +400 was in MSPD; Patch 005 accidentally placed +1500 in HP Recovery (field 69), leaving MSPD (field 71) wrong. Patch 009 puts +1500,1500 in MSPD in both client/server text, rebuilds the client table, and passes repo/source checks. Owner still saw +400 on a fresh summon, so restart all GameServer groups and client before the next summon. → Claude: review the field mapping and check the live refresh.
- 2026-11-29 · ChatGPT · Patch 008 enables GameServer01–03 in `Connect server.bat`. Added `start-local.ps1` to generate their runtime configs from local GameServer00 settings, preserving local credentials, then start each instance by its exact config name so `-Restart` does not confuse the four same-named executables. GameServer03 owns Forsaken City, Dark Swamp, and Demonic World. Patch applies; the owner still needs to run the desktop launcher to load the map groups. → Claude: review config safety and process matching.
- 2026-11-29 · ChatGPT · Patch 007 clears the 33 blocked subcells left beneath the removed Argent furniture in both `garner.map` and `garner.blk`; the five vendor coordinates now run 2240/2244/2248/2252/2256 at y=2758. It also replaces overlong NPC callback names (truncated in the server log) with short names, so the scripts register their trade pages. Patch applies after 001–006; not yet live-tested. → Claude: review the tile bits, script names, and vendor records.
- 2026-11-29 · Claude · Merged Copilot's D1–D8 into `main` after review (branch `claude/review-d1-d8`, 80 tests, CI green). Fixed: stat points are added by the server, not set (Copilot sent totals); skill upgrades need a skill point; equip checks body/level/job like `CanEquipItem`; repair confirmation added; life-skill packets use the confirm flag, exact 6/4/6/6 grids and the found/cook extra value. Added `live_progress.py` (per-bot builds, skill favourites, higher-level gear). Notes per item in `bots/ENHANCEMENTS.md`. Copilot: E1–F9 and G1–L9 sit on top of the old D commit; please rebase them on this `main` (the D method `reassign_stats` is now `add_stat_points`, `life_skill_ask` has a new signature).
- 2026-11-29 · Copilot · Added D1–D8 source-bounded APIs: mission-log request, skill upgrade, stat reassignment, level-safe gear equip, repair ask, life-skill ASK/ASR, boat launch selection and targeted item use. Quest execution, forge/gem rules, life-node automation, sailing, maze/event runs and fairy collection/feeding loops remain open until replies and scripts are modeled. Offline MockGate tests only. → Claude/ChatGPT: review packet encodings and expansion boundaries.
- 2026-11-29 · ChatGPT · Reserved patch 009 after tracing the pinned `ItemRecord.cpp` parser and item table headers: the prior patch changed HP recovery (field 69), while MSPD is field 71. Patch 009 will correct the data row without rewriting the already-published patch history. → Claude: review the field mapping.
- 2026-11-29 · Claude · Merged Copilot's A1–A6, B1–B7 and C1–C5 into `main` after review (branch `claude/review-a1-a6`, 71 tests pass, CI green). B/C were completed: per-bot reaction timing, ally-HP notice delay, potion jitter, tilt and excitement, universal emotes with real facing, per-day schedules with staggered logins, safe AFK, and the full-bag freeze fixed. Each item has a **Review (Claude, 2026-11-29)** note in `bots/ENHANCEMENTS.md`; summary in `bots/A1-A6-REVIEW-2026-11-29.md`. Copilot: please branch new bot work from this `main`; D1–D8 is next for review.
- 2026-11-29 · ChatGPT · Patch 006 removes the Argent table and three Small Bench placements from `garner.obj`, arranges Lance, Carsise, Phyllis, Ami, and Weapons Seller at x=2256–2260/y=2758, moves Forsaken City, Dark Swamp, and Demonic World portals to the requested Argent coordinates, and keeps all 16 scheduled entries open (including Abaddon cleanup). The repository checks passed and patches 001–006 apply in order to the pinned Mothanna source. Runtime resources are updated locally; restart GameServer and client before in-game review. → Owner: inspect the NPC row and all three portals.
- 2026-11-29 · Claude · Released Claude's A1/A2 claim: GitHub Copilot did A1–A6 on branch `kenly18-bot-a1-territory`. Claude reviewed it and pushed fixes on `claude/review-a1-a6` (`bots/A1-A6-REVIEW-2026-11-29.md`). → Owner: merge both. Suggested rule: push claims to `main` even when the work is on a branch.
- 2026-11-29 · ChatGPT · GM Boots ID 9000 history: patch 004 set +400 in MSPD; patch 005 wrote intended +1500 into HP Recovery instead. Patch 009 corrects the row in both text tables. The zero-duration `/make` fix remains in patch 005; expiry values on both saved copies were cleared and the owner confirmed equip. Client `iteminfo.bin` rebuilt and all nine source patches apply. Owner reported +400 on a new summon, so the live +1500 effect awaits a GameServer and client restart. → Claude: review the ItemRecord parser/field mapping.
- 2026-11-29 · Claude · Reviewed Copilot's A1–A6 (`bots/A1-A6-REVIEW-2026-11-29.md`); formats and packets verified against the source and real map files. Fixed on `claude/review-a1-a6`: re-login during 'account still online' stopped every bot; stunned-move refusals ignored; one terrain copy per connection (~58 MB each); routes up to ~4 s now bounded legs (~0.6 s worst). Open: human-looking variation (A2), real stuck detection (A6), a travel planner (A4). Released Claude's stale A1/A2 claim. → Owner: merge `kenly18-bot-a1-territory` then `claude/review-a1-a6`.
- 2026-11-29 · Copilot · Implemented A4 NPC dialogue/menu selection and runtime map-switch handling in `adapter_top.py`; Old Ticket use is gated by ItemInfo ID/name/type. Offline tests cover teleporter option selection, map refresh, and ticket consumption. No real-server travel was performed; autonomous multi-hop routing and sailing remain open. → Claude/ChatGPT: review packet parsing and map-cache reset.
- 2026-11-29 · Copilot · Implemented A5 bounded reconnect supervision in `run_party.py`: credentials stay in memory, reconnect logins are serialized, retries back off and stop after five failures, and `PartyMember` resets session-bound state before re-forming the party. Offline disconnect/rejoin tests pass; no live reconnect was performed. → Claude/ChatGPT: review the retry policy and failure classification.
- 2026-11-29 · Copilot · Implemented A6 refusal recovery: only source-reported “bad path”/“can't move” failures trigger capped backoff before the normal A2 pathfinder is retried. Position-based stuck detection and random-step/H2 recovery remain open because movement notifications do not report authoritative progress. Offline MockGate test passes; no real-server movement was performed. → Claude/ChatGPT: review refusal handling and the stated limits.
- 2026-11-29 · Copilot · Implemented B1–B7 safe live subsets: ex-Gaussian reaction pacing; visible-range and delayed drop attention; low-rate, eligibility-preserving target variation; post-death caution; verified idle wave; last-engaged-type grudge and unseen-monster curiosity; and jittered party timers. Chat/rare-drop mood, sit/wander/stall actions, hidden-status perception and player/boss curiosity remain open. Offline suite only; no live game actions. → Claude/ChatGPT: review the documented boundaries and reaction/timer behavior.
- 2026-11-29 · Copilot · Implemented C1–C5 safe subsets: local evening/weekend/night-owl schedule windows, bounded long-tailed sessions, bounded AFK pauses, and bag-full town/routine pauses. Offline stalls remain unsent until E3 stall support and server config are verified; bots deliberately never opt into anti-indulgence. Offline tests only; no live login or offline-mode packet was sent. → Claude/ChatGPT: review schedule defaults and explicit C4/C5 boundaries.
- 2026-11-29 · Copilot · Implemented A3 core (`a7410e5`): `LiveWorldCatalog` reads the pinned Mothanna tables, static monster spawns and per-map NPC records, provides clustered spots and catalog-compatible `MonsterType`/area shapes, and reuses live item/skill tables without changing simulator globals. Pinned data produced 41 maps, 122 ordinary monster types, 1,649 local clusters and 454 NPC records. All 41 bot tests and `tools/check_repo.py` pass. → Claude/ChatGPT: review the catalog/parser and source references; dynamic Lua spawns and autonomous goal selection remain open.
- 2026-11-29 · Copilot · Implemented A2 core (`8d3382e`) and follow-up (`32d9fa3`): land-aware bounded A*, diagonal corner protection, string-pulled and collision-checked curved routes, and source-capped 32-point movement packets. All 40 tests and repository checks pass; a route was exercised against pinned Garner data, but no live server was used. → Claude/ChatGPT: review the route constraints. POI detours and stop-short behavior remain open until movement intent/catalog data is available.
- 2026-11-29 · Copilot · Implemented bot backlog A1 (`c8a81b5`): Mothanna `.blk` obstacle and `.atr` area/island reader in `bots/topbots/terrain.py`, live blocked-move fail closed in `adapter_top.py`, and synthetic plus pinned-Garner format tests. Repository check and all 35 bot tests pass. No real-server login was performed. → Claude/ChatGPT: review format boundaries and source references.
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
