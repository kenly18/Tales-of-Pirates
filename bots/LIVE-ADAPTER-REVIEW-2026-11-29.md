# Live adapter review — Claude, 2026-11-29

A review of ChatGPT's `topbots/adapter_top.py` (commits `32514aa`…`cf8d437`), done
against the pinned Mothanna source (`35d9e8fd9e526e659d2249a2670e9b5b175fb448`).

## Verified correct

| Area | Source checked | Result |
|---|---|---|
| Command numbers (19 used) | `NetCommand.h` bases and offsets | all match |
| Byte order | `Packet.cpp` (`htons`/`htonl`) | big-endian scalars; move paths are raw little-endian `Point` arrays |
| Frame | `SetPKParse(0,2,…)`, `GetPktHead` | u16 length that counts itself, no session field |
| RSA step | `ToClient.cpp`, `ProCirculateCS.cpp::SendPrivateKey` | SPKI DER key; 16-byte AES key, RSA-OAEP SHA-1, base64, sent in clear |
| AES envelope | `NetIF.cpp`, `GateServer.cpp` | AES-GCM, 16-byte IV, 12-byte tag, base64 + `\0` + IV |
| WPE counter | `ToClient.cpp`, `WPacket::WriteCmd` | u32 after the command for 1..500 and 6000..6500; reset on 355 and 438 |
| Login | `CProCirculate::Login`, `SC_Login` | account, BLAKE2s upper hex, MAC string, 911, 32125; slot layout with 34 equipment IDs |
| Map entry | `SC_EnterMap` | field order to the end of the attributes |
| Attributes | `ChaAttrType.h` | IDs 0,1,2,4,8,15,16,25–32 match |
| Move, pick-up, say, revive, ping | client senders | match |
| DDoS rule | `ToClient.cpp` | BEGIN/END ACTION are not counted; other commands are |

## Bugs found and fixed

1. **Missing see-type byte.** `SC_ChaBeginSee` reads a `chSeeType` byte before the
   actor base packet; the adapter did not, so every visible actor was misparsed and the
   bot would see nothing. (`MC_ENTERMAP` has no such byte; that part was right.)
2. **Instance attributes: 10 → 5.** `defITEM_INSTANCE_ATTR_NUM` is 5 (`ItemContent.h`);
   10 is `…_VER110`. Any character wearing gear with rolled stats broke parsing — for
   your own character this failed the login itself.
3. **Basic attack sent skill 0.** The GameServer looks the skill up
   (`GetSkillRecordInfo`) and refuses unknown IDs ("skill inexistence"). A basic attack
   is the character's default skill, `m_sDefSkillNo`, sent first in the skill bag.
4. **Keep-alives killed the reader.** The SDK sends a bare two-byte frame when a socket
   has been quiet for two seconds; the adapter treated a length under 4 as fatal, so
   the connection dropped at the first quiet moment. Now skipped, and the adapter sends
   its own keep-alives so `EnablePing` cannot time it out.

Also added: `CMD_CM_ENDACTION` before a new action (the server refuses a new action while
one runs), and no re-sending an attack the server is still carrying out.

## Added

- Party packets: `CP_TEAM_INVITE` (name), `CP_TEAM_ACCEPT`/`REFUSE` (inviter
  character ID), `CP_TEAM_LEAVE`; `PC_TEAM_INVITE`, `PC_TEAM_CANCEL`, and
  `PC_TEAM_REFRESH` roster handling that follows the client's `NetPCTeam` rules.
- `topbots/live_party.py` and `run_party.py`: one live party.
- `tests/mock_gate.py`: an offline GateServer stand-in with the same rules, and
  `tests/test_live.py` (4 tests). The original adapter fails all four; the fixed one
  passes, together with the 15 simulator tests.

## For the first real run

- Use ordinary accounts (GM level 0) for bots; one account per character; close the
  normal client for those accounts.
- `MaxIpLogin = 5` limits one machine to five logins, so one full party.
- If a login fails, `run_live.py` first, then send the GateServer console lines
  (`Packet CMD ID`, `WPE detected`, `ddos suspected`) together with the bot output.
