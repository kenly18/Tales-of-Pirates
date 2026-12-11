"""A small stand-in for the Mothanna DX9 GateServer, for testing the live adapter offline.

It follows the wire rules read from the matching C++ source:

* frames are a big-endian u16 length (counting itself) and a body; a bare 2-byte frame
  is a keep-alive and is ignored (Receiver.cpp / Comm.cpp);
* on connect the server sends CMD_MC_SEND_SERVER_PUBLIC_KEY (u16 size + DER SPKI);
* the client answers CMD_CM_SEND_PRIVATE_KEY in clear: base64 of RSA-OAEP(SHA-1) of a
  16-byte AES key; after that every body is base64(AES-GCM, 12-byte tag) + one spacer byte
  (whose value is ignored) + a 16-byte IV;
* every client command 1..500 and 6000..6500 carries a u32 counter that must equal the
  server's count for that socket, or the socket is dropped (ToClient.cpp WPE check);
* actor packets are written field by field the way CharacterPacket.cpp writes them,
  including the see-type byte and five instance attributes per item.

Several clients can connect to one MockGate; they share a tiny world with one monster,
so party invites, acceptance, following and assisting can be exercised end to end.
"""
from __future__ import annotations

import base64
import hashlib
import os
import socket
import struct
import threading
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def gcm_encrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    # The gate (ClientConnection::EncryptAES) appends a 12-byte GCM tag, not 16.
    enc = Cipher(algorithms.AES(key), modes.GCM(iv)).encryptor()
    out = enc.update(data) + enc.finalize()
    return out + enc.tag[:12]


def gcm_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    # A 16-byte tag (Python's AESGCM default) fails here, as it does on the real gate.
    dec = Cipher(algorithms.AES(key), modes.GCM(iv, data[-12:], min_tag_length=12)).decryptor()
    return dec.update(data[:-12]) + dec.finalize()

DEFAULT_SKILL = 25          # a basic-attack skill number; 0 is not a valid skill
MONSTER_ID, MONSTER_HANDLE = 0x50000001, 777

# Items used by the mock (ID: (name, type)); tests write the same rows to ItemInfo.txt.
ITEMS = {1: ("Short Sword", 1), 1847: ("Health Potion", 31), 3141: ("Old Ticket", 36),
         3142: ("Ship Deed", 43),
         4407: ("Wolf Fang", 41), 4999: ("Pirate Crest", 42), 5100: ("Unpickable Rock", 41),
         436: ("Newbie Chest", 36), 437: ("Winged Chest", 36), 6050: ("Newbie Strike", 34)}
DROPS = [(4407, 3), (4999, 1)]          # what the monster drops when it dies
HEAL, BOLT, TEMPEST = 97, 99, 101       # real skill IDs: Heal, Spiritual Bolt, Tempest Boost
KITS = {"Bram": {HEAL: (1, 5, 2000), BOLT: (1, 5, 3000), TEMPEST: (1, 5, 30000)}}  # id: (level, SP, resume ms)
RESTORE = {1847: 20, 1848: 80}          # Apple and Bread heal this much HP
BAG_SIZE = 24
PICKUP_DISTANCE = 700
NPC_ID = 0x70000001

_KEY = None
_KEY_LOCK = threading.Lock()


def _server_key():
    """One RSA key for the whole test run (the real server makes a 3072-bit key per socket)."""
    global _KEY
    with _KEY_LOCK:
        if _KEY is None:
            _KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        return _KEY


KEY_SETTLE = 0.05   # seconds the mock gate takes to start decrypting after the key


# ---------------- writers (mirror dbc::WPacket) ----------------
def u8(v): return struct.pack(">B", v & 0xFF)
def u16(v): return struct.pack(">H", v & 0xFFFF)
def u32(v): return struct.pack(">I", v & 0xFFFFFFFF)
def i32(v): return struct.pack(">i", v)
def seq(raw: bytes): return u16(len(raw)) + raw
def string(text: str): return seq(text.encode("cp1252") + b"\0")


