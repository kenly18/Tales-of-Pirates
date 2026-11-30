# GM Newbie Boots

**Updated:** 2026-11-29  
**Build base:** Mothanna DX9 at `35d9e8fd9e526e659d2249a2670e9b5b175fb448`  
**Source change:** [`009-gm-boots-correct-mspd-field.patch`](patches/009-gm-boots-correct-mspd-field.patch), applied after patches 001–008; the permanent grant fix remains in patch 005

## Item definition

| Property | Value |
|---|---|
| Item ID | `9000` |
| Display name | GM Newbie Boots |
| Base item | Newbie Shoes (same icon, model, and class textures) |
| Type / equip slot | Shoes / slot 4 |
| Required level / class | Level 1 / any class |
| Movement speed | Fixed +1500 (`sMSpdValu` min/max = `1500,1500`) |
| STR, AGI, ACC, CON, SPR | +5,000 each |
| LUK | +5,000 (`5000,5000`) |
| Physical defense | 0 (`sPDef` min/max = `0,0`) |

The six stat values are fixed, not random ranges. ID 9000 is unused in both pinned server and client item tables and is within the source's 32,768-entry item table.

## GM summon command

In game chat, use:

```text
/make 9000,1,0,0
```

This creates one pair of boots in the character's inventory. The source command is in `server/GameServer/Addons/chathandler.lua`; `/give` is an alias. It requires GM level 99 and an unlocked inventory. With patch 005, the last parameter is the expiration duration in seconds; zero grants a permanent item because the handler omits the optional expiration argument.

The GM level restriction applies to the command. The item keeps the normal Newbie Shoes trade and sale flags.

## Local Go-Live state

- Patch 004 originally set +400,400 in the actual MSPD field (field index 71 / `sMSpdValu`).
- Patch 005 intended to raise movement speed to +1500 but wrote the values into HP Recovery (field index 69 / `sHRecValu`), leaving the movement field at 0. Patch 009 moves +1500,1500 to MSPD in both server and client text tables; physical defense remains 0 and all six +5,000 stats are unchanged.
- The local client `iteminfo.bin` has been rebuilt from the corrected text. The owner reported that a new summon still showed +400, which indicates the live GameServer had not loaded the corrected row yet. Restart the GameServer groups and client, then summon a new pair.
- The zero-duration `/make` expiry bug is fixed in patch 005: the Lua handler omits the expiration argument for zero, so the server uses permanent expiry value 0. Positive durations remain seconds.
- The saved expiry fields on both previously created ID 9000 copies were cleared, and the owner confirmed the boots equip. The +1500 live movement effect is not yet verified.

Run the local `start-local.ps1 -Restart` launcher from regular desktop PowerShell. Then close and reopen the client, log in with a GM level 99 character, unlock the inventory, and run the command above. Existing boots may retain their old values; inspect a fresh pair.
