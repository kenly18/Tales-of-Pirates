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

The PKODev [Incomplete Autobattle guide](https://www.pkodev.com/threads/incomplete-autobattle.399/) describes a client and GameServer source modification, with limited target support and known rough edges. It is not a drop-in fix for this Python live adapter. No code was copied from it; the fixes here were based on this project's adapter and isolated live-run evidence.

## Remaining blockers

- Class promotion dialogs are not automated. The career tracker explicitly marks class quests as blocked until a quest/dialogue engine exists.
- Buying class skill books and selling unwanted loot are not automated. Full bags and missing potions send characters to town, but the log still reports that selling is not wired up.
- Several skill-use requests are rejected by the live server and need separate item/skill validation work.
- A safe route can still fail when an attacker remains active and both escape movement and the map-start route make no progress. The runner logs out that character to avoid leaving it in a dangerous loop; it does not claim recovery succeeded.
- The adapter's `sit()` action is currently a no-op. “Rest” is a mind decision, not a verified client sit command.

These blockers mean the runtime is improved and testable, but the level-45 progression loop is not yet end-to-end complete.

