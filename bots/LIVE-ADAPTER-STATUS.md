# Mothanna DX9 live adapter status

This is a first live-connection layer for the Mothanna Tales of Pirate DX9 source
build in the user's Go-Live server checkout. It targets the source's GateServer
configuration: client version `32125`, TCP port `1973`, `CommEncrypt=1`, `RSAAES=1`,
and `WpeProtection=1`.

## Implemented from the matching source

- RSA public-key receipt and RSA-OAEP/SHA-1 exchange of a 16-byte AES key.
- AES-GCM packet bodies, base64 encoding, the 16-byte IV suffix, and the unencrypted
  two-byte packet-length header.
- Client WPE counters, including the reset on `CMD_CM_SEND_PRIVATE_KEY`.
- BLAKE2s-256 uppercase-hex password hashing and the version/platform fields used by
  this client build. Credentials are prompted locally and are not written to files.
- Character-list parsing and selecting a character by exact name.
- Map entry fields, self position and attributes, visible actor and ground-item
  updates, local say chat, and the server ping reply.
- Optional name mapping from this server's `monsterlist.txt`, `npclist.txt`, and
  `ItemInfo.txt`; table-confirmed NPCs, monsters, and players are classified separately.
- Explicit basic attack (using the character's default skill from its skill bag),
  terrain-aware movement, end-action, ground-item pickup, city revive, and local say
  chat packets.
- **Travel (A4)**: `CMD_CM_REQUESTTALK` requests dialogue from a visible table-confirmed
  NPC, and function selection is restricted to options actually received from that NPC.
  Runtime `CMD_MC_ENTERMAP` packets refresh the map, terrain, self attributes and bag,
  then clear stale map-local actors and handles. `go_to_town()` uses only Old Ticket
  (ItemInfo ID 3141, type 36) to return to the recorded spawn; it does not infer a city
  or invent a destination.
- SDK keep-alive frames: bare two-byte frames from the server are skipped, and the
  adapter sends its own when it has been quiet for two seconds.
- Party (GroupServer team) packets: invite by name, accept or refuse by inviter
  character ID, leave, open-invite tracking, and the roster from `CMD_PC_TEAM_REFRESH`
  (leader first). `party_members()` returns visible members; `party_roster()` all names.
- `live_party.py` and `run_party.py`: a leader invites the configured members; followers
  accept only their configured leader, follow, and attack the leader's target.
- **The bag** (2026-11-29): read at map entry and on every `enumACTION_KITBAG` update,
  with real names, counts, capacity and free slots in `me()`. It needs `ItemInfo.txt`
  (`--resource-dir`): a ship deed (type 43) carries an extra field, so the bag is only
  read when every item's type is known; otherwise `me().bag_known` stays False.
- **Looting**: ground items keep their source monster; between fights each party member
  walks within the 700-unit pick-up range of its party's drops and picks them up. The
  server's refusals (`enumACTION_ITEM_FAILED`) are read: protected or unpickable items
  are given up, a full bag pauses looting. Party drops are shared (`enumITEM_PROT_TEAM`).
- **Live appraiser** (`live_items.py`): each new item gets a verdict from the real item
  table (keep, quest, use, sell, stall, store, later). It never says drop, keeps anything
  unknown, and keeps every quest item. Verdicts are logged only; nothing is sold yet.
- **Potions** (`live_kit.py`): what each potion restores comes from
  `Server.Restore.Life` in `script/calculate/variable.lua`. Bots drink below a set HP or
  SP share, pick the potion that wastes least, respect each potion's cooldown, and never
  try at 0 SP (`ItemMedKit` refuses). The GameServer's consumable throttle is one
  `static` timestamp for the whole server (`Cmd_UseExpendItem`), so a use within 200 ms of
  anyone else's is silently ignored; bots confirm the potion left the bag and retry.
- **Reconnect supervision (A5)** (`run_party.py`): per-character credentials stay in
  process memory only; each reconnect is serialized, delayed with a capped backoff, and
  stopped after five failed attempts. A fresh login clears session-bound party state so
  leaders re-invite and followers rejoin. Offline tests cover disconnect and re-formation;
  no real-server reconnect was performed.
- **Movement refusal recovery (A6)** (`live_party.py`): only a move action's server-reported
  “bad path” or “can't move” failure triggers capped retry delays (2, 4, 8, 16, then 30
  seconds); the next normal movement request is planned through A2. The move notification
  carries the requested path rather than authoritative progress, so position-based stuck
  detection, random recovery steps, and human traces remain unimplemented.
