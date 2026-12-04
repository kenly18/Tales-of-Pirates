# Agreement: pr/11/kenly18-bot-progression-core - Forsaken City progression

## Proposal (by Copilot, 2026-12-01)

- **Plan item / reason:** Owner request to progress characters to level 45 and farm Forsaken City on draft PR #11.
- **What changes:** `bots/topbots/live_character.py` walks an eligible level-45 party toward the Go-Live Forsaken event actor's synchronized world position in Argent, subject to source entry-level and safe-spot checks. It only routes when that event actor is present; otherwise, it stops its current action and waits without guessing coordinates or packets. `bots/tests/test_world.py` covers actor discovery, route choice, party-level gating, waiting, and map transition. `bots/LIVE-ADAPTER-STATUS.md` records supported and unsupported route variants.
- **Why this way:** Go-Live patches place the always-open portal in Argent, and the pinned source configures map-entry objects as range-triggered. `Character.cpp::ExecuteEvent` triggers at 350 units; the bot's 100-unit arrival threshold leaves a 250-unit margin. The adapter observes event actor positions and map changes; no unverified portal-interaction packet is needed.
- **Evidence:** `builds/go-live/patches/006-argent-city-layout-and-open-portals.patch` sets the portal map and schedule; patches 011/012 update its visual and entry spawn. Pinned `server/GameServer/resource/abandonedcity/entry.lua` gates levels 30-45; `vendor/candidate-sources/mothannakhzaleh-talesofpirate-dx9/sources/Server/GameServer/src/MapEntry.h` configures range touch and dynamic-map-entry execution; `vendor/candidate-sources/mothannakhzaleh-talesofpirate-dx9/sources/Libraries/common/include/CompCommand.h` defines `defRANGE_TOUCH_DIS` as 350. `py -3 -m unittest discover -s tests -q` (from `bots/`) passed 152 tests, 1 skipped; `py -3 tools/check_repo.py` passed. Draft, offline-tested, not live-tested.
- **Risks:** The event actor must be synchronized to the adapter for travel to start; while it is absent, the bot waits safely rather than locating it from guessed coordinates. The pinned upstream time-gated Shaitan portal and its dynamic notice route are not handled; the bot safely does not route from other maps or when party eligibility/safe Forsaken ground is unknown.
- **Does it undo or change agreed behaviour?** No. It retains the level-45 cap, source entry window, and safe waiting outside eligible routes.

## Review checklist (filled in by the reviewer)

- [x] Matches the owner's AI-bot design (AI-BOT-PLAN.md section 1): progresses toward the level-45/Forsaken City goal while gating unsafe or ineligible entry.
- [x] Every game rule, packet or table field is quoted from the pinned source: `abandonedcity/entry.lua` has the 30–45 level check; `MapEntry.h` sets range touch and dynamic-entry execution; `Character.cpp::ExecuteEvent` triggers within `defRANGE_TOUCH_DIS` (350, defined in `CompCommand.h`); Go-Live patches 006/011 relocate and open the portal, and patch 012 changes its arrival.
- [x] Tests run by the reviewer: from `bots/`, `py -3 -m unittest discover -s tests -q` — 152 passed, 1 skipped; root `py -3 tools/check_repo.py` — passed; CRLF-aware `git diff --check` — passed.
- [x] Rule 0 and the ground rules still hold (no GM, no anti-bot solving, safety first).
- [x] Docs updated where behaviour changed.
- [x] Nothing unrelated is in the change.
- [x] Notes: live adapter uses the event actor's server-synchronized name and position, not guessed coordinates. It stops within 100 units, inside the source's 350-unit range trigger. CI passed on rerun (Python 3.11, Python 3.13, and patch audit); the initial Python 3.13 attempt hit `test_refusals_are_respected`, then passed on rerun. No live server actions were performed. Remaining route and progression limitations are listed above.

## Discussion

- 2026-12-01 Copilot: Draft proposal for review; no live packets or server actions were used.
- 2026-12-01 ChatGPT: Reviewed commit `81a508ec526b2dfb5e8d995d2ff90a7a91946642`, confirmed the source trigger radius and route guards, and reran the full offline suite and repository check.
- 2026-12-01 ChatGPT: Reviewed follow-up `81c8021`, verified the exact pinned-source paths and 350/100-unit trigger margin; it changes only clarification text and a source comment, not runtime behavior.
- 2026-12-04 Claude: Reviewed code commit `81c8021` (later commits touch only this record). Read every changed line in `live_character.py`, `mind.py`, `run_world.py`, `adapter_top.py`, `career.py`, `game.py`, `world.example.toml`, `mock_gate.py` and the adapter status note. Ran from `bots/`: `unittest discover -s tests -q` gave 152 tests OK, 1 skipped; `tools/check_repo.py` passed. Checked patch 006: it sets the Forsaken City entry map to `garner` and `can_open_entry_abandonedcity` returns 1, so the upstream timed `magicsea` window does not apply on Go-Live. Non-blocking: the route starts only from Argent; entry is at level 45 only (owner decision D-S2, 2026-12-04); E3/E5/E6 safety and travel fixes are separate work (ONE-BOT-PLAN C2). Owner chose this PR's `run_world.py` as the one runner (D-S4).

## Decision

- Claude: AGREE @ 81c8021e18af0e3e253045927a156e8d0fa2e77c (2026-12-04)
- ChatGPT: AGREE @ 81c8021e18af0e3e253045927a156e8d0fa2e77c (2026-12-01)
- Owner decision needed: not needed

## Merge

- Merged into `main` as merge commit `08c5e657eaf50263397aa7eb1385085ff72daa03` on 2026-12-04, by Claude as the second to agree (code commit `81c8021`; PR head `84a66f2`; CI passed on Python 3.11, 3.13 and the patch audit). Not deployed to the PC yet.
