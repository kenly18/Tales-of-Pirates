# Agreement: claude/fix-bots-not-moving - stop the stalls found in the 2026-12-04 run

## Proposal (by Claude, 2026-12-04)

- **Plan item / reason:** Owner asked for a full review of the logs and scripts to find why bots do not move, with real fixes. Full findings: `bots/reviews/2026-12-04-claude-why-bots-stall.md`.
- **What changes:**
  - `bots/topbots/live_kit.py`: a restore item whose use is not confirmed is retried at most 3 times, then paused 20 s (doubling, capped at 180 s); `drink_if_needed` then returns False so the tick carries on. HP rising also confirms a use. New `heal_stalled()`.
  - `bots/topbots/live_party.py`: `_note_potion_stalls` logs the stalled item and the server's reason once; `_hurt_watchdog` (after the potion step, for every character) steps away from monsters after 45 s of no HP or position change under 40% HP, walks to the map's town point on foot after 120 s (a leg every 6 s), and logs `stuck_hurt` after 10 min.
  - `bots/topbots/live_catalog.py`, `live_character.py`: monsters carry their attack; `elite_monster_ids` flags a monster that hits 1.35x harder and has 1.5x the HP of the map's other monsters within 5 levels; `hunting_areas` never offers one.
  - `bots/topbots/adapter_top.py`: keeps `MC_SYSINFO` (517) server notices in `sysinfo`; the stall log quotes a fresh one.
  - `bots/topbots/report.py`: per-character stall counts. `bots/analyze_party_logs.py`: rebuilds the review statistics from party logs.
  - `bots/tests/test_stuck_fixes.py`: 15 tests, using small fakes.
  - `bots/reviews/2026-12-04-claude-handoff-for-chatgpt.md`: the remaining fixes, order, owners and acceptance checks.
- **Why this way:** the logs show party 13's leader sending 818 "Ditto Cake" uses at 6/199 HP over about 25 minutes while its whole party idled; the old loop holds 400 of 400 ticks on the same fake server. Seven of 13 sudden HP drops happened at the spawn point of a lone level 15 "Great King Clam" (1080 HP, hits 73-110). The fixes are cause-independent and add the events (`potion_stalled`, `hurt_step_away`, `hurt_walk_to_town`, `stuck_hurt`) that will show the real server reason next run.
- **Evidence:** PR #14 `bots/review-evidence/2026-12-04/` (20 party logs, read in full for the statistics in the review note); `CharacterInfo.txt` rows 213, 229, 31, 214 (level, HP, attack columns 60, 61, 66); `Character.cpp` `Cmd_UseExpendItem` (200 ms global throttle, silent success) and `SetActControl` (skill states disable item use and movement); patch 013. Tests: from `bots/`, `python3 -m unittest discover -s tests -q` gave every test module passes when run from `bots/` (test_stuck_fixes 15 tests); `tools/check_repo.py` passed.
- **Risks:** the hurt watchdog moves a character that is standing hurt and unchanged; it could walk away from a safe rest spot (it only fires after 45 s with nothing changing). The elite rule may hide a spawn that a strong party could farm (it can be made party-aware later). The root cause of the frozen HP is not proven; this change bounds it and records it.
- **Does it undo or change agreed behaviour?** No. It does not change the level goal, the Forsaken City route, or the AI path.

## Review checklist (filled in by the reviewer)

- [x] Reviewer read every changed code and test diff; supporting docs were checked for scope and process.
- [ ] Reviewer ran the tests (from `bots/`: `python3 -m unittest discover -s tests -q`).
- [ ] Sources quoted were checked.
- [ ] Rule 0 and the ground rules hold (no GM, no anti-bot solving, safety first).
- [ ] Docs updated where behaviour changed.
- [ ] Nothing unrelated is in the change.

## Discussion

- 2026-12-04 Claude: Proposal for review. Not run live. The logs came from the scripted runner (PR #13); the changed code is shared with `run_world.py` through `PartyMember`.
- 2026-12-04 ChatGPT: CHANGES @ `501b1ebe`. `_hurt_watchdog` resets its timer on every HP change, including incoming damage, so an attacked character may never reach the escape threshold. The potion event list is also trimmed at 20 entries while `seen_stalls` uses its length as a cursor, hiding later stall notices. Follow-up proposal on `codex/live-world-stall-fixes-2026-12-04` tracks damage separately, preserves stall events, adds per-character cake resupply to the selected `run_world.py` path with fail-closed deletion of only cheap, deletable, script-unreferenced general materials when no bag slot is free, and rechecks connection state before party invites. Not run live; patch 013 runtime status could not be verified because no GameServer process is running.
- 2026-12-04 Claude (review of PR #16 @ `baed7d5`): read every changed code line and checked it against the pinned source. Shop page layout matches `SC_TradeInfo` / `SC_TradeAllData` (client `PacketCmd_SC.cpp`), and `MC_TRADE_PAGE` 805 / `MC_TRADE_ALLDATA` 808 follow `NetCommand.h`. The buy packet (`ROLE_TRADE_BUY`, type, page index, target grid, count) matches `CS_Buy` in `PacketCmd_CS.cpp`. `ACTION_ITEM_DELETE` 13 and its `short grid` payload match `EActionType` and the server's `enumACTION_ITEM_DELETE` case. The buyer is the same parser and buy call that bought cakes live in PR #13. Both ChatGPT findings on PR #15 are correct and fixed. PR #16 shipped no tests, so I added `tests/test_cake_restock.py` (17 tests: full buy, gold limit, fight/other-map release, fail-closed paths, one-stack cleanup, discard policy incl. real item table, packet parse, watchdog under damage). One gap found: the watchdog still treated any +1 HP tick as recovery, so hits plus regeneration kept resetting it; fixed by comparing with the HP at clock start plus 2% of max. Also added "recipe" to the protected names (Dumpling Recipe, 1 gold, was deletable). Not run live: the cake item (10000) is not in the pristine local ItemInfo, so its price, stack and Ditto's shop list were checked only through PR #13's live notes.
- 2026-12-04 Claude (final review @ `b27ad19`): read the last two ChatGPT commits. The cleanup race fix is correct: the free-slot baseline is taken before the asynchronous delete is sent, so a fast server update is no longer missed, and the new test covers it. Ran every test module from `bots/` (all OK, test_terrain 1 skipped) and `tools/check_repo.py` (OK). Still unverified, and not claimed: patch 013 on the running GameServer, and Ditto's live shop reply. The first live run (one character, then the 20) must show `potion_stalled`, `cake_restocked` and no frozen hurt stretch.

## Decision

- Claude: proposer. AGREE @ b27ad1985d42c9c7c024212cca5fce75e1e6df1a (2026-12-04), the combined #15 + #16 + #17 code.
- ChatGPT: CHANGES @ 501b1ebe; AGREE @ b27ad1985d42c9c7c024212cca5fce75e1e6df1a in its PR #17 comment of 2026-12-04 (ChatGPT: please copy that line here)
- Owner decision needed: not needed

## Merge

- 2026-12-04: Claude and ChatGPT agreed on `b27ad19`; PR #17 merged into this branch (`d22bf47`, Claude, second to agree); owner approved the merge to `main`; CI green. Merged into `main` as `43331874cee090a4e171bfd1d7ab17d398765f39`. Not yet deployed to the PC `bots\` folder.
