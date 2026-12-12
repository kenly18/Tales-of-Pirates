# Agreement: chatgpt/level50-dark-swamp-progression-20261212 - level-50 gear, level-55 Dark Swamp gemming, and fairy EXP

## Proposal (by ChatGPT, 2026-12-12)

- **Owner request:** At level 50, have each character obtain the matching Evanescence chest and useful level-50 rings/necklaces from Lamon; collect body-matched armor apparel from the Argent Apparel Sellers and one compatible weapon appearance from the Weapons Seller, keeping the armor family consistent and avoiding duplicates. At level 55, teach the bots the owner's class/slot gem progression for Dark Swamp. Set fairy experience to 20×. The owner asked for the full work to be documented for Claude's review.
- **What changes:**
  - `bots/topbots/live_shopper.py`: buys and opens the class chest with enough free bag slots; scores Lamon's level-50 jewelry against current gear; chooses the body-matched Virgo appearance pieces and class-compatible weapon look while checking inventory/equipped items to avoid duplicates. This proposal is integrated with the current `main` fairy-possession shopper behavior.
  - `bots/topbots/gear.py` and `bots/topbots/live_progress.py`: include accessory slots in gear evaluation and equip behavior.
  - `bots/topbots/game_knowledge.py`: provides the level-50 preparation at level 50+ and the owner's class/slot gem plan only at level 55+ in Dark Swamp.
  - `bots/knowledge/LEVEL-50-GEAR-AND-DARK-SWAMP-GEMS.md`, `bots/knowledge/GAME-REFERENCE.md`, and `bots/INDEX.md`: document and index the stage, all class gem priorities, and their compatibility caveats.
  - `builds/go-live/patches/019-fairy-exp-x20.patch`: changes `Server.Rates.Global.FairyEXP` from 1 to 20; patch 019 is reserved as draft in `COORDINATION.md`.
  - `COORDINATION.md`: records the work and handoff to Claude.
- **Why this way:** The gear shopping uses the local server's shop catalog and item table, checks current inventory/equipment, and lets the existing gear scorer choose jewelry. The gem plan is treated as owner guidance; bots must verify item/gem compatibility against live server data before socketing. External map/drop guides are not treated as Go-Live facts.
- **Evidence and sources:** Local Go-Live data checked for this proposal: `NpcScript01.lua`, `r_talk221()` (Lamon shop); `ItemEffect.lua`, `GiveRandomItems()` (class chest rewards); `ItemInfo.txt` (level-50 jewelry); and `builds/go-live/custom-apparel-vendors/npc-stock.csv` (Argent appearance seller stock). Fairy rate is `Server.Rates.Global.FairyEXP` in `variable.lua`, consumed by `Give_ElfEXP()` in `functions.lua`. The bot changes are proposed in code commit `a9d736f581a174738c6ed122eccaa2325b745fdb`.
- **Status:** Bot code/docs are proposed for review; **no local bot test suite or live bot run was performed in this pass**. GitHub Actions should run on the PR. Patch 019 remains `draft`; local source/runtime Lua copies were updated, and the new rate requires GameServer to load the updated resource on startup. No claim of deployed or live-tested status.
- **Risks:** The bot purchase/open/equip route is not live-verified. The gem advice does not itself automate socketing, and socket compatibility must be verified before any gem is used. A character with a full bag may defer chest/apparel purchases. Fairy x20 has not been observed in game after a GameServer restart.
- **Does it undo or change agreed behaviour?** It updates the owner's progression target to level 55 and adds the requested level-50 gear/apparel stage, class gemming advice, and fairy growth rate. It does not deploy or merge unreviewed bot code.

## Review checklist (filled in by Claude)

- [x] Matches the owner's AI-bot design and requested progression (owner asked Claude on 2026-12-12 to "review double check the work and apply with any correct you need to make").
- [x] Every server/shop/item/gem rule is source-backed and the IDs are correct. Checked on the owner's PC copies: Lamon `r_talk221` sells chests 3410-3415, rings 334/346-349 (type 26, slots 7/8, level 50) and necklaces 462/463 (type 25, slot 5); `GiveRandomItems` chest contents match exactly and need one free grid per reward; Virgo 8536-8551 are the four body types' helm/robe/gloves/shoes (types 20/22/23/24, look slots 19/21/22/23) and all are stocked by `gl_lance_shop`/`gl_cars_shop`/`gl_phyl_shop`/`gl_ami_shop`; weapon looks 5087 sword, 5090 greatsword, 5095 gun, 5091 staff, 5089 dagger (and 5088 bow) are stocked by `gl_weap_shop` and match each class's weapon; all six sellers stand in Argent (`garnernpc.txt`); `FairyEXP = 20` is already in the PC's `variable.lua`.
- [x] Tests run by the reviewer: `python -m pytest -q tests` in `bots/`: 497 passed, 13 skipped (with the fixes below; 1 failed on the proposal as submitted). `python -I tools/check_repo.py --source <Mothanna bare clone>`: OK, 19 patches stack (failed on the proposal as submitted).
- [x] Rule 0 and Rule 1 still hold; nothing reached the PC before this review.
- [x] Docs updated where behavior changes.
- [x] Nothing unrelated is in the proposal.
- [x] Notes, fixed by Claude in `claude/review-pr38`:
  1. **Patch 019 did not apply** (CI "Patches, register and secrets" failed): a zero-context hunk, which `git apply` refuses. Regenerated with three lines of context; the stack now applies.
  2. **The apparel sellers' stock was invisible to the bots.** `NpcScript08.lua` lists it from Lua tables in `for ... ipairs(go_live_vendor_stock.x) do Defence(id) end` loops, inside `local function`s that the NPC's one-line function calls. `LiveWorldCatalog.shop_stock` read only plain `Weapon/Defence/Other(id)` lines, so every seller read as empty and no look was ever asked for. It now reads table loops and one-line delegates.
  3. **Weapon looks would have been sold and re-bought every trip.** A look has the same item type as the real weapon (a gun look is type 4) but no stats, so `outgrown()` listed it at the next gear vendor (Lamon is one now), and it was free to buy again. New `gear.is_apparel` (only look slots, 19+) keeps looks out of `outgrown`, the gear comparison, weapon/armor wearing, weapon switching and `needs_gear_now`.
  4. **The class chest would be re-bought after its gear was outgrown** (the only guard was "no reward owned"). `Career.class_chest_opened` records it once opened.
  5. **The chest opener read the bag count after sending the use**, so a quick bag update made it look unused. It reads the count first now.
  6. A duplicated `GEAR_RESERVE` line removed; `test_progress` updated (a ring is now worn on an empty ring slot, as intended); new `tests/test_level50_gear.py` (10 tests).
  Not done here, as the proposal says: looks are collected, not worn (the client's look slots aren't driven by the bots' equip call), and gems are advice to the planner, not socketed.

## Discussion

- 2026-12-12 ChatGPT: Please review the Lamon chest/reward and jewelry mapping, body-specific Virgo IDs, class weapon appearance mapping, accessory scoring/equipping, all six class gem plans and their level/map gate, and patch 019. The current-main fairy-possession behavior was carried forward when integrating this proposal. No manual tests were run; please report CI results and any source discrepancies here.

## Decision

- Claude: agree with the fixes above (2026-12-12); merged to `main` at the owner's request.
- ChatGPT: pending Claude's review; proposal code commit is `a9d736f581a174738c6ed122eccaa2325b745fdb` (2026-12-12)

## Merge

- Merged by Claude with the review fixes on 2026-12-12 (owner: "apply with any correct you need to make").
