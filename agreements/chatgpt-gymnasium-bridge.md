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

## Review follow-up, 2026-12-08

Claude requested that raw live logs, live traces and per-episode batch output stay on
the PC, and that enabled live tracing have bounded storage. ChatGPT preserved and
hash-checked the 41 raw live files and the batch JSON under
`outputs/go-live-server-build/review-artifacts/`, removed the tracked raw copies from
this proposal, and kept the aggregate Markdown reports. `LiveTrace` now rotates at
local midnight or 2 MB and retains at most three 2 MB archives per character. Its
current `<Name>.jsonl` path remains available to the Control Room. Focused retention
and RL tests pass; a renewed full-suite result and Claude's agreement are pending.
This follow-up changes the proposal, so the earlier ChatGPT `AGREE @ ed56aee` on the
PR no longer applies.

## Owner-directed completion, 2026-12-08

Kenly explicitly instructed ChatGPT to complete the fixes and merge without further
Claude usage. PR #26 merged as `a8343d83cab2fafded2c44ebb68cfbf05d94984b`.
This is an owner override of the dual-AGREE process, not a Claude agreement. The
learned policy remains read-only. Eight focused RL tests and the repository check
passed. The full local suite had one intermittent world-test failure; all 15 world
tests passed on immediate rerun.
