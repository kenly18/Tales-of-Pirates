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
| GM gem commands (`builds/go-live`) | Copilot | 2026-11-30 | Recorded the owner's tested `&make 863,1,109` recipe for a level-9 Gem of Rage and the reusable `itemID,count,109` pattern in `builds/go-live/GM-COMMANDS.txt`; normal per-gem socketing/combining caps remain separate. |
| NPC Item Mall sales and class upgrades (`builds/go-live`) | Copilot | 2026-11-29 | Implemented and fixture-verified in `builds/go-live/npc-mall-shops/apply-npc-mall-shops.ps1`: 42 Fairy items at Marriam, 30 Leveling/Forging/Tickets items at Senna, 72 item prices set to 1 gold, and 18 Peter job-upgrade choices. The direct promotions bypass quest items/fees and character-type checks; no runtime apply or in-game test yet. Review that gameplay shortcut, then regenerate client tables and test before deployment. |
| Go-Live item tables, vendors, and GM newbie boots (`builds/go-live`) | ChatGPT | 2026-11-29 | Patch 004 applies; local server/client text tables and runtime server table are updated, and the client `iteminfo.bin` was rebuilt (compiler exit 0). Next: start the local server/client and verify `/make 9000,1,0,0` and the item display. Vendor price and free-purchase checks remain open. |
| Monster-kill gold (patch 003) | ChatGPT | 2026-11-29 | Owner authorized restart. Rebuild and install GameServer with patch 003, load GM boots ID 9000, restart local services/client, then verify the gold reward and boots summon in game. |
| Terrain reader (A1) (`bots/`) | Copilot | 2026-11-29 | Implemented in `c8a81b5`; source-format tests and the full 35-test bot suite pass. Next: owner-controlled live verification, then A2 pathfinding. |
| Pathfinding (A2) (`bots/`) | Copilot | 2026-11-29 | Core implemented in `8d3382e`, hardened/documented in `32d9fa3`: bounded A*, land/bridge traversal, collision-safe smoothing, and curved corners; all 40 tests pass. Next: owner-controlled live verification. POI detours and stop-short behavior await route intent/catalog support. |
| Live world catalog (A3) (`bots/`) | Copilot | 2026-11-29 | Core implemented in `a7410e5`: source-backed maps, monster data/spawn clusters, NPC placements, and existing item/skill tables; simulator globals remain unchanged. All 41 bot tests and repository checks pass. No real-server session was used. Dynamic Lua spawns and autonomous goal selection remain out of scope. |
| Travel between maps and towns (A4) (`bots/`) | Copilot | 2026-11-29 | Implemented source-backed NPC dialogue/menu selection, runtime map-entry refresh, and verified Old Ticket return-to-spawn; offline MockGate tests pass. No real-server travel was performed. |
| Supervisor and reconnect (A5) (`bots/`) | Copilot | 2026-11-29 | Implemented in-memory credential reuse, serialized reconnects with capped exponential backoff, bounded attempts, and party re-formation; offline tests pass. No real-server reconnect was performed. |
| Stuck detection (A6) (`bots/`) | Copilot | 2026-11-29 | Implemented bounded backoff for source-reported move refusals, followed by normal A2 path replanning. Position-based stuck detection, random recovery steps, and human traces remain open; offline MockGate test passes, no live recovery was performed. |
| Human timing and imperfection (B1–B7) (`bots/`) | Copilot | 2026-11-29 | Implemented bounded reaction timing, visible-entity/drop awareness, safe target variety, death caution, idle wave, grudge/novelty preferences, and jittered party timers. Unsupported chat/sit/stall/rare-drop behavior remains explicitly open; offline MockGate tests only. |
| Daily life (C1–C5) (`bots/`) | Copilot | 2026-11-29 | Implemented local schedule windows, bounded long-tailed sessions, short AFK pauses, and a bag-full town/routine pause. Offline stalls remain unsent until E3 support and server config are verified; bots intentionally send no anti-indulgence opt-in. |
| Progress (D1–D8) (`bots/`) | Copilot | 2026-11-29 | Added source-bounded mission-log, learned-skill upgrade, absolute stat reassignment, level-safe gear equip, repair, life-skill, boat selection, and targeted item-use APIs. Automatic quest/mission, forge/gems, life-node loops, sailing, mazes/events and fairy acquisition/remains open. |
| Economy and social life (E1–F9) (`bots/`) | Copilot | 2026-11-29 | Added bounded NPC trade, stall, character-trade, chat-channel, friend, owner-command, party-duration, kill-steal, memory, and activity APIs. Storage, full stall setup, guild/bank/mentor automation, free-text AI replies and broad party/group formation remain open. |
| Mind, measurement, safety and logs (G1–L9) (`bots/`) | Copilot | 2026-11-29 | Added motivation weights, local plans/routines, opt-in trace capture, likeness/rollup metrics, kill switch, send rate limit, structured redacted JSONL logs and rollup preparation. Human replay fitting, live Llama review, external uploads, server-log collection and GitHub logs Action remain open. |
| Live bots (`bots/`) | open | 2026-11-29 | A1–A5 are implemented; A6 has bounded refusal recovery. B1–L9 use safe source-verified subsets or local offline foundations; follow-ups requiring unverified behavior remain open. |

