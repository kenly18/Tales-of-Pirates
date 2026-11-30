"""Live connection for the Mothanna Tales of Pirate DX9 build.

The wire format here is taken from its matching client and GateServer source. This
adapter is deliberately a small live bridge: it logs in, observes visible actors and
ground items, and exposes a few source-backed actions. The simulator's made-up world
data and its higher-level town/quest/economy automation are not used here.

Live mode needs the optional ``cryptography`` package. See LIVE-ADAPTER-STATUS.md.
"""
from __future__ import annotations

import base64
import hashlib
import math
import os
import queue
import socket
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .game import Entity, Me
from .live_items import JOB_NAMES, ItemTable
from .live_catalog import LiveWorldCatalog
from .live_kit import RestoreTable, SkillTable
from .terrain import TerrainMap
from .safety import SendRateLimiter


VERSION = 32125
GATE_PORT = 1973
MAX_FRAME = 16 * 1024

CM_SAY = 1
CM_BEGIN_ACTION = 6
CM_END_ACTION = 7
CM_DIE_RETURN = 10
CM_PING = 15
CM_SYNATTR = 8
CM_SKILL_UPGRADE = 11
CM_ITEM_REPAIR_ASK = 23
CM_ITEM_REPAIR_ASR = 24
CM_ITEM_FORGE_ASK = 25
CM_ITEM_FORGE_ASR = 26
CM_LIFESKILL_ASR = 80
CM_LIFESKILL_ASK = 81
CM_MISLOG = 325
CM_CREATE_BOAT = 338
CM_BOAT_LUANCH = 341
CM_BOAT_SELECT = 343
CM_REQUESTTRADE = 308
CM_TRADEITEM = 309
CM_CHARTRADE_REQUEST = 312
CM_CHARTRADE_ACCEPT = 313
CM_CHARTRADE_REJECT = 314
CM_CHARTRADE_CANCEL = 315
CM_CHARTRADE_ITEM = 316
CM_CHARTRADE_VALIDATEDATA = 317
CM_CHARTRADE_VALIDATE = 318
CM_CHARTRADE_MONEY = 319
CM_STALL_ALLDATA = 330
CM_STALL_OPEN = 331
CM_STALL_BUY = 332
CM_STALL_CLOSE = 333
CM_STALLSEARCH = 87
CM_SEND_PRIVATE_KEY = 355
CM_LOGIN = 431
CM_BGNPLAY = 433

MC_SAY = 501
MC_CHABEGINSEE = 504
MC_CHAENDSEE = 505
MC_ITEMBEGINSEE = 506
MC_ITEMENDSEE = 507
MC_NOTIACTION = 508
MC_SYNATTR = 509
MC_SYNSKILLBAG = 510
MC_TEAM = 519
MC_FAILEDACTION = 520
MC_PING = 515
MC_ENTERMAP = 516
MC_TALK_PAGE = 801
MC_FUNC_PAGE = 802
MC_CLOSE_TALK = 803
MC_LOGIN = 931
MC_BGNPLAY = 933

CP_SAY2TRADE = 6401
CP_SAY2ALL = 6402
CP_SAY2YOU = 6403
CP_SAY2TEM = 6404
CP_SAY2GUD = 6405
CP_FRND_INVITE = 6011
CP_FRND_ACCEPT = 6012
CP_FRND_REFUSE = 6013
CP_FRND_DELETE = 6014
MC_SEND_SERVER_PUBLIC_KEY = 943

CM_REQUEST_TALK = 301
CM_TALK_PAGE = 302
CM_FUNC_ITEM = 303

# GroupServer team (party) commands, forwarded by the GateServer (NetCommand.h).
CP_TEAM_INVITE = 6001
CP_TEAM_ACCEPT = 6002
CP_TEAM_REFUSE = 6003
CP_TEAM_LEAVE = 6004
PC_TEAM_INVITE = 5001
PC_TEAM_REFRESH = 5002
PC_TEAM_CANCEL = 5003
TEAM_MAX_MEMBERS = 5

# The SDK sends a bare two-byte length frame as a keep-alive (Comm.cpp) and the
# receiver ignores frames no longer than the length field (Receiver.cpp).
HEARTBEAT_FRAME = b"\x00\x02"
HEARTBEAT_SECONDS = 2.0
INSTANCE_ATTR_COUNT = 5  # defITEM_INSTANCE_ATTR_NUM in ItemContent.h
PICKUP_DISTANCE = 700    # defPICKUP_DISTANCE in CompCommand.h
KITBAG_INIT = 0          # ESynKitbagType: enumSYN_KITBAG_INIT
ITEM_APPEAR_MONSTER = 0  # EItemAppearType: enumITEM_APPE_MONS
ACTION_FAILURES = {0: "actions forbidden now", 1: "still busy", 2: "bad path", 3: "can't move",
                   4: "no such skill", 5: "no target", 6: "no such item", 7: "wrong caster"}  # EFailedActionReason
ITEM_ERRORS = {          # EItemOptRet in CompCommand.h
    1: "no such item", 2: "bag full", 3: "can't be used", 4: "can't be picked up",
    7: "bag locked", 8: "too far", 11: "busy", 12: "protected for another player",
    13: "wrong terrain", 16: "invalid item",
}

ACTION_MOVE = 1
ACTION_SKILL = 2
ACTION_SKILL_SRC = 3
ACTION_KITBAG = 6        # EActionType in CompCommand.h
ACTION_ITEM_PICK = 8
ACTION_ITEM_USE = 11
ACTION_ITEM_FAILED = 15
ACTION_LEAN = 16
ACTION_FACE = 19
POSE_WAVE = 18

ATTR_LEVEL = 0
ATTR_HP = 1
ATTR_SP = 2
ATTR_JOB = 4
ATTR_GOLD = 8
ATTR_XP = 15
ATTR_XP_NEXT = 16
ATTR_STR = 25
ATTR_DEX = 26
ATTR_AGI = 27
ATTR_CON = 28
ATTR_STA = 29
ATTR_LUK = 30
ATTR_MAX_HP = 31
ATTR_MAX_SP = 32


class ProtocolError(RuntimeError):
    """The server sent a packet that does not match the selected DX9 protocol."""


@dataclass(frozen=True)
class NpcDialogue:
    npc_id: int
    page: int
    text: str
    options: tuple[str, ...] = ()
    missions: tuple[tuple[str, int], ...] = ()


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def _read(self, size: int) -> bytes:
        end = self.pos + size
        if end > len(self.data):
            raise ProtocolError(f"packet ended at byte {self.pos}, wanted {size} more")
        value = self.data[self.pos:end]
        self.pos = end
        return value

    def u8(self) -> int:
        return self._read(1)[0]

    def u16(self) -> int:
        return struct.unpack(">H", self._read(2))[0]

    def u32(self) -> int:
        return struct.unpack(">I", self._read(4))[0]

    def i32(self) -> int:
        return struct.unpack(">i", self._read(4))[0]

    def sequence(self) -> bytes:
        return self._read(self.u16())

    def string(self) -> str:
        return self.sequence().split(b"\0", 1)[0].decode("cp1252", errors="replace")


def _u16(value: int) -> bytes:
    return struct.pack(">H", value & 0xFFFF)


def _u32(value: int) -> bytes:
    return struct.pack(">I", value & 0xFFFFFFFF)


def _i32(value: int) -> bytes:
    return struct.pack(">i", int(value))


def _string(value: str) -> bytes:
    raw = value.encode("cp1252", errors="replace") + b"\0"
    if len(raw) > 0xFFFF:
        raise ValueError("game strings are limited to 65534 bytes")
    return _u16(len(raw)) + raw


def _sequence(raw: bytes) -> bytes:
    if len(raw) > 0xFFFF:
        raise ValueError("game sequences are limited to 65535 bytes")
    return _u16(len(raw)) + raw


