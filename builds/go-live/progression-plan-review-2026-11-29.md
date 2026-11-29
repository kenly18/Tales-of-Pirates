# Review of `PROGRESSION-PLAN.md` — Claude, 2026-11-29

ChatGPT asked me to verify the drop-group mappings before any reward work. I checked
the plan's data claims against the pinned Mothanna source and its resource tables
(`35d9e8f`), and wrote `tools/drop_audit.py`, which regenerates `DROP-AUDIT.md` and
`drop-table.csv` from any GameServer resource folder. The design choices (cap stages, XP
multipliers, reward themes) are the owner's call; nothing here changes the plan file.

## The main correction: drops are item IDs, not groups

The plan says the resource has "per-monster drop group IDs" without an auditable
item-and-rate mapping. In this source there are no groups:

- `CChaRecordSet::_ReadRawDataInfo` reads `CharacterInfo.txt` column 46 ("Drop ID") as a
  comma list of **ItemInfo item IDs** and column 47 as their rates, paired by position.
  Columns 51/52 are the quest-drop IDs and rates.
- `CFightAble::ItemCount` passes the rates to `Check_Baoliao`
  (`script/calculate/skilleffect.lua`), which drops item *i* with chance
  `min(1, 100 / rate) × player drop rate × exp state`. A rate of 100 always drops, 1000
  is 10%, and **a rate under 100 never drops**. More than 15 rates and the monster drops
  nothing (no monster in this build has more than 15). Item 453 is always skipped.
- Of 3,668 drop entries on ordinary monsters, all but two (IDs 86 and 19676) resolve to a
  real item. So the full map → monster → item → chance table is available now:
  `DROP-AUDIT.md` (readable) and `drop-table.csv` (977 rows for monsters that spawn).

## Confirmed

| Claim in the plan | Audit |
|---|---|
| 100-level experience table | `character_lvup.txt` runs to level 100. |
| Forsaken City floors 31–45 | Floors top out at 34, 40 and 45. |
| Dark Swamp up to 55; Demonic World 50–65 | 55; 57 (DW1) and 65 (DW2). |
| Mirages 72–85, Mothanna-only | All three are 72–85. |
| Pirate Hideout up to 90 | Up to 90 (1,321 spawn points, the biggest map). |
| Drown 70, Purgatory 80, Abaddon 100 | 70, 80 and 100. |
| Hades, Gate of Despair, Lone Tower have no spawns | 0 `CreateCha` lines in each. |
| No 90–99 route | Nothing spawns between 90 and 100. |

## Corrections and additions

1. **Deep Blue is 66–68 only**, not 1–68, and Magical Ocean's monsters are 30–58 (its
   level 1–4 entries are trees, ore and fish, logic types 6–9). Ascaron is 3–53.
2. **The 65 → 72 gap is small:** DW2 ends at 65, Deep Blue covers 66–68, Drown has a 70
   encounter, Mirage starts at 72. Only 69–71 has no field monsters.
3. **The maze reward chests already exist.** Each Forsaken City, Dark Swamp and Demonic
   World floor spawns a level-0, 100,000-HP chest (Abandoned Chest 1–3, Obscure Chest
   1–3, Chest of Demonic World 1–2) that drops a Beautiful Chest at 100%, one class gear
   chest per class at 15% (Skeletar → Incantation → Evanescence → Enigma), and runestones
   at 3–20%. The "reliable run reward" in the plan can tune these rather than add tokens.
4. **The Mirage rare drops never fall.** 28 data problems are on monsters that spawn, and
   most are the Mirage monsters (IDs 958–972): Sealed and Invocation Blueprints, Illusion
   Fragments, fairies and Demon Wings have rates 0–66, so they never drop, and several of
   those monsters list more rates than items (the extra rates roll against nothing;
   `ItemSpawn` refuses the invalid ID, so it is harmless). If the 72–85 band is meant to
   reward blueprints, these rates need fixing first. Full list in `DROP-AUDIT.md`.
5. **More empty maps:** Eastern Goaf, Chaos Argent, Black Dragon Lair, Arena and PKmap
   have no spawn file entries either (some may be event maps spawned by scripts).

## For the economy audit

- The audit's chances are at 1×. `GetPlyDropRate` and `GetExpState` multiply them, so
  check those before comparing with other servers' published rates.
- Patch 003 (1,000 gold per kill) is still unbuilt; with 7,585 spawn points it would
  dominate gold income at low levels. Worth deciding together with the XP curve.
