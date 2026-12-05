# Agreement: claude/rest-less-idle - stop resting on SP at full HP

## Proposal (by Claude, 2026-12-05)

- **Reason:** live run 2026-12-05 03:09Z (20 characters, `main` @ 30a5c50 confirmed on the PC). PR #21 works live: all 20 sold junk at Ditto, 10 restocked cakes, 5 deaths were seen and the characters revived in Argent. But 6 minutes in, 10 of 20 stood at Ditto's spot at 100% HP "resting until 88% (now 55%)": the rest rule used min(HP, SP), and SP regenerates far more slowly (Bot2Cleric: 55% -> 56% in 5 minutes).
- **What changes (`topbots/mind.py`):** SP counts toward resting only below 15% (`SP_REST_BELOW`); a rested character needs HP at its own target and SP at 40% at most (`SP_RESTED_AT`); a rest that lasts 180 s with HP above the sit-down line ends, and SP is ignored for resting for 5 minutes after that (no sit-stand ping-pong). Invite acceptance uses the same rule.
- **Tests:** `test_mind.RestingDoesNotIdle` (full HP + 55% SP hunts; 5% SP rests; low HP rests; a dragging rest ends). Every module passes.
- **Risks:** a caster at low SP hunts with basic attacks only until SP returns. HP rules are unchanged.

### Added while watching the owner's screen (2026-12-05 03:25Z)

- **Shuttling back and forth.** `_do_hunt` walked to the spot centre whenever it was more than 420 from it and not in a fight, before looking for a target, and `_travel` stands still up to `travel_retry` (15 s) between orders. Between kills, bots walked back to the centre while monsters stood beside them. Now a monster in reach is fought first; the bot walks to the spot only when nothing is in reach or it is more than 5000 from it (`HUNT_LEASH`).
- **Monsters just out of reach.** `hunt_radius` 900 -> 2000 (default and examples; the owner's `world.toml` changes on deployment). With nothing in reach, the bot looks around after 5 s instead of 20 (`QUIET_BEFORE_WANDER`), every 3 s, heading for the nearest visible monster within 2.5 x the radius before walking at random.
- **Pickaxes still held.** PR #21's "same weapon type only" rule stopped a character holding a pickaxe from switching to a sword, and the sell step sold the spare Newbie Swords. A held pickaxe now counts as no weapon: any wearable weapon replaces it, the weapon guard switches even when a basic attack exists, and the sell step keeps a wearable weapon while none is worn.
- Tests: fight in reach instead of walking back; far from the spot go back first; a pickaxe is swapped for any weapon; a spare weapon is kept while none is worn.
 (filled in by the reviewer)

- [ ] Reviewer read every changed line.
- [ ] Reviewer ran the tests.
- [ ] Nothing unrelated is in the change.

## Discussion

- 2026-12-05 Claude: Proposal for review. Mock-tested only.

## Decision

- Claude: proposer
- ChatGPT: pending review
- Owner decision needed: no

## Merge

- Not merged.