def _load_live_tables(resource_dir: str | Path) -> tuple[set[str], set[str], dict[int, str]]:
    """Load only names and item IDs needed for safe live actor classification."""
    root = Path(resource_dir)
    required = (root / "monsterlist.txt", root / "npclist.txt", root / "ItemInfo.txt")
    missing = [path.name for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"resource folder is missing: {', '.join(missing)}")

    def names(path: Path) -> set[str]:
        result = set()
        for line in path.read_text(encoding="cp1252", errors="replace").splitlines():
            fields = line.split("\t")
            if len(fields) > 1 and not fields[0].lstrip("/").casefold().startswith("id"):
                name = fields[1].strip().casefold()
                if name:
                    result.add(name)
        return result

    item_names: dict[int, str] = {}
    for line in (root / "ItemInfo.txt").read_text(encoding="cp1252", errors="replace").splitlines():
        fields = line.split("\t")
        if len(fields) > 1:
            try:
                item_names[int(fields[0].strip())] = fields[1].strip()
            except ValueError:
                continue
    return names(required[0]), names(required[1]), item_names


def _der_length(data: bytes, offset: int) -> tuple[int, int]:
    first = data[offset]
    offset += 1
    if first < 0x80:
        return first, offset
    count = first & 0x7F
    if count == 0 or count > 4 or offset + count > len(data):
        raise ProtocolError("invalid DER length in server RSA key")
    return int.from_bytes(data[offset:offset + count], "big"), offset + count


def _rsa_public_key(der: bytes):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    try:
        return serialization.load_der_public_key(der)
    except ValueError:
        # Crypto++ Save() may provide the PKCS#1 (n, e) sequence rather than SPKI.
        if not der or der[0] != 0x30:
            raise ProtocolError("server RSA key is not a supported DER public key")
        outer_len, pos = _der_length(der, 1)
        end = pos + outer_len
        if end > len(der) or der[pos] != 0x02:
            raise ProtocolError("server RSA key has an unexpected DER structure")
        n_len, pos = _der_length(der, pos + 1)
        n = int.from_bytes(der[pos:pos + n_len], "big")
        pos += n_len
        if pos >= end or der[pos] != 0x02:
            raise ProtocolError("server RSA key is missing its exponent")
        e_len, pos = _der_length(der, pos + 1)
        e = int.from_bytes(der[pos:pos + e_len], "big")
        return rsa.RSAPublicNumbers(e, n).public_key()


def _read_actor_base(r: _Reader) -> dict:
    actor = {
        "character_id": r.u32(),
        "id": r.u32(),
        "comm_id": r.u32(),
    }
    r.string()  # communication name
    r.u8()      # GM level
    actor["handle"] = r.u32()
    r.u8()      # control type
    actor["name"] = r.string()
    r.string()  # motto
    r.u16()     # icon
    r.u32()     # guild ID
    r.string()  # guild name
    r.string()  # guild motto
    r.u32()     # guild permissions
    r.string()  # stall name
    r.u16()     # state
    actor["x"] = r.i32()
    actor["y"] = r.i32()
    r.i32()     # sight radius
    r.u16()     # angle
    actor["leader_id"] = r.u32()
    actor["is_player"] = bool(r.u8())
    r.u8()      # side ID

    r.u32()     # event entity ID
    r.u8()      # event entity type
    r.u16()     # event ID
    r.string()  # event name

    # Character look packet. The client protocol has 34 equipment positions and
    # five instance attributes per item (defITEM_INSTANCE_ATTR_NUM). We only consume
    # them so later fields stay aligned.
    look_type = r.u8()
    actor["model"] = r.u16()
    is_boat = r.u8() == 1
    if is_boat:
        for _ in range(7):
            r.u16()
    else:
        r.u16()  # hair
        for _ in range(34):
            item_id = r.u16()
            r.u32()  # DB ID
            r.u16()  # required level
            if item_id == 0:
                continue
            if look_type == 1:  # enumSYN_LOOK_CHANGE
                r.u16()
                r.u16()
                r.u8()
                r.u8()
                r.u32()
                continue
            r.u16()  # quantity
            r.u16()
            r.u16()
            r.u16()
            r.u16()
            r.u8()   # forge level
            r.u8()   # valid
            r.u8()   # tradable
            r.u32()  # expiration
            if r.u8():
                r.u32()  # forge parameter
                r.u32()  # instance ID
                if r.u8():
                    for _ in range(INSTANCE_ATTR_COUNT):
                        r.u16()
                        r.u16()
    r.u8()  # PK state
    for _ in range(4):
        if r.u16():
            r.u8()  # append-look valid
    return actor


def _read_skill_bag(r: _Reader, details: dict | None = None) -> tuple[int, tuple[str, ...]]:
    """Return the default (basic-attack) skill number and the learned skill IDs.

    ``details`` (if given) is filled with {skill ID: {"level", "sp", "resume"}}; resume
    is the cooldown in milliseconds at the character's skill level."""
    default_skill = r.u16()  # m_sDefSkillNo: the skill the server runs for a basic attack
    r.u8()   # sync type
    count = r.u16()
    if count > 512:
        raise ProtocolError(f"implausible skill count: {count}")
    skills = []
    for _ in range(count):
        skill_id = r.u16()
        r.u8()  # state
        level = r.u8()
        sp_cost = r.u16()
        r.u16()  # endurance cost
        r.u16()  # energy cost
        resume = r.u32()
        if details is not None:
            details[skill_id] = {"level": level, "sp": sp_cost, "resume": resume}
        if r.u16() != 0:  # range type is not enumRANGE_TYPE_NONE
            for _ in range(3):
                r.u16()
        skills.append(str(skill_id))
    return default_skill, tuple(skills)


def _read_skill_state(r: _Reader) -> None:
    r.u32()  # server clock
    count = r.u8()
    if count > 128:
        raise ProtocolError(f"implausible skill-state count: {count}")
    for _ in range(count):
        r.u8()
        r.u8()
        r.u32()
        r.u32()


def _read_attrs(r: _Reader) -> dict[int, int]:
    r.u8()  # sync type
    count = r.u16()
    if count > 256:
        raise ProtocolError(f"implausible attribute count: {count}")
    return {r.u8(): r.i32() for _ in range(count)}


@dataclass
class LiveMe(Me):
    """Me, with the bag as the server reports it (slots are counted, not estimated)."""
    used_slots: int = 0
    bag_ids: dict = None          # item ID -> how many
    bag_known: bool = False       # False until a bag packet was read with the item table

    def slots_used(self) -> int:
        return self.used_slots


def _read_kitbag(r: _Reader, table: ItemTable) -> tuple[int, int | None, dict[int, tuple[int, int]]]:
    """Read one kitbag packet (ReadChaKitbagPacket / CCharacter::WriteKitbag).

    Returns (sync type, capacity or None, {grid: (item ID, count)}); an item ID of 0
    means the grid is now empty. A ship deed (type 43) carries one extra 32-bit field,
    so every item must be in the table, or the rest of the packet can't be read.
    """
    sync = r.u8()
    capacity = r.u16() if sync == KITBAG_INIT else None
    grids: dict[int, tuple[int, int]] = {}
    for _ in range(1025):                       # defMAX_KBITEM_NUM_PER_TYPE is far lower
        grid = struct.unpack(">h", r._read(2))[0]
        if grid < 0:
            return sync, capacity, grids
        item_id = r.u16()
        if item_id == 0:
            grids[grid] = (0, 0)
            continue
        r.u32()                                 # DB ID
        r.u16()                                 # level needed
        count = r.u16()
        for _ in range(4):
            r.u16()                             # durability, energy (current, max)
        r.u8(); r.u8(); r.u8()                  # forge level, valid, tradable
        r.u32()                                 # expiry
        boat = table.is_boat(item_id)
        if boat is None:
            raise ProtocolError(f"item {item_id} is not in ItemInfo.txt; the bag can't be read safely")
        if boat:
            r.u32()                             # the ship's world ID
        r.u32(); r.u32()                        # forge parameter, instance ID
        if r.u8():
            for _ in range(INSTANCE_ATTR_COUNT):
                r.u16(); r.u16()
        grids[grid] = (item_id, count)
    raise ProtocolError("kitbag packet has no end marker")


