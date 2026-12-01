# Tales of Pirates AI-bot system

This project has two distinct parts: an offline simulator with rule-driven agents, and the live AI-bot path under development. The live path is documented in [AI-BOT-IMPLEMENTATION.md](AI-BOT-IMPLEMENTATION.md). Its central rule is that each character's model makes the gameplay decisions. The body validates those decisions, performs the requested game actions, and reports measured results. It does not choose a monster, route, class, skill, break, or party on the character's behalf.

## First Ollama smoke test

See [OLLAMA-TEST-SETUP.md](OLLAMA-TEST-SETUP.md) for the Windows install, private one-character profile, safe launcher, clean stop, and evidence review. The starter launcher does not enable or create a five-character live acceptance run.

## Current live AI-bot status

The model-backed path is implemented through the first development milestones, but it is not accepted for live play yet. The provider benchmark and owner model choice are open. The five-character, two-hour live acceptance run has not happened. Do not treat the older simulator results or prior manual-order sessions as evidence that the AI-bot passed that gate.

Read these before any live run:

- [AI-BOT-IMPLEMENTATION.md](AI-BOT-IMPLEMENTATION.md) — milestone status, open decisions, and live gate.
- [PR #4 AI-BOT-MIND-SPEC.md](https://github.com/kenly18/Tales-of-Pirates/blob/claude/ai-bot-plan-and-guide/bots/AI-BOT-MIND-SPEC.md) — the design contract.
- [MANAGING.md](MANAGING.md) — manager supervision and incident recording.
- [LIVE-ADAPTER-STATUS.md](LIVE-ADAPTER-STATUS.md) — verified protocol capabilities and limits.
- [LIVE-TEST-LOG.md](LIVE-TEST-LOG.md) — observed live evidence, with dates.
- [ORDERS-HOWTO.md](ORDERS-HOWTO.md) — how the model and validated executor interact.

PR #5 supplies the executor and safety body. This implementation work is stacked on that branch for Claude's review; it is not merged into main.

## Offline simulator

The simulator is separate from live control. It runs quickly and does not connect to the game:

- python run_sim.py
- python run_sim.py --minutes 180 --seed 4
- python -m unittest discover -s tests -v

Its rule-based agents, personalities, groups, and optional planning model are useful for experiments. They do not control live characters and do not stand in for each character's live AI mind.

## Live path, when acceptance gates are cleared

Use run_world.py with one [[bot]] entry per account and character. Set the local resource directory and select the model provider only after the two-model benchmark and owner decision in M-1. Keep account passwords and provider keys in local ignored files. The mind can be configured for Ollama, OpenAI, or Anthropic, but provider support in code is not a benchmark or an endorsement.

The runner currently requests a mind decision at login, when a queue is nearly exhausted, after a configured think-again interval, on level-up, safety/step failures, and new manager advice. Urgent requests bypass the short normal think gap. The model call is asynchronous; the current order continues while it thinks. If the model is unavailable, the runner reports the problem and never substitutes the old scripted chooser.

A manual order can still be written for body-only diagnostics when mind.enabled is false. That is stand-in mode, not an AI-bot session. With mind.enabled true, the manager gives advice but does not play each character.

## Privacy and credentials

Keep bot account credentials, API keys, and generated bot data out of GitHub. The repository ignores local credential files and runtime data. Never paste a key into world.toml or a commit.


