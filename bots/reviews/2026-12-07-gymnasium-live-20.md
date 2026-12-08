# Gymnasium shadow trial: 20 live characters, 2026-12-07

## Setup and limits

- The 20-character world ran from approximately 20:49 to 21:09 Eastern on December 7, 2026. All 20 characters logged in and logged out. The server was already running when the trial began.
- The existing live character controller played the game. The PPO policy trained in the approximate Gymnasium simulator made read-only suggestions every 30 seconds. It sent no game actions and its weights did not update during this run. This is a shadow evaluation, not a head-to-head test or online learning demonstration.
- One-second live observation tracing was enabled. Actual sampling varied with the world loop. `intent_activity` records a high-level decision, not a confirmed movement or attack packet.
- The characters began around levels 12–16. This run does not validate level 1–45 progression or dungeon behavior.

## Observed results

| Measure | Result |
| --- | ---: |
| Characters logged in / logged out | 20 / 20 |
| Live observation rows | 8,520 |
| Level gains | 2 |
| Skills learned | 2 |
| Deaths | 8 |
| Stuck events | 27 |
| Samples with no free bag slot | 5,139 / 8,520 (60.3%) |
| Shadow suggestions | 707 `attack`, zero other actions |
| Shadow attacks with no target | 237 / 707 (33.5%) |
| Shadow attacks below 25% HP | 16 |
| Shadow attacks while dead | 5 |

The live controller is making some progress: Bot2Cleric and Bot3Leader gained a level; Bot2Cleric learned Diligence, and Bot3Leader learned Range Mastery. But a “hunt” intent does not prove productive combat. Bot3Scout spent much of the run traveling toward an Armored Crab spot before gaining only 252 XP. BotLeader repeatedly switched exploration destinations, hunted 0% of its online time, and died twice. BotCleric lost net XP after death. The other characters gained between 238 and 1,950 XP without leveling.

## What the trial exposed

1. **Simulator gap.** The training environment starts beside two weak Piglets with a usable target and short episodes. The live world includes town errands, full bags, travel, no nearby target, low HP, death and party activity. The learned policy collapsed to `attack` everywhere. Applying it to live characters now would be unsafe and unlikely to improve progress.
2. **Inventory blocks progression.** The full bag appears in 60% of observations. Nineteen characters logged a chest step blocked because the Winged Chest needs nine free slots or the Flowery Chest needs six. Junk selling happened 15 times but did not resolve the larger space requirement.
3. **Exploration can outrank leveling indefinitely.** BotLeader had 110 decision events by about 13 minutes, frequently changing exploration spots. Its exploration score can remain above its hunt score, and it does not commit long enough to reach or clear a spot.
4. **Town-return reporting is unreliable.** There were 17 `town_return_failed` events. `LiveGameConnection.go_to_town()` calls `return_to_spawn()` without returning its boolean, so callers always see `None` even if the Old Ticket request was sent. The log cannot establish whether the actual return succeeded. Fix that return value before using these events as failure counts.
5. **Status command robustness.** `manage.py status` for the entire world raised a `TypeError` while a newly starting character had `hp_pct=None`; per-character status and the report command worked.

## Next iteration

- Keep the shadow policy off live controls. Add action availability and target/range checks to the observation and evaluation. Train with episodes covering no-target, low-health, full-bag, death and travel states; compare on held-out live traces before any limited live trial.
- Fix the town-return boolean and world status formatting. Then address the bag cleanup/chest space policy and exploration commitment with focused tests and another supervised run.
- Measure confirmed attacks, kills, XP per minute, movement progress and inventory changes. Current traces record intent and server state, but do not fully connect an action packet to its acknowledged outcome. That instrumentation is needed to compare a learned controller fairly with the existing controller.

Raw per-character traces and JSONL event logs from this run are preserved on the PC in `outputs/go-live-server-build/review-artifacts/2026-12-07-gymnasium-live-20/` (41 files, hashes checked before removal from this branch). They contain no bot account passwords or API credentials. This GitHub proposal carries only the aggregate findings.
