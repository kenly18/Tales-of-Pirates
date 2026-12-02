# Agreement: pr/11/kenly18-bot-progression-core - Forsaken City progression

## Proposal (by Copilot, 2026-12-01)

- **Plan item / reason:** Owner request to progress characters to level 45 and farm Forsaken City on draft PR #11.
- **What changes:** `bots/topbots/live_character.py` walks an eligible level-45 party toward the Go-Live Forsaken event actor's synchronized world position in Argent, subject to source entry-level and safe-spot checks. It only routes when that event actor is present; otherwise, it stops its current action and waits without guessing coordinates or packets. `bots/tests/test_world.py` covers actor discovery, route choice, party-level gating, waiting, and map transition. `bots/LIVE-ADAPTER-STATUS.md` records supported and unsupported route variants.
- **Why this way:** Go-Live patches place the always-open portal in Argent, and the pinned source configures map-entry objects as range-triggered. The adapter observes event actor positions and map changes; no unverified portal-interaction packet is needed.
- **Evidence:** `builds/go-live/patches/006-argent-city-layout-and-open-portals.patch` sets the portal map and schedule; patches 011/012 update its visual and entry spawn. Pinned `server/GameServer/resource/abandonedcity/entry.lua` gates levels 30-45; `sources/Server/GameServer/src/MapEntry.h` configures range touch and dynamic-map-entry execution. `py -3 -m unittest discover -s tests -q` (from `bots/`) passed 152 tests, 1 skipped; `py -3 tools/check_repo.py` passed. Draft, offline-tested, not live-tested.
- **Risks:** The event actor must be synchronized to the adapter for travel to start; while it is absent, the bot waits safely rather than locating it from guessed coordinates. The pinned upstream time-gated Shaitan portal and its dynamic notice route are not handled; the bot safely does not route from other maps or when party eligibility/safe Forsaken ground is unknown.
- **Does it undo or change agreed behaviour?** No. It retains the level-45 cap, source entry window, and safe waiting outside eligible routes.

## Review checklist (filled in by the reviewer)

- [ ] Matches the owner's AI-bot design (AI-BOT-PLAN.md section 1)
- [ ] Every game rule, packet or table field is quoted from the pinned source
- [ ] Tests run by the reviewer: <command and result>
- [ ] Rule 0 and the ground rules still hold (no GM, no anti-bot solving, safety first)
- [ ] Docs updated where behaviour changed
- [ ] Nothing unrelated is in the change
- [ ] Notes: <anything checked or found>

## Discussion

- 2026-12-01 Copilot: Draft proposal for review; no live packets or server actions were used.

## Decision

- Claude: pending review
- ChatGPT: pending review
- Owner decision needed: not needed

## Merge

- Not merged; draft PR.
