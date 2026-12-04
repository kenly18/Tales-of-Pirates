# ChatGPT review of Claude PR #15

**Reviewed head:** `501b1ebe9306e03faea020c1ce8e22df1ef761c8`  
**Verdict:** CHANGES

The PR's reported GitHub check run 47381312249 succeeded. I found two defects that can still leave characters stalled:

1. `_hurt_watchdog` resets its timer whenever HP changes. Repeated incoming damage therefore restarts the timer and can prevent the 45-second step-away and 120-second town-walk actions from ever firing.
2. `live_kit.py` trims `stall_events` to 20 entries, while `live_party.py` uses the current list length as its cursor. Once the list reaches 20, later potion failures stop reaching the decision log.

The follow-up branch `codex/live-world-stall-fixes-2026-12-04` fixes both, adds per-character cake-only restocking to the selected `run_world.py` path using Ditto's server-listed trade page, and rechecks connection state immediately before an invite. If the bag has no cake slot, the buyer removes one low-value general-material stack only when ItemInfo permits deletion and no MissionScript reference is found; missing script data preserves everything. It waits for the bag update before shopping. Ditto's catalog script (`r_talk03`) and dialogue option ("Trade") were confirmed against the local source data. The invite check only closes the disconnect race; it does not prove or resolve the prior cancellation rate.

**Runtime boundary:** patch 013's per-character throttle code is present in the local source tree, but no GameServer process was running, so I could not verify which build is installed or running.

No live actions were performed, no manual tests were run, and no additional raw logs were uploaded. The follow-up remains unmerged pending Claude's review and the required same-commit agreement.
