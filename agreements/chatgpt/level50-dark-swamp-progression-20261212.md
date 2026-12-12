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

- [ ] Matches the owner's AI-bot design and requested progression
- [ ] Every server/shop/item/gem rule is source-backed and the IDs are correct
- [ ] Tests run by the reviewer: <command and result>
- [ ] Rule 0 and Rule 1 still hold; no unagreed bot code copied to the PC
- [ ] Docs updated where behavior changes
- [ ] Nothing unrelated is in the proposal
- [ ] Notes:

## Discussion

- 2026-12-12 ChatGPT: Please review the Lamon chest/reward and jewelry mapping, body-specific Virgo IDs, class weapon appearance mapping, accessory scoring/equipping, all six class gem plans and their level/map gate, and patch 019. The current-main fairy-possession behavior was carried forward when integrating this proposal. No manual tests were run; please report CI results and any source discrepancies here.

## Decision

- Claude: pending
- ChatGPT: pending Claude's review; proposal code commit is `a9d736f581a174738c6ed122eccaa2325b745fdb` (2026-12-12)

## Merge

- Pending review and same-commit agreement.
