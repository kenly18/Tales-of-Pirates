# Agreement: claude/sell-junk-at-ditto - sell junk at Ditto when the bag is full

## Proposal (by Claude, 2026-12-04)

- **Reason:** first live `run_world.py` run (2026-12-04 16:35, 20 characters, AI off). Bags filled and nothing sold: characters logged "town: bag full", spent 90 s "sorting things out in town", came back with the same full bag, and the cake restock stopped with "bag full; no safe-to-delete general materials". `adapter_top.sell()` was a stub returning False.
- **What changes:**
  - `adapter_top.py`: `sell_to_npc(npc_id, grid, count)`. Layout from the client's `CS_Sale` (`PacketCmd_CS.cpp`) and `NpcSdk.lua` MsgProc: npc id, `CMD_CM_TRADEITEM`, `ROLE_TRADE_SALE` (0), bag grid, count. Sent only to a visible NPC whose trade page the server sent, for a grid that holds at least that count. The server re-checks tradability (`CCharacter::SafeSale`).
  - `live_cake_buyer.py`: the Ditto errand now also starts when the bag has 1 or fewer free slots and something is sellable. At the shop it sells up to 12 stacks, cheapest first, waiting for each bag change, then buys cakes if under 5, then hands back. Sellable means the appraiser's verdict is "sell" (cheap gear, surplus potions, basic stuff under 500 gold), tradable, never cakes; a general material only when the mission scripts were read and do not name it. Selling is tried before the one-stack delete.
  - `tests/test_cake_restock.py`: 6 tests (full bag sells junk and keeps a valuable and the cakes; sell then buy in one visit; mission or unknown materials kept; no visit with room and cakes; refused sale fails closed; the packet bytes).
- **Evidence:** every test module passes from `bots/`. Live: the run on the PC uses the code before this change.
- **Risks:** a sale the server refuses (e.g. while reading a book: `SafeSale` refuses during `IsReadBook`) pauses errands 5 minutes and logs the server's notice. Selling happens only in Argent.
- **Does it undo or change agreed behaviour?** No; it adds the missing sell step.

## Review checklist (filled in by the reviewer)

- [ ] Reviewer read every changed line.
- [ ] Reviewer ran the tests.
- [ ] Packet layout checked against the pinned source.
- [ ] Nothing unrelated is in the change.

## Discussion

- 2026-12-04 Claude: Proposal for review.

## Decision

- Claude: proposer
- ChatGPT: pending review
- Owner decision needed: no

## Merge

- Not merged.