def look(equipped: bool) -> bytes:
    out = u8(0) + u16(1) + u8(0) + u16(2001)          # syn type FULL, model, not a boat, hair
    for slot in range(34):
        if equipped and slot == 2:
            out += u16(15) + u32(9001) + u16(10)       # item ID, DB ID, required level
            out += u16(1) + u16(100) + u16(100) + u16(50) + u16(50)
            out += u8(3) + u8(1) + u8(1) + u32(0)     # forge, valid, tradable, expiry
            out += u8(1) + u32(123) + u32(456)         # has DB params: forge, instance ID
            out += u8(1) + b"".join(u16(26 + j) + u16(5) for j in range(5))  # 5 instance attrs
        else:
            out += u16(0) + u32(0) + u16(0)
    out += u8(0)                                       # PK control
    out += b"".join(u16(0) for _ in range(4))          # append look, all empty
    return out


def base(a: "Actor") -> bytes:
    return (u32(a.chaid) + u32(a.world_id) + u32(a.world_id) + string("") + u8(0)
            + u32(a.handle) + u8(1 if a.is_player else 2) + string(a.name) + string("")
            + u16(0) + u32(0) + string("") + string("") + u32(0) + string("") + u16(0)
            + i32(a.x) + i32(a.y) + i32(40) + u16(0) + u32(a.leader) + u8(1 if a.is_player else 0)
            + u8(0)                                         # side
            + u32(a.event_entity_id) + u8(a.event_entity_type) + u16(a.event_id)
            + string(a.event_name)
            + look(a.is_player))


def attrs(a: "Actor") -> bytes:
    pairs = [(0, a.level), (1, a.hp), (2, a.sp), (4, a.job), (31, a.max_hp), (32, 50), (8, 1000),
             (6, a.ap), (7, a.tp)]
    return u8(0) + u16(len(pairs)) + b"".join(u8(k) + i32(v) for k, v in pairs)


def kit_item(grid: int, item_id: int, count: int) -> bytes:
    """One kitbag entry the way CCharacter::WriteKitbag writes it."""
    out = u16(grid) + u16(item_id)
    if not item_id:
        return out
    out += u32(7000 + grid) + u16(1) + u16(count) + u16(10) + u16(10) + u16(0) + u16(0)
    out += u8(0) + u8(1) + u8(1) + u32(0)
    if ITEMS[item_id][1] == 43:
        out += u32(0x20000001)                  # the ship's world ID, only for ship deeds
    out += u32(0) + u32(0) + u8(0)
    return out


# item -> (kind, level needed, items given, skill taught): see Game.use_scripted.
SCRIPTED_ITEMS = {436: ("chest", 5, (6050, 437), None), 6050: ("book", 1, (), 475)}


def kitbag(sync: int, entries: list[tuple[int, int, int]], capacity: int | None = None) -> bytes:
    out = u8(sync) + (u16(capacity) if sync == 0 else b"")
    return out + b"".join(kit_item(*e) for e in entries) + struct.pack(">h", -1)


def skill_state() -> bytes:
    return u32(int(time.time() * 1000) & 0xFFFFFFFF) + u8(0)


class Actor:
    def __init__(self, chaid, world_id, handle, name, x, y, *, is_player, level=10, hp=200):
        self.chaid, self.world_id, self.handle, self.name = chaid, world_id, handle, name
        self.x, self.y, self.is_player, self.level = x, y, is_player, level
        self.hp = self.max_hp = hp
        self.sp, self.job = 50, 0
        self.ap, self.tp = 4, 1                # unspent attribute and skill points
        self.leader = 0
        self.event_entity_id, self.event_entity_type, self.event_id = 0, 0, 0
        self.event_name = ""
        self.skills = {DEFAULT_SKILL: (1, 0, 0)}
        self.bag: dict[int, tuple[int, int]] = {0: (1847, 5), 1: (3142, 1), 2: (1, 1)} if is_player else {}


