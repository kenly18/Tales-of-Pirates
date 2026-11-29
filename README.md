# Tales of Pirates

A private Tales of Pirates server for personal use, inside the owner's homelab, with about ten AI-steered bots that play like real players. Shared between the owner, Claude and ChatGPT.

A separate local Go-Live build is now compiled from the pinned Mothanna DX9 candidate, and the owner confirmed a successful local login before the latest vendor edits. The current vendor screens and a free purchase still need in-game verification. A direct 1,000-gold monster-kill reward (patch 003, corrected by Claude) applies to the Go-Live source but has not been compiled, deployed or live-tested. This build remains separate from the deguix Corsairs Online and Alexxst candidates.

## Read this first

0. **[COORDINATION.md](COORDINATION.md)**: for Claude and ChatGPT, before every change: who is working on what, the patch register, and the push rules. GitHub runs `tools/check_repo.py` and the bot tests on every push.
1. **[knowledge/tales-of-pirates.md](knowledge/tales-of-pirates.md)**: the knowledge base. The game (classes, quests, systems), its versions and server families, how a server works (programs, ports, config files, databases, scripts), known backdoors and security holes, how it will run in the lab, what server builders recommend, troubleshooting, the bot design, and the roadmap.
2. **[bots/README.md](bots/README.md)**: topbots simulator and the experimental Mothanna live adapter. The simulator uses Python 3.11+ standard library; live mode has an optional dependency and its own status page.
3. [knowledge/research-notes.md](knowledge/research-notes.md): the raw research notes behind the knowledge base.
4. **[knowledge/deguix-build-readiness.md](knowledge/deguix-build-readiness.md)**: the verified tool, source, database and first-login checklist for the deguix Corsairs Online candidate.
5. **[knowledge/corsairs-dx9-candidate-comparison.md](knowledge/corsairs-dx9-candidate-comparison.md)**: comparison of the Alexxst and Mothanna DX9 links, including the Drive config link.
6. **[knowledge/candidate-source-inventory.md](knowledge/candidate-source-inventory.md)**: pinned repositories, tracked file inventory, and clone instructions for all candidate sources.
7. **[builds/go-live/README.md](builds/go-live/README.md)**: Claude handoff for the local Go-Live build, verified setup, current status, vendor data, and remaining checks.
8. **[builds/go-live/PROGRESSION-PLAN.md](builds/go-live/PROGRESSION-PLAN.md)**: researched level caps from 45 to 100, supported map bands, reward themes, pacing ideas, and content gaps.
9. **[builds/go-live/DROPS-GEMS-AND-RATES.md](builds/go-live/DROPS-GEMS-AND-RATES.md)**: map-by-map candidate loot, gem progression, private-server comparisons, and proposed XP/drop-rate tuning.
10. **[bots/LIVE-ADAPTER-STATUS.md](bots/LIVE-ADAPTER-STATUS.md)**: source-backed Mothanna live connection scope, run instructions, and unverified limits.

The homelab itself (networks, machines, the AI on ai01) is in `kenly18/HomeLab`; its `LAB-FACTS.md` has the addresses.

## Ground rules

- Personal use only, inside the lab: no public server, no strangers, files never passed on.
- Never on the internet: its own network (VLAN 70, GAME) with no internet access.
- Server and client files are treated as hostile until checked: hashes, Defender, a lineage check for the known backdoors, Sysmon and Wazuh watching, snapshots.
- **Pinned source candidates are available as submodules** under `vendor/candidate-sources/`; the parent repository stores exact commit pointers rather than copying multi-gigabyte source/data trees. Use `git clone --recurse-submodules` to fetch every tracked file at the reviewed commits. Review them before running anything.

The candidate source inventory and clone steps are in [knowledge/candidate-source-inventory.md](knowledge/candidate-source-inventory.md). The Visual Studio configuration from Google Drive remains a separate referenced file.
- Keep completed server and bot changes updated here so Claude sees the current checkpoint. Keep live configs, credentials, databases and runtime files local.
- No real passwords. Every pack ships with a publicly known default database password: replace it.

## Open questions

- Which "Corsair" file set the owner has (Corsairs Online, a "Corsair 1.38" pack, or the Russian "Corsarian" source), its version, and whether it includes source code.
- From the source: party size, how experience is shared, whether storage is shared across an account, and whether stalls stay open offline. The bot live-adapter status page lists the protocol features still unverified or unimplemented.
