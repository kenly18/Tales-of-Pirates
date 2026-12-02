# Ollama readiness and first AI test

This guide prepares the model-owned live runner in PR #6 for a controlled local test. The Ollama model is the runtime mind for each character. Codex in this chat is not a background process and does not continue choosing actions after the conversation pauses.

## What the first test proves

The launcher runs **one existing character for 15 minutes**. It checks the local model, credentials file shape, game resources, GateServer, and manager lease; then it starts the model-owned `run_world.py` path. It does not create accounts or start the game server/client. This is a connectivity and behavior smoke test, not the five-character/two-hour M-7 acceptance.

The runtime asks the model for decisions when the character needs an order or a fresh decision. The body continues the accepted order while the model thinks. If the mind is unavailable, it reports the problem and has no scripted chooser fallback.

## Install Ollama

1. Install Ollama for Windows from [ollama.com/download/windows](https://ollama.com/download/windows).
2. Open Ollama and, in PowerShell, download the starter model:

   ```powershell
   ollama pull qwen3.5:4b
   ollama show qwen3.5:4b
   ```

3. Keep Ollama running locally. The example uses `http://127.0.0.1:11434`. Qwen 3.5 4B is the first smoke-test candidate because it is already installed locally; record model quality and latency before treating it as the project's final choice (M-1 / D-10).

The current PC runs Qwen on CPU. In the latest one-character run, a compact decision used
about 556 prompt tokens and took about 63 seconds. While the model thinks, the character keeps
carrying out its last accepted order. This local setup is not a per-second mind; review the
live measurements in `LIVE-TEST-LOG.md` before choosing larger live tests.

## Prepare a private one-character profile

1. Copy `world.ollama-smoke.example.toml` to `world.ollama-smoke.toml` in this folder. The private filename is ignored by Git.
2. Set `server.resource_dir` to the local GameServer `resource` folder and confirm `server.host` and `server.port` match GateServer.
3. Put one already-created account and its existing character in the single `[[bot]]` entry. Do not put passwords in this file.
4. Keep the local `bot-accounts.toml` alongside it. The launcher checks that the account is present there without printing or copying the password.
5. Confirm the server is already running and that the account can log in normally with the game client.

The local Bot4Leader profile writes memory, state, decisions, and logs to `bot-data-ollama-bot4leader-20261201/`, separate from the legacy party profiles and previous run data.

## Start and stop

Double-click `Start-AI-Test.bat` or `Start-Bots.bat`. The launcher refuses to run a multi-character profile and refuses stand-in mode. It checks for Python 3.11+, the exact Ollama model, account-secret coverage, resources, and a reachable GateServer before starting. It creates a one-hour manager lease for this user-started smoke run and removes it when the runner exits.

Use `Stop-AI-Test.bat` or `Stop-World.bat` to request a clean logout. The stop file is scoped to this test's data directory. Keep the runner window open until it reports that it stopped and checked out. If you close the window manually, the manager lease expires after one hour.

## Review evidence

After the test, inspect:

- `bot-data-ollama-bot4leader-20261201/logs/` — dated per-character event and decision records.
- `bot-data-ollama-bot4leader-20261201/state/` — last observed character and world state.
- `bot-data-ollama-bot4leader-20261201/minds/` — the character's local identity, memories, and lessons.

Before interpreting the run, compare requested orders with measured movement, attacks, skill use, healing, level progress, disconnects, and decision latency. Save a dated summary to `LIVE-TEST-LOG.md` only after observing the files; do not claim success from startup alone.

## Gameplay scope of this first test

The current order contract allows `travel`, `hunt`, `rest`, `return_town`, `use_item`, `party`, `say`, and `idle`. The mind may receive server-derived skill-book and class-promotion facts, but the live body does not yet implement NPC `talk`, `buy`, `sell`, point spending, or equipping as model-issued orders. Those actions are explicitly listed as later work in the order validator.

That means an existing level-9 character cannot yet complete Peter's class dialogue or shop for Jimberry's books in this build. Use the first smoke to verify AI login, observations, safe model orders, movement/combat, event response, memory, and clean stop. Do not count it as class-progression or shop acceptance.

## Benchmark and remaining gates

The offline mind benchmark does not connect to the game or move a character. Run it after Ollama is installed and the private profile has the model settings:

```powershell
py -3 tools/bench_mind.py world.ollama-smoke.toml --output bot-data-ollama-bot4leader-20261201/benchmark-qwen3.5-4b.md
```

M-1 still requires benchmark results for at least two candidate models and the owner's D-10 choice. M-6's three-character mock acceptance and M-7's five-character/two-hour live acceptance remain separate gates. This single-character Bot4Leader smoke is the explicitly authorized initial live check; it does not close those gates or authorize scaling up. Do not run the five-character live acceptance until the documented review gates and owner model choice are complete.

## Troubleshooting

- `ollama show` cannot connect: open the Ollama Windows app, then retry.
- Model missing: run `ollama pull qwen3.5:4b`.
- Resource or port check fails: start the existing server and correct the private TOML path/port.
- Password check fails: correct only the local `bot-accounts.toml`; never add credentials to Git.
- A character stops choosing: read `alerts.jsonl`, its dated mind log, and `think-stats`; do not replace the mind with a route script.
