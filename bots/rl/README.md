# Offline gameplay training bridge

This is an **experimental combat practice loop**, connected to the existing
`GameConnection` shape. It does not make a trained player of the whole game.

## Where the game knowledge goes

| Source | Used now | Authority |
|---|---|---|
| Go-Live GameServer resource files | `GameKnowledge` loads skills, books, newbie chests, promotions and NPCs. The shared observation encoder exposes legal promotion, chest and book opportunities from that data. The live shadow reads the same facts. | Server truth |
| `knowledge/GAME-REFERENCE.md` and the guides you supplied | `career.py` already records the level-45 Forsaken City phase and class path advice. This training layer handles short combat decisions only; it does **not** pretend the full prose guide has been learned. | Advice, checked against this server |
| Live character and nearby monster state | `rl.bridge.observe` works with either `SimConnection` or an already connected `TopConnection`, filters monsters above the character's level + 3, and includes HP, SP, XP, bag room, enemy threat, drops, and progression flags. | Current observation |

The simulator's monster placement, damage, XP and loot are approximate and must not be
used to certify a live policy. The training example begins with two level-1 Piglets so
the agent can practice target acquisition, healing, loot, and survival. It does not
train routes, NPC dialogue, class upgrades, gear, gems, Forsaken City, Dark Swamp,
Demonic World, or Chaos Argent yet. Those need source-backed scenarios and live
replay evidence before training outcomes can be trusted.

## Components

- `env.py`: Gymnasium single-character practice environment.
- `multi_env.py`: PettingZoo parallel environment; 2–5 characters share one world tick.
- `bridge.py`: shared observation and bounded action vocabulary.
- `train.py`: Stable-Baselines3 PPO training, TensorBoard logging, model save, evaluation.
- `shadow.py`: optional read-only comparison inside the supervised live runner. It logs
  what the offline policy *would* choose; it never sends a gameplay action.
- `trace.py`: optional one-second live observation and outcome records during normal
  supervised play. Records HP, XP, gold, death, map and nearby target state, but no
  credentials. `intent_activity` is a goal label, not a confirmed attack packet.
- Existing `topbots/manager.py`/`run_world.py`: still own live choices and Rule 0.
  Existing optional Ollama planning is separate and unchanged.

## Run offline on the PC

From `bots/` with the project training environment's Python:

```powershell
$py = 'C:\Users\Kenly Alberto\Documents\Codex\2026-11-28\t\outputs\go-live-server-build\ai-training\.venv\Scripts\python.exe'
$resources = 'C:\Users\Kenly Alberto\Documents\Codex\2026-11-28\t\outputs\go-live-server-build\go-live\runtime-local\GameServer\resource'
& $py -m unittest tests.test_rl -v
& $py -m rl.train --steps 4096 --seed 7 --resource-dir $resources --out 'C:\Users\Kenly Alberto\Documents\Codex\2026-11-28\t\outputs\go-live-server-build\ai-training\runs\beginner-4096'
```

`evaluation.json`, `combat_policy.zip` and TensorBoard event files stay local. To
inspect curves, run the venv's `tensorboard.exe --logdir <run>\tensorboard`.

Observed smoke run on 2026-12-07: 4,096 training steps, level 2 and 8 Piglet kills
in a 128-step seeded **simulator** evaluation; reward 25.639. The earlier 256-step
run had 0 kills. This demonstrates an offline learning loop, **not live readiness**.

## Optional live shadow, after review

Set `[manager] rl_shadow_model` to an absolute `.zip` model path and run the normal
supervised `run_world.py` using the training Python. It writes `rl_shadow` events
every 30 seconds per online character. The trained action is never executed.
Keep `rl_shadow_model = ""` for normal operation. A supervised 20-character shadow
session on 2026-12-07 is recorded in `bots/reviews/2026-12-07-gymnasium-live-20.md`.
Its offline policy chose attack for all 707 suggestions, including 237 with no target.
The stress batch in `bots/reviews/2026-12-07-gymnasium-stress-batch.md` confirms that
this policy is not suitable for live control.

To collect real-server evidence, set `[manager] rl_trace = true` for a supervised
one-character session. Each second writes a local `bot-data/rl-traces/<Name>.jsonl`
row with observed state and the change since the prior row. It never sends a learned
action. Compare the rows with existing decision and packet-refusal logs before
building a replay environment. A full gameplay policy must use these live outcomes
to correct the simulator and pass shadow checks before it controls a character.

Traces rotate at local midnight or when the active file reaches 2 MB. Up to three
2 MB archives per character remain beside the active file (about 8 MB per character,
400 MB for 50); older archives are deleted. The current `<Name>.jsonl` remains the
Control Room's recent-history source. Export a trial deliberately before retention
removes it; raw traces stay on the PC.