class Session(threading.Thread):
    def __init__(self, gate: "MockGate", sock: socket.socket):
        super().__init__(daemon=True)
        self.gate, self.sock = gate, sock
        self.key: bytes | None = None
        self.key_at = 0.0
        self.counter = 0
        self.actor: Actor | None = None
        self.send_lock = threading.Lock()
        self.alive = True
        self.heartbeats_seen = 0

    def map_entry_payload(self, map_name: str, skill_bag: bytes | None = None) -> bytes:
        a = self.actor
        skills = skill_bag
        if skills is None:
            skills = (u16(DEFAULT_SKILL) + u8(0) + u16(len(a.skills)) + b"".join(
                u16(sid) + u8(1) + u8(lv) + u16(sp) + u16(0) + u16(0) + u32(resume) + u16(0)
                for sid, (lv, sp, resume) in sorted(a.skills.items())))
        return (u16(0) + u8(0) + u8(0) + u8(0) + u8(0) + string(map_name) + u8(1) + u32(0)
                + base(a) + skills + skill_state() + attrs(a)
                + kitbag(0, [(g, i, n) for g, (i, n) in sorted(a.bag.items())], BAG_SIZE)
                + b"\x00" * 40)

    # ---- transport ----
    def send(self, command: int, payload: bytes = b"") -> None:
        body = u16(command) + payload
        if self.key is not None:
            iv = os.urandom(16)
            # GateServer::EncryptAES leaves this spacer byte in its packet buffer;
            # the matching decryptor ignores its value.
            body = base64.b64encode(gcm_encrypt(self.key, iv, body)) + b"X" + iv
        with self.send_lock:
            try:
                # dbc packet: length, RPC session ID (4 bytes, never encrypted), then the body
                self.sock.sendall(u16(len(body) + 6) + u32(0) + body)
            except OSError:
                self.alive = False

    def heartbeat(self) -> None:
        with self.send_lock:
            try:
                self.sock.sendall(b"\x00\x02")
            except OSError:
                self.alive = False

    def recv_exact(self, n: int) -> bytes:
        data = b""
        while len(data) < n:
            part = self.sock.recv(n - len(data))
            if not part:
                raise ConnectionError("client closed")
            data += part
        return data

    def drop(self, why: str) -> None:
        self.gate.log.append(f"drop {self.actor.name if self.actor else '?'}: {why}")
        self.alive = False
        try:
            self.sock.close()
        except OSError:
            pass

    # ---- main loop ----
    def run(self) -> None:
        der = _server_key().public_key().public_bytes(serialization.Encoding.DER,
                                                      serialization.PublicFormat.SubjectPublicKeyInfo)
        self.send(943, u16(len(der)) + seq(der))
        try:
            while self.alive:
                n = struct.unpack(">H", self.recv_exact(2))[0]
                if n == 2:
                    self.heartbeats_seen += 1
                    continue
                if n < 8:
                    return self.drop(f"frame of {n} bytes has no session field and command")
                rest = self.recv_exact(n - 2)
                session, body = rest[:4], rest[4:]
                if session != b"\0\0\0\0":
                    return self.drop("client frames carry session 0")
                if self.key is not None and time.monotonic() - self.key_at < KEY_SETTLE:
                    # The real gate switches decryption on a moment after the key packet;
                    # anything sooner is read as plaintext and fails its WPE check.
                    return self.drop("encrypted packet arrived before the key was in use (WPE)")
                if self.key is not None:
                    if len(body) < 18:
                        return self.drop("bad AES envelope")
                    body = gcm_decrypt(self.key, body[-16:], base64.b64decode(body[:-17]))
                cmd = struct.unpack(">H", body[:2])[0]
                if 0 < cmd <= 500 or 6000 <= cmd <= 6500:
                    counter = struct.unpack(">I", body[2:6])[0]
                    if counter != self.counter:
                        return self.drop(f"WPE counter {counter} != {self.counter} (cmd {cmd})")
                    self.counter += 1
                    data = body[6:]
                else:
                    data = body[2:]
                self.handle(cmd, data)
        except (ConnectionError, OSError):
            pass
        finally:
            self.alive = False
            self.gate.leave(self)

    def handle(self, cmd: int, data: bytes) -> None:
        r = Reader(data)
        g = self.gate
        if cmd == 355:
            secret = base64.b64decode(r.string())
            key = _server_key().decrypt(secret, padding.OAEP(mgf=padding.MGF1(hashes.SHA1()),
                                                             algorithm=hashes.SHA1(), label=None))
            self.key = key[:16]
            self.key_at = time.monotonic()
        elif cmd == 431:
            account, digest, _mac = r.string(), r.string(), r.string()
            magic, version = r.u16(), r.u16()
            expected = hashlib.blake2s(g.passwords.get(account, "").encode()).hexdigest().upper()
            if magic != 911 or version != 32125 or digest != expected:
                # Real gate (ToClient.cpp, CM_LOGIN error branch): the GroupServer reply, which
                # starts with the code, copied, then the code appended again.
                self.send(931, u16(1001) + u16(1001))
                return
            if g.login_refusals:
                code = g.login_refusals.pop(0)
                self.send(931, u16(code) + u16(code))
                return
            names = g.char_lists.setdefault(account, [g.characters[account]] if g.characters.get(account) else [])
            slots = b"".join(u8(1) + string(n) + string("Newbie") + u16(10) + u16(1)
                             + b"".join(u16(0) for _ in range(34)) for n in names)
            pin_flag = u8(1 if g.pins.get(account) else 0)
            # 3 max; the listed characters plus one empty slot; then the PIN flag (TP_LOGIN)
            self.send(931, u16(0) + u8(3) + u8(len(names) + 1) + slots + u8(0) + pin_flag)
            self.account = account
        elif cmd == 346:                               # CMD_CM_CREATE_PASSWORD2
            pin = r.string()
            if g.pins.get(self.account) or not pin.isalnum():
                self.send(941, u16(534))
                return
            g.pins[self.account] = pin
            self.send(941, u16(0))
        elif cmd == 435:                               # CMD_CM_NEWCHA
            name, birth = r.string(), r.string()
            body, hair, face = r.u32(), r.u32(), r.u32()
            g.created.append((self.account, name, birth, body, hair, face))
            names = g.char_lists.setdefault(self.account, [])
            if birth not in ("Argent City", "Shaitan City", "Icicle Castle"):
                self.send(935, u16(527))
            elif not 1 <= body <= 4 or not 2554 <= face <= 2561:
                self.send(935, u16(520))
            elif any(name in n for n in g.char_lists.values()) or name in g.characters.values():
                self.send(935, u16(526))
            else:
                names.append(name)
                self.send(935, u16(0))
        elif cmd == 436:                               # CMD_CM_DELCHA (GroupServer TP_DELCHA)
            index, pin = r.u8(), r.string()
            names = g.char_lists.setdefault(self.account, [g.characters[self.account]]
                                            if g.characters.get(self.account) else [])
            if index >= len(names):
                self.send(936, u16(524))
            elif pin != g.pins.get(self.account, ""):
                self.send(936, u16(534))
            else:
                g.deleted.append((self.account, names.pop(index)))
                if g.characters.get(self.account) == g.deleted[-1][1]:
                    g.characters[self.account] = ""
                self.send(936, u16(0))
        elif cmd == 432:                               # CMD_CM_LOGOUT: the gate hangs up after it
            g.logouts.append(getattr(self, "account", None))
            self.drop("logout")
        elif cmd == 433:
            index = r.u8()
            names = g.char_lists.get(self.account, [])
            if index >= len(names):
                self.send(933, u16(524))
                return
            if not g.pins.get(self.account):
                self.send(933, u16(534))               # TP_BGNPLAY: no secondary password
                return
            self.character = names[index]
            self.actor = g.join(self)
            self.map_name = "garner"
            a = self.actor
            a.skills.update(KITS.get(a.name, {}))
            if a.name in KITS:
                a.job = 13                                  # Cleric
            bag = u16(DEFAULT_SKILL) + u8(0) + u16(len(a.skills)) + b"".join(
                u16(sid) + u8(1) + u8(lv) + u16(sp) + u16(0) + u16(0) + u32(resume) + u16(0)
                for sid, (lv, sp, resume) in sorted(a.skills.items()))
            self.send(516, self.map_entry_payload("garner", bag))
            g.introduce(self)
        elif cmd == 15:
            g.pings += 1
        elif cmd == 6:
            g.action(self, r)
        elif cmd == 7:
            g.actions.append((self.actor.name, "end"))
        elif cmd == 8:
            count = r.u8()
            values = [(r.u16(), r.u32()) for _ in range(count)]
            g.actions.append((self.actor.name, "stats", tuple(values)))
        elif cmd == 11:
            g.actions.append((self.actor.name, "skill_up", r.u16(), r.u8()))
        elif cmd == 6001:
            g.team_invite(self, r.string())
        elif cmd == 6002:
            g.team_accept(self, r.u32())
        elif cmd == 6004:
            g.team_leave(self)
        elif cmd == 1:
            g.log.append(f"say {self.actor.name}: {r.string()}")
        elif cmd == 301:
            npc_id, nested = r.u32(), r.u16()
            if npc_id != NPC_ID:
                return
            if nested == 302:
                r.u8()
                self.send(801, u32(npc_id) + u8(0) + string("Where would you like to go?"))
                self.send(802, u32(npc_id) + u8(0) + string("Choose a destination.")
                          + u8(2) + string("Travel to Ascaron") + string("Cancel") + u8(0))
            elif nested == 303:
                page, index = r.u8(), r.u8()
                if page == 0 and index == 0:
                    self.gate.switch_map(self, "ascaron")
        elif cmd == 23:
            g.actions.append((self.actor.name, "repair", r.u32(), r.u32(), r.u8(), r.u8()))
        elif cmd == 325:
            g.actions.append((self.actor.name, "mission_log"))
        elif cmd in (80, 81):
            kind, npc = r.u32(), r.u32()
            rest = [struct.unpack(">h", r.d[i:i + 2])[0] for i in range(r.p, len(r.d) - 1, 2)]
            g.actions.append((self.actor.name, "life_skill", cmd, kind, npc, tuple(rest)))
        elif cmd == 24:
            g.actions.append((self.actor.name, "repair_answer", r.u8()))
        elif cmd in (338, 341, 343):
            g.actions.append((self.actor.name, "boat", cmd))


