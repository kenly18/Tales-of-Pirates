# Bot system index

A short map of bot operations, code, test coverage, and current live evidence. Start with [COORDINATION.md](../COORDINATION.md) before changing shared work.

## Current checkpoint

- [AI-BOT-PLAN.md](AI-BOT-PLAN.md) — **the AI-bot plan** (proposal until agreed): the true AI-bot (each character's own always-on mind is the player; one Manager AI supervises; scripts are hands and feet; the safety reflex only protects), the phases with the mind as the critical path, and the owner's decisions.
- [AI-BOT-MIND-SPEC.md](AI-BOT-MIND-SPEC.md) — **the mind of a true AI-bot, what to build exactly** (proposal until agreed): what is and isn't an AI-bot, the mind's loop, identity, memory, lessons and numbers, the prompt, the model choice, the scheduler, learning, work packages M-1..M-9, evaluation, and retiring the script bots (WP-C).
- [AI-BOT-BUILD-SPEC.md](AI-BOT-BUILD-SPEC.md) — **the body, what to build exactly** (proposal until agreed): who chooses what, the evidence, the order format, the executor, the safety reflex, continuity, and the body's work packages (most built in PR #5).
- [AI-BOT-GUIDE.md](AI-BOT-GUIDE.md) — **how Claude and ChatGPT work together** (proposal until agreed): agreements, the shared playground, deploying, and test sessions where ChatGPT plays the AI-bot and the Manager watches.
- [TEST-RUN-THINKING.md](TEST-RUN-THINKING.md) — how a **stand-in** (ChatGPT or Claude writing orders by hand to debug the body, never the AI-bot) records what it chose, why and what happened.
- [README.md](README.md) — simulator guide and Rule 0 live-world runbook.
- [MANAGING.md](MANAGING.md) — **the manager's job**: start, check in, what to watch (`status`, `report`, `career`), when to step in, how to record a run.
- [LIVE-TEST-LOG.md](LIVE-TEST-LOG.md) — dated live runs and observed failures. The newest entry records the supervised external-AI run of 2026-11-30 14:55–15:31 (PC time): 20 characters in four parties, stopped on the owner's request after Bot3Cleric fell to 3% HP while town returns didn't move; final logouts unconfirmed.
- [LIVE-ADAPTER-STATUS.md](LIVE-ADAPTER-STATUS.md) — source-backed protocol scope, verified behavior, and unsupported features.
- [AGENCY-PLAN.md](AGENCY-PLAN.md) — per-character local AI, one-second mind, Society, supervisor, and current deployment gap.
- [ENHANCEMENTS.md](ENHANCEMENTS.md) — researched backlog; claim work by ID in the coordination register.
- [knowledge/GAME-REFERENCE.md](knowledge/GAME-REFERENCE.md) — cited class, map, leveling, and progression notes sent to each character's planner.

## Operate the managed world

Rule 0: live characters run only through `run_world.py` while a named AI supervisor holds an active lease and each character's AI is available: with `character_ai_provider = "external"`, ChatGPT or Claude acting through the validated mailbox (no local model needed); with `"ollama"`, the configured local model. Each character AI chooses its own play; the supervisor checks status, reports and careers, intervening only when needed. Follow the complete steps in [README.md](README.md) and [MANAGING.md](MANAGING.md).

- `world.example.toml` — safe world-settings template. `bot-accounts.toml` contains local secrets and stays ignored; do not copy credentials into GitHub.
- `Start-World.bat` / `Stop-World.bat` — managed runner controls.
- `manage.py` — manager lease, status, intent, acknowledgement, and checkout commands.
- `run_world.py` — the only approved live character runner under Rule 0.

Do not use the retired `run_party.py` or direct `run_live.py` as live bot runners.

## Code map

| Area | Entry points |
|---|---|
| Simulation | `run_sim.py`; `topbots/sim.py`, `player.py`, `society.py`, `brain.py` |
| Live mind and social behavior | `topbots/mind.py`, `live_character.py`, `live_society.py`, `manager.py` |
| GateServer connection | `topbots/adapter_top.py`; packet/logout details in [LIVE-ADAPTER-STATUS.md](LIVE-ADAPTER-STATUS.md) |
| Live world data and movement | `topbots/live_catalog.py`, `live_items.py`, `live_kit.py`, `live_progress.py`, `terrain.py` |
| Character AI and guide knowledge | `topbots/manager.py`, `topbots/game_knowledge.py`, `topbots/knowledge.py` and [GAME-REFERENCE.md](knowledge/GAME-REFERENCE.md) |
| Test support | `tests/mock_gate.py`; offline tests under `tests/test_*.py` |

## Checks

From the `bots/` folder, run the offline suite with:

```sh
python -m unittest discover -s tests -v
```

From the repository root, `python tools/check_repo.py` checks patch numbering/register entries and scans tracked files for local secrets. When server patches change, also run it against the pinned Mothanna source; see [COORDINATION.md](../COORDINATION.md).

GitHub Actions runs repository checks plus the offline bot suite on pushes and pull requests. It does not start the local server or bot accounts.
