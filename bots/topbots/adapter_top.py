"""The real Tales of Pirates connection. Not written yet, on purpose.

Everything else in topbots works against game.GameConnection. This class is where a
bot will speak the game's actual network protocol to GateServer (TCP 1973), and none of
it can be guessed safely: packet layouts differ between 1.3x, 2.x and source-built
servers. With your files we fill it in from the source code, which defines every
command. Client-to-server ones are named like CMD_CM_..., the naming seen in the
2022 DX9 backdoor (CMD_CM_KITBAGTEMPlocks).

What we'll pull out of your source, in this order:

  1. Framing: how a packet's length and command number are written on the wire.
  2. Encryption: what GateServer.cfg's CommEncrypt = 1 does to the bytes, and any key
     exchange. Test whether your client still connects with CommEncrypt = 0 on the
     closed lab network; if it does, start there.
  3. Login: every packet from "connect to 1973" to "standing in Argent City": account,
     password (how the client hashes it), character list, choosing a character.
  4. World updates: players and monsters appearing, moving, attacking, health, deaths;
     items dropping; buffs and debuffs; party members; chat. These feed me(), nearby(),
     party_members() and chat_since().
  5. Actions: move, attack, skills, sit, pick up, use and equip items, drop, revive.
  6. Towns: NPC shops (buy, sell), storage (deposit, withdraw), quest NPCs (take and
     hand in the class quests), and the stall ("Set Stall"): open it, price items,
     see other stalls, buy from one, and the message a seller gets for each sale.
  7. People: party invite, accept, leave; the trade window (two-sided: both players
     confirm), including gold; whisper, party and world chat.
  8. Keep-alive: GateServer drops quiet connections (EnablePing), so we answer pings.

Rules to read in the source, because the simulator only guesses them:
  - the party size limit, and how experience and quest kills are shared in a party
  - whether storage is shared by all characters on an account (then a bot can pass
    items to its stall alt through storage instead of trading)
  - whether a stall stays open when its character logs out (offline stalls are a mod)
  - stat points and skill points per level, and how skills are learned (books, NPCs)

And from the data tables in the server's resource folder:
  - ItemInfo.txt: every item's name, type, level, class limits, price, stack size
    (this replaces catalog.ITEMS, so the bots judge real items)
  - SkillInfo.txt: each class's skills (this replaces catalog.SKILLS and KITS)
  - CharacterInfo.txt: monsters, their levels and drops (this replaces MONSTERS)
  - map coordinates of hunting areas, towns, NPCs and a good spot for stalls
"""
from __future__ import annotations


class TopConnection:
    """One bot (or its stall alt) logged in to your real server. Implements game.GameConnection."""

    def __init__(self, host: str, port: int, account: str, password: str, character: str):
        self.host, self.port = host, port
        self.account, self.password, self.character = account, password, character
        raise NotImplementedError("needs the packet definitions from your server's source code")
