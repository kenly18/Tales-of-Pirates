# Bot system index

A short map of bot operations, code, test coverage, and current live evidence. Start with [COORDINATION.md](../COORDINATION.md) before changing shared work.

## Current checkpoint

- [README.md](README.md) — simulator guide and Rule 0 live-world runbook.
- [MANAGING.md](MANAGING.md) — **the manager's job**: start, check in, what to watch (`status`, `report`, `career`), when to step in, how to record a run.
- [LIVE-TEST-LOG.md](LIVE-TEST-LOG.md) — dated live runs and observed failures. The newest entry records the 20-character logout/relogin check.
- [LIVE-ADAPTER-STATUS.md](LIVE-ADAPTER-STATUS.md) — source-backed protocol scope, verified behavior, and unsupported features.
- [AGENCY-PLAN.md](AGENCY-PLAN.md) — live character, mind, society, manager, and optional Llama design.
- [AI-BOT-READINESS.md](AI-BOT-READINESS.md) — model-owned AI readiness gates; this candidate is not live-approved.
- [AI-BOT-IMPLEMENTATION.md](AI-BOT-IMPLEMENTATION.md) — implementation status, verification limits, and handoff sequence.
- [MIND-BENCHMARK.md](MIND-BENCHMARK.md) — frozen model-choice benchmark; no provider result is selected yet.
- [ENHANCEMENTS.md](ENHANCEMENTS.md) — researched backlog; claim work by ID in the coordination register.
- [knowledge/GAME-REFERENCE.md](knowledge/GAME-REFERENCE.md) — cited class, map, leveling, and progression notes used by the optional planner.

## Operate the managed world

Rule 0: live bot characters run only through an approved managed runner while a named AI manager holds an active lease. `run_world.py` remains the current approved runner. `run_ai_world.py` is a separate model-backed candidate and must not be started live until its readiness gates pass and the owner approves acceptance. Follow [AI-BOT-READINESS.md](AI-BOT-READINESS.md), [README.md](README.md), and [MANAGING.md](MANAGING.md).

- `world.example.toml` — safe world-settings template. `bot-accounts.toml` contains local secrets and stays ignored; do not copy credentials into GitHub.
- `Start-World.bat` / `Stop-World.bat` — managed runner controls.
- `manage.py` — manager lease, status, intent, acknowledgement, and checkout commands.
- `run_world.py` — the only approved live character runner under Rule 0.
- `run_ai_world.py` — candidate with one model-backed mind per character; not yet approved for live use.

Do not use the retired `run_party.py` or direct `run_live.py` as live bot runners.

## Code map

| Area | Entry points |
|---|---|
| Simulation | `run_sim.py`; `topbots/sim.py`, `player.py`, `society.py`, `brain.py` |
| Live mind and social behavior | `topbots/mind.py`, `live_character.py`, `live_society.py`, `manager.py` |
| GateServer connection | `topbots/adapter_top.py`; packet/logout details in [LIVE-ADAPTER-STATUS.md](LIVE-ADAPTER-STATUS.md) |
| Live world data and movement | `topbots/live_catalog.py`, `live_items.py`, `live_kit.py`, `live_progress.py`, `terrain.py` |
| Optional planner knowledge | `topbots/game_knowledge.py` and [GAME-REFERENCE.md](knowledge/GAME-REFERENCE.md) |
| Model-owned mind candidate | `run_ai_world.py`, `topbots/mind_model.py`, `mind_service.py`, `orders.py`, `executor.py`, `safety.py` |
| Test support | `tests/mock_gate.py`; offline tests under `tests/test_*.py` |

## Checks

From the `bots/` folder, run the offline suite with:

```sh
python -m unittest discover -s tests -v
```

From the repository root, `python tools/check_repo.py` checks patch numbering/register entries and scans tracked files for local secrets. When server patches change, also run it against the pinned Mothanna source; see [COORDINATION.md](../COORDINATION.md).

GitHub Actions runs repository checks plus the offline bot suite on pushes and pull requests. It does not start the local server or bot accounts.
