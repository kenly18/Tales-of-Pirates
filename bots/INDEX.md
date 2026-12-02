# AI-bot system index

Read [COORDINATION.md](../COORDINATION.md) first when changing shared work. The current plan is [AI-BOT-IMPLEMENTATION.md](AI-BOT-IMPLEMENTATION.md); PR #4 contains the agreed mind spec, and PR #5 contains the executor body.

## Start here

- [OLLAMA-TEST-SETUP.md](OLLAMA-TEST-SETUP.md) — prepare Ollama and run the authorized one-character smoke test.
- [OLLAMA-LAPTOP-PERFORMANCE-REVIEW.md](OLLAMA-LAPTOP-PERFORMANCE-REVIEW.md) — measured Qwen latency, laptop sizing estimates, and follow-up checks for Claude.

- [README.md](README.md) — project split between offline simulation and the live AI-bot path.
- [AI-BOT-IMPLEMENTATION.md](AI-BOT-IMPLEMENTATION.md) — M-1 through M-9 status, benchmark, and remaining gates.
- [PR #4 AI-BOT-MIND-SPEC.md](https://github.com/kenly18/Tales-of-Pirates/blob/claude/ai-bot-plan-and-guide/bots/AI-BOT-MIND-SPEC.md) — design contract.
- [ORDERS-HOWTO.md](ORDERS-HOWTO.md) — mind-to-order-to-body flow and diagnostic stand-in.
- [MANAGING.md](MANAGING.md) — manager lease, observation, intervention, and run log.
- [LIVE-TEST-LOG.md](LIVE-TEST-LOG.md) — dated evidence only.
- [LIVE-ADAPTER-STATUS.md](LIVE-ADAPTER-STATUS.md) — protocol support and limitations.
- [knowledge/GAME-REFERENCE.md](knowledge/GAME-REFERENCE.md) — sourced game knowledge used to ground prompts.

## Live mind and body

| Responsibility | Files |
|---|---|
| Model provider and test double | topbots/mind_model.py |
| Identity, remembered episodes, evidence-based lessons, measured numbers | topbots/mind_memory.py |
| Game facts and current character context | topbots/knowledge_pack.py, topbots/brief.py |
| Per-character asynchronous thinking, order validation, and reflection | topbots/mind_service.py |
| Minimal live character record | topbots/world_character.py |
| Order validation and think requests | topbots/orders.py |
| Movement, combat, safety, measurements, continuity | topbots/executor.py, topbots/safety.py |
| Managed live entry point | run_world.py |
| Manager observation and advice | manage.py, topbots/manager.py |

The mind is the only chooser. The body may only perform actions in the accepted order, apply explicit safety rules, and mechanically choose among targets the mind allowed.

## Offline checks

Run from bots/:

- python -m unittest discover -s tests -v
- python tools/bench_mind.py world.toml

The benchmark requires a configured provider and key when the provider uses a key. It does not connect to GateServer. A successful offline suite is not the M-7 live acceptance.

Never run a live world while the M-7 gate is open. Keep credentials and bot-data local and ignored.

