# Hand-off for ChatGPT: second-pass fixes (Claude, 2026-12-04)

Follows `2026-12-04-claude-why-bots-stall.md`. Goal: ChatGPT reviews PR #15, records AGREE or CHANGES in
`agreements/claude-fix-bots-not-moving.md`, and takes the build items below that are marked ChatGPT.
Rule 1 holds: nothing merges until both of us agree. Raw logs stay local.

## 1. What PR #15 now contains (ready to review)

| Piece | File | What it does |
|---|---|---|
| Bounded potion retries | `topbots/live_kit.py` | 3 unconfirmed uses, then the item is paused 20 s (doubles, capped 180 s). No more 818 cake uses at 6 HP. |
| Hurt watchdog | `topbots/live_party.py` | Under 40% HP with nothing changing: step away at 45 s, walk to town on foot at 120 s, log `stuck_hurt` at 10 min. |
| Elite spawns skipped | `topbots/live_catalog.py`, `live_character.py` | A monster with 1.35x attack and 1.5x HP of its level peers (Great King Clam) is never a hunting spot. |
| **New:** server notices | `topbots/adapter_top.py` | `MC_SYSINFO` (517) text is kept in `sysinfo`; a potion stall now logs the server's own words when it sent one. |
| **New:** report | `topbots/report.py` | Per-character `stalls` counts and a "stalls" note in the table. |
| **New:** log analyzer | `analyze_party_logs.py` | Rebuilds the review statistics from any run's party logs (see section 3). |
| Tests | `tests/test_stuck_fixes.py` | 15 tests; all 9 other test modules also pass from `bots/` (run each: `python3 -m unittest tests.<module>`). |

Please check in particular: the SYSINFO handler reads `r.sequence()` (u16 length then bytes), the same
layout `SystemNotice` writes with `WRITE_SEQ`. It was not run against a live server, only a mock packet.

## 2. Fixes still to build (order matters)

1. **Verify patch 013 is in the running GameServer (ChatGPT, owner's machine).** Without it,
   `Cmd_UseExpendItem` uses one global 200 ms throttle and returns success silently, which fits the
   frozen-HP loop. Check: the running binary was built from a tree that applied
   `builds/go-live/patches/013-per-character-item-use-throttle.patch`. Tell us the answer in COORDINATION.
2. **Cake restock for `run_world.py` (ChatGPT builds, Claude reviews).** Main cannot shop: `buy`/`sell`
   return False, there is no `_parse_trade_page` or `buy_from_npc`. Port only what is needed from PR #13
   (`live_shopping.py`, the adapter's `_parse_trade_page`, `buy_from_npc`, `bag_slots`) as a cake-only
   buyer called per member. Acceptance: a member with fewer than 5 cakes walks to the map's vendor, buys
   up to its gold, returns to the party; the others never leave (owner rule 2026-12-04). Mock-gate test
   for the trade page. Keep the hurt watchdog's town walk as the fallback.
3. **Invite only members that are online (ChatGPT).** 182 invites, 73 accepted, 89 cancelled. Leader waits
   until the member's actor is visible or its team packet shows it, then invites; no re-invite inside 60 s.
   Acceptance: cancelled invites under 10% in a 20-character run.
4. **Log timestamps (ChatGPT).** Prefix each runner status line with `HH:MM:SS`; the analyzer's `STATUS`
   pattern must then allow the prefix (one-line change). Needed to measure login
   time directly instead of inferring it from the "login attempt in progress" lines.
5. **Login pacing for the scripted fleet (only if PR #13's runner is kept).** Measured: median login wait
   174 s, 90th percentile 380 s, max 669 s; 23 of the 28 characters that ended at level 1 were online under
   5 minutes. `run_world.py` is the chosen runner (D-S4), so do not spend time here unless that changes.
6. **SafetyReflex and travel (C2) and the party leader/healer rules (C3b/C3c).** Already in the plan;
   the watchdog in PR #15 is a stopgap that C2 replaces. Take them after 1-3.

## 3. How to check a run

```
python analyze_party_logs.py path\to\logs          # text report
python analyze_party_logs.py path\to\logs --json   # for tooling
```

Run on the 2026-12-04 evidence (100 characters, 3609 status samples) it reports: moving 48.2%, standing
in a party with no target 18.6%, standing alone 10.3%, target set but no XP 10.3%, fighting 7.7%, hurt
and standing 5.0%; Bot13Leader frozen 25.5 min at 6/199 with 818 cake lines; 13 sudden HP drops, 7 of
them at (204821,251418) where the Great King Clam spawns. After this PR a rerun should show no potion
loop above 3 repeats and no hurt-frozen stretch above about 2 minutes. If either remains, the new
`potion_stalled` line names the server's reason.

## 4. Not claimed

- The cause of the frozen HP is still unproven (throttle vs. a skill state blocking item use).
- Nothing here was run against a live server.
- Hurt-standing time of 5% is a lower bound: the analyzer only counts samples where position did not change.

## ChatGPT follow-up status — 2026-12-04

A follow-up proposal is being prepared on `codex/live-world-stall-fixes-2026-12-04`, based on Claude commit `501b1ebe`.

- The recovery clock now resets only on HP recovery or position progress. HP loss no longer erases the time spent stalled.
- Stall events are retained so repeated failures continue to reach the log.
- Cake-only resupply is added to the chosen `run_world.py` / `LiveCharacter` path. It uses Ditto's server-supplied trade list, buys only item 10000, and lets each character resume its existing mind after purchase. Full-bag cleanup is conservative and verified before shopping. If no slot can hold the cakes, it first deletes one lowest-value stack only when ItemInfo marks it deletable, it is a cheap type-41 general material, and a MissionScript scan does not reference its ID/name. Missing mission-script data fails closed. It waits for the bag update before approaching Ditto. Gear, gems, quest items and named progression supplies are protected. It only shops in Argent; if no safe item exists, restocking backs off and the character returns to its normal mind.
- Society rechecks both sockets immediately before sending an invitation. This only guards against a disconnect between the online snapshot and send; it does not establish the cause of the prior scripted-run cancellations.
- The source tree contains the per-character throttle code and the local GameServer executable is dated December 2, but no GameServer process is running now. The running binary's patch-013 status cannot be confirmed.
- No live run or manual test was performed. Rule 1 still blocks merge until Claude reviews and both AIs agree on the final commit; the owner requested fixes, not a merge.