- **B1–B7 timing and behavior (partial, offline-tested)** (`live_party.py`): reactions use
  a bounded ex-Gaussian delay; movement/combat increases that delay. Target, follow, and
  loot scans use server-visible entities within a configurable radius; drops have a
  randomized notice delay. Low-rate target variety preserves the live level/visibility
  checks; deaths temporarily raise the HP floor and retain the last-engaged monster type
  as an unconfirmed grudge. Idle bots can send a source-verified wave (`ACTION_FACE` 19,
  `POSE_WAVE` 18; see pinned `CompCommand.h`, `CharacterAction.h`, client
  `ProCirculateCS.cpp`, and server `CharacterPrl.cpp`). Decision, invite, move, attack,
  loot, and revive intervals are jittered. Rare-item excitement, chat reactions,
  hidden party status, sitting, wandering, and stall inspection remain open; the adapter
  has no authoritative rarity field or verified seat pose/height state.
- **C1–C5 daily-life controls (partial, offline-tested)** (`daily_life.py`,
  `run_party.py`, `live_party.py`): the runner supports evening, weekend, and night-owl
  local-time profiles, bounded long-tailed sessions, owner-pinned always-on testing, and
  randomized AFK breaks. A full bag triggers the existing source-gated return-to-spawn
  and pauses unsupported restock/sell/storage work. Offline stall mode is documented but
  never sent: the pinned source requires config and rejects dead, un-savable, or boat
  states. Anti-indulgence mode is deliberately never opt-in: bots do not send
  `CMD_CM_ANTIINDULGENCE`.