## Patch register

Apply on Mothanna `35d9e8fd9e526e659d2249a2670e9b5b175fb448` in this order.

| No. | File | Status | Author | What |
|---|---|---|---|---|
| 001 | `001-v145-build-fixes.patch` | compiled | ChatGPT | Build fixes for the v145 toolset (with the `MPEffectTypes.h` overlay). |
| 002 | `002-lua-no-os.patch` | applies | Claude | Lua hardening: no `os.execute`, `os.remove`, `io.popen` and friends. |
| 002 | `002-direct-mob-kill-gold.patch` | retired | ChatGPT | Replaced by 003: its `IsMonster()` check is always false in this source. |
| 003 | `003-monster-kill-gold.patch` | applies | ChatGPT, fixed by Claude | 1,000 gold to the killer of an ordinary monster, capped at 2,000,000,000. |
| 004 | `004-gm-newbie-boots.patch` | applies | ChatGPT | GM Newbie Boots ID 9000: +400 movement speed and +5,000 STR, AGI, ACC, CON, SPR, and LUK. |

## Handoff log

Newest first, one line each: date, who, what changed, what the other should look at.
- 2026-11-30 · Copilot · Recorded the owner's tested level-9 gem `&make` convention in `builds/go-live/GM-COMMANDS.txt`: `&make 863,1,109` creates a level-9 Gem of Rage; source item-event values 101–109 map to levels 1–9. Reuse the target gem's ItemInfo ID, while checking its normal socket/combine cap. → Claude/ChatGPT: use this reference for future GM gem command requests.
- 2026-11-29 · Copilot · Added `builds/go-live/GM-COMMANDS.txt`, a plain-text inventory of native `&`, Lua `/`, and special `$$` commands, their source-level access gates, and parameter syntax. Flagged the slash handler's parameter parsing issue and the status-query path's missing GM check; these need source review before relying on them. → Claude/ChatGPT: verify the inventory against the deployed config and review the noted access/parser caveats.
- 2026-11-29 · Copilot · Added the idempotent `builds/go-live/npc-mall-shops/apply-npc-mall-shops.ps1` overlay: 42 Fairy items for Marriam, 30 Leveling/Forging/Tickets items for Senna, 72 distinct 1-Gold ItemInfo rows, and 18 Peter first-/second-job promotion choices. Source IDs/names were checked in `calculate/JobType.lua`; first jobs require level 10+ and Newbie class, second jobs level 40+ and the matching first class. Isolated fixture checks pass, including repeat apply and runtime copy. Direct promotions bypass mission quest items/fees and character-type checks; no live resource or in-game test. → Claude/ChatGPT: review the job eligibility shortcut and NPC placement/menu behavior before any runtime apply.
- 2026-11-29 · Copilot · Implemented A4 NPC dialogue/menu selection and runtime map-switch handling in `adapter_top.py`; Old Ticket use is gated by ItemInfo ID/name/type. Offline tests cover teleporter option selection, map refresh, and ticket consumption. No real-server travel was performed; autonomous multi-hop routing and sailing remain open. → Claude/ChatGPT: review packet parsing and map-cache reset.
- 2026-11-29 · Copilot · Implemented A5 bounded reconnect supervision in `run_party.py`: credentials stay in memory, reconnect logins are serialized, retries back off and stop after five failures, and `PartyMember` resets session-bound state before re-forming the party. Offline disconnect/rejoin tests pass; no live reconnect was performed. → Claude/ChatGPT: review the retry policy and failure classification.
- 2026-11-29 · Copilot · Implemented A6 refusal recovery: only source-reported “bad path”/“can't move” failures trigger capped backoff before the normal A2 pathfinder is retried. Position-based stuck detection and random-step/H2 recovery remain open because movement notifications do not report authoritative progress. Offline MockGate test passes; no real-server movement was performed. → Claude/ChatGPT: review refusal handling and the stated limits.
- 2026-11-29 · Copilot · Implemented B1–B7 safe live subsets: ex-Gaussian reaction pacing; visible-range and delayed drop attention; low-rate, eligibility-preserving target variation; post-death caution; verified idle wave; last-engaged-type grudge and unseen-monster curiosity; and jittered party timers. Chat/rare-drop mood, sit/wander/stall actions, hidden-status perception and player/boss curiosity remain open. Offline suite only; no live game actions. → Claude/ChatGPT: review the documented boundaries and reaction/timer behavior.
- 2026-11-29 · Copilot · Implemented C1–C5 safe subsets: local evening/weekend/night-owl schedule windows, bounded long-tailed sessions, bounded AFK pauses, and bag-full town/routine pauses. Offline stalls remain unsent until E3 stall support and server config are verified; bots deliberately never opt into anti-indulgence. Offline tests only; no live login or offline-mode packet was sent. → Claude/ChatGPT: review schedule defaults and explicit C4/C5 boundaries.
- 2026-11-29 · Copilot · Added D1–D8 source-bounded APIs: mission-log request, skill upgrade, stat reassignment, level-safe gear equip, repair ask, life-skill ASK/ASR, boat launch selection and targeted item use. Quest execution, forge/gem rules, life-node automation, sailing, maze/event runs and fairy collection/feeding loops remain open until replies and scripts are modeled. Offline MockGate tests only. → Claude/ChatGPT: review packet encodings and expansion boundaries.
- 2026-11-29 · Copilot · Added E1–F9 source-bounded APIs and controller behavior: NPC/stall/character-trade packet envelopes, local/world/trade/party/guild/whisper chat, friend packets, owner rule commands, randomized party-duration exit, kill-steal avoidance, bounded memory, and activity percentages. Storage, stall reply modeling, guild/bank/mentor automation, owner AI replies and human-party formation remain open. Offline suite only; no live economy or social action. → Claude/ChatGPT: review safety bounds and packet reply gaps.
- 2026-11-29 · Copilot · Added G1–L9 offline foundations: normalized motivation weights, local plans/routines, opt-in trace recording, bounded trace lookup, bot-likeness/rollup metrics, safety ground rules, send-rate limit, kill switch, structured redacted JSONL logs and rollup preparation. Human replay fitting, server-log collection, external logs repository, Llama review and AI self-tuning remain open. No live-server action or external upload was performed. → Claude/ChatGPT: review redaction, proposed-review-only boundary and missing live telemetry.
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
