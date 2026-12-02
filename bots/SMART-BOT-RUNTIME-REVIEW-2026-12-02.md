# Smart bot runtime review — 2026-12-02

## Scope

This is a follow-on review of PR #11's 20-character rule-based world. It was run from an isolated playground with `character_ai_provider = "none"`; it did not use Ollama or a hosted AI model. The installed live bot folder was not changed. Each run had a separate data directory. Passwords and raw character logs are not included in GitHub.

The target remains level 45, followed by party farming in Forsaken City. These short runs verify runtime behavior and fixes; they do not prove that a fresh character can reach level 45.

## What changed

- Measured travel now confirms arrival from observed position, backs off stalled move requests, and reports a bounded no-progress result.
- Old Ticket use is gated by the server's 50% HP/SP rule; a request is not treated as arrival until map/position changes confirm it.
- Safety now distinguishes a low first health snapshot from damage taken during the current retreat, chooses a nonzero escape direction for overlapping monsters, waits for a quiet window without repeating completed moves, and holds characters at a safe recovery state until health rises or a new threat/damage appears.
- A stalled return route now falls back to recovery-in-place only when no attacker remains. Active threats still cause a bounded safety failure and that character is logged out for review.
- Progress samples are logged every 30 seconds, independent of decision changes. The report uses those samples to calculate XP/hour.
- The manager status view tolerates partial first-login snapshots, and the world runner retires only the character whose safety episode failed.

## Offline verification

The full Python suite passed after the travel, safety, XP telemetry, and reporting changes: **168 passed, 1 skipped**.

## Live runs

All runs used the local test GateServer and the same 20 configured characters. There were no recorded deaths. Logs below are aggregate counts only.

| Run | Logins / logouts | Decisions | Safety outcomes | Retired | Party joins | Notes |
|---|---:|---:|---|---:|---:|---|
| 1 baseline | 20 / 20 | 150 | 13: 5 escaped, 8 failed | 8 | 10 | No deaths. Stalled movement and first-login low-HP handling were the main defects. |
| 2 travel retry | 20 / 20 | — | 19: 6 escaped, 1 healed, 12 failed | 12 | — | Eight false “critical HP while walking” outcomes came from treating the initial health snapshot as new damage. |
| 3 stale-HP and overlap fixes | 20 / 20 | 132 | 210: 202 safe-start arrivals, 8 escaped | 0 | 17 | No deaths. Repeated safe-start episodes exposed the need for a recovery hold. |
| 4 recovery hold | 20 / 20 | 148 | 16: 14 escaped, 2 no-progress routes | 2 | 13 | No deaths. Escape orders still repeated while waiting for the quiet window. |
| 5 re-aim and progress samples | 20 / 20 | 145 | 13: 4 safe-start arrivals, 7 escaped, 2 no-progress routes | 2 | 15 | 345 progress samples; 4 recovery holds began and ended cleanly. Escape phase events fell from 164 in run 4 to 14. Two characters leveled; highest observed XP/hour was 3,557. |
| 6 no-attacker route fallback | 20 / 20 | 149 | 20: 9 escaped, 3 healed, 6 safe waits, 2 failed | 2 | 14 | 338 progress samples. No deaths. The no-attacker fallback completed safe waits instead of retiring characters; the two remaining retirements had active-threat recovery failures. One character leveled from 13 to 14. |

The sixth run lasted 10 minutes, 5 seconds from first manager sample to final logout. It confirmed clean shutdown for all 20 characters. The two safety failures were `Bot2Cleric` (no progress toward the safe map start while under threat) and `Bot2Leader` (critical HP while still under attack); both were stopped for review rather than left in a dangerous loop.

## PKODev reference check

The PKODev [Incomplete Autobattle guide](https://www.pkodev.com/threads/incomplete-autobattle.399/) describes a GameServer combat loop running on a 250 ms timer. It targets ordinary land monsters, favors targets already in skill range, walks toward out-of-range targets, rotates offensive shortcut skills, waits for the previous move/skill action, and uses an SP item from a configured slot. It requires GameServer source changes and a client source change for the human chat command.

The author labels the work AI-assisted and incomplete, and reports three known defects: no movement animation, a search-range change bug after activation, and no buff automation. The thread's testing checklist is not a record that its builds or performance tests passed. It gives no CPU measurements, concurrent-character limit, XP/hour result, or verified load-test data. At the nominal 250 ms interval, that would mean up to 80 update invocations per second for 20 active characters or 400 for 100, before accounting for variable target scans and pathing cost; these are scheduling estimates, not benchmark results.

This could help us as a low-level combat executor, but it cannot replace the characters' high-level progression decisions. A hybrid could keep the Python manager responsible for leveling, map selection, party composition, skills/books, inventory, NPCs, and safety, while a proven server-side loop handles nearby target selection and combat actions. The current live adapter can send local chat and game action packets, so a command bridge may be possible; it has not been verified against a modified GameServer. First prototype with one development character, confirm commands and stop/death behavior, then measure server CPU, action latency, XP/hour, and stuck/death counts at 1, 5, and 20 characters before scaling. Do not enable it on the live server until those checks pass.

A separate paid "TOP/PKO PlayerBot system" listing also appears in the PKODev marketplace index, but its thread could not be read in this review and the accessible listing provides no usable performance evidence. No code was copied from either listing; the fixes in this PR came from this project's adapter and isolated live-run evidence.

## Remaining blockers

- Class promotion dialogs are not automated. The career tracker explicitly marks class quests as blocked until a quest/dialogue engine exists.
- Buying class skill books and selling unwanted loot are not automated. Full bags and missing potions send characters to town, but the log still reports that selling is not wired up.
- Several skill-use requests are rejected by the live server and need separate item/skill validation work.
- A safe route can still fail when an attacker remains active and both escape movement and the map-start route make no progress. The runner logs out that character to avoid leaving it in a dangerous loop; it does not claim recovery succeeded.
- The adapter's `sit()` action is currently a no-op. “Rest” is a mind decision, not a verified client sit command.

These blockers mean the runtime is improved and testable, but the level-45 progression loop is not yet end-to-end complete.



## 2026-12-02 hybrid pilot follow-up

The one-character pilot has now installed a modified GameServer and exercised the hybrid command path. The server resolved BotLeader's selected Oyster by world ID plus current handle and started the normal skill action. That confirms target lookup and action start; the three-minute run recorded no kill or XP gain, so it does not yet confirm successful combat or progression.

BotLeader entered at 49% HP, rested to about 72–73%, then fought a level-13 Oyster with no healing items and a full 24-slot bag. HP reached 5%. One 800-unit retreat move succeeded, but a later escape and a 40,687-unit route to the safe map start made no progress while one attacker remained. The manager retired and logged out the character at 11:03:33; the server confirmed the save. Its saved HP is 5% at `(185501, 299448)` in Garner. Do not reuse it for combat before recovery.

The town behavior explains why the character went back out unprepared: the planner makes one trip for a full bag, then treats bag capacity as unknown because selling is not implemented, and resumes hunting after its town cooldown without buying healing supplies. This does not explain the lack of a kill. The exact reason the later escape order did not move and whether the skill dealt damage remain unconfirmed. Keep the hybrid experiment at one healthy, supplied character until both are understood; do not scale to five or twenty yet. Detailed timestamps and server evidence are in [`LIVE-TEST-LOG.md`](LIVE-TEST-LOG.md).