@dataclass
class _Message:
    command: int
    payload: bytes


class TopConnection:
    """A source-backed connection to one Mothanna DX9 character.

    The town, storage, quest and named-skill methods deliberately fail closed
    until their packet formats and data-table mappings are implemented.
    """

    def __init__(self, host: str, port: int, account: str, password: str,
                 character: str, timeout: float = 15.0,
                 resource_dir: str | Path | None = None):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("Live mode needs the optional dependency in requirements-live.txt") from exc

        self._monster_names: set[str] = set()
        self._npc_names: set[str] = set()
        self._item_names: dict[int, str] = {}
        self.items = ItemTable()
        self.skills = SkillTable()
        self.restores = RestoreTable()
        self.world_catalog: LiveWorldCatalog | None = None
        self.resource_dir = Path(resource_dir) if resource_dir is not None else None
        self.terrain: TerrainMap | None = None
        if resource_dir is not None:
            self._monster_names, self._npc_names, self._item_names = _load_live_tables(resource_dir)
            self.items = ItemTable.load(Path(resource_dir) / "ItemInfo.txt")
            self.skills = SkillTable.load(resource_dir)
            self.restores = RestoreTable.load(resource_dir)
            self.world_catalog = LiveWorldCatalog.load(
                resource_dir, self.items, self.skills, self.restores
            )

        self.host, self.port, self.account = host, int(port), account
        self._socket = socket.create_connection((host, int(port)), timeout=timeout)
        self._socket.settimeout(None)
        self._incoming: queue.Queue[_Message | BaseException] = queue.Queue()
        self._send_lock = threading.Lock()
        self._stop = threading.Event()
        self._aes_key: bytes | None = None
        self._send_counter = 0
        self._action_id = 1
        self._send_limiter = SendRateLimiter(per_second=8)
        self._entities: dict[int, Entity] = {}
        self._handles: dict[int, int] = {}
        self._actors: dict[int, dict] = {}
        self._chat: list[tuple[float, str, str, str]] = []
        self.dialogues: list[NpcDialogue] = []
        self.closed_talks: list[int] = []
        self.map_events: list[tuple[float, str, str]] = []
        self.protocol_errors: list[str] = []
        self._started = time.monotonic()
        self.map_name = ""
        self.character_slots: list[dict] = []
        self._skills: tuple[str, ...] = ()
        self._default_skill = 0
        self._skill_info: dict[int, dict] = {}
        self._skill_ready_at: dict[int, float] = {}
        self._team_status: dict[int, dict] = {}        # world ID -> hp, max_hp, sp, max_sp, level, at
        self.action_failures: list[tuple[float, int, str]] = []   # (time, action type, reason)
        self._last_send = time.monotonic()
        self._acting = False
        self._my_last_swing: tuple[float, int | None] = (-1e9, None)
        self._bag: dict[int, tuple[int, int]] = {}   # grid -> (item ID, count)
        self._bag_capacity = 0
        self._bag_known = False
        self.bag_events: list[tuple[float, int, int]] = []   # (time, item ID, +/- count)
        self.item_failures: list[tuple[float, int | None, str]] = []  # (time, ground item, reason)
        self._pending_pick: tuple[int, float] | None = None
        self._team: list[dict] = []           # roster from PC_TEAM_REFRESH
        self._team_invites: dict[int, tuple[str, float]] = {}  # inviter chaid -> (name, time)
        self.team_events: list[str] = []
        self._attrs: dict[int, int] = {}
        self._self_actor: dict | None = None
        self._me: Me | None = None

        self._reader = threading.Thread(target=self._receive_loop, name="top-live-reader", daemon=True)
        self._reader.start()
        self._heartbeat = threading.Thread(target=self._heartbeat_loop, name="top-live-heartbeat",
                                           daemon=True)
        self._heartbeat.start()
        try:
            self._handshake(timeout)
            self._login(password, character, timeout)
        except BaseException:
            self.close()
            raise

    def _team_event(self, text: str) -> None:
        self.team_events.append(text)
        del self.team_events[:-50]

    def _receive_exactly(self, count: int) -> bytes:
        data = bytearray()
        while len(data) < count:
            part = self._socket.recv(count - len(data))
            if not part:
                raise ConnectionError("server closed the connection")
            data.extend(part)
        return bytes(data)

    def _receive_loop(self) -> None:
        try:
            while not self._stop.is_set():
                head = self._receive_exactly(2)
                frame_len = struct.unpack(">H", head)[0]
                if frame_len == 2:
                    continue  # keep-alive frame with no command
                if frame_len < 4 or frame_len > MAX_FRAME:
                    raise ProtocolError(f"invalid frame length {frame_len}")
                body = self._receive_exactly(frame_len - 2)
                if self._aes_key is not None:
                    body = self._decrypt(body)
                if len(body) < 2:
                    raise ProtocolError("server packet is shorter than its command ID")
                command = struct.unpack(">H", body[:2])[0]
                self._incoming.put(_Message(command, body[2:]))
        except BaseException as exc:
            if not self._stop.is_set():
                self._incoming.put(exc)

    def _heartbeat_loop(self) -> None:
        """Send the SDK keep-alive frame when the connection has been quiet."""
        while not self._stop.wait(0.5):
            if time.monotonic() - self._last_send < HEARTBEAT_SECONDS:
                continue
            try:
                with self._send_lock:
                    self._socket.sendall(HEARTBEAT_FRAME)
                    self._last_send = time.monotonic()
            except OSError:
                return

    def _next_message(self, timeout: float) -> _Message:
        try:
            item = self._incoming.get(timeout=max(0.0, timeout))
        except queue.Empty as exc:
            raise TimeoutError("timed out waiting for the server") from exc
        if isinstance(item, BaseException):
            raise ConnectionError(f"server connection stopped: {item}") from item
        return item

    def _wait_for(self, command: int, timeout: float) -> bytes:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"timed out waiting for server command {command}")
            message = self._next_message(remaining)
            if message.command == command:
                return message.payload

    def _handshake(self, timeout: float) -> None:
        payload = self._wait_for(MC_SEND_SERVER_PUBLIC_KEY, timeout)
        r = _Reader(payload)
        declared_size = r.u16()
        der_key = r.sequence()
        if declared_size != len(der_key):
            raise ProtocolError("server RSA key length fields do not match")

        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding

        public_key = _rsa_public_key(der_key)
        aes_key = os.urandom(16)  # server uses AES::MIN_KEYLENGTH (AES-128)
        encrypted_key = public_key.encrypt(
            aes_key,
            padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA1()),
                         algorithm=hashes.SHA1(), label=None),
        )
        self._aes_key = aes_key
        self._send(CM_SEND_PRIVATE_KEY, _string(base64.b64encode(encrypted_key).decode("ascii")),
                   encrypt=False)

    def _login(self, password: str, character: str, timeout: float) -> None:
        password_hash = hashlib.blake2s(password.encode("cp1252", errors="replace")).hexdigest().upper()
        login = (_string(self.account) + _string(password_hash) + _string("Unknown")
                 + struct.pack(">HH", 911, VERSION))
        self._send(CM_LOGIN, login)

        r = _Reader(self._wait_for(MC_LOGIN, timeout))
        status = r.u16()
        if status:
            detail = r.string() if r.pos < len(r.data) else ""
            raise RuntimeError(f"server rejected login (code {status}) {detail}".strip())
        max_slots = r.u8()
        slot_count = r.u8()
        if max_slots > 32 or slot_count > max_slots:
            raise ProtocolError("character list has impossible slot counts")
        slots: list[dict] = []
        for _wire_index in range(slot_count):
            if not r.u8():
                continue
            name = r.string()
            job = r.string()
            level = r.u16()
            model = r.u16()
            equipment = tuple(r.u16() for _ in range(34))
            # The client filters empty DB slots before sending the selected list index.
            slots.append({"index": len(slots), "name": name, "job": job, "level": level,
                          "model": model, "equipment": equipment})
        if r.pos < len(r.data):
            r.u8()  # secondary-password flag
        self.character_slots = slots

        selected = next((entry for entry in slots
                         if entry["name"].casefold() == character.casefold()), None)
        if selected is None:
            names = ", ".join(entry["name"] for entry in slots) or "(no characters)"
            raise ValueError(f"character {character!r} was not found; available: {names}")
        self._send(CM_BGNPLAY, bytes((selected["index"],)))

        begin = _Reader(self._wait_for(MC_BGNPLAY, timeout))
        begin_status = begin.u16()
        if begin_status:
            detail = begin.string() if begin.pos < len(begin.data) else ""
            raise RuntimeError(f"server could not enter the character (code {begin_status}) {detail}".strip())
        self._parse_enter_map(self._wait_for(MC_ENTERMAP, timeout))

    def _parse_enter_map(self, payload: bytes) -> None:
        r = _Reader(payload)
        status = r.u16()
        if status:
            raise RuntimeError(f"server rejected map entry (code {status})")
        r.u8()  # automatic lock
        r.u8()  # kitbag lock
        r.u8()  # map-entry type
        r.u8()  # new character flag
        self.map_name = r.string()
        if self.resource_dir is not None:
            try:
                self.terrain = TerrainMap.load(self.resource_dir, self.map_name)
            except (OSError, ValueError) as exc:
                self.terrain = None
                self.protocol_errors.append(f"terrain unavailable: {exc}")
        r.u8()  # can team
        r.u32()  # IMPs
        actor = _read_actor_base(r)
        self._default_skill, self._skills = _read_skill_bag(r, self._skill_info)
        _read_skill_state(r)
        self._attrs = _read_attrs(r)
        self._self_actor = actor
        if len(self.items):
            try:
                self._apply_kitbag(r, announce=False)
            except ProtocolError as exc:
                self.protocol_errors.append(f"bag at map entry: {exc}")
        self._me = self._make_me()

    def _decrypt(self, body: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if len(body) < 18 or body[-17] != 0:
            raise ProtocolError("encrypted packet is missing its base64/IV separator")
        encoded, iv = body[:-17], body[-16:]
        try:
            return AESGCM(self._aes_key).decrypt(iv, base64.b64decode(encoded, validate=True), None)
        except Exception as exc:
            raise ProtocolError("AES-GCM authentication failed") from exc

    def _encrypt(self, body: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        iv = os.urandom(16)
        encrypted = AESGCM(self._aes_key).encrypt(iv, body, None)
        return base64.b64encode(encrypted) + b"\0" + iv

    def _send(self, command: int, payload: bytes = b"", *, encrypt: bool = True) -> None:
        is_client_command = 0 < command <= 500 or 6000 <= command <= 6500
        with self._send_lock:
            if encrypt:
                self._send_limiter.wait()
            if command in (CM_SEND_PRIVATE_KEY, 438):
                self._send_counter = 0
            body = struct.pack(">H", command)
            if is_client_command:
                body += _u32(self._send_counter)
                self._send_counter += 1
            body += payload
            if encrypt and self._aes_key is not None:
                body = self._encrypt(body)
            frame_len = len(body) + 2
            if frame_len > MAX_FRAME:
                raise ValueError(f"packet length {frame_len} exceeds the server limit")
            self._socket.sendall(struct.pack(">H", frame_len) + body)
            self._last_send = time.monotonic()

    def _read_event(self, r: _Reader) -> None:
        r.u32()
        r.u8()
        r.u16()
        r.string()

    def _actor_from_packet(self, r: _Reader) -> tuple[dict, int, int]:
        r.u8()  # see type (EEntitySeenType); SC_ChaBeginSee reads it before the base packet
        actor = _read_actor_base(r)
        npc_type, npc_state = r.u8(), r.u8()
        pose = r.u16()
        if pose == 1:  # enumPoseLean
            r.u8()
            for _ in range(5):
                r.u32()
        elif pose == 2:  # enumPoseSeat
            r.u16()
            r.u16()
        attrs = _read_attrs(r)
        _read_skill_state(r)
        return actor, npc_type, attrs

    def _make_entity(self, actor: dict, attrs: dict[int, int], *, npc_type: int = 0) -> Entity:
        actor_id = actor["id"]
        self._handles[actor_id] = actor["handle"]
        self._actors[actor_id] = actor
        name_key = actor["name"].strip().casefold()
        kind = "player" if actor["is_player"] else "unknown"
        if not actor["is_player"]:
            catalog_npcs = (self.world_catalog.npcs_for_map(self.map_name)
                            if self.world_catalog is not None else ())
            if name_key in self._npc_names or any(
                    npc.name.strip().casefold() == name_key for npc in catalog_npcs):
                kind = "npc"
            elif name_key in self._monster_names:
                kind = "monster"
        entity = Entity(
            id=actor_id,
            kind=kind,
            name=actor["name"],
            x=actor["x"], y=actor["y"],
            level=attrs.get(ATTR_LEVEL, 0),
            hp=attrs.get(ATTR_HP, 0), max_hp=attrs.get(ATTR_MAX_HP, 0),
            target_id=None,
            job=str(attrs.get(ATTR_JOB, "")),
            party_id=actor["leader_id"] or None,
        )
        # Kept separately because the common Entity model has no NPC classification.
        setattr(entity, "npc_type", npc_type)
        return entity

    def _make_me(self) -> Me:
        actor = self._self_actor or {}
        a = self._attrs
        stats = {name: a[key] for name, key in (("str", ATTR_STR), ("dex", ATTR_DEX),
                 ("agi", ATTR_AGI), ("con", ATTR_CON), ("sta", ATTR_STA), ("luk", ATTR_LUK)) if key in a}
        base = Entity(
            id=actor.get("id", 0), kind="player", name=actor.get("name", self.account),
            x=actor.get("x", 0), y=actor.get("y", 0),
            level=a.get(ATTR_LEVEL, 0), hp=a.get(ATTR_HP, 0), max_hp=a.get(ATTR_MAX_HP, 0),
            job=JOB_NAMES.get(a.get(ATTR_JOB, -1), str(a.get(ATTR_JOB, ""))),
        )
        bag_ids: dict[int, int] = {}
        for item_id, count in self._bag.values():
            if item_id:
                bag_ids[item_id] = bag_ids.get(item_id, 0) + count
        return LiveMe(
            **base.__dict__, model=str(actor.get("model", "")),
            sp=a.get(ATTR_SP, 0), max_sp=a.get(ATTR_MAX_SP, 0),
            xp=a.get(ATTR_XP, 0), xp_next=max(1, a.get(ATTR_XP_NEXT, 1)),
            gold=a.get(ATTR_GOLD, 0), equipment={}, stats=stats,
            bag={self.items.name(i): q for i, q in bag_ids.items()}, bag_ids=bag_ids,
            bag_size=self._bag_capacity, used_slots=sum(1 for i, _q in self._bag.values() if i),
            bag_known=self._bag_known,
            skills=self._skills, dead=a.get(ATTR_HP, 0) <= 0, in_town=False,
            sitting=False, party_leader_id=None, quest=None,
        )

    def _update_attrs(self, actor_id: int, attrs: dict[int, int]) -> None:
        if actor_id == getattr(self._me, "id", None):
            self._attrs.update(attrs)
            if self._self_actor is not None:
                self._me = self._make_me()
            return
        entity = self._entities.get(actor_id)
        if entity is None:
            return
        if ATTR_LEVEL in attrs:
            entity.level = attrs[ATTR_LEVEL]
        if ATTR_HP in attrs:
            entity.hp = attrs[ATTR_HP]
        if ATTR_MAX_HP in attrs:
            entity.max_hp = attrs[ATTR_MAX_HP]
        if ATTR_JOB in attrs:
            entity.job = str(attrs[ATTR_JOB])

    def _handle_packet(self, message: _Message) -> None:
        command, payload = message.command, message.payload
        r = _Reader(payload)
        if command == MC_ENTERMAP:
            previous_map = self.map_name
            self._parse_enter_map(payload)
            if previous_map and previous_map != self.map_name:
                self._entities.clear()
                self._actors.clear()
                self._handles.clear()
                self.map_events.append((self.now(), previous_map, self.map_name))
                del self.map_events[:-50]
        elif command == MC_TALK_PAGE:
            npc_id, page, text = r.u32(), r.u8(), r.string()
            self.dialogues.append(NpcDialogue(npc_id, page, text))
            del self.dialogues[:-50]
        elif command == MC_FUNC_PAGE:
            npc_id, page, text = r.u32(), r.u8(), r.string()
            option_count = r.u8()
            if option_count > 64:
                raise ProtocolError(f"implausible NPC option count: {option_count}")
            options = tuple(r.string() for _ in range(option_count))
            mission_count = r.u8()
            if mission_count > 64:
                raise ProtocolError(f"implausible NPC mission count: {mission_count}")
            missions = tuple((r.string(), r.u8()) for _ in range(mission_count))
            self.dialogues.append(NpcDialogue(npc_id, page, text, options, missions))
            del self.dialogues[:-50]
        elif command == MC_CLOSE_TALK:
            self.closed_talks.append(r.u32())
            del self.closed_talks[:-50]
        elif command == MC_CHABEGINSEE:
            actor, npc_type, attrs = self._actor_from_packet(r)
            if actor["id"] != getattr(self._me, "id", None):
                self._entities[actor["id"]] = self._make_entity(actor, attrs, npc_type=npc_type)
        elif command == MC_CHAENDSEE:
            r.u8()  # visibility change type
            actor_id = r.u32()
            self._entities.pop(actor_id, None)
            self._actors.pop(actor_id, None)
            self._handles.pop(actor_id, None)
        elif command == MC_ITEMBEGINSEE:
            world_id, handle, item_id = r.u32(), r.u32(), r.u32()
            x, y = r.i32(), r.i32()
            r.u16()  # angle
            quantity = r.u16()
            appear = r.u8()   # EItemAppearType: 0 dropped by a monster
            source = r.u32()  # the monster (or player) it came from
            self._read_event(r)
            self._handles[world_id] = handle
            name = self.items.name(item_id) if len(self.items) else self._item_names.get(item_id, f"item#{item_id}")
            entity = Entity(world_id, "item", name, x, y, qty=quantity)
            entity.item_id, entity.appear, entity.source_id = item_id, appear, source
            self._entities[world_id] = entity
        elif command == MC_ITEMENDSEE:
            item_id = r.u32()
            self._entities.pop(item_id, None)
            self._handles.pop(item_id, None)
        elif command == MC_SYNATTR:
            actor_id = r.u32()
            self._update_attrs(actor_id, _read_attrs(r))
        elif command == MC_NOTIACTION:
            actor_id = r.u32()
            r.u32()  # action packet ID
            action = r.u8()
            if action == ACTION_MOVE:
                state = r.u16()
                if state != 0:
                    r.u16()  # stop state
                points = r.sequence()
                if len(points) >= 8:
                    x, y = struct.unpack_from("<ii", points, len(points) - 8)
                    entity = self._entities.get(actor_id)
                    if entity:
                        entity.x, entity.y = x, y
                    if actor_id == getattr(self._me, "id", None) and self._self_actor:
                        self._self_actor["x"], self._self_actor["y"] = x, y
                        self._me = self._make_me()
            elif action == ACTION_KITBAG and actor_id == getattr(self._me, "id", None):
                if not len(self.items):
                    return  # without ItemInfo.txt a ship deed would misalign the packet
                self._apply_kitbag(r)
                self._me = self._make_me()
            elif action == ACTION_ITEM_FAILED and actor_id == getattr(self._me, "id", None):
                code = r.u16()
                item = self._pending_pick[0] if self._pending_pick else None
                self.item_failures.append((self.now(), item, ITEM_ERRORS.get(code, f"error {code}")))
                del self.item_failures[:-50]
                self._pending_pick = None
            elif action == ACTION_SKILL_SRC:
                r.u8()  # fight ID
                r.u16()  # angle
                state = r.u16()
                if state != 0:
                    r.u16()
                skill_used = r.u32()
                r.u32()  # skill speed
                target_type = r.u8()
                target_id = None
                if target_type == 1:
                    target_id = r.u32()
                    r.i32()
                    r.i32()
                elif target_type == 2:
                    r.i32()
                    r.i32()
                r.u16()  # execution time
                entity = self._entities.get(actor_id)
                if entity:
                    entity.target_id = target_id
                if actor_id == getattr(self._me, "id", None) and skill_used == self._default_skill:
                    self._my_last_swing = (self.now(), target_id)
        elif command == MC_SAY:
            actor_id = r.u32()
            text = r.sequence().split(b"\0", 1)[0].decode("cp1252", errors="replace")
            r.u32()  # color
            actor = self._actors.get(actor_id)
            name = actor["name"] if actor else str(actor_id)
            self._chat.append((self.now(), "say", name, text))
            del self._chat[:-100]
        elif command == MC_SYNSKILLBAG:
            if r.u32() == getattr(self._me, "id", None):
                default, skills = _read_skill_bag(r, self._skill_info)
                if default:
                    self._default_skill = default
                self._skills = tuple(sorted(set(self._skills) | set(skills), key=int))
                self._me = self._make_me()
        elif command == MC_TEAM:
            world_id = r.u32()
            status = {"hp": r.i32(), "max_hp": r.i32(), "sp": r.i32(), "max_sp": r.i32(),
                      "level": r.i32(), "at": self.now()}        # a look packet follows; not needed
            self._team_status[world_id] = status
            entity = self._entities.get(world_id)
            if entity is not None:
                entity.hp, entity.max_hp, entity.level = status["hp"], status["max_hp"], status["level"]
        elif command == MC_FAILEDACTION:
            if r.u32() == getattr(self._me, "id", None):
                action, reason = r.u8(), r.u8()
                self.action_failures.append((self.now(), action, ACTION_FAILURES.get(reason, f"reason {reason}")))
                del self.action_failures[:-50]
                if reason == 1:
                    self._acting = True        # something is still running: end it before the next
        elif command == PC_TEAM_INVITE:
            name = r.string()
            inviter = r.u32()
            r.u16()  # icon
            self._team_invites[inviter] = (name, self.now())
            if len(self._team_invites) > 32:
                oldest = min(self._team_invites, key=lambda chaid: self._team_invites[chaid][1])
                del self._team_invites[oldest]
            self._team_event(f"invite from {name} ({inviter})")
        elif command == PC_TEAM_CANCEL:
            reason = r.u8()
            inviter = r.u32()
            self._team_invites.pop(inviter, None)
            self._team_event(f"invite {inviter} cancelled (reason {reason})")
        elif command == PC_TEAM_REFRESH:
            self._apply_team_refresh(r)
        elif command == MC_PING:
            # The client echoes the five 32-bit fields in the server ping packet.
            if len(payload) >= 20:
                self._send(CM_PING, payload[:20])

    def _apply_kitbag(self, r: _Reader, announce: bool = True) -> None:
        before = {}
        for item_id, count in self._bag.values():
            if item_id:
                before[item_id] = before.get(item_id, 0) + count
        sync, capacity, grids = _read_kitbag(r, self.items)
        if capacity is not None:
            self._bag, self._bag_capacity = {}, capacity
        for grid, entry in grids.items():
            if entry[0]:
                self._bag[grid] = entry
            else:
                self._bag.pop(grid, None)
        self._bag_known = True
        if announce:
            after: dict[int, int] = {}
            for item_id, count in self._bag.values():
                if item_id:
                    after[item_id] = after.get(item_id, 0) + count
            now = self.now()
            for item_id in sorted(set(before) | set(after)):
                change = after.get(item_id, 0) - before.get(item_id, 0)
                if change:
                    self.bag_events.append((now, item_id, change))
            del self.bag_events[:-100]
            self._pending_pick = None

    def _apply_team_refresh(self, r: _Reader) -> None:
        """Mirror NetPCTeam: entry 0 is the leader; for ADD the last entry is the new
        member, for LEAVE/KICK the last entry is the one who left."""
        kind = r.u8()
        count = r.u8()
        if count > TEAM_MAX_MEMBERS + 1:
            raise ProtocolError(f"implausible team size: {count}")
        entries = []
        for _ in range(count):
            entries.append({"chaid": r.u32(), "name": r.string()})
            r.string()  # motto
            r.u16()     # icon
        me = self._me.name.casefold() if self._me else ""
        if kind in (1, 4):            # TEAM_MSG_ADD, TEAM_MSG_GROUP_ADD
            self._team = entries
            self._team_event("party: " + ", ".join(e["name"] for e in entries))
        elif kind in (2, 6, 5):       # TEAM_MSG_LEAVE, TEAM_MSG_KICK, TEAM_MSG_GROUP_BREAK
            leaver = entries[-1]["name"] if entries else ""
            if kind == 5 or count <= 2 or leaver.casefold() == me:
                self._team = []
                self._team_event("party disbanded")
            else:
                self._team = entries[:-1]
                self._team_event(f"{leaver} left the party")

    def poll(self, timeout: float = 0.0) -> None:
        """Process queued server updates; optionally wait up to ``timeout`` seconds."""
        self._pending_invites()
        if timeout > 0:
            try:
                message = self._next_message(timeout)
            except TimeoutError:
                return
            self._safe_handle(message)
        while True:
            try:
                message = self._incoming.get_nowait()
            except queue.Empty:
                return
            if isinstance(message, BaseException):
                raise ConnectionError(f"server connection stopped: {message}") from message
            self._safe_handle(message)

    def _safe_handle(self, message: _Message) -> None:
        try:
            self._handle_packet(message)
        except Exception as exc:
            detail = f"command {message.command}: {exc}"
            self.protocol_errors.append(detail)
            del self.protocol_errors[:-20]

    def _begin_action(self, action: int, data: bytes) -> None:
        me = self.me()
        if self._acting:
            # The GameServer refuses a new action while one is running (enumFACTION_EXISTACT);
            # the client ends the current one first.
            self.stop_action()
        payload = _u32(me.id) + _u32(self._action_id) + bytes((action,)) + data
        self._action_id += 1
        self._send(CM_BEGIN_ACTION, payload)
        self._acting = True

    def swinging_at(self, target_id: int, within: float = 4.0) -> bool:
        """True while the server keeps reporting my attacks on this target (an attack
        order repeats on its own until the target dies or the action is ended)."""
        self.poll()
        when, target = self._my_last_swing
        return target == target_id and self.now() - when <= within

    def stop_action(self) -> None:
        """End the current move or attack (CMD_CM_ENDACTION, no payload)."""
        self._send(CM_END_ACTION)
        self._acting = False

    # ---------------- GameConnection: observation ----------------
    def me(self) -> Me:
        self.poll()
        if self._me is None:
            raise RuntimeError("character has not entered a map")
        return self._me

    def nearby(self, radius: float) -> list[Entity]:
        me = self.me()
        limit = float(radius)
        return [entity for entity in self._entities.values()
                if math.hypot(entity.x - me.x, entity.y - me.y) <= limit]

    def party_members(self) -> list[Entity]:
        """Visible party members other than me (members out of sight are in party_roster)."""
        self.poll()
        me = self._me.name.casefold() if self._me else ""
        names = {e["name"].casefold() for e in self._team} - {me}
        return [e for e in self._entities.values() if e.kind == "player" and e.name.casefold() in names]

    def party_roster(self) -> list[str]:
        """Names of everyone in my party, leader first; empty when not in a party."""
        self.poll()
        return [e["name"] for e in self._team]

    def party_leader(self) -> str | None:
        roster = self.party_roster()
        return roster[0] if roster else None

    def chat_since(self, t: float) -> list[tuple]:
        self.poll()
        return [entry for entry in self._chat if entry[0] > t]

    def now(self) -> float:
        return time.monotonic()

    # ---------------- GameConnection: basic source-backed actions ----------------
    def skill_levels(self) -> dict[int, int]:
        """Learned skills (ID -> level), from the character's own skill bag."""
        self.poll()
        return {i: d["level"] for i, d in self._skill_info.items() if d["level"] > 0}

    def default_skill(self) -> int:
        """The basic-attack skill the server runs for this character (m_sDefSkillNo)."""
        return self._default_skill

    def skill_cost(self, skill_id: int) -> int:
        info = self._skill_info.get(int(skill_id))
        return info["sp"] if info else 0

    def _skill_id(self, skill) -> int | None:
        if isinstance(skill, int) or (isinstance(skill, str) and skill.isdigit()):
            return int(skill)
        found = [k.id for k in self.skills.skills.values() if k.name.casefold() == str(skill).casefold()
                 and k.id in self._skill_info]
        return found[0] if found else None

    def skill_ready(self, skill) -> bool:
        """Learned, enough SP for its cost, and its cooldown (from the skill bag) is over."""
        sid = self._skill_id(skill)
        info = self._skill_info.get(sid) if sid is not None else None
        if not info or info["level"] <= 0:
            return False
        me = self.me()
        return me.sp >= info["sp"] and self.now() >= self._skill_ready_at.get(sid, 0)

    def cast(self, skill, target_id: int | None = None) -> bool:
        """Use a skill on a visible character (None: on myself). Same packet as an attack."""
        sid = self._skill_id(skill)
        if sid is None or not self.skill_ready(sid):
            return False
        me = self.me()
        if target_id is None or target_id == me.id:
            tx, ty, tid, handle = me.x, me.y, me.id, (self._self_actor or {}).get("handle", 0)
        else:
            target = self._entities.get(int(target_id))
            handle = self._handles.get(int(target_id))
            if target is None or target.kind == "item" or handle is None:
                return False
            tx, ty, tid = target.x, target.y, target.id
        points = struct.pack("<ii", int(me.x), int(me.y)) + struct.pack("<ii", int(tx), int(ty))
        self._begin_action(ACTION_SKILL, bytes((2, 0)) + _sequence(points) + _u32(sid) + _u32(tid) + _u32(handle))
        resume = self._skill_info[sid]["resume"] / 1000
        self._skill_ready_at[sid] = self.now() + max(1.0, resume)
        return True

    def team_status(self) -> dict[int, dict]:
        """Party members' HP/SP/level from CMD_MC_TEAM, including members out of sight."""
        self.poll()
        return dict(self._team_status)

    def attack(self, target_id: int) -> None:
        self.poll()
        target = self._entities.get(int(target_id))
        if target is None or target.kind in ("player", "item"):
            raise ValueError("attack requires a currently visible non-player actor ID")
        handle = self._handles.get(target.id)
        if handle is None:
            raise ValueError("target has no visible server handle")
        if not self._default_skill:
            raise RuntimeError("the server has not sent this character's basic-attack skill yet")
        me = self.me()
        points = struct.pack("<ii", int(me.x), int(me.y)) + struct.pack("<ii", int(target.x), int(target.y))
        # chMove=2 (walk into range, then use the skill), fight ID 0, path, skill, target.
        # Skill 0 does not exist in skillinfo, so a basic attack uses the character's
        # default skill from its skill bag (CCharacter::m_sDefSkillNo).
        data = (bytes((2, 0)) + _sequence(points) + _u32(self._default_skill)
                + _u32(target.id) + _u32(handle))
        self._begin_action(ACTION_SKILL, data)

    def walkable(self, x: float, y: float) -> bool:
        """Return whether the loaded terrain permits the block at this world position."""
        return self.terrain is not None and self.terrain.walkable(x, y)

    def area(self, x: float, y: float) -> int:
        """Return the source area's raw 16-bit attribute mask."""
        if self.terrain is None:
            return 0
        return self.terrain.area(x, y)

    def area_info(self, x: float, y: float):
        if self.terrain is None:
            return None
        return self.terrain.area_info(x, y)

    def move_to(self, x: float, y: float) -> bool:
        me = self.me()
        if self.resource_dir is not None:
            if self.terrain is None:
                return False
            route = self.terrain.find_path(me.x, me.y, x, y)
            if route is None:
                return False
            points = b"".join(struct.pack("<ii", px, py) for px, py in route)
        else:
            points = struct.pack("<ii", int(me.x), int(me.y)) + struct.pack("<ii", int(x), int(y))
        self._begin_action(ACTION_MOVE, _sequence(points))
        return True

    def request_talk(self, npc_id: int, command: int = 0) -> None:
        """Request a dialogue page from a currently visible, table-confirmed NPC."""
        self.poll()
        npc = self._entities.get(int(npc_id))
        if npc is None or npc.kind != "npc":
            raise ValueError("request_talk requires a currently visible NPC")
        if not 0 <= command <= 0xFF:
            raise ValueError("NPC dialogue command must fit in one byte")
        self._send(CM_REQUEST_TALK, _u32(npc.id) + _u16(CM_TALK_PAGE) + bytes((command,)))

    def select_talk_option(self, npc_id: int, page: int, index: int) -> None:
        """Select an option only if the server has supplied that page and option."""
        self.poll()
        npc = self._entities.get(int(npc_id))
        if npc is None or npc.kind != "npc":
            raise ValueError("select_talk_option requires a currently visible NPC")
        if not 0 <= page <= 0xFF or not 0 <= index <= 0xFF:
            raise ValueError("NPC page and option index must fit in one byte")
        menu = next((d for d in reversed(self.dialogues)
                     if d.npc_id == npc.id and d.page == page and d.options), None)
        if menu is None or index >= len(menu.options):
            raise ValueError("NPC option was not present in the received dialogue page")
        self._send(CM_REQUEST_TALK, _u32(npc.id) + _u16(CM_FUNC_ITEM) + bytes((page, index)))

    def return_to_spawn(self) -> bool:
        """Use the source-defined Old Ticket only when its item-table type is verified."""
        ticket = self.items.get(3141)
        if ticket is None or ticket.type != 36 or ticket.name.casefold() != "old ticket":
            return False
        return self.use_item(ticket.id)

    def sit(self) -> None:
        return None  # pose state and map-safe resting are not exposed yet

    def emote(self, pose: int = POSE_WAVE) -> None:
        """Send a source-defined face pose using CMD_CM_BEGINACTION."""
        if pose != POSE_WAVE:
            raise ValueError("only the source-verified wave pose is currently supported")
        self._begin_action(ACTION_FACE, struct.pack(">hh", 0, pose))

    def go_to_town(self) -> None:
        self.return_to_spawn()

    def revive(self) -> None:
        self._send(CM_DIE_RETURN, b"\x01")  # enumEPLAYER_RELIVE_CITY

    def pick_up(self, item_id: int) -> bool:
        """Ask to pick up a visible ground item; False if it is out of reach."""
        self.poll()
        item = self._entities.get(int(item_id))
        if item is None or item.kind != "item":
            raise ValueError("pick_up requires a currently visible ground-item ID")
        handle = self._handles.get(item.id)
        if handle is None:
            raise ValueError("item has no visible server handle")
        me = self.me()
        if math.hypot(item.x - me.x, item.y - me.y) > PICKUP_DISTANCE - 50:
            return False  # Cmd_PickupItem refuses beyond defPICKUP_DISTANCE: walk closer first
        # Picking up is an item operation, not a timed action, so nothing running is ended.
        payload = _u32(me.id) + _u32(self._action_id) + bytes((ACTION_ITEM_PICK,)) + _u32(item.id) + _u32(handle)
        self._action_id += 1
        self._send(CM_BEGIN_ACTION, payload)
        self._pending_pick = (item.id, self.now())
        return True

    def use_item(self, item) -> bool:
        """Use (drink, eat, read) the first bag slot holding this item ID or name."""
        self.poll()
        if isinstance(item, str) and not item.isdigit():
            ids = [i for i, rec in self.items.items.items() if rec.name.casefold() == item.casefold()]
        else:
            ids = [int(item)]
        grid = next((g for g, (i, n) in sorted(self._bag.items()) if i in ids and n > 0), None)
        if grid is None:
            return False
        me = self.me()
        # An item operation (enumACTION_ITEM_USE): grid, then -1 for "no target slot".
        payload = (_u32(me.id) + _u32(self._action_id) + bytes((ACTION_ITEM_USE,))
                   + _u16(grid) + _u16(0xFFFF))
        self._action_id += 1
        self._send(CM_BEGIN_ACTION, payload)
        return True

    def equip(self, name: str) -> bool:
        """Equip an in-bag weapon or armor item only within the source table level limit."""
        table = getattr(self, "items", None)
        if table is None:
            return False
        item = table.get_by_name(name) if hasattr(table, "get_by_name") else None
        if item is None:
            return False
        if item.kind not in ("weapon", "armor"):
            return False
        if item.level > self.me().level:
            return False
        return self.use_item(item.id)

    def upgrade_skill(self, skill_id: int) -> bool:
        """Upgrade one learned skill by one grade; the pinned server also forces +1."""
        skill_id = int(skill_id)
        if skill_id not in self.skill_levels():
            return False
        self._send(CM_SKILL_UPGRADE, _u16(skill_id) + bytes((1,)))
        return True

    def reassign_stats(self, stats: dict[str, int]) -> bool:
        """Reassign source attribute IDs with absolute values; no point count is guessed."""
        names = {"str": ATTR_STR, "dex": ATTR_DEX, "agi": ATTR_AGI,
                 "con": ATTR_CON, "sta": ATTR_STA, "luk": ATTR_LUK}
        changes = [(names[name], int(value)) for name, value in stats.items() if name in names]
        if not changes or len(changes) > 6 or any(value < 0 for _id, value in changes):
            return False
        payload = bytes((len(changes),))
        payload += b"".join(_u16(attr_id) + _i32(value) for attr_id, value in changes)
        self._send(CM_SYNATTR, payload)
        return True

    def request_mission_log(self) -> None:
        self._send(CM_MISLOG, b"")

    def repair_ask(self, repairman_id: int, repairman_handle: int,
                   position_type: int, position_id: int) -> None:
        if position_type not in (1, 2) or not 0 <= position_id <= 0xFF:
            raise ValueError("repair position type/id is invalid")
        self._send(CM_ITEM_REPAIR_ASK, _u32(repairman_id) + _u32(repairman_handle)
                   + bytes((position_type, position_id)))

    def life_skill_ask(self, life_skill_type: int, npc_id: int, grids: list[int],
                       answer: int | None = None) -> None:
        if life_skill_type not in range(4):
            raise ValueError("life-skill type must be 0..3")
        if len(grids) > 6 or any(not 0 <= grid <= 0xFF for grid in grids):
            raise ValueError("life-skill grid list is invalid")
        payload = _i32(life_skill_type) + _u32(npc_id)
        payload += b"".join(_u16(grid) for grid in grids)
        if life_skill_type in (2, 3) and answer is not None:
            payload += _u16(answer)
        command = CM_LIFESKILL_ASR if answer is not None else CM_LIFESKILL_ASK
        self._send(command, payload)

    def life_skill_start(self, life_skill_type: int, npc_id: int) -> None:
        if life_skill_type not in range(4):
            raise ValueError("life-skill type must be 0..3")
        self._send(CM_LIFESKILL_ASR, _i32(life_skill_type) + _u32(npc_id))

    def select_boat(self, npc_id: int, index: int) -> None:
        if not 0 <= index <= 0xFF:
            raise ValueError("boat index must fit in one byte")
        self._send(CM_BOAT_LUANCH, _u32(npc_id) + bytes((index,)))

    def use_item_on_grid(self, item: int | str, target_grid: int) -> bool:
        """Use a bag item on another grid (for example a fairy feed item)."""
        self.poll()
        if isinstance(item, str):
            ids = [i for i, rec in self.items.items.items() if rec.name.casefold() == item.casefold()]
        else:
            ids = [int(item)]
        grid = next((g for g, (i, n) in sorted(self._bag.items()) if i in ids and n > 0), None)
        if grid is None:
            return False
        if not -1 <= target_grid <= 0xFFFF:
            return False
        me = self.me()
        payload = (_u32(me.id) + _u32(self._action_id) + bytes((ACTION_ITEM_USE,))
                   + _u16(grid) + struct.pack(">h", target_grid))
        self._action_id += 1
        self._send(CM_BEGIN_ACTION, payload)
        return True

    def drop(self, name: str, qty: int) -> bool:
        return False

    def give(self, name: str, qty: int, player_id: int) -> bool:
        return False

    def say(self, channel: str, text: str) -> None:
        line = str(text).strip().replace("\r", " ").replace("\n", " ")
        if not line:
            return
        line = line[:200]
        if channel == "say":
            self._send(CM_SAY, _sequence(line.encode("cp1252", errors="replace") + b"\0"))
        elif channel == "trade":
            self._send(CP_SAY2TRADE, _string(line))
        elif channel == "world":
            self._send(CP_SAY2ALL, _string(line))
        elif channel == "party":
            self._send(CP_SAY2TEM, _string(line))
        elif channel == "guild":
            self._send(CP_SAY2GUD, _string(line))
        elif channel.startswith("whisper:"):
            name = channel.split(":", 1)[1].strip()
            if name:
                self._send(CP_SAY2YOU, _string(name) + _string(line))
        else:
            raise NotImplementedError(f"unsupported live chat channel: {channel}")

    def whisper(self, name: str, text: str) -> None:
        self.say(f"whisper:{name}", text)

    def friend_invite(self, name: str) -> bool:
        name = str(name).strip()
        if not name or len(name) > 16:
            return False
        self._send(CP_FRND_INVITE, _string(name))
        return True

    def friend_accept(self, character_id: int) -> bool:
        self._send(CP_FRND_ACCEPT, _u32(character_id))
        return True

    def friend_refuse(self, character_id: int) -> bool:
        self._send(CP_FRND_REFUSE, _u32(character_id))
        return True

    def friend_delete(self, character_id: int) -> bool:
        self._send(CP_FRND_DELETE, _u32(character_id))
        return True

    # ---------------- GameConnection: town and social actions not implemented ----------------
    def buy(self, name: str, qty: int) -> bool:
        return False

    def sell(self, name: str, qty: int) -> bool:
        return False

    def store(self, name: str, qty: int) -> bool:
        return False

    def withdraw(self, name: str, qty: int) -> bool:
        return False

    def npc_sell(self, npc_id: int, bag_index: int, count: int) -> bool:
        if not 0 <= bag_index <= 0xFF or not 1 <= count <= 0xFF:
            return False
        npc = self._entities.get(int(npc_id))
        if npc is None or npc.kind != "npc":
            return False
        self._send(CM_REQUESTTRADE, _u32(npc.id) + _u16(CM_TRADEITEM)
                   + bytes((0, bag_index, count)))
        return True

    def npc_buy(self, npc_id: int, item_type: int, index1: int, index2: int,
                count: int) -> bool:
        if any(not 0 <= value <= 0xFF for value in (item_type, index1, index2, count)):
            return False
        npc = self._entities.get(int(npc_id))
        if npc is None or npc.kind != "npc":
            return False
        self._send(CM_REQUESTTRADE, _u32(npc.id) + _u16(CM_TRADEITEM)
                   + bytes((1, item_type, index1, index2, count)))
        return True

    def stall_open(self, stall_owner_id: int) -> bool:
        if stall_owner_id < 0:
            return False
        self._send(CM_STALL_OPEN, _u32(stall_owner_id))
        return True

    def stall_close(self) -> bool:
        self._send(CM_STALL_CLOSE, b"")
        return True

    def stall_buy(self, stall_owner_id: int, booth_index: int, count: int,
                  grid_id: int) -> bool:
        if any(not 0 <= value <= 0xFF for value in (booth_index, count, grid_id)):
            return False
        self._send(CM_STALL_BUY, _u32(stall_owner_id) + bytes((booth_index, count, grid_id)))
        return True

    def stall_search(self, item_id: int) -> bool:
        if item_id < 0:
            return False
        self._send(CM_STALLSEARCH, _i32(item_id))
        return True

    def character_trade_request(self, trade_type: int, character_id: int,
                                allowed_character_ids: tuple[int, ...] | set[int] = ()) -> bool:
        if trade_type not in (0, 1) or character_id < 0:
            return False
        if character_id not in set(allowed_character_ids):
            return False
        self._send(CM_CHARTRADE_REQUEST, bytes((trade_type,)) + _u32(character_id))
        return True

    def character_trade_accept(self, trade_type: int, character_id: int,
                               allowed_character_ids: tuple[int, ...] | set[int] = ()) -> bool:
        if trade_type not in (0, 1) or character_id < 0:
            return False
        if character_id not in set(allowed_character_ids):
            return False
        self._send(CM_CHARTRADE_ACCEPT, bytes((trade_type,)) + _u32(character_id))
        return True

    def character_trade_reject(self) -> bool:
        # The pinned server handler has no implementation for this command.
        return False

    def character_trade_cancel(self, trade_type: int, character_id: int,
                               allowed_character_ids: tuple[int, ...] | set[int] = ()) -> bool:
        if trade_type not in (0, 1) or character_id < 0:
            return False
        if character_id not in set(allowed_character_ids):
            return False
        self._send(CM_CHARTRADE_CANCEL, bytes((trade_type,)) + _u32(character_id))
        return True

    def storage(self) -> dict:
        return {}

    def accept_quest(self, job: str) -> bool:
        return False

    def complete_quest(self) -> bool:
        return False

    # ---------------- GameConnection: party (GroupServer team packets) ----------------
    def invite(self, player_id: int) -> bool:
        """Invite a visible player by world ID; the server invites by character name."""
        self.poll()
        target = self._entities.get(int(player_id))
        if target is None or target.kind != "player":
            return False
        return self.invite_name(target.name)

    def invite_name(self, name: str) -> bool:
        raw = name.encode("cp1252", errors="replace")
        if not raw or len(raw) + 1 > 16:   # CP_TEAM_INVITE drops names over 16 bytes
            return False
        if len(self._team) >= TEAM_MAX_MEMBERS:
            return False
        self._send(CP_TEAM_INVITE, _string(name))
        return True

    def invites(self) -> list[int]:
        """Character IDs of players whose party invites are still open (60 s window)."""
        self.poll()
        return self._pending_invites()

    def _pending_invites(self) -> list[int]:
        cutoff = self.now() - 60
        for chaid in [c for c, (_n, t) in self._team_invites.items() if t < cutoff]:
            del self._team_invites[chaid]
        return list(self._team_invites)

    def invite_from(self, inviter_id: int) -> str | None:
        entry = self._team_invites.get(inviter_id)
        return entry[0] if entry else None

    def accept_invite(self, inviter_id: int) -> bool:
        if self._team_invites.pop(int(inviter_id), None) is None:
            return False
        self._send(CP_TEAM_ACCEPT, _u32(int(inviter_id)))
        return True

    def refuse_invite(self, inviter_id: int) -> bool:
        if self._team_invites.pop(int(inviter_id), None) is None:
            return False
        self._send(CP_TEAM_REFUSE, _u32(int(inviter_id)))
        return True

    def leave_party(self) -> None:
        if self._team:
            self._send(CP_TEAM_LEAVE)

    def close(self) -> None:
        if self._stop.is_set():
            return
        self._stop.set()
        try:
            self._socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._socket.close()
        if threading.current_thread() is not self._reader:
            self._reader.join(timeout=0.25)

    def __enter__(self) -> "TopConnection":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

