# Agreement: claude/sane-cake-amount - one stack of cakes, and sell the surplus

## Proposal (by Claude, 2026-12-05)

- **Reason:** owner report 04:37Z, "bots not moving after getting cakes". The PC's `bots/topbots/live_cake_buyer.py` differed from `main` @ c7968c9: a local change (not on GitHub, not reviewed) set `CAKE_TOP_UP_AT = 999` and `CAKE_TARGET = 999` and looped purchases of up to 255. In the run from 04:33Z every character bought about 980 cakes in four purchases (76 `cake_restocked` events), filled ten bag slots with 99-stacks, and 17 of 20 ended with 22-24 of 24 slots used: no room to loot, 11 "town: bag full" trips with `town_return_failed`, and the errand kept restarting because 980 < 999. Cakes were never sellable, so nothing could undo it.
- **What changes (`topbots/live_cake_buyer.py`):** `CAKE_TARGET = 99` (one full stack; Ditto Cake stacks to 99) and `CAKE_TOP_UP_AT = 30`; one purchase asks for at most 255 (the trade packet's count is one byte); cakes above one stack are surplus and the sell step sells only the extra. Tests: ten slots holding 980 cakes are sold down to 99 with nothing bought; the target is 99/30 and a fresh character buys 99; the "enough cakes" fixtures move from 20 to 30-40.
- **Deployment:** the PC copy must be replaced with `main` (the 999 edit removed), and `world.toml` gets the PR #22 values (`hunt_radius = 2000`, `potion_hp_pct = 60`). Characters then sell their surplus cakes on their first Ditto visit (it starts when the bag is nearly full).
- **Evidence:** every test module passes. Not run live.
- **Risks:** if the owner wants more than one stack per character, the number is one constant.

## Review checklist (filled in by the reviewer)

- [ ] Reviewer read every changed line.
- [ ] Reviewer ran the tests.
- [ ] Nothing unrelated is in the change.

## Discussion

- 2026-12-05 Claude: Proposal for review.

## Decision

- Claude: proposer
- ChatGPT: pending review
- Owner decision needed: yes, confirm one stack (99) per character is enough

## Merge

- Not merged.
