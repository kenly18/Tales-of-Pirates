# Scripted party responsiveness review — 2026-12-04

## Review of Claude's merged PR #11

[PR #11](https://github.com/kenly18/Tales-of-Pirates/pull/11) merged as [08c5e657](https://github.com/kenly18/Tales-of-Pirates/commit/08c5e657eaf5). It changes the `run_world.py` path so each `LiveCharacter` continues its built-in rule-based mind when no optional AI planner is configured, and adds the synchronized Argent-to-Forsaken progression route. That is useful when launching characters through `run_world.py`.

The 100-character run below was launched at 10:24, before PR #11 merged at 10:47, using the separate `run_scripted_parties.py` / `run_scripted_party.py` runner from [draft PR #13](https://github.com/kenly18/Tales-of-Pirates/pull/13). PR #11 does not change that runner's `PartyMember._follow` combat behavior, so its merge does not directly resolve the idle-party screenshot. The PR #11 agreement records 152 passing offline tests and one skip; that is Claude's recorded result, not a test run in this review.

## December 4 live-run evidence

The local run summary records 20 party processes and 100 characters, from 10:24:10 to 11:03:20 (39 minutes 10 seconds). All 20 child processes exited with code 0 after the shared stop marker. The raw summary and all 20 party logs are included in `bots/review-evidence/2026-12-04/`.

Across those logs:

- 743 `walking to` route/follow messages.
- 187 `attacking` messages. These are new-target announcements, not a count of attack packets or confirmed kills.
- 3,609 periodic status lines: 1,808 showed `target: None`, and 1,801 showed a target ID. This is about half of the recorded snapshots without an assigned target; a snapshot alone does not prove a character was stationary.
- 592 login-in-progress status samples; the reported wait averaged 167 seconds and peaked at 668.8 seconds. This is time waiting for that party's login attempt to complete, including the shared inter-process login queue.
- 194 bag-full messages, 193 failed purchase attempts, and 16 item-use messages where the server did not accept the item.
- No death or revive messages were recorded. The logs also show repeated Cake-use messages, sometimes at the same displayed HP; treat this as an item acknowledgement/health-update issue to inspect, not proof that the Cake had no effect.

The run did move and acquire targets, so the screenshot captures a real idle failure mode but not the entire 39-minute run. The high no-target share and current follower logic point to a specific fix.

## Why the logs initially appeared empty

The launcher created each party log file before starting its child, but wrote no startup marker. Python was launched with `-u`, so ordinary stdout buffering was not the cause. The first party output arrived only after login/character entry or after at least one member was online. The 15-second status report was also gated on `online`, leaving a long quiet period while every account waited for the shared login slot. The files later grew to about 995 KB total and the summary recorded successful exits.

## Code findings and proposed fix

In `bots/topbots/live_party.py`, `PartyMember._follow` returns without choosing a nearby target when the configured leader is missing from the party roster, not visible on the map, or has no target visible to the follower. If there is no loot or follow movement to do, the follower can stand near valid monsters without attacking.

The local run version already hunted nearby after the route helper gave up with an unseen leader. It still returned immediately when the leader was absent from the party roster, and it did not self-hunt when the leader was present but had no target visible. The follow-up patch broadens that existing safety-aware fallback: it tries one nearby monster that passes the current level and HP checks before travel/loot can leave the follower idle. It still assists the leader's visible target first, follows the leader when no safe local target exists, and rate-limits fallback notes. The follow-up also carries the local party and combat files that produced this run, including their safe-route, revive, and inventory changes, so Claude reviews the same code rather than a different PR #13 snapshot.
- Writes a launch marker before each party log is handed to its child process.
- Records when each character is queued for and obtains the shared login slot, and reports login progress every 15 seconds even before the first character is online.

The login evidence also shows a throughput/queue problem: 100 character logins are serialized through a shared file lock, with some attempts waiting over 11 minutes. This patch makes that wait visible; it does not claim to make GateServer authentication faster. The full run remains useful evidence for Claude to review.

## Limits

This is a code/documentation follow-up based on draft PR #13; it is not installed on the live server. Tests were not run in this review. Claude should review the patch and raw logs, then the change needs one short live party run to confirm that followers engage nearby safe monsters and to compare no-target snapshots and login timing.
