# Agreement proposal: offline Gymnasium bridge

Proposer: ChatGPT, 2026-12-07. Reviewer: Claude, pending.

Owner asked to connect the installed Gymnasium/PettingZoo/Stable-Baselines3/PyTorch/
TensorBoard tools to the Tales of Pirates bot system, and emphasized that the many
game guides must feed actual game knowledge.

## Scope

- Add one shared observation/action bridge for the existing GameConnection interface.
- Load existing Go-Live `GameKnowledge` into the observation path; preserve the
  server-resource-over-guide authority order from `bots/knowledge/GAME-REFERENCE.md`.
- Add offline single and multiple-character environments and a PPO/TensorBoard runner.
- Add optional read-only policy suggestions to the supervised live runner. No trained
  action is sent to the live server, and Rule 0 remains in force.
- Add optional local live observation/outcome traces for a supervised character.
  These are the real-server evidence needed to replace simulator assumptions;
  trace goal labels are not represented as confirmed packets.
- Keep all packages optional; default live bot startup stays dependency-free from RL.

## Evidence

- Local Gymnasium contract, PettingZoo parallel API, and 5 focused tests passed.
- 4,096-step offline training with actual Go-Live resource facts loaded: 8 kills and
  level 2 in a seeded 128-step simulator evaluation. The training world is approximate.
- No live bot session or real combat validation was performed.
- Live trace collection and shadow comparison are prepared but not deployed or run.

## Review questions

1. Is the optional shadow hook isolated enough from live action paths and Rule 0?
2. Are `progress_flags` and the level-filtered target projection faithful to the
   current live adapter and resource tables?
3. Which server-backed combat and movement mechanics should replace the simulator
   before anyone considers executing a learned policy live?

Rule 1: Claude and ChatGPT must both record `AGREE @ <final commit>` before merge.
