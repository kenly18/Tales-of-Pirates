# Go-Live source security review

## Scope

- Repository: `mothannakhzaleh/TalesOfPirateDX9`
- Pinned revision: `35d9e8fd9e526e659d2249a2670e9b5b175fb448`
- Reviewed file: `sources/Server/GameServer/src/CharacterPrl.cpp`
- SHA-256 of that file: `3643D057344F08900CF1FE739FF788225A269EE6E6ABB2781BA951AEEA0A4B39`

## Finding

The PKO Dev advisory for the 2022 DX9 lineage identifies a client-reachable `CMD_CM_KITBAGTEMPlocks` handler gated by a fixed magic value and calling unrestricted Lua. A scan of this pinned GameServer source for `KITBAGTEMPlocks` and `7777` returned no matches. The packet switch contains the regular `CMD_CM_KITBAGTEMP_SYNC` handler, and the previous case ends with a `break`.

This is a narrow source check for the specific issue described in that advisory. It is not a complete security audit. The source still contains Lua execution paths for game/server functions, so internal server and database ports must remain restricted to the private homelab network.

## Binary limit

The four supplied server EXEs and bundled client EXE have unknown build provenance. Their hashes are recorded in [`baseline-binaries.sha256`](baseline-binaries.sha256), but a matching hash only identifies these files. It does not prove that the GameServer binary includes the source state reviewed above. Rebuild the client and server from the pinned source and keep the first login on localhost before moving to the isolated VLAN.

At the time of this narrow source review, no executable had been launched and no SQL script had been run. The separate Mothanna Go-Live copy was later compiled and brought up locally; the owner confirmed a successful login before the vendor edits. The vendor display and free purchase are still unverified. See the [current Go-Live status](../STATUS.md).

## Reference

- [PKO Dev security advisory and patch guidance](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-6)

