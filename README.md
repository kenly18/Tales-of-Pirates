# Tales of Pirates

Private Tales of Pirates server work for the owner's homelab, shared between the owner, Claude and ChatGPT. The separate Go-Live build is based on the pinned Mothanna DX9 candidate. The deguix Corsairs Online, Alexxst, and Mothanna candidate sources remain distinct.

The local server has been compiled and the owner has logged in. On 2026-11-30, all 20 AI-managed test characters logged out cleanly and logged back in without the former 1104 “account still online” refusal. That verifies the session/logout path, not every gameplay feature. Low HP at login and several bot behaviors remain under review. All 12 registered Go-Live patches apply in order to the pinned Mothanna source.

## Read this first

0. **[COORDINATION.md](COORDINATION.md)** — shared ownership, patch register, review rules, and current handoffs.
1. **[bots/INDEX.md](bots/INDEX.md)** — bot operations, code map, tests, and current live evidence.
2. **[bots/README.md](bots/README.md)** — simulation guide and Rule 0 live-world runbook.
3. **[bots/OLLAMA-TEST-SETUP.md](bots/OLLAMA-TEST-SETUP.md)** — Ollama setup and the one-character first smoke run.
4. **[knowledge/tales-of-pirates.md](knowledge/tales-of-pirates.md)** — game systems, server families, ports, databases, security notes, troubleshooting, and roadmap.
5. **[knowledge/research-notes.md](knowledge/research-notes.md)** — source research notes.
6. **[knowledge/deguix-build-readiness.md](knowledge/deguix-build-readiness.md)** and [candidate comparison](knowledge/corsairs-dx9-candidate-comparison.md) — deguix readiness, Alexxst/Mothanna comparison, and the Drive config reference.
7. **[knowledge/candidate-source-inventory.md](knowledge/candidate-source-inventory.md)** — pinned repositories, tracked-file inventory, and clone instructions.
8. **[builds/go-live/README.md](builds/go-live/README.md)** — separate Go-Live setup, overlays, patch status, and remaining in-game checks.
9. **[builds/go-live/PROGRESSION-PLAN.md](builds/go-live/PROGRESSION-PLAN.md)** and [drop/gem/rate plan](builds/go-live/DROPS-GEMS-AND-RATES.md) — level 45–100 progression and map rewards.
10. **[bots/LIVE-ADAPTER-STATUS.md](bots/LIVE-ADAPTER-STATUS.md)** and [bots/LIVE-TEST-LOG.md](bots/LIVE-TEST-LOG.md) — protocol limits and dated live evidence.

## Repository map

- `bots/`: simulator, managed live runner, tests, bot knowledge, and dated reviews.
- `builds/go-live/`: reproducible server patches, NPC/stacking overlays, setup templates, and status. Live configs, credentials, databases, binaries, and logs stay local.
- `knowledge/`: game research, candidate comparisons, and source inventory.
- `tools/`: repository validation and data-audit utilities.
- `vendor/candidate-sources/`: pinned candidate source repositories as submodules. Use `git clone --recurse-submodules` to fetch the reviewed commits.

The homelab network and machine details are in `kenly18/HomeLab`, especially `LAB-FACTS.md`.

## Ground rules

- Personal use only, inside the lab; no public server or distribution.
- The game network is isolated from the internet. Treat server and client files as untrusted: review hashes, Defender results, source lineage, and monitoring before running.
- Keep completed work and current evidence in this repository so Claude and ChatGPT share the same checkpoint. Keep real credentials and runtime files local.
- Replace pack defaults. Never commit real passwords or bot account secrets.
- For live bots, follow Rule 0 in [COORDINATION.md](COORDINATION.md): run characters only through `bots/run_world.py` while an AI manager has an active lease.

## Open questions

- Confirm the precise Corsairs Online file set, version, and source availability; keep it separate from this Go-Live candidate.
- Verify party experience sharing, account storage behavior, and offline-stall rules from the pinned source before relying on them.
- Track unmerged bot branches and feature status in [COORDINATION.md](COORDINATION.md); do not merge diverged branches without review.
