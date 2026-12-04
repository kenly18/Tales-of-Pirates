# Why the bots stand still: Claude's review of the 2026-12-04 live run

Scope: ChatGPT's 100-character run (10:24 to 11:03, 39 minutes, 20 party logs plus summary, PR #14 `bots/review-evidence/2026-12-04/`) and the code on `main` after PR #11. Character names below are the in-game display names; no account names or passwords appear in these logs (checked: 0 matches for password, secondary, account).

Honest limit: the logs are from the scripted runner (PR #13), not `run_world.py`. The code that failed lives in shared files (`live_kit.py`, `live_party.py`), and `LiveCharacter.tick` calls `PartyMember.tick`, so `main` has the same defects. Verified by reading `main`, and by running the same fake server against unmodified `main` (below).

## What the 3,509 status samples say

| What the character was doing | Share |
|---|---|
| Moving | 48.2% |
| Standing, in a party, no target | 18.6% |
| Standing, no party, no target | 10.3% |
| Had a target but gained no XP | 10.3% |
| Fighting and gaining XP | 7.7% |
| Standing at under 50% HP | 5.0% |

20 of 100 characters spent more than 60% of their samples standing idle or hurt. 28 of 100 finished at level 1. Login waits for 80 characters: median 174 s, 90th percentile 382 s, maximum 669 s.

## Root causes, in order of damage

**1. A failing potion holds the whole character forever (proven).** In `live_kit.drink_if_needed` an unconfirmed use is "ignored (the 200 ms throttle): try again", with no limit, and `PartyMember._support` returns True while it tries, so `tick` returns before anything else runs (invites, movement, shopping, hunting).
- Party 13's leader went from 199/199 to 6/199 HP in one 15 s step. It then sent **818** cake uses at exactly 6 HP over about 25 minutes. Its status line was identical in 102 consecutive samples. It never invited two of its four members, never moved, and the other four stood idle behind it (all 5 characters in that party were idle or hurt in at least 89% of their samples).
- The same shape, shorter, hit all four fighters of party 3 at once (13 to 18 uses each at one fixed HP, for about a minute and a half) and four more characters (7 to 9 uses each at one fixed HP).
- Same fake server, unmodified `main`: the potion loop held **400 of 400** ticks and sent 400 packets. With the fix it releases the tick after 3 misses and holds 9 of 40 ticks (9 packets), then paused.

**2. A hurt character with nothing to heal it stands still (proven by the logs, mechanism partly inferred).** `LiveCharacter._do_rest` only emotes, `_do_retreat` returns when no threat is visible, and `go_to_town()` fails below 50% HP (the Old Ticket is refused). Bot18's leader, Bot20's archer and Bot14's swordsman stood at 48/228, 13/124 and 22/100 HP, with no cakes tried, for 5, 4 and 1 minutes with identical HP, SP and position. No natural regeneration was seen.

**3. A lone elite's spawn point was a hunting spot (proven).** 7 of the 13 sudden drops (85% HP or more lost in one 15 s step) happened at exactly (204821, 251418). That is the spawn of "Great King Clam": level 15, 1,080 HP, hits 73 to 110, standing among level 9 Bubble Clams (129 HP, hits 23 to 34). Its level looked fine for level 12 to 15 characters, so the level checks never saw it. Two parties walked their whole party onto it.

**4. Followers have no behaviour of their own.** 18.6% of samples are party members idle with no target (another 10.3% are characters with no party and no target). PR #14 addresses the scripted runner. On `main` the rule mind (`LiveCharacter`) decides for itself, so this particular defect does not apply there.

**5. Supplies jam.** 194 "bag full" notes and 193 failed purchases: junk labelled "sell" is not sold before buying cakes, so characters run out of food at the exact moment cause 1 and 2 bite.

**6. Login throughput.** 100 logins queued through one lock; 28 characters ended at level 1; the logs do not give online time per character, so how much of that is waiting for a login slot is not measured (the 80 characters that logged in later waited a median 174 s). `run_world.py` runs the fleet in one process with its own login spacing and should not need the shared file lock, but this was not measured.

**7. The item-use throttle (unproven here).** The unpatched server ignores any consumable used within 200 ms of anyone's, silently, returning success (`Cmd_UseExpendItem`, global `static dwLastTime`). Patch 013 makes it per character. If patch 013 is not in the running GameServer, a 20-to-100 character fleet will lose most item uses. Cause 1 is bounded either way, but please confirm the server build includes patch 013.

## What was changed (branch `claude/fix-bots-not-moving`, from `main`)

1. `live_kit.py`: an unconfirmed restore is retried at most 3 times, then paused 20 s, doubling to 180 s, and `drink_if_needed` returns False so the tick carries on. HP rising now also confirms a use. New `heal_stalled()`.
2. `live_party.py`: `_note_potion_stalls` logs (once) which item stopped working, how many tries, HP, and the server's refusal text if it sent one. `_hurt_watchdog` runs for every character after the potion step: hurt under 40% with HP and position unchanged for 45 s steps away from nearby monsters, at 120 s walks to the map's town point on foot (a leg every 6 s), at 10 min logs `stuck_hurt` for a person. Any change resets it.
3. `live_catalog.py` / `live_character.py`: monsters carry their attack. `elite_monster_ids` flags a monster that hits 1.35x harder and has 1.5x the HP of the map's other monsters within 5 levels; `hunting_areas` never offers one. On the real data it flags Great King Clam and Mud Monster on Argent, and the bosses on the late maps; it flags nothing on the other early maps.
4. `tests/test_stuck_fixes.py`: 11 tests. Full suite: 163 passed, 1 skipped (was 152).

## Not fixed, and what to check next run

- Why HP never moved in the frozen episodes is not proven. Two candidates: item use is silently dropped by the 200 ms throttle (cause 7), or a skill state on the character disables item use and movement (`SetActControl` for USE_ITEM and MOVE). The new `potion_stalled` and `stuck_hurt` events will show which: a server refusal text means a state; none means a drop.
- Add the SafetyReflex and Travel from PR #5 (plan C2) so a hurt character leaves the fight and goes to buy food by a measured route, not a watchdog.
- Sell junk before buying (cause 5), and make the elite rule party-aware later (an elite with a healer and 5 members may be fine).
- Live test: one character, then five, then 20, from `run_world.py`, with these events in the log.
