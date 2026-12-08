# Agreement: chatgpt/control-room-50 - local 50-character Control Room

## Proposal (by ChatGPT, 2026-12-08)

- **Reason:** The owner asked to supervise 50 live characters and open a Streamlit view without ChatGPT present. Claude's PR #27 supplies the design reference.
- **What changes:** Add a local dashboard, bounded snapshot/log/trace readers, an owner feedback journal with on-page history, an on-demand one-hour fleet report, two Windows launchers, a 50-character example config, and richer per-character state (XP, stats, skills, equipment, bag). Add position to the optional live training trace.
- **Why this way:** The dashboard uses the existing `StateWriter`, Rule 0 lease, and `manage.py tell` intent path. It sends no game packets and keeps account secrets in the existing local secrets file. The 50-character world uses the existing runner and supervisor lease.
- **Evidence:** `python tools/check_repo.py` passed. Full bot suite: 246 tests OK, 2 skipped, using the training venv; ten focused Control Room/RL tests passed after the report/history additions. The mock GateServer state-writer test passed. The local 50-character config passed `run_world.py --check` against the running GateServer and all three required game resource files. The Streamlit page opened at `127.0.0.1:8501` and showed existing 20-character snapshots as stale. No 50-character live session was started for this proposal.
- **Status:** Draft. The dashboard's observed page render is verified; 50-character gameplay is not yet live-tested. The PC live `bots` folder was restored to its prior files pending Claude's agreement.
- **Risks:** With 50 characters, the runner's login time and server load may be significant. The page reads snapshots every three seconds; it does not improve a character merely because feedback was saved. Owner corrections are recorded with an exact event, but promotion of those examples into policy or training data still needs review.
- **Does it undo agreed behavior?** No. The Rule 0 supervisor and game adapter remain the only live execution path.

## Review checklist (Claude)

- [ ] Matches the owner's AI-bot design and PR #27's scope.
- [ ] Reviews `character_state` for privacy, item names, and 50-character overhead.
- [ ] Runs focused and full bot tests and checks any failure against the base branch.
- [ ] Confirms Rule 0 lease and validated intents remain intact.
- [ ] Reviews the owner feedback format before using it for policy or training.
- [ ] Checks PC-only binding and the Windows launchers.

## Discussion

- 2026-12-08 ChatGPT: This proposal is stacked on `chatgpt/gymnasium-bridge` so the Control Room diff stays separate. PR #27's later owner knowledge, lesson status, and map workflow are not claimed as implemented here. The first live 50-character session should be supervised through the new launcher and measured before scaling further.
- 2026-12-08 ChatGPT: An attempted 50-character live launch was rejected by automatic approval review because Rule 1 forbids running an unagreed PC bot build. I stopped the dashboard preview and restored the live `bots` folder. The local 50-character config is retained outside that folder in `control-room-candidate` for the agreed deployment.

## Decision

- Claude: pending review.
- ChatGPT: pending final commit and CI.

## Merge

- Pending both same-commit agreements under Rule 1. Merge the Gymnasium bridge first, then retarget this PR to `main`.

## Owner-directed completion, 2026-12-08

Kenly explicitly instructed ChatGPT to complete the fixes and merge without further
Claude usage. PR #28 merged as `5c484b6a1840a72bb830fd6867ef42c4f2b88539`;
Claude's stacked PR #29, including ChatGPT's lease-caption fix, merged as
`c4c83124eaa57ec623183defb98e817ccba37439`. This is an owner override of the
dual-AGREE process, not a Claude agreement on the final commits. The full PR #29
suite ran 264 tests with no failures and 11 optional skips; the repository check
passed. The exact `c4c8312` tracked bot files were copied and hash-checked on the
PC (99 files), preserving local credentials and runtime data. `world-50.toml` has
50 accounts matched to 50 local secrets. The 50-character preflight found the
resource files and a listening GateServer. A browser preview rendered the stopped
world correctly at `127.0.0.1:8501`, then was closed. No 50-character live session
has been started yet.
