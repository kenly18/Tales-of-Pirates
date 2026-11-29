# GM Newbie Boots

**Updated:** 2026-11-29  
**Build base:** Mothanna DX9 at `35d9e8fd9e526e659d2249a2670e9b5b175fb448`  
**Source change:** [`004-gm-newbie-boots.patch`](patches/004-gm-newbie-boots.patch)

## Item definition

| Property | Value |
|---|---|
| Item ID | `9000` |
| Display name | GM Newbie Boots |
| Base item | Newbie Shoes (same icon, model, and class textures) |
| Type / equip slot | Shoes / slot 4 |
| Required level / class | Level 1 / any class |
| Movement speed | Fixed +400 (`+ MSPD Bonus` min/max = `400,400`) |
| STR, AGI, ACC, CON, SPR | +5,000 each |
| LUK | +5,000 (`5000,5000`) |

The six stat values are fixed, not random ranges. ID 9000 is unused in both pinned server and client item tables and is within the source's 32,768-entry item table.

## GM summon command

In game chat, use:

```text
/make 9000,1,0,0
```

This creates one pair of boots in the character's inventory. The source command is in `server/GameServer/Addons/chathandler.lua`; `/give` is an alias. It requires GM level 99 and an unlocked inventory. The last two zeroes are the command's extra item parameters.

The GM level restriction applies to the command. The item keeps the normal Newbie Shoes trade and sale flags.

## Local Go-Live state

- Patch 004 passes `git apply --check` against the pinned source and has been applied to the Go-Live server/client text tables.
- The same item row is in the local runtime server's `GameServer/resource/ItemInfo.txt`.
- The bundled client table compiler ran successfully (`Client/compiler_table.bat` / `system/Game.exe pKcfT0PcaX table_bin`, exit code 0); the local client `iteminfo.bin` hash changed.
- The local server and game client were not running during the update. The server will load the runtime item row on its next start. No in-game summon or appearance check has been done yet.

Start the local server, log in with a GM level 99 character, unlock the inventory, and enter the command above in chat. Restart the client before checking the item if it was already open while the client table was rebuilt.
