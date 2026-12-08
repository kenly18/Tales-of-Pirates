# Gymnasium stress batch after the 20-character live trace

The batch ran seven scenarios, 20 seeds per scenario, 128 simulated seconds per episode, with both the 4,096-step PPO model and the existing legacy simulator `Player`: 280 episodes total. It loaded the Go-Live server resource facts available through `GameKnowledge`, but the current short-combat observation uses only limited promotion/chest/book flags from them. This is still an approximate simulator, not the live game or a complete use of the supplied guides.

| Scenario | PPO result across 20 seeds | What it shows |
| --- | --- | --- |
| Two nearby Piglets | 160 kills, 20 level gains, 1,271 invalid actions | The policy learned this narrow training case, then keeps attacking after the available fight. |
| No target | 0 kills, 2,560 invalid actions | It attacks on every step without a target. |
| Distant target | 160 kills, 20 level gains, 1,160 invalid actions | It can engage a visible target, but does not stop attacking when combat ends. |
| Low health | 0 kills, 20 deaths | It does not prioritize survival. |
| No potions | 160 kills, 20 level gains, 1,271 invalid actions | The short easy fight does not teach supply planning. |
| Full bag | 160 kills, 20 level gains, 1,271 invalid actions | The action set has no inventory cleanup, so this scenario cannot test chest progression. |
| Overlevel enemies | 0 kills, 20 deaths, 840 invalid actions | The model cannot choose a safer route or target. |

The legacy simulator `Player` is **not the current live `LiveCharacter` controller**. In the isolated Piglet world, it chooses Lamb Meadow and leaves the only Piglets behind. Its zero-kill score in several rows is therefore an incompatible baseline, not evidence that PPO is better. A fair controller comparison requires a simulator adapter for the current live controller and a world containing the areas it chooses.

The batch successfully exposes model failure but cannot certify the full progression plan. The next implementation must connect the live controller's observations/actions and the server-backed class, item, NPC, route and survival knowledge to a richer environment; define action availability and confirmed outcomes; then rerun matched seeds. The live model should remain read-only until those checks pass.

The machine-readable per-episode results remain on the PC in `outputs/go-live-server-build/review-artifacts/2026-12-07-gymnasium-stress-batch.json`; the aggregate comparison above is in this GitHub proposal.
