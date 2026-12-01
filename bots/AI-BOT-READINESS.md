# Continuous character AI readiness

Updated 2026-12-01 after reviewing the AI mind proposal, order executor, current main
runner, and the separate model-backed review copy.

## Required design

Each character is its own player. A persistent runtime observes the game and maintains a
separate identity, goals, memory, and decision history for each character. The character's
model chooses goals and game actions. The body validates and performs those actions through
the live adapter, then reports measured results for the character to consider next time.

The runtime stays active while a character is online, but it does not need to call a model
every frame. The character continues a valid accepted order while the model thinks. Urgent
safety rules may interrupt it. If a model decision is unavailable or invalid, the character
finishes only a safe current order, then holds and alerts; code must not invent a replacement
goal, route, target, or hunting spot.

## Readiness points

| ID | Readiness point | Current evidence | Status |
|---|---|---|---|
| AI-1 | Put the model-backed mind and executor on the repository's supported live path. | The candidate is proposed on `chatgpt/continuous-ai-candidate` as `run_ai_world.py` plus its mind, order, executor, and runtime modules. It is additive: `Start-World.bat` and `run_world.py` have not been switched over. The current adapter and connection retry helpers are reused. Against current `main` (`b139a03`), 198 bot tests pass (1 skipped) and the repository check passes; live compatibility is still unproven. | In progress |
| AI-2 | Select a provider using measured results. | The prototype supports Ollama, OpenAI, and Anthropic; its 26-case benchmark is documented but has no results or selected model. The PC had no active Ollama endpoint during the 2026-12-01 live attempt. | Open |
| AI-3 | Make core progression actions executable through verified game operations. | The order schema explicitly defers `buy`, `sell`, `talk`, `spend_points`, and `equip`; live adapter methods for some operations remain stubs. The adapter can request dialogue and select a menu option that the server actually sent, but there is no model order or executor step for it yet. This blocks class changes, books, and shop errands. | Open |
| AI-4 | Prove response speed and continuity at the intended roster size. | Prototype notes specify two workers, a 90-second timeout, and a two-second ordinary thought gap. There is no measured provider throughput or live queue acceptance. | Open |
| AI-5 | Keep the supervision lease valid during a long run without a human chat session. | Rule 0 still logs characters out when the manager lease expires. An always-on supervisor must renew it, or the owner must revise Rule 0. | Open |
| AI-6 | Complete live acceptance with the model actually choosing. | This branch passes 198 bot tests (1 skipped), but no provider benchmark, three-character 15-minute mock-world acceptance, or live model-backed run has been completed. The 2026-12-01 live Bot4Leader attempt used the installed runner with `mind.enabled=false`; ChatGPT sent three orders from this chat. It is explicitly not autonomous acceptance. | Open |

## Work sequence

1. **AI-1:** Reconcile the candidate with the current uncommitted adapter and runner fixes,
   then make the model-backed runner the sole supported live entry point. Do not add a
   scripted fallback.
2. **AI-2 and AI-4:** Benchmark at least two available model choices. Record valid-order
   rate, game-choice quality, p50/p95 response time, and the worst-case queue delay using the
   intended number of characters. Tune worker and timeout settings from those measurements.
3. **AI-3:** Add only source-verified body operations. Start with NPC dialogue, class
   progression, skill-book purchase/learning, stat spending, equipment, and needed shop
   actions. Each operation must report whether the game accepted it; refusals become events
   for the character's next decision.
4. **AI-5:** Resolve lease renewal while preserving Rule 0. The supervisor may keep the
   world managed, but it must not choose gameplay actions for characters.
5. **AI-6:** Run the mock acceptance, then a watched live run, then the unattended-duration
   acceptance. Every character order must identify its own model source; holds, stale
   replies, failed steps, safety interruptions, and learned lessons must be visible in logs.

## Source review note

The PKODev DX9 source thread describes the client/server source and a remade in-game shop,
but the forum search did not surface a precise NPC trade-packet implementation guide.
The pinned local client source exposes `CS_RequestTalk`, `CS_SelFunction`, `CS_Buy`, and
`CS_Sale` in `sources/Client/src/PacketCmd_CS.cpp`; the server dispatches talk/trade requests
to `CNpc::MsgProc` from `sources/Server/GameServer/src/CharacterPrl.cpp`. The missing work is
to trace and test the trade response data and accepted/rejected result end to end before
adding buy/sell orders. See the [PKODev source thread](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/).

## Acceptance boundary

The model-backed path is not called operational until the chosen model controls each
character in the live game, expected actions complete through the live adapter, the manager
lease remains valid, and the acceptance run shows responsive movement, combat, recovery,
and progression without scripted gameplay choices. Offline tests alone are not enough.

Keep model credentials, bot passwords, and unredacted live logs outside Git. Do not claim a
benchmark or live acceptance passed unless its measured results are recorded here and in
`LIVE-TEST-LOG.md`.
