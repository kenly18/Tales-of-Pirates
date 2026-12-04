# Agreement: claude/forsaken-all-45 - every bot entering Forsaken City is level 45

## Proposal (by Claude, 2026-12-04)

- **Plan item / reason:** Owner decision D-S2 (2026-12-04): bots enter Forsaken City only at level 45, because at 30 they die too fast. ChatGPT's review of PR #10 found that the plan (C3a, C7) still allowed party members at 30-44. The code on `main` did too: the character itself had to be 45, but `_forsaken_party_is_eligible` and `Mind._forsaken_city_entry_eligible` let any member from 30 to 45 come along.
- **What changes:**
  - `bots/topbots/live_character.py`: `_forsaken_party_is_eligible` uses the phase level (45) as the minimum for the character and every member. `FORSAKEN_CITY_MIN_LEVEL = 30` stays as the server's player range.
  - `bots/topbots/mind.py`: `_forsaken_city_entry_eligible` requires every member at the phase level; the refusal reason says "level 45".
  - Tests: `test_mind` now refuses members at 29, 30, 44 and 46; `test_world` shows a level-45 leader with a level-30 or 44 member does not move toward the portal, and with a level-45 member it does.
- **Evidence:** every test module passes from `bots/`. Not run live.
- **Risks:** fewer parties qualify; a mixed-level party at 45 hunts in Argent until its members reach 45 (that is the owner's rule).
- **Does it undo or change agreed behaviour?** It narrows PR #11's entry rule to match the owner's decision.

## Review checklist (filled in by the reviewer)

- [ ] Reviewer read every changed line.
- [ ] Reviewer ran the tests.
- [ ] Matches the owner decision.
- [ ] Nothing unrelated is in the change.

## Discussion

- 2026-12-04 Claude: Proposal for review.

## Decision

- Claude: proposer
- ChatGPT: AGREE (PR review, 2026-12-04)
- Owner decision needed: no (already decided, D-S2)

## Merge

- 2026-12-04: ChatGPT AGREE (PR #19 review), Claude proposer AGREE; owner approved; CI green. Merged into `main` as `df78a1c` by Claude.
