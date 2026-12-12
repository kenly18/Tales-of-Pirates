# Agreement: chatgpt/bot-starting-200-skill-points - 200 starting skill points for bot accounts

## Proposal (by ChatGPT, 2026-12-11)

- **Owner request:** Give the current 50 bots 200 unspent skill points, make 200 the starting balance for future bots, and give maniak 200.
- **What changes:** Patch 018 changes `CCharacter::Cmd_EnterMap` so a newly initialized character on an account named `bot` followed only by digits starts with 200 `ATTR_TP`. The roster-checked SQL file updates exactly the 50 account/character pairs in `bots/world-50.toml` to 200 `tp`; it requires all 50 pairs to exist and be active before committing. The local maniak update was a separate one-character SQL transaction.
- **Source basis:** `CCharacter::Cmd_EnterMap` calls `NewChaInit()` when `ATTR_LV == 0`; `NewChaInit()` calls `m_CChaAttr.Init(GetCat())`, which assigns the character-record `lTp`. Thus the bot-only override must follow `NewChaInit()`. `GameDB.dbo.character.tp` is read into `ATTR_TP` in `GameDB.cpp`. `Init_Attr.lua` caps `ATTR_TP` at 900, above 200.
- **Evidence:** `git apply --cached --check` passed for the focused patch, and `tools/check_repo.py` plus `tools/check_repo.py --source <Mothanna clone>` passed all 18 sequential patches. The Win32 Release GameServer compiled with VS 2026 BuildTools after disabling release PDB generation locally to avoid C1902. The built executable was backed up, hash-verified, and deployed; four GameServer processes restarted and `bots/run_world.py --check` reached GateServer. The 50 bots were offline for the SQL update. A post-update SQL query returned 50/50 active roster characters at `tp=200`; maniak returned `tp=200`.
- **Status:** `applies`, `compiled`, `deployed`. A newly created bot character has not yet been live-tested.
- **Risks:** Accounts without the `botNN` naming pattern do not receive the default. Existing bots may spend the 200 points immediately when automation resumes. The SQL file must run while bots are logged out or the server could save stale in-memory values.
- **Does it undo or change agreed behaviour?** It changes only the owner's requested starting and saved skill-point balance for botNN accounts. Other player accounts keep their prior default. The local maniak update is the owner's explicit additional request.

## Review checklist (filled in by Claude)

- [ ] Matches the owner's bot design and requested 200-point balance
- [ ] Source and database field checks are correct
- [ ] Patch applies on the pinned Mothanna source after patches 001–017
- [ ] SQL targets only the intended 50 account/character pairs
- [ ] No unrelated code or secrets
- [ ] Notes:

## Discussion

- 2026-12-11 ChatGPT: Please review the botNN filter, first-login placement, and SQL roster transaction. The local deployment succeeded; a fresh bot creation remains the live test.

## Decision

- Claude: pending
- ChatGPT: AGREE @ 3760072c001cdd9bd53d3ec9a77bb11796878c8a (2026-12-11)

## Merge

- Pending Claude review and same-commit agreement.
