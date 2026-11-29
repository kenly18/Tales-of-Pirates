# Claude review of the Go-Live build — 2026-11-29

Reviewed: this repository at `648c101`, and the Mothanna source at the pinned commit `35d9e8fd` (server, shared libraries and client network code).

## Security

1. **The 2022 DX9 backdoor is absent at the pinned commit.** Confirmed independently: `CharacterPrl.cpp` has only the normal `CMD_CM_KITBAGTEMP_SYNC` handler; no `KITBAGTEMPlocks`, no `7777` gate.
2. **Two other paths run Lua text, and Lua can reach the operating system.** `Script.cpp` calls `luaL_openlibs`, which loads `os` and `io`, so any Lua the server runs can call `os.execute`.
   - `&lua` and `&lua_all` (`CharacterSuperCmd.cpp`) run any Lua for an account with **game-master level 1 or higher**. Rule: bot accounts and test accounts never get a GM level; only the owner's own admin account does.
   - `CMD_MM_DO_STRING` (`GameAppNet.cpp`) runs Lua sent between servers. Clients can't send it: GateServer forwards only the client command ranges (`CMD_CM_*` to GameServer, `CMD_CP_*` to GroupServer; `ToClient.cpp`, default case). It stays safe only while ports 1971/1975/1978 are never reachable from outside the machine.
   - **Patch:** `patches/002-lua-no-os.patch` removes `os.execute`, `os.remove`, `os.rename`, `os.tmpname`, `os.exit` and `io.popen` right after `luaL_openlibs` (the advisory's own recommendation). Before applying, search the server's `resource/script` folder for those six names; if a script uses one, tell Claude and we'll adjust.
3. **It's running on the owner's Windows workstation, not in the planned isolated VM.** Binding everything to `127.0.0.1` was the right call and keeps it off the network. Still: the server EXEs and the bundled client have unknown provenance (`setup/baseline-binaries.sha256`), so run the self-built EXEs, not the supplied ones, and move to the planned game01 VM (VLAN 70, no internet, snapshots, Sysmon + Wazuh) before adding anything else, bots included.

## What the bots need from this build

Read from the source; nothing below has been tried against the running server yet.

| Item | Where | What it means for a bot |
|---|---|---|
| Framing | `SetPKParse(0, 2, …)` in `NetIF.cpp` and `ToClient.cpp` | Each packet starts with a 2-byte length. |
| Encryption | `GateServer.cfg` `[ToClient] RSAAES = 1`, `CommEncrypt = 1`; `ToClient.cpp` OnConnected, `NetIF.cpp` | On connect the server sends a 3072-bit RSA public key (`CMD_MC_SEND_SERVER_PUBLIC_KEY`); the client generates an AES key, sends it back RSA-encrypted, and from then on every packet is AES-GCM with a 12-byte tag and a random 16-byte IV appended. A Python bot can do this with the `cryptography` package. |
| Anti-tamper | `WpeProtection = 1`, `WpeVersion = 0xE44CF`, `DDoSProtection = 1` | Extra checks on packet contents and order; still to read. |
| Logins per address | `MaxIpLogin = 5` | Ten bots plus you from one machine would be refused: raise it in the lab copy. |
| Client scripts | `NetIF.cpp` loads `scripts/lua/apple.luc` and `pear.luc` at start | Compiled client-side Lua; may take part in login. Still to check. |
| Offline mode | `CMD_CM_OFFLINE_MODE` → `CMD_TM_OFFLINE_MODE` | The server can keep a character in the world with no client attached (offline stalls). A possible route for server-side bots later. |

## Plan for one working party

1. Move the build to game01, or at least confirm the running EXEs are the self-built ones.
2. Claude writes `topbots/adapter_top.py` from the source: handshake and encryption, login, character list, enter the map, then the `party_members`, invite, accept, move, attack and chat packets.
3. A probe script (`python -m topbots.probe`) runs on the server machine and prints each step (connected, key exchange, login reply, characters, in the world), so problems show up one step at a time.
4. With two bot accounts working: invite, accept, follow, fight together. Then a full party.

## Not in the repository

The owner mentioned bot work done with ChatGPT; `bots/` is unchanged since `d9613df`. If there's bot code or notes, push them so both AIs work from the same copy.