class Reader:
    def __init__(self, data): self.d, self.p = data, 0
    def take(self, n):
        v = self.d[self.p:self.p + n]
        if len(v) != n:
            raise ValueError("short packet")
        self.p += n
        return v
    def u8(self): return self.take(1)[0]
    def u16(self): return struct.unpack(">H", self.take(2))[0]
    def u32(self): return struct.unpack(">I", self.take(4))[0]
    def seq(self): return self.take(self.u16())
    def string(self): return self.seq().split(b"\0", 1)[0].decode("cp1252")


class MockGate:
    def __init__(self, accounts: dict[str, tuple[str, str]], monster_hp: int = 3):
        """accounts: account -> (password, character name)."""
        self.passwords = {k: v[0] for k, v in accounts.items()}
        self.characters = {k: v[1] for k, v in accounts.items()}
        self.char_lists: dict[str, list[str]] = {}         # account -> character names
        self.pins = {k: "1234" for k, v in accounts.items() if v[1]}   # fresh accounts have none
        self.created: list[tuple] = []
        self.deleted: list[tuple] = []             # (account, character) removed by CM_DELCHA
        self.sessions: list[Session] = []
        self.lock = threading.RLock()
        self.log: list[str] = []
        self.actions: list[tuple] = []
        self.move_requests: list[str] = []
        self.fail_next_move = False
        self.move_fail_reason = 2                  # EFailedActionReason: 2 MOVEPATH, 0 ACTFORBID
        self.login_refusals: list[int] = []        # NetRetCode codes for the next logins
        self.logouts: list = []                    # accounts that sent CMD_CM_LOGOUT
        self.pings = 0
        self.invites: dict[int, int] = {}          # invitee chaid -> inviter chaid
        self.team: list[Session] = []              # one party is enough here
        self.monster = Actor(9999, MONSTER_ID, MONSTER_HANDLE, "Forest Spirit", 1200, 1000,
                             is_player=False, level=5, hp=monster_hp)
        self.npc = Actor(8888, NPC_ID, 778, "Shipyard Keeper", 1050, 1000, is_player=False)
        self.ground: dict[int, dict] = {}          # world ID -> {id, n, x, y, handle, owner_team}
        self.picks: list[tuple[str, int]] = []
        self.next_ground = 0x60000001
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self._next = 1
        self._stop = threading.Event()
        threading.Thread(target=self._accept, daemon=True).start()
        threading.Thread(target=self._tick, daemon=True).start()

    def _accept(self):
        while not self._stop.is_set():
            try:
                sock, _ = self.listener.accept()
            except OSError:
                return
            s = Session(self, sock)
            with self.lock:
                self.sessions.append(s)
            s.start()

    def _tick(self):
        """Keep-alives and pings, like the real GateServer."""
        n = 0
        while not self._stop.wait(0.5):
            n += 1
            for s in list(self.sessions):
                if s.alive and s.key is not None:
                    s.heartbeat()
                    if n % 4 == 0:
                        s.send(515, b"".join(u32(i) for i in range(5)))

    def close(self):
        self._stop.set()
        self.listener.close()
        for s in list(self.sessions):
            s.drop("server stopping")

    # ---- world ----
    def players(self):
        return [s for s in self.sessions if s.alive and s.actor]

    def join(self, s: Session) -> Actor:
        with self.lock:
            i = self._next
            self._next += 1
            return Actor(100 + i, 0x10000000 + i, 10 + i, getattr(s, "character", None) or self.characters[s.account],
                         1000 + 150 * i, 1000, is_player=True)

    def see(self, viewer: Session, a: Actor) -> None:
        npc = 0 if a.is_player else 1
        viewer.send(504, u8(0) + base(a) + u8(npc) + u8(0) + u16(0) + attrs(a) + skill_state())

    def introduce(self, s: Session) -> None:
        with self.lock:
            if s.map_name == "garner" and self.monster.hp > 0:
                self.see(s, self.monster)
            if s.map_name == "garner":
                self.see(s, self.npc)
            for other in self.players():
                if other is not s and other.map_name == s.map_name:
                    self.see(s, other.actor)
                    self.see(other, s.actor)

    def switch_map(self, s: Session, map_name: str) -> None:
        s.map_name = map_name
        s.actor.x, s.actor.y = 500, 500
        s.send(516, s.map_entry_payload(map_name))
        self.introduce(s)

    def use_scripted(self, s: Session, grid: int, item: int, n: int):
        """The two Go-Live use scripts the bots rely on, in their real shape:
        NewbieChest (ItemEffect.lua, chest 436: Lv 5 and 4 free slots; gives the Newbie Strike
        book 6050 and the next chest 437) and AddPlayerSkill (book 6050 teaches skill 475 at
        Lv 1-10, refused if already known), which ends in a skill bag sync."""
        a = s.actor
        kind, need_level, gives, skill = SCRIPTED_ITEMS[item]
        if a.level < need_level or (skill is not None and skill in a.skills):
            return self.fail(s, 3)
        if kind == "chest" and len(a.bag) > 24 - 4:
            return self.fail(s, 3)
        changes = []
        if n > 1:
            a.bag[grid] = (item, n - 1)
            changes.append((grid, item, n - 1))
        else:
            del a.bag[grid]
            changes.append((grid, 0, 0))
        for got in gives:
            free = next(g for g in range(24) if g not in a.bag)
            a.bag[free] = (got, 1)
            changes.append((free, got, 1))
        s.send(508, u32(a.world_id) + u32(0) + u8(6) + kitbag(9, changes))
        if skill is not None:
            a.skills[skill] = (1, 0, 0)
            bag = u16(DEFAULT_SKILL) + u8(0) + u16(len(a.skills)) + b"".join(
                u16(sid) + u8(1) + u8(lv) + u16(sp) + u16(0) + u16(0) + u32(resume) + u16(0)
                for sid, (lv, sp, resume) in sorted(a.skills.items()))
            s.send(510, u32(a.world_id) + bag)           # MC_SYNSKILLBAG
        self.actions.append((a.name, "use", item))

    def give_item(self, s: Session, grid: int, item_id: int, count: int = 1) -> None:
        s.actor.bag[grid] = (item_id, count)
        s.send(508, u32(s.actor.world_id) + u32(0) + u8(6)
               + kitbag(3, [(grid, item_id, count)]))

    def leave(self, s: Session) -> None:
        with self.lock:
            if s in self.team:
                self.team_leave(s)

    def by_name(self, name):
        return next((p for p in self.players() if p.actor.name.casefold() == name.casefold()), None)

    def by_chaid(self, chaid):
        return next((p for p in self.players() if p.actor.chaid == chaid), None)

    def roster(self, kind: int, members: list[Session]) -> None:
        payload = u8(kind) + u8(len(members)) + b"".join(
            u32(m.actor.chaid) + string(m.actor.name) + string("") + u16(0) for m in members)
        for m in set(members) | set(self.team):
            m.send(5002, payload)

    def team_invite(self, s: Session, name: str) -> None:
        with self.lock:
            target = self.by_name(name)
            if not target or target is s or target in self.team:
                self.log.append(f"invite refused: {name}")
                return
            if self.team and self.team[0] is not s:
                self.log.append("only the leader may invite")
                return
            self.invites[target.actor.chaid] = s.actor.chaid
            target.send(5001, string(s.actor.name) + u32(s.actor.chaid) + u16(0))
            self.log.append(f"{s.actor.name} invited {name}")

    def team_accept(self, s: Session, inviter_chaid: int) -> None:
        with self.lock:
            if self.invites.pop(s.actor.chaid, None) != inviter_chaid:
                self.log.append(f"{s.actor.name} accepted an invite that does not exist")
                return
            leader = self.by_chaid(inviter_chaid)
            if not self.team:
                self.team = [leader]
            self.team.append(s)
            for m in self.team:
                m.actor.leader = self.team[0].actor.world_id
            self.roster(1, self.team)
            self.log.append(f"{s.actor.name} joined {leader.actor.name}'s party")

    def team_leave(self, s: Session) -> None:
        with self.lock:
            if s not in self.team:
                return
            rest = [m for m in self.team if m is not s]
            self.roster(2, rest + [s])
            self.team = rest if len(rest) >= 2 else []

    def action(self, s: Session, r: Reader) -> None:
        world_id, _packet_id, kind = r.u32(), r.u32(), r.u8()
        if world_id != s.actor.world_id:
            self.log.append(f"{s.actor.name} sent an action for someone else")
            return
        if kind == 1:
            pts = r.seq()
            self.move_requests.append(s.actor.name)
            if self.fail_next_move:
                self.fail_next_move = False
                return s.send(520, u32(s.actor.world_id) + u8(1) + u8(self.move_fail_reason))  # FAILEDACTION
            x, y = struct.unpack_from("<ii", pts, len(pts) - 8)
            s.actor.x, s.actor.y = x, y
            points = tuple(struct.unpack_from("<ii", pts, offset)
                           for offset in range(0, len(pts), 8))
            self.actions.append((s.actor.name, "move", x, y, points))
            note = u32(s.actor.world_id) + u32(0) + u8(1) + u16(0) + seq(pts)
            for p in self.players():
                p.send(508, note)
        elif kind == 8:
            self.pickup(s, r.u32(), r.u32())
        elif kind == 11:
            self.use_item(s, r.u16(), struct.unpack(">h", r.take(2))[0])
        elif kind == 2:
            chmove, _fight = r.u8(), r.u8()
            if chmove == 2:
                r.seq()
            skill, target, handle = r.u32(), r.u32(), r.u32()
            if skill != DEFAULT_SKILL:
                return self.cast(s, skill, target, handle)
            if target != self.monster.world_id or handle != self.monster.handle or self.monster.hp <= 0:
                self.log.append(f"bad target {target}/{handle}")
                return s.send(520, u32(s.actor.world_id) + u8(2) + u8(5))   # FAILEDACTION: no target
            self.actions.append((s.actor.name, "attack", target))
            # Tell everyone who is hitting what (enumACTION_SKILL_SRC, target type 1).
            note = (u32(s.actor.world_id) + u32(0) + u8(3) + u8(0) + u16(0) + u16(0) + u32(skill)
                    + u32(1000) + u8(1) + u32(target) + i32(self.monster.x) + i32(self.monster.y) + u16(0))
            for p in self.players():
                p.send(508, note)
            self.damage_monster(s)
        elif kind == 19:
            angle, pose = r.u16(), r.u16()
            self.actions.append((s.actor.name, "emote", pose, angle))

    # ---- ground items (Cmd_PickupItem rules) ----
    def team_of(self, s: Session) -> set:
        return {m.actor.chaid for m in self.team} if s in self.team else {s.actor.chaid}

    def drop_loot(self, killer: Session, extra=()):
        for n, (item_id, count) in enumerate(list(DROPS) + list(extra)):
            wid = self.next_ground
            self.next_ground += 1
            g = {"id": item_id, "n": count, "x": self.monster.x + 40 * n, "y": self.monster.y,
                 "handle": 900 + n, "team": self.team_of(killer)}
            self.ground[wid] = g
            for p in self.players():
                p.send(506, u32(wid) + u32(g["handle"]) + u32(item_id) + i32(g["x"]) + i32(g["y"])
                       + u16(0) + u16(count) + u8(0) + u32(self.monster.world_id)
                       + u32(0) + u8(0) + u16(0) + string(""))

    def fail(self, s: Session, code: int):
        s.send(508, u32(s.actor.world_id) + u32(0) + u8(15) + u16(code))

    def pickup(self, s: Session, wid: int, handle: int):
        with self.lock:
            g = self.ground.get(wid)
            if not g or g["handle"] != handle:
                return self.fail(s, 1)                       # enumITEMOPT_ERROR_NONE
            if g["id"] == 5100:
                return self.fail(s, 4)                       # not pickable
            if s.actor.chaid not in g["team"]:
                return self.fail(s, 12)                      # protected
            if ((g["x"] - s.actor.x) ** 2 + (g["y"] - s.actor.y) ** 2) ** 0.5 > PICKUP_DISTANCE:
                return self.fail(s, 8)                       # too far
            bag = s.actor.bag
            grid = next((k for k, (i, _n) in bag.items() if i == g["id"]), None)
            if grid is None:
                grid = next((k for k in range(BAG_SIZE) if k not in bag), None)
            if grid is None:
                return self.fail(s, 2)                       # bag full
            have = bag.get(grid, (g["id"], 0))[1]
            bag[grid] = (g["id"], have + g["n"])
            del self.ground[wid]
            for p in self.players():
                p.send(507, u32(wid))
            s.send(508, u32(s.actor.world_id) + u32(0) + u8(6) + kitbag(3, [(grid, g["id"], have + g["n"])]))
            self.picks.append((s.actor.name, g["id"]))

    # ---- skills, SP, party status and potions ----
    def sync_hp(self, a: Actor):
        """SYNATTR to the character itself, CMD_MC_TEAM to its party (Player.cpp)."""
        owner = next((p for p in self.players() if p.actor is a), None)
        if owner:
            owner.send(509, u32(a.world_id) + u8(0) + u16(2) + u8(1) + i32(a.hp) + u8(2) + i32(a.sp))
        for m in self.team:
            if m.actor is not a and owner in self.team:
                m.send(519, u32(a.world_id) + i32(a.hp) + i32(a.max_hp) + i32(a.sp) + i32(50)
                       + i32(a.level) + b"\x00" * 8)

    def damage_monster(self, s: Session):
        """One hit; at 0 HP everyone gets the HP sync, the despawn and the drops."""
        self.monster.hp -= 1
        for p in self.players():
            p.send(509, u32(self.monster.world_id) + u8(0) + u16(1) + u8(1) + i32(self.monster.hp))
        if self.monster.hp <= 0:
            for p in self.players():
                p.send(505, u8(0) + u32(self.monster.world_id))
            self.log.append(f"monster defeated by {s.actor.name}")
            self.drop_loot(s)

    def hurt(self, name: str, hp: int):
        a = next(p.actor for p in self.players() if p.actor.name == name)
        a.hp = hp
        self.sync_hp(a)

    def cast(self, s: Session, skill: int, target: int, handle: int):
        me = s.actor
        if skill not in me.skills:
            return s.send(520, u32(me.world_id) + u8(2) + u8(4))        # FAILEDACTION: no such skill
        _lv, cost, _resume = me.skills[skill]
        if me.sp < cost:
            return s.send(520, u32(me.world_id) + u8(2) + u8(0))
        me.sp -= cost
        if skill == HEAL:
            t = next((p.actor for p in self.players() if p.actor.world_id == target), None)
            if t is None:
                return s.send(520, u32(me.world_id) + u8(2) + u8(5))
            t.hp = min(t.max_hp, t.hp + 100)
            self.sync_hp(t)
        elif skill == BOLT and target == self.monster.world_id and self.monster.hp > 0:
            self.damage_monster(s)
        self.sync_hp(me)
        self.actions.append((me.name, "cast", skill, target))

    def use_item(self, s: Session, grid: int, target_grid: int):
        now = time.monotonic()
        # Cmd_UseExpendItem keeps one static timestamp for the whole server: a second use
        # within 200 ms is silently treated as done.
        if now - getattr(self, "_last_use", -1) < 0.2:
            self.log.append(f"throttled use by {s.actor.name}")
            return
        self._last_use = now
        a = s.actor
        item, n = a.bag.get(grid, (0, 0))
        if item == 3141 and target_grid == -1:
            if n > 1:
                a.bag[grid] = (item, n - 1)
                entry = (grid, item, n - 1)
            else:
                del a.bag[grid]
                entry = (grid, 0, 0)
            s.send(508, u32(a.world_id) + u32(0) + u8(6) + kitbag(9, [entry]))
            self.actions.append((a.name, "return", item))
            return self.switch_map(s, "ascaron")
        if item in SCRIPTED_ITEMS and target_grid == -1:
            return self.use_scripted(s, grid, item, n)
        if item not in RESTORE or target_grid != -1:
            return self.fail(s, 3)
        if a.hp <= 0 or a.sp <= 0:                      # ItemMedKit: UseItemFailed at 0 HP or SP
            self.log.append(f"{a.name} can't drink at 0 SP")
            return
        a.hp = min(a.max_hp, a.hp + RESTORE[item])
        if n > 1:
            a.bag[grid] = (item, n - 1)
            entry = (grid, item, n - 1)
        else:
            del a.bag[grid]
            entry = (grid, 0, 0)
        s.send(508, u32(a.world_id) + u32(0) + u8(6) + kitbag(9, [entry]))
        self.sync_hp(a)
        self.actions.append((a.name, "drink", item))
