# AI-bot implementation and handoff

This page tracks the model-backed candidate derived from Claude's plan in PR #4 and the order executor in PR #5. The governing concept is simple: the model is the player. Each character's mind observes its own character and chooses its own goals and actions. The runner is a body: it validates, moves, fights, follows accepted actions, enforces explicit safety rules, and returns measured outcomes. There is no scripted gameplay chooser or party leader in the model-backed path.

## Current branch and scope

This candidate is proposed on `chatgpt/continuous-ai-candidate` as `run_ai_world.py` and
its supporting `topbots` modules. It is not yet the default runner:
`run_world.py` and `Start-World.bat` have not been replaced or redirected. The current
adapter fixes and `run_party.py` remain in place and are reused by the candidate. PR #4,
`claude/ai-bot-plan-and-guide`, remains the design reference; PR #5,
`claude/wp-2-orders-executor`, remains the body reference. Neither pull request was merged
by this work. See [the readiness checklist](AI-BOT-READINESS.md) for the current gates.

The implemented path has a provider interface for Ollama, OpenAI, Anthropic and a FakeModel used only by offline tests; one independent prompt and memory stream per character; a grounded brief; validated, all-or-nothing model orders; asynchronous model calls; event-driven thought requests; response refresh when new events arrive during inference; no scripted fallback; outcome reflection; measured per-ground numbers; and a manager view/advice route. The body remains a finite action executor, because movement and protocol packets must be carried out by code. The proposal and review checklist are in [the agreement record](../agreements/chatgpt-continuous-ai-candidate.md).

## Milestones

| Milestone | Status | Evidence and remaining work |
|---|---|---|
| M-1 Provider and benchmark | Partial | Provider-neutral interface and 26 frozen behavioral scenarios exist. Run at least two provider/model candidates, compare valid-order rate, scenario score, and p50/p95 latency, then record the owner's D-10 choice. No candidate benchmark has been run here. |
| M-2 Identity and persistent memory | Partial | Identity seeds, memories, lessons and measured numbers persist per character. The planned owner review of identities and live persistence check remain; the seeds are not presented as a model choosing actions. |
| M-3 Game knowledge | Partial | Prompt grounding includes server-derived skills, books, chests, class promotions, current bag/gear and hunting grounds when available, plus cited guide notes. Shop knowledge and completeness of all game facts still need review against the installed server. |
| M-4 Mind decisions and safe delivery | Implemented for offline path | The model creates the complete order; validation rejects invalid output and retries with corrections. After retries fail, it holds and alerts. No model output means no new gameplay choice. |
| M-5 Learning from outcomes | Implemented for offline path | Step metrics, expectation checks, death and safety events feed reflection. The mind may add memories/lessons; lesson confidence is not increased just because an order cites it. |
| M-6 Scheduler and mock run | Partial | Per-character asynchronous scheduling, stale-connection and stale-request protection, retry behavior, FakeModel tests, and a three-character scheduler test are present. The planned three-character, 15-minute mock-world acceptance still needs run and review. |
| M-7 Live acceptance | Not accepted | Requires the accepted provider/model, 5 characters, 2 hours, monitored logs, and owner/Claude/ChatGPT review. A 2026-12-01 single-character run used the installed legacy runner with its mind disabled; ChatGPT supplied three orders externally. It ended cleanly but is not a model-backed or continuous-mind run. |
| M-8 Communication and social response | Deferred | Complete only after M-7. |
| M-9 Independent play schedules | Deferred | Complete only after M-7. |

“Implemented for offline path” means code and tests exist; it is not a claim that the feature passed live acceptance.

## Responsiveness and continuity

The normal minimum gap between thought requests is two seconds; priority-one safety/death/failure requests bypass it. Calls run off the game-loop thread. A character continues its current accepted order while the model thinks. If a new event arrives during a call, the pending answer is discarded and the character receives an updated prompt before that order is applied. Disconnect/reconnect or executor replacement also invalidates late answers. An import-boundary test confirms that the candidate runner does not load the legacy scripted Mind, LiveCharacter, party chooser, or Llama planner. The candidate remains separate from the current runner, and its live compatibility and behavior are unproven.

An AI mind cannot literally think every millisecond through a text-completion API. The current build is event-driven, not a constant one-call-per-second loop. Its measured response speed depends on the chosen provider and model; M-1 is where that is measured. If a queue ends while the model is unavailable, the character holds safely and alerts the manager instead of fabricating a choice. M-7 must show whether current queue sizing and model latency let each character keep playing smoothly.

## Benchmark

The benchmark is described in [MIND-BENCHMARK.md](MIND-BENCHMARK.md), with 26 cases in tests/mind_cases.json. It invokes only the configured model endpoint and local validators; it never logs into the game or moves a character. Benchmark output must include two candidates before D-10 is decided. Do not fill results with estimates.

## Review and acceptance sequence

1. Claude reviews this branch against PR #4 and PR #5 and resolves design and implementation issues.
2. Run the offline suite and the 26-case model benchmark for two candidate models; record exact model IDs and measured scores/latency.
3. The owner selects a provider/model after reviewing those results (D-10).
4. After review/merge agreement, prepare a five-character mock run, then the M-7 live acceptance run under Rule 0. Keep the detailed logs in LIVE-TEST-LOG.md.
5. Only after M-7 is accepted, build M-8 and M-9.

## Verification in this checkout

- Candidate syntax compilation with Python 3.11: passed.
- Candidate focused offline tests: 54 passed across `test_ai_mind.py` (23), `test_orders.py`
  (17), `test_executor.py` (9), `test_mind_benchmark.py` (2), and
  `test_ai_world_import_boundary.py` (3).
- Full bot suite on this clean review branch, based on GitHub `main` at `b139a03`: 198
  passed, 1 skipped (`py -3.11 -m unittest discover -s tests`).
- Repository check: passed (`py -3.11 tools/check_repo.py`).
- The earlier isolated review copy recorded 170 tests passed and 1 skipped; that result was
  not a full-repository run and is not counted as verification of this integration.
- `git diff --check`: passed after final docs review.
- Model benchmark, three-character mock-world acceptance, and live game/server/bots: not
  run.
