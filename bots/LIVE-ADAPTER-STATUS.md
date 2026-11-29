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
  `ItemInfo.txt`; this keeps NPC actors unclassified even when their packet shape is
  similar to a monster.
- Explicit basic attack, direct two-point movement, ground-item pickup, city revive,
  and local say chat packets.
- An opt-in single-character auto-hunt loop that targets only table-matched monsters,
  pauses at low health, and limits target level and distance.

## Source files used

- `server/GateServer/GateServer.cfg` — client version, port, encryption, RSA/AES, and
  WPE settings.
- `sources/Server/GateServer/src/ToClient.cpp` — public-key exchange, WPE counter
  validation, and GateServer login flow.
- `sources/Client/src/NetIF.cpp` — AES-GCM envelope and ping dispatch.
- `sources/Client/src/ProCirculateCS.cpp` — password hash, character selection,
  action payloads, and local chat.
- `sources/Client/src/PacketCmd_SC.cpp` — server packet and character-data layouts.
- `sources/Libraries/Server/sdk/src/Packet.cpp` — framing, scalar byte order, and
  client command counters.

## Limits to keep in mind

- No live connection or gameplay run has been performed. This adapter has only been
  checked against the source packet definitions, so the first login should be treated
  as a protocol integration check.
- Visible non-player actors are labeled `unknown`; the current packet subset does not
  distinguish monsters from NPCs. The command-line runner requires an explicit actor
  ID before sending an attack.
- The adapter is not yet wired into the autonomous `Player` bot loop. The simulator's
  `catalog.py` contains invented map coordinates, monster levels, and item data; the
  live runner does not consume those values.
- Skill names, inventory grids, item names, potions, equipment, safe navigation,
  party, quests, shops, storage, trades, stalls, and the AI advisor are not wired to
  this live protocol layer. Their `GameConnection` methods fail closed or return no
  data rather than guessing packets or game data.
- Direct movement sends a straight two-point path and does not route around terrain.
- Item names are shown as `item#<ID>` until the server's item table is loaded.
- Auto-hunt is a basic-attack loop only; it does not heal, revive, loot, or navigate.
  Its cadence and map-coordinate radius have not been calibrated in a live session.

## Run

From the `bots` folder, install the optional dependency and start the local GateServer
connection tool:

```text
python -m pip install -r requirements-live.txt
python run_live.py --account YOUR_ACCOUNT --character "Your Character"
```

The password is requested in a hidden prompt. Stop the regular client session for that
account before connecting the tool, because the account may be limited to one active
session. `--host` and `--port` can override the local defaults. Use `list` to inspect
visible IDs; `attack <id>` sends one explicit basic attack. To map server actor names
and item IDs, pass the path to `server/GameServer/resource` with `--resource-dir`. An
optional, limited hunt loop can be started with `--auto-hunt --resource-dir <path>`;
it pauses when HP reaches 35% and stops when you press Ctrl+C.

