# Scripted character progression

The owner requested a single scripted bot with fleet start and stop controls. The proposed live controller is PartyMember. The deployed 100-character scripts use this controller for hunts, resupply and inventory cleanup. PR 12 improved the independent world controller but its launcher does not start those parties. Chest and book handling and NPC progression helpers now run on the party path. Prior experiments are available in Git history. This proposal supersedes the historical manager lease requirement for the scripted fleet.

The new dungeon and gem actions follow Event.cpp, PacketCmd_CS.cpp, objevent.txt and calculate/forge.lua. Gem combination requires a scroll, two separate matching bag slots, an affordable server quote and a returned result. Same-stack splitting and placing gems into gear sockets remain open. Live acceptance should observe one new character through both promotions, confirm Forsaken City map entry and record the bag before and after a combination. Review and live acceptance are pending.

## Solo progression review, December 3

A one-member profile now enables continuous solo progression through level 45.
The route searches the whole current map, recalculates each level, remembers
temporarily blocked camps and abandons targets after 20 seconds without damage.
Partial movement paths are continued. Critical HP triggers retreat and Cake
restocking. XP boost use is confirmed by inventory changes and renewed after
900 seconds. Gear is reconsidered after promotions and level changes.

Installed resource inspection found a walkable camp for every level from 1 to
44 on Garner. Coast, forest and mine spawn levels include 3, 5, 8, 9, 13, 15,
22, 31, 35, 36 and 38. The server's exp_and_level.lua gives reduced positive XP
for lower-level monsters, so the final levels can use the level-38 mine camps.
This is route coverage evidence. It does not measure leveling speed or prove a
complete live solo run. The default class follows body type. Existing jobs
continue along their compatible second promotion.

Focused tests cover the spawn-level gaps, abandoning a no-damage target,
renewing a consumed XP boost, and avoiding party fruit purchases for a solo
character. Live leveling and NPC acceptance remain pending.

## Owner's four-phase acceptance checklist

1. Safe combat. Verify spawn/login, fresh observations, valid targets, actual
   movement into range, skill use, healing/retreat, owned loot and decision/error
   logs in a live run. Existing packet and mock tests are supporting evidence.
2. Navigation and leveling. Verify A* legs, portals, blocked-route recovery,
   monster filtering, measured XP per minute and automatic camp changes.
   XP-rate reporting and sustained level-1 to 45 live evidence remain open.
3. Dungeons. Entrance rules, cooldowns, floor routes, boss behavior, death recovery,
   prioritized loot and exits require dungeon-specific implementation and tests.
   Forsaken City entry alone does not satisfy this phase.
4. Gems and equipment. Class-aware item scoring, retention, banking, cleanup,
   socketing and refining need explicit valuable-item protections.
   Current equipment choice compares eligibility and required level.
   Gem combination handles distinct matching stacks, with a quote check.
   Banking, socketing and refined item scoring remain open.

Each phase needs observed completion and failure-recovery evidence before being
described as operational. Review findings should become concrete fixes and
regression tests, with live results recorded separately from mocks.
