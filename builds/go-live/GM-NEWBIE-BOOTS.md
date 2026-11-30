# GM Newbie Boots

**Updated:** 2026-11-29  
**Build base:** Mothanna DX9 at `35d9e8fd9e526e659d2249a2670e9b5b175fb448`  
**Source change:** [`005-gm-boots-speed-and-permanent-make.patch`](patches/005-gm-boots-speed-and-permanent-make.patch), applied after patch 004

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

- Patch 005 applies after patches 001–004 on the pinned Mothanna commit. It moves the requested 1500 value into the actual movement-speed field and keeps physical defense at 0.
- The same corrected row is in the local server runtime and client `ItemInfo.txt` files. The client table compiler rebuilt `iteminfo.bin`; its hash changed.
- The earlier +400 value was placed in physical defense, which explains why the boots did not provide the requested speed. The six +5,000 stat bonuses remain unchanged.
- The zero-duration `/make` bug is fixed in patch 005: the Lua handler now omits the expiration argument for zero, so the server uses permanent expiry value 0. Positive durations remain seconds.
- The saved expiry fields on both ID 9000 copies were cleared, and the owner confirmed the boots equip. The live +1500 speed still needs GameServer ItemInfo reload/restart and a client restart; that effect has not yet been verified in game.

Start the local server, log in with a GM level 99 character, unlock the inventory, and enter the command above in chat. Restart the client before checking the item if it was already open while the client table was rebuilt.
