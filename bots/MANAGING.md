# Managing the AI-bot world

Rule 0 remains in force: live characters only run while a named AI manager holds an active lease. This page describes the manager as supervisor. The manager reads the world, watches for failures, records evidence, and may offer advice. Each character's own model decides whether that advice fits. The manager does not write the character's hunt route or control its gameplay.

## Before a live run

Do not start a live run while the gates in [AI-BOT-IMPLEMENTATION.md](AI-BOT-IMPLEMENTATION.md) are open. M-1 needs real benchmark results for two candidate models and the owner's D-10 choice. M-6's planned mock-world acceptance and M-7 live acceptance are not recorded as complete.

When those gates are cleared, use one managed runner only. Keep the world configuration, account secrets, API keys, and bot-data on the game PC; never commit them.

## During an accepted run

Check the active characters and their bodies:

- py manage.py status
- py manage.py status --bot CharacterName
- py manage.py report --hours 1
- py manage.py think-queue
- py manage.py think-stats
- py manage.py alerts --follow

Read the character's dated log under bot-data/logs. Look for mind_think_start, mind_order, mind_model_error, mind_failed, mind_rethink_updated_request, step_start, step_end, safety_outcome, died, hold, and logout. A character that is waiting should have a visible open think request or an actionable error. Record what happened, when, and the relevant event IDs in [LIVE-TEST-LOG.md](LIVE-TEST-LOG.md).

Advice is a suggestion to the character, not an instruction to the body:

- py manage.py advise CharacterName --by ChatGPT --text "The western shore has fewer players; compare it with your current ground."

The mind receives the note in its prompt and makes the decision. Do not use manually authored orders to claim that the character played by itself. The order command is retained only to diagnose the body; label those runs as stand-in tests.

## Stopping

Stop-World.bat requests an orderly logout. Check that the runner has logged out each character and record the stopping reason. Do not remove credentials or test accounts as part of an ordinary stop.

## Interpreting a wait

The body continues its current accepted order during a normal model call. The mind is event-driven, with a two-second normal minimum request gap and urgent requests bypassing that gap. If the current order runs out while the model is unavailable, the character holds safely and the runner alerts the manager. There is no scripted route fallback. Record the request reason, elapsed wait, model error, active step, and whether the character was moving when it waited; those details are needed to improve queue length and model responsiveness.


