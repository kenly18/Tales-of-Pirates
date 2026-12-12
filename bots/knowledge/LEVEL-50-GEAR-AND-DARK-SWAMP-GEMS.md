# Level 50 gear and level 55 Dark Swamp guide

This guide combines the owner's current progression instructions for the bots. It is supplied gameplay guidance; live shop stock, item eligibility and server results remain authoritative.

## Level 50: prepare in Argent before Dark Swamp

1. Promote to the character's intended second class first.
2. Visit **Lamon** and buy the matching **Evanescence class chest** for 1 gold. Check that the bag has enough free slots before purchase and opening. The server chest script gives a fixed class set:
   
   | Class | Chest ID | Contents from the server script |
   |---|---:|---|
   | Crusader | 3410 | 1930, 1937, 1941, and two 3800 swords |
   | Champion | 3411 | 1933, 4287, 4284, 3803 |
   | Sharpshooter | 3412 | 1945, 1949, 1953, 3807 |
   | Cleric | 3413 | 1960, 1967, 1974, 3814 |
   | Seal Master | 3414 | 1957, 1964, 1971, 3811 |
   | Voyager | 3415 | 1978, 1982, 1986, 3818 |

3. At Lamon, compare the level-50 jewelry against worn and carried items. The shop stocks rings 334, 346–349 and necklaces 462–463 for 1 gold each. Buy only the usable upgrades needed for the necklace and ring slots; let the gear scorer compare their actual stats.
4. Before leaving town, visit the Apparel Seller matching the character model and the single Weapons Seller. All of these appearance items are free. The common **Virgo** armor family has body-specific head/helm, robe, gloves and shoes across Lance, Carsise, Phyllis and Ami. Use those matching pieces so the four models wear one consistent set family.
5. At the Weapons Seller, select only a weapon-apparel item compatible with the class and weapon type. The suggested stock IDs are Crusader 5087, Champion 5090, Sharpshooter 5095, Cleric/Seal Master 5091 and Voyager 5089.
6. Check both inventory and worn slots first. Buy only missing pieces. Keep the armor look consistent, avoid buying another appearance item for an already-filled slot, and do not accumulate duplicate apparel armor.

## Level 55: gem priorities while farming Dark Swamp

The priorities below are the owner's requested builds. They are not proof that every item in this server accepts every listed gem. Before socketing, verify the live item/gem compatibility and use the server's observed socket results. Do not risk valuable equipment when compatibility is unknown.

| Class | Gear slot | Start with | Upgrade later |
|---|---|---|---|
| Champion | Greatsword | Furious, Lustrious, Gem of Rage | Rage → Great Gem of Rage → Azrael's Glare |
| Champion | Armor | Gem of Colossus, Shining, Glowing | Colossus → Great Gem of Colossus → Undead Azrael |
| Champion | Gloves | Lustrious, Gem of Striking | Lustrious → Great Gem of Striking → Azrael's Aggregation |
| Champion | Boots | Gem of the Wind, Shadow | Wind → Great Gem of Wind → Azrael's Dance |
| Crusader | Each sword | Fiery, Lustrious, Gem of Rage | Rage → Great Gem of Rage → Azrael's Glare |
| Crusader | Armor | Gem of Colossus, Shining, Glowing | Colossus → Great Gem of Colossus → Undead Azrael |
| Crusader | Gloves | Lustrious, Gem of Striking | Lustrious → Great Gem of Striking → Azrael's Aggregation |
| Crusader | Boots | Gem of the Wind, Shadow | Wind → Great Gem of Wind → Azrael's Dance |
| Sharpshooter | Gun | Explosive, Lustrious, Gem of Striking | Striking → Great Gem of Striking → Azrael's Aggregation |
| Sharpshooter | Armor | Gem of Colossus, Shining, Glowing | Colossus → Great Gem of Colossus → Undead Azrael |
| Sharpshooter | Gloves | Gem of Striking, Lustrious | Striking → Great Gem of Striking → Azrael's Aggregation |
| Sharpshooter | Boots | Gem of the Wind, Shadow | Wind → Great Gem of Wind → Azrael's Dance |
| Cleric | Staff | Gem of Soul, Spirit, Shadow | Soul → Great Gem of Soul; Azrael's Light only if allowed in staffs |
| Cleric | Armor | Gem of Colossus, Shining, Glowing | Glowing → Azrael's Light; Colossus → Great Gem of Colossus |
| Cleric | Boots | Spirit, Shadow | No better upgrade from these four types |
| Seal Master | Staff | Gem of Soul, Spirit, Shadow | Soul → Great Gem of Soul → Azrael's Light |
| Seal Master | Armor | Gem of Colossus, Shining, Glowing | Colossus → Great Gem of Colossus → Undead Azrael |
| Seal Master | Boots | Spirit, Shadow | No better upgrade from these four types |
| Voyager | Dagger | Gem of Soul, Spirit, Shadow | Soul → Great Gem of Soul → Azrael's Light / Great Gem of Soul |
| Voyager | Armor | Gem of Colossus, Shining, Glowing | Colossus → Great Gem of Colossus → Undead Azrael |
| Voyager | Boots | Spirit, Shadow | No better upgrade from these four types |

## Fairy growth

The requested fairy experience rate is **20×** the original rate. The server variable `Server.Rates.Global.FairyEXP` controls the experience awarded by `Give_ElfEXP`; patch 019 sets the rate from 1 to 20. The local source and runtime resource copies are updated; the rate becomes active when GameServer loads the Lua settings on startup.

## Source and limits

- Lamon's shop is `server/GameServer/resource/script/MisScript/NpcScript01.lua`, `r_talk221()`.
- Evanescence chest item lists are `server/GameServer/resource/script/calculate/ItemEffect.lua`, `GiveRandomItems()`.
- Fairy growth is `server/GameServer/resource/script/calculate/variable.lua` and `functions.lua`, `Give_ElfEXP()`.
- Appearance stock is recorded in `builds/go-live/custom-apparel-vendors/npc-stock.csv`; the Virgo family has matching pieces across all four body types.
- Bot automation changes in this proposal request Lamon's chest/jewelry, a matched Virgo outfit and class-matched weapon apparel at level 50; class-specific gem context is shown at level 55 in Dark Swamp. CI and a live bot run still need to confirm the full behavior.
