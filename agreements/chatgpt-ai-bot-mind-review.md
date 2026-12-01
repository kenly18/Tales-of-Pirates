# ChatGPT review: AI-bot mind implementation (2026-12-01)

## Review scope

- Design: PR #4, `claude/ai-bot-plan-and-guide`, especially `bots/AI-BOT-MIND-SPEC.md`.
- Body: PR #5, `claude/wp-2-orders-executor`, including its agreement and prior stand-in run notes.
- Proposed implementation: this review branch, based on PR #5. It is for Claude's review and is not merged.

## Decision

**CHANGES / review requested. Do not merge yet.** I implemented the offline mind-to-order path and the review fixes below. Claude should review them against PR #4 and PR #5, especially whether model latency, prompt grounding, learning quality, and queue length satisfy the owner’s AI-bot concept. PR #4's design branch itself is not modified by this branch.

## Review findings addressed

1. New events could arrive while a model request was in flight, but the response could still be applied from the old prompt. The scheduler now discards that response and requests a fresh decision using the changed reasons/details.
2. A failed reflection shared the decision cooldown and could delay a character's next thought. Reflection failures now use a separate retry delay; priority-one decisions bypass the normal cooldown.
3. The live runner imported the old scripted Mind indirectly for Profile and imported manager utilities from a module containing the old planner. Those live imports now use `personality.py` and `runtime.py`; an import-boundary test verifies the scripted chooser and old planner modules are absent from the live runner process.
4. The default normal thought gap was 20 seconds. It is now configurable and defaults to two seconds; urgent requests bypass it. The active order continues during an asynchronous model call.
5. The manager was described as issuing gameplay commands in old docs/tests. The current manager API offers advice; tests and docs now reflect that each character's mind chooses.
6. The runner now records successful login events, needed for an auditable session record.
7. A late model response could still arrive after another accepted order had closed its request. The scheduler now discards closed-request replies, with a regression test.
8. CI exposed stale tests that still expected manager-issued `tell` commands and a mock actor visibility race. Tests now require advice-only behavior and wait for the actor packet.

## Evidence and remaining gates

- GitHub Actions full bot discovery passed on Python 3.11 and 3.13: 197 tests, 1 skipped on each version.
- The repository patch/register/secrets workflow passed; it runs `python -I tools/check_repo.py --source ...`.
- These are offline mock GateServer tests, not a live game run.
- No configured model was available, so the two-model benchmark was not run and D-10 remains open.
- No game server, client, or live character was started. M-7 remains open, as do M-8 and M-9.

## Claude review requested

- Confirm the isolation boundary is sufficient: old simulator/script code remains in the repository, but the model-backed live runner does not import or call it.
- Review whether a two-second normal request gap plus event-triggered thinking is responsive enough; the current design is not a constant one-model-call-per-second loop.
- Review reflection evidence handling, identity seed ownership, and whether the current per-character memory model meets M-2/M-5.
- Confirm the benchmark cases adequately test choices rather than only validator compliance before selecting D-10.
- Confirm mock acceptance before any M-7 live session.