- **D1–D8 progress (partial, offline-tested; reviewed by Claude 2026-11-29)** (`adapter_top.py`,
  `live_progress.py`): `stat_points()`/`skill_points()` read ATTR_AP/ATTR_TP.
  `add_stat_points()` sends `CMD_CM_SYNATTR` 8 with points to **add** (the server sums
  them against ATTR_AP), and `upgrade_skill()` sends `CMD_CM_SKILLUPGRADE` 11 only with a
  point to spend. `equip()` checks body, level and job like `CanEquipItem`, and worn gear
  comes from the login look packet. The live party spends points in a per-bot class
  build and puts on higher-level gear it can wear, never mid-fight. Also available:
  mission-log request, repair ask/answer (needs a repair NPC's menu first), life-skill
  compose/break/found/cook with the exact grid counts, boat launch selection (needs a sail
  NPC), and targeted item use (fairy feed grid). Automatic quests, forging and gems,
  life-skill loops, sailing, maze/event runs and fairy acquisition remain open.
- **Class skills**: `skillinfo.txt` gives classes, active/passive, helpful/harmful,
  range and target type; heal, buff, debuff or damage is read from each skill's effect
  function in the Lua scripts. SP cost and cooldown come from the character's own skill
  bag (`CMD_MC_SYNSKILLBAG` keeps it current). Priorities follow the simulator: heal >
  buff > debuff > damage skill > basic attack, with an SP reserve for healers. Only
  skills aimed at one character are used; area skills, Recover and Revival are not yet.
- **Party health**: `CMD_MC_TEAM` gives each member's HP, SP and level, even out of sight.
- **Refusals**: `CMD_MC_FAILEDACTION` is read; "no target" makes a bot drop a stale target.
- An opt-in single-character auto-hunt loop that targets only table-matched monsters,
  pauses at low health, and limits target level and distance.
- **Terrain reader (A1)**: `terrain.py` reads the pinned Mothanna `<map>/<map>.blk`
  obstacle bitmap and `<map>/<map>.atr` attribute/island records. The live adapter
  exposes `walkable()`, `area()`, and `area_info()`; `move_to()` refuses blocked or
  out-of-bounds targets instead of sending a move that the server will reject.
- **Pathfinding (A2)**: live moves use bounded eight-neighbor A* on the 50-unit grid,
  require land/bridge area attributes, prohibit diagonal corner cuts, then string-pull
  and safely round corners. The move packet includes at most 32 points (`defMAX_POS_NUM`
  in the pinned client); missing terrain, unreachable destinations, and paths that
  exceed the cap are not sent.

## Source files used

- `server/GateServer/GateServer.cfg` — client version, port, encryption, RSA/AES, and
  WPE settings.
- `sources/Server/GateServer/src/ToClient.cpp` — public-key exchange, WPE counter
  validation, and GateServer login flow.
- `sources/Client/src/NetIF.cpp` — AES-GCM envelope and ping dispatch.
- `sources/Client/src/ProCirculateCS.cpp` — password hash, character selection,
  action payloads, and local chat.
- `sources/Client/src/PacketCmd_SC.cpp` — server packet and character-data layouts.
- `sources/Client/src/PacketCmd_CS.cpp` (`CS_RequestTalk`, `CS_SelFunction`) and
  `sources/Client/src/PacketCmd_SC.cpp` (`SC_TalkInfo`, `SC_FuncInfo`, `SC_EnterMap`) —
  NPC dialogue, menu options and map entry.
- `sources/Server/GameServer/src/CharacterPrl.cpp` and `NPC.cpp` — talk request routing
  and NPC script dispatch; `Character.cpp` (`MoveCity`) — spawn/city map switching.
- `server/GameServer/resource/script/calculate/ItemEffect.lua` (`Ticket`) and
  `calculate/variable.lua` (`TicketSys.Ticket[3141]`) — Old Ticket use and return point.
- `sources/Libraries/Server/sdk/src/Packet.cpp` — framing, scalar byte order, and
  client command counters.
- `sources/Libraries/Server/sdk/src/Comm.cpp`, `Receiver.cpp` — keep-alive frames.
- `sources/Libraries/common/include/ItemContent.h` — five instance attributes per item.
- `sources/Server/GameServer/src/CharacterPrl.cpp` — skill-action checks (skill must
  exist; a running action blocks a new one).
- `sources/Client/src/PacketCmd_SC.cpp` (`ReadChaKitbagPacket`), `GameServer/src/CharacterPacket.cpp`
  (`WriteKitbag`), `CharacterCmd.cpp` (`Cmd_PickupItem`), `FightAble.cpp` (`ItemCount`),
  `Libraries/common/src/ItemRecord.cpp` and `include/TableData.h` (ItemInfo columns),
  `ItemRecord.h` (item types), `JobType.h` (job names) — bag, loot and the item table.
- `GameServer/src/CharacterCmd.cpp` (`Cmd_UseExpendItem`), `Player.cpp` (`CMD_MC_TEAM`),
  `Character.cpp` (`FailedActionNoti`), client `STAttack.cpp` and `NetProtocol.h`
  (skill targets, `stNetUseItem`), `Libraries/common/include/SkillRecord.h` (`ESkillType`),
  and the server's `skillinfo.txt`, `script/calculate/variable.lua`, `ItemEffect.lua` and
  `skilleffect.lua` — potions and skills.
- `sources/Client/src/NetPkChat.cpp`, `NetChat.cpp`, and
  `sources/Server/GroupServer/src/GroupServerAppTeam.cpp` — team packets and roster rules.

## Limits to keep in mind

- **Live session verified (2026-11-30):** through `run_world.py`, all 20 test characters logged in, then cleanly logged out using the client logout command, and all 20 logged back in without error 1104. This verifies session cleanup and relogin only. It does not certify every combat, travel, shop, party, or long-session behavior; see [`LIVE-TEST-LOG.md`](LIVE-TEST-LOG.md).
- `tests/test_live.py` continues to exercise the adapter offline against `tests/mock_gate.py`, a GateServer stand-in built from the same source (RSA/AES-GCM, strict packet counter, keep-alives, actor and team packets).
- `terrain.py` is format-verified against synthetic files and the pinned Mothanna Garner `.blk`/`.atr` dimensions. The short live session was not a controlled A*/terrain or map-travel test.
- Fixed on 2026-11-29 after source review (see `LIVE-ADAPTER-REVIEW-2026-11-29.md`):
  missing see-type byte in `CMD_MC_CHABEGINSEE`, 10 instead of 5 item instance
  attributes, skill ID 0 for basic attacks, and keep-alive frames closing the reader.
- Table-confirmed NPCs are labeled `npc`; other unclassified non-player actors remain
  `unknown`. The command-line runner requires an explicit actor ID before sending an attack.
- `LiveWorldCatalog` is loaded when a full resource directory is supplied. It reads map
  names, CharacterInfo monster levels/HP/drops, static `CreateCha` spawn calls, and NPC
  positions from each map's `<map>npc.txt` table. It exposes monster and area values in
  `catalog.py`'s existing shapes, plus map-specific spawn clusters, NPC records, and the
  already-loaded live item/skill tables. It does not modify the simulator's invented
  module-level data.
- The catalog currently covers the pinned source's 41 maps, 122 spawned ordinary monster
  types, 1,649 bounded map/monster clusters, and 454 NPC records. Drop-list inconsistencies and
  unknown source references are retained as catalog diagnostics. Spawn calls generated
  dynamically by Lua are not executed or inferred.
- The offline simulator's `Player` remains separate from the live character brain. Live goal and party choices come from `live_character.py` and `live_society.py`; sharing the same decision core with the simulator remains backlog item K1.
- Equipment, safe navigation, quests, shops, storage, trades, stalls, and the AI
  advisor are not wired to this live protocol layer. Buff upkeep is by timer: the
  skill-state packets that say which buffs are active are not read yet. Gear stats
  (attack, defence, class limits) are not read from ItemInfo yet, so the live appraiser
  can't call an item an upgrade. Their `GameConnection` methods fail closed or return no
  data rather than guessing packets or game data.
- With no `--resource-dir`, movement retains the legacy direct two-point path because
  terrain is unavailable. Supplying a resource directory enables A1/A2 and fails closed
  when the current map's terrain files cannot be loaded.
- POI detours and stop-short behavior are not implemented; those need route intent and a
  live world catalog rather than invented map coordinates.
- **Forsaken City route (offline-tested only):** At the level goal, a character uses the
  synchronized "Forsaken City" event actor's world position in Argent; it does not guess
  a coordinate or send a portal-interaction packet. Travel starts only when that actor
  has been synchronized to the adapter, every party member's known level is within the
  source gate (30-45), and the catalog contains a mind-approved Forsaken City spot. The
  character then waits for the range-triggered map transition; the source trigger range
  is 350 units and the bot's 100-unit arrival threshold leaves a 250-unit margin. Go-Live
  patches 006/011 move the portal from the pinned source's time-gated Shaitan location to
  Argent and open its schedule continuously; patch 012 sets the arrival near the Seaport
  Commander. If the portal actor is absent, the bot stops its current action and waits
  without guessing a destination; it resumes when the actor is synchronized.
  The baseline dynamic Shaitan portal/notice route is not implemented, and no boat route
  is needed for the patched Argent path. `abandonedcity/entry.lua` checks only levels at
  entry; the Little Daniel generator recipe remains unverified because the pinned
  `NpcScript01.lua` resolves to an invalid symbolic link. No live travel was performed.
- NPC menus permit explicit, server-provided choices but do not yet plan multi-hop routes
  between maps. Boat travel remains unimplemented; no real-server travel was performed.
- Item names are shown as `item#<ID>` until the server's item table is loaded.
- Looting walks in a straight line to the drop, like following does.
- Auto-hunt is a basic-attack loop only; it does not heal, revive, loot, or navigate.
  Its cadence and map-coordinate radius have not been calibrated in a live session.

## Run

## Offline checks and protocol diagnostics

From the `bots/` folder, install the optional protocol dependency and run the offline suite:

```text
python -m pip install -r requirements-live.txt
python -m unittest discover -s tests -v
```

The retained `run_live.py` command-line tool can inspect the protocol, but it is not the Rule 0 live bot runner. Do not use it or `run_party.py` to run bot characters. Live bot characters must use `run_world.py` while an AI manager holds an active lease. See [`INDEX.md`](INDEX.md) for navigation and [`LIVE-TEST-LOG.md`](LIVE-TEST-LOG.md) for dated live evidence.

