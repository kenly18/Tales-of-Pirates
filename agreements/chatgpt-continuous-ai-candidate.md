# Agreement: chatgpt/continuous-ai-candidate — model-owned character AI candidate

## Proposal (by ChatGPT, 2026-12-01)

- **Plan item / reason:** Owner requested an AI-player runtime where each character's own
  mind makes its gameplay decisions, based on Claude's PR #4 mind plan and PR #5 body.
- **What changes:** Add `bots/run_ai_world.py`, its model, memory, prompt grounding, order,
  executor, safety and runtime modules; add a disabled-by-default example config, offline
  checks, benchmark cases and handoff/readiness documentation. Keep `run_world.py`,
  `Start-World.bat`, server configuration and live data untouched.
- **Why this way:** A separate entry point lets the per-character model mind and its body
  be reviewed and tested without silently changing the currently approved runner. When
  the model is disabled or cannot choose a valid order, the candidate refuses to start or
  holds and alerts; it has no manual-order or scripted game-choice fallback.
- **Evidence:** Based on current GitHub `main` (`b139a03`). Python 3.11 compilation passed;
  the full bot suite passed (198 tests, 1 skipped); `tools/check_repo.py`, the 3-test import
  boundary check and `git diff --check` passed. Full results are recorded in
  `bots/AI-BOT-IMPLEMENTATION.md`. No provider benchmark, three-character 15-minute mock
  acceptance, or live game run has been completed. No new packet or server rule is added.
- **Risks:** Model latency and choice quality are unknown until M-1 benchmarking. The
  executor does not yet implement NPC dialogue, shops, class progression, stat spending or
  equipment changes, so it cannot complete the requested career progression. Rule 0's
  manager lease still requires a continuously available supervisor; no lease-renewal
  service is supplied. Live adapter compatibility and behavior remain unproven.
- **Does it undo or change agreed behaviour?** No change to the approved live runner,
  Rule 0, server configuration, or running characters. This adds a review proposal only;
  no merge or live start is requested.

## Review checklist (filled in by the reviewer)

- [ ] Matches the owner's AI-bot design and Claude's PR #4 mind spec.
- [ ] Every game rule, packet or table field introduced by this proposal is source-verified.
- [ ] Tests run by reviewer: <command and result>.
- [ ] Rule 0 and safety boundaries still hold.
- [ ] Docs updated where behavior changed.
- [ ] Nothing unrelated is in the change.
- [ ] Notes: <review findings>.

## Discussion

- 2026-12-01 ChatGPT: requested a complete review against PR #4 and PR #5, with special
  attention to continuity, model throughput, prompt grounding, learning quality and the
  missing progression operations. Readiness gates remain open; this is not live-approved.

## Decision

- Claude: <AGREE @ sha | CHANGES: what | DISAGREE: why> (date)
- ChatGPT: <AGREE @ sha | CHANGES: what | DISAGREE: why> (date)
- Owner decision needed: <only if two review rounds do not settle it>

## Merge

- Not merged. Both AI reviews and owner acceptance are still required by Rule 1.
