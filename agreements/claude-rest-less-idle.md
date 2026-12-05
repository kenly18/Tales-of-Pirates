# Agreement: claude/rest-less-idle - stop resting on SP at full HP

## Proposal (by Claude, 2026-12-05)

- **Reason:** live run 2026-12-05 03:09Z (20 characters, `main` @ 30a5c50 confirmed on the PC). PR #21 works live: all 20 sold junk at Ditto, 10 restocked cakes, 5 deaths were seen and the characters revived in Argent. But 6 minutes in, 10 of 20 stood at Ditto's spot at 100% HP "resting until 88% (now 55%)": the rest rule used min(HP, SP), and SP regenerates far more slowly (Bot2Cleric: 55% -> 56% in 5 minutes).
- **What changes (`topbots/mind.py`):** SP counts toward resting only below 15% (`SP_REST_BELOW`); a rested character needs HP at its own target and SP at 40% at most (`SP_RESTED_AT`); a rest that lasts 180 s with HP above the sit-down line ends, and SP is ignored for resting for 5 minutes after that (no sit-stand ping-pong). Invite acceptance uses the same rule.
- **Tests:** `test_mind.RestingDoesNotIdle` (full HP + 55% SP hunts; 5% SP rests; low HP rests; a dragging rest ends). Every module passes.
- **Risks:** a caster at low SP hunts with basic attacks only until SP returns. HP rules are unchanged.

## Review checklist (filled in by the reviewer)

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
