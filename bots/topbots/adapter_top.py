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
from .live_items import JOB_NAMES, ItemTable, LiveAppraiser
from .live_catalog import LiveWorldCatalog
from .live_kit import RestoreTable, SkillTable
from .terrain import MAX_MOVE_POINTS, TerrainMap


VERSION = 32125
GATE_PORT = 1973
MAX_FRAME = 16 * 1024
# dbc packet head (TcpCommApp::GetPktHead): a 2-byte length, then, because the gate's
# ToClient is an RPCMGR, a 4-byte session ID (RPCMGR::__ses_size). Review fix 2026-11-29:
# the first live test timed out because the adapter read the session bytes as the command.
SESSION_SIZE = 4
HANDSHAKE_SETTLE = 1.0   # seconds between the key exchange and the login (see _handshake)
FRAME_HEAD = 2 + SESSION_SIZE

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
CM_SEND_PRIVATE_KEY = 355
CM_LOGIN = 431
CM_LOGOUT = 432            # CMD_CM_CHARBASE + 2 (NetCommand.h)
CM_BGNPLAY = 433
CM_NEWCHA = 435
CM_DELCHA = 436           # CMD_CM_CHARBASE + 6: [u8 list index][string secondary password]
CM_CREATE_PASSWORD2 = 346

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
MC_SYNASKILLSTATE = 511   # CFightAble::SynSkillStateToEyeshot: a character's states (Numb, Cripple...)
MC_QUERY_RELIVE = 535     # CCharacter::SetRelive: "X wishes to revive you. Accept?"
RELIVE_ORIGIN = 2         # enumEPLAYER_RELIVE_ORIGIN: get up where I fell (a Revival)
MC_PING = 515
MC_SYSINFO = 517          # CCharacter::SystemNotice: the server's own text ("Target item is locked.", ...)
MC_ENTERMAP = 516
MC_TALK_PAGE = 801
MC_FUNC_PAGE = 802
MC_CLOSE_TALK = 803
MC_TRADE_PAGE = 805
MC_TRADE_RESULT = 806
MC_TRADE_DATA = 807
MC_TRADE_ALLDATA = 808
MC_LOGIN = 931
MC_NEWCHA = 935
MC_DELCHA = 936
MC_CREATE_PASSWORD2 = 941
MC_BGNPLAY = 933
MC_SEND_SERVER_PUBLIC_KEY = 943

CM_REQUEST_TALK = 301
CM_TALK_PAGE = 302
CM_FUNC_ITEM = 303
CM_REQUEST_TRADE = 308
CM_TRADE_ITEM = 309

ROLE_TRADE_SALE = 0     # NpcSdk.lua MsgProc: sale, then bag grid and count (CCharacter::SafeSale)
ROLE_TRADE_BUY = 1
TRADE_GOODS = 2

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
# A* cells per move request. A long trip is walked in legs and re-planned on the way, so a
# small budget only shortens the leg; 40,000 took ~0.5 s a move and stalled every bot
# behind it (live run 2026-12-10: runner rounds of 15-25 s with 50 characters).
MOVE_SEARCH_BUDGET = 3_000
KITBAG_INIT = 0          # ESynKitbagType: enumSYN_KITBAG_INIT
ITEM_APPEAR_MONSTER = 0  # EItemAppearType: enumITEM_APPE_MONS
ACTION_FAILURES = {0: "actions forbidden now", 1: "still busy", 2: "bad path", 3: "can't move",
                   4: "no such skill", 5: "no target", 6: "no such item", 7: "wrong caster"}  # EFailedActionReason
ITEM_ERRORS = {          # EItemOptRet in CompCommand.h
    1: "no such item", 2: "bag full", 3: "can't be used", 4: "can't be picked up",
    5: "can't be thrown away", 6: "can't be deleted", 7: "bag locked", 8: "too far",
    9: "level too low", 10: "wrong class", 11: "busy", 12: "protected for another player",
    13: "wrong terrain", 14: "wrong body", 15: "wrong item type", 16: "invalid item",
    17: "outside the bag", 18: "expired",
}

ACTION_MOVE = 1
ACTION_SKILL = 2
ACTION_SKILL_SRC = 3
ACTION_SKILL_TAR = 4      # someone was hit: carries the target's new HP (CFightAble::NotiSkillTarToEyeshot)
ACTION_KITBAG = 6        # EActionType in CompCommand.h
ACTION_ITEM_PICK = 8
ACTION_ITEM_UNFIX = 10       # EActionType: take a worn item off (Cmd_UnfixItem)
ACTION_ITEM_USE = 11
BOTH_HAND_MARK = 9999        # enumEQUIP_BOTH_HAND: the other hand of a two-handed weapon
ACTION_ITEM_DELETE = 13        # EActionType: delete one item stack from the bag
ACTION_ITEM_FAILED = 15
ACTION_LEAN = 16
ACTION_FACE = 19
POSE_WAVE = 18
# CharacterAction.h marks poses 18-22 as usable by every character ("通用"):
POSE_CRY, POSE_JUMP, POSE_ANGER, POSE_DARE = 19, 20, 21, 22
UNIVERSAL_POSES = frozenset({POSE_WAVE, POSE_CRY, POSE_JUMP, POSE_ANGER, POSE_DARE})


def facing_toward(from_x: float, from_y: float, to_x: float, to_y: float) -> int | None:
    """Facing in degrees, as the client's CCharacter::_GetTargetAngle computes it."""
    dx, dy = to_x - from_x, to_y - from_y
    if dx == 0 and dy == 0:
        return None
    return int(180.0 - math.degrees(math.atan2(dx, dy))) % 360

ATTR_LEVEL = 0
ATTR_HP = 1
ATTR_SP = 2
ATTR_JOB = 4
ATTR_AP = 6     # unspent attribute points
ATTR_TP = 7     # unspent skill points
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


LOGIN_ERRORS = {   # NetRetCode.h
    1001: "no such account", 1002: "wrong password", 1004: "already logged in",
    1005: "logins disabled for this account", 1006: "account banned", 1104: "account still online",
    1105: "account still being saved", 1106: "account logged in twice", 534: "no secondary password",
}


class LoginRejected(RuntimeError):
    """The AccountServer/GateServer refused a login; ``code`` is from NetRetCode.h."""

    def __init__(self, code: int, detail: str = ""):
        meaning = LOGIN_ERRORS.get(code)
        text = f"server rejected login (code {code}{': ' + meaning if meaning else ''})"
        super().__init__(f"{text} {detail}".strip())
        self.code = code


# NetRetCode.h: the account is still online, still being saved, or logged in again
# elsewhere. All three clear on their own after a drop, so a reconnect should wait.
ERR_AP_ONLINE, ERR_AP_SAVING, ERR_AP_LOGINTWICE = 1104, 1105, 1106
ERR_PT_INVALID_PW2 = 534

# GroupServer TP_NEWCHA answers (NetRetCode.h, ERR_PT_BASE 500)
NEWCHA_ERRORS = {
    2: "the account is not at character selection", 520: "invalid look (body/hair/face)",
    521: "server error", 525: "the account already has the maximum number of characters",
    526: "that character name is taken", 527: "unknown birthplace", 528: "name longer than 16",
    531: "name not allowed (letters and digits only, and the server's name filter)",
}

# GroupServer TP_DELCHA / GateServer CM_DELCHA answers (NetRetCode.h)
DELCHA_ERRORS = {
    2: "the account is not at character selection", 521: "server error",
    524: "the account has no such character", 530: "the character leads a guild",
    532: "the server is busy", ERR_PT_INVALID_PW2: "wrong secondary password (PIN)",
    538: "the character is still in the game",
}

# GroupServerApp.cpp m_mapBirthplace (en_US.txt GP_GROUPSERVERAPP_CPP_00001-3)
BIRTHPLACES = ("Argent City", "Shaitan City", "Icicle Castle")
# TP_NEWCHA look ranges: body type 1-4 = Lance, Carsise, Phyllis, Ami
BODY_TYPES = {"lance": 1, "carsise": 2, "phyllis": 3, "ami": 4}
HAIR_RANGES = {1: (2000, 8), 2: (2062, 8), 3: (2124, 8), 4: (2291, 4)}
FACE_RANGE = (2554, 8)


GCM_TAG_SIZE = 12   # ClientConnection::EncryptAES/DecryptAES: AuthenticatedEncryptionFilter(..., 12)


def gcm_encrypt(key: bytes, iv: bytes, plaintext: bytes) -> bytes:
    """AES-GCM as the gate does it: 16-byte IV, 12-byte tag appended to the ciphertext.
    Python's AESGCM class only makes 16-byte tags, which the gate rejects (live test
    2026-11-29: the login was left undecrypted and refused as "WPE detected")."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    enc = Cipher(algorithms.AES(key), modes.GCM(iv)).encryptor()
    data = enc.update(plaintext) + enc.finalize()
    return data + enc.tag[:GCM_TAG_SIZE]


def gcm_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    if len(data) < GCM_TAG_SIZE:
        raise ValueError("ciphertext shorter than its tag")
    body, tag = data[:-GCM_TAG_SIZE], data[-GCM_TAG_SIZE:]
    dec = Cipher(algorithms.AES(key), modes.GCM(iv, tag, min_tag_length=GCM_TAG_SIZE)).decryptor()
    return dec.update(body) + dec.finalize()


def password_digest(password: str) -> str:
    """What the client sends and AccountServer compares with account_login.password
    (exact match): uppercase hex BLAKE2s of the password."""
    return hashlib.blake2s(password.encode("cp1252", errors="replace")).hexdigest().upper()


def new_character_look(name: str, body: str | int | None = None, birth: str | None = None) -> dict:
    """A legal look for CMD_CM_NEWCHA, varied per character but stable (seeded by name)."""
    import random as _random
    rng = _random.Random(f"look:{name}")
    if body is None:
        body_type = rng.randint(1, 4)
    elif isinstance(body, str):
        if body.casefold() not in BODY_TYPES:
            raise ValueError(f"body must be one of {', '.join(b.title() for b in BODY_TYPES)}")
        body_type = BODY_TYPES[body.casefold()]
    else:
        body_type = int(body)
    if body_type not in HAIR_RANGES:
        raise ValueError("body type must be 1-4")
    birth = birth or BIRTHPLACES[0]
    if birth not in BIRTHPLACES:
        raise ValueError(f"birthplace must be one of {', '.join(BIRTHPLACES)}")
    hair0, hairs = HAIR_RANGES[body_type]
    face0, faces = FACE_RANGE
    return {"birth": birth, "type": body_type, "hair": hair0 + rng.randrange(hairs),
            "face": face0 + rng.randrange(faces)}
RETRYABLE_LOGIN_CODES = frozenset({ERR_AP_ONLINE, ERR_AP_SAVING, ERR_AP_LOGINTWICE})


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


@dataclass(frozen=True)
class _SharedTables:
    live_names: tuple
    items: ItemTable
    skills: SkillTable
    restores: RestoreTable
    catalog: LiveWorldCatalog
    script_refs: tuple


_SHARED_TABLES: dict[str, _SharedTables] = {}
_SHARED_TABLES_LOCK = threading.Lock()


def _shared_tables(resource_dir: str | Path) -> _SharedTables:
    """The server's tables, read once per runner instead of once per login.

    They never change while the runner is up and nothing writes to them. Live run 2026-12-10:
    with every login reading ItemInfo, the spawn catalog and every mission script again, the
    runner's round took 8-13 s for the first ten minutes while 50 characters logged in.
    """
    key = str(Path(resource_dir).resolve())
    with _SHARED_TABLES_LOCK:
        tables = _SHARED_TABLES.get(key)
        if tables is None:
            from .live_items import _script_item_references
            items = ItemTable.load(Path(resource_dir) / "ItemInfo.txt")
            skills = SkillTable.load(resource_dir)
            restores = RestoreTable.load(resource_dir)
            tables = _SharedTables(
                live_names=_load_live_tables(resource_dir), items=items, skills=skills,
                restores=restores,
                catalog=LiveWorldCatalog.load(resource_dir, items, skills, restores),
                script_refs=_script_item_references(items, Path(resource_dir) / "script"))
            _SHARED_TABLES[key] = tables
        return tables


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
    actor["angle"] = r.u16()  # facing in degrees (the client's _nYaw)
    actor["leader_id"] = r.u32()
    actor["is_player"] = bool(r.u8())
    r.u8()      # side ID

    r.u32()     # event entity ID
    r.u8()      # event entity type
    r.u16()     # event ID
    actor["event_name"] = r.string()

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
        worn: dict[int, int] = {}
        actor["equipment"] = worn                   # enumEQUIP_* slot -> item ID
        worn_attrs: dict[int, dict[int, int]] = {}
        actor["equipment_attrs"] = worn_attrs       # slot -> the item's own rolled stats
        for slot in range(34):
            item_id = r.u16()
            r.u32()  # DB ID
            r.u16()  # required level
            if item_id:
                worn[slot] = item_id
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
                    worn_attrs[slot] = _read_inst_attrs(r)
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


def _read_skill_state(r: _Reader) -> frozenset:
    """CFightAble::WriteSkillState: the state IDs a character has now (skilleffect.lua STATE_*)."""
    r.u32()  # server clock
    count = r.u8()
    if count > 128:
        raise ProtocolError(f"implausible skill-state count: {count}")
    out = set()
    for _ in range(count):
        out.add(r.u8())
        r.u8()       # level
        r.u32()      # duration
        r.u32()      # start
    return frozenset(out)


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


def _read_inst_attrs(r: _Reader) -> dict[int, int]:
    """An item's own stats (SItemGrid::sInstAttr): five (ITEMATTR id, value) pairs, id 0 ends.
    Values are signed shorts: a chest roll can give a negative stat."""
    out: dict[int, int] = {}
    ended = False
    for _ in range(INSTANCE_ATTR_COUNT):
        attr, value = r.u16(), r.u16()
        if attr == 0:
            ended = True
        if not ended:
            out[attr] = value - 0x10000 if value >= 0x8000 else value
    return out


def _read_kitbag(r: _Reader, table: ItemTable, attrs_out: dict | None = None
                 ) -> tuple[int, int | None, dict[int, tuple[int, int]]]:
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
        attrs = _read_inst_attrs(r) if r.u8() else {}
        if attrs_out is not None:
            attrs_out[grid] = attrs
        grids[grid] = (item_id, count)
    raise ProtocolError("kitbag packet has no end marker")


@dataclass
class _Message:
    command: int
    payload: bytes


def _ground_near(terrain, there: tuple[int, int], reach: int) -> list[tuple[int, int]]:
    """Walkable points a target is within reach from, on the nearest ring (50 units apart,
    one terrain cell) that has any."""
    spots: list[tuple[int, int]] = []
    for r in range(50, int(reach * 0.9) + 1, 50):
        for k in range(16):
            a = k * math.pi / 8
            p = (int(there[0] + r * math.cos(a)), int(there[1] + r * math.sin(a)))
            if terrain.walkable(*p):
                spots.append(p)
        if spots:
            break
    return spots


class TopConnection:
    """A source-backed connection to one Mothanna DX9 character.

    The town, storage, quest and named-skill methods deliberately fail closed
    until their packet formats and data-table mappings are implemented.
    """

    def __init__(self, host: str, port: int, account: str, password: str,
                 character: str | None, timeout: float = 15.0,
                 resource_dir: str | Path | None = None, create: dict | None = None,
                 pin=None):
        """``create``: a look from new_character_look(), to create the character if the
        account doesn't have it. ``pin``: the secondary password to set if the account
        has none yet (the server won't enter a character without one), or a function that
        asks for it, called only if it is needed. Neither is kept."""
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("Live mode needs the optional dependency in requirements-live.txt") from exc

        self._monster_names: set[str] = set()
        self._npc_names: set[str] = set()
        self._item_names: dict[int, str] = {}
        self.items = ItemTable()
        self.item_policy = LiveAppraiser(self.items)
        self.skills = SkillTable()
        self.restores = RestoreTable()
        self.world_catalog: LiveWorldCatalog | None = None
        self.resource_dir = Path(resource_dir) if resource_dir is not None else None
        self.terrain: TerrainMap | None = None
        if resource_dir is not None:
            shared = _shared_tables(resource_dir)
            self._monster_names, self._npc_names, self._item_names = shared.live_names
            self.items = shared.items
            self.item_policy = LiveAppraiser(self.items)
            self.item_policy.use_script_references(shared.script_refs)
            self.skills = shared.skills
            self.restores = shared.restores
            self.world_catalog = shared.catalog

        self.host, self.port, self.account = host, int(port), account
        self._socket = socket.create_connection((host, int(port)), timeout=timeout)
        self._socket.settimeout(None)
        self._incoming: queue.Queue[_Message | BaseException] = queue.Queue()
        self._send_lock = threading.Lock()
        self._stop = threading.Event()
        self._aes_key: bytes | None = None
        self._send_counter = 0
        self._action_id = 1
        self._entities: dict[int, Entity] = {}
        self._states: dict[int, frozenset] = {}     # character -> state IDs (Numb, Cripple, ...)
        self.relive_offer: tuple[float, int] | None = None   # (when, from) a Revival was offered
        self._handles: dict[int, int] = {}
        self._actors: dict[int, dict] = {}
        self._chat: list[tuple[float, str, str, str]] = []
        self.dialogues: list[NpcDialogue] = []
        self.trade_pages: dict[int, dict[int, tuple[int, ...]]] = {}
        self.closed_talks: list[int] = []
        self.map_events: list[tuple[float, str, str]] = []
        self.protocol_errors: list[str] = []
        self.packets_handled = 0
        self.packet_seconds = 0.0
        self._started = time.monotonic()
        self.map_name = ""
        self.character_slots: list[dict] = []
        self._skills: tuple[str, ...] = ()
        self._default_skill = 0
        self._facing = 0
        self._equipped: dict[int, int] = {}
        self._pending_equip = None
        self._skill_info: dict[int, dict] = {}
        self._skill_ready_at: dict[int, float] = {}
        self._team_status: dict[int, dict] = {}        # world ID -> hp, max_hp, sp, max_sp, level, at
        self.action_failures: list[tuple[float, int, str]] = []   # (time, action type, reason)
        self.sysinfo: list[tuple[float, str]] = []                # (time, text) of server system notices
        self._last_send = time.monotonic()
        self._acting = False
        self._my_last_swing: tuple[float, int | None] = (-1e9, None)
        self._bag: dict[int, tuple[int, int]] = {}   # grid -> (item ID, count)
        self._bag_attrs: dict[int, dict[int, int]] = {}   # grid -> the item's own rolled stats
        self._worn_attrs: dict[int, dict[int, int]] = {}  # slot -> the worn item's rolled stats
        self._pending_unequip = None                      # (item ID, slot, count before, time)
        self._bag_capacity = 0
        self._bag_known = False
        self.bag_events: list[tuple[float, int, int]] = []   # (time, item ID, +/- count)
        self.item_failures: list[tuple[float, int | None, str]] = []  # (time, ground item, reason)
        self._pending_pick: tuple[int, float] | None = None
        # The last bag deletion sent: (item ID, time). The server answers a refused one with an
        # item failure and nothing else; a granted one with a new bag.
        self._pending_delete: tuple[int, float] | None = None
        self.last_delete_sent: tuple[int, float] | None = None
        self.delete_failures: list[tuple[float, int, str]] = []   # (time, item ID, reason)
        # Orders sent and the last time the server showed me moving or swinging: a bot whose
        # orders go unanswered stands still without any refusal (live run 2026-12-11).
        self.orders_sent = 0
        self.last_self_action_at = time.monotonic()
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
            self._login(password, character, timeout, create, pin)
            pin = None
        except BaseException:
            self.close()
            raise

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
                if frame_len < FRAME_HEAD + 2 or frame_len > MAX_FRAME:
                    raise ProtocolError(f"invalid frame length {frame_len}")
                rest = self._receive_exactly(frame_len - 2)
                body = rest[SESSION_SIZE:]           # the RPC session field is never encrypted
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
        return self._wait_for_any((command,), timeout).payload

    def _wait_for_any(self, commands: tuple[int, ...], timeout: float) -> _Message:
        deadline = time.monotonic() + timeout
        expected = ", ".join(str(command) for command in commands)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"timed out waiting for server command(s) {expected}")
            try:
                message = self._next_message(remaining)
            except TimeoutError as exc:
                raise TimeoutError(f"timed out waiting for server command(s) {expected}") from exc
            if message.command in commands:
                return message

    def _handshake(self, timeout: float) -> None:
        try:
            payload = self._wait_for(MC_SEND_SERVER_PUBLIC_KEY, timeout)
        except TimeoutError as exc:
            raise TimeoutError("no encryption key from the GateServer (handshake)") from exc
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
        # The gate decrypts on its receive thread but only switches encryption on when its
        # processing thread handles this key (ToClient::OnProcessData sets handshakeDone).
        # A login sent straight after arrives before that, is not decrypted, and is
        # rejected as "WPE detected" (live test 2026-11-29). The real client never hits
        # this because a person types the password first. The gate sends no reply, so wait.
        time.sleep(HANDSHAKE_SETTLE)

    def _login(self, password: str, character: str | None, timeout: float,
               create: dict | None = None, pin=None) -> None:
        password_hash = password_digest(password)
        login = (_string(self.account) + _string(password_hash) + _string("Unknown")
                 + struct.pack(">HH", 911, VERSION))
        self._send(CM_LOGIN, login)

        try:
            r = _Reader(self._wait_for(MC_LOGIN, timeout))
        except TimeoutError as exc:
            raise TimeoutError("no answer to the login (account check)") from exc
        status = r.u16()
        if status:
            # GateServer/src/ToClient.cpp (CMD_CM_LOGIN, error branch): `l_wpk = l_rpk;` copies
            # the GroupServer reply, which already starts with the error code, then appends
            # the code again, so a refusal is [code][...][code], not [code][text]. Read a text
            # detail only when the rest really is one (live run 2026-11-30: 1104 "still online"
            # was read as a 1104-byte string, and the runner gave up instead of retrying).
            detail = ""
            rest = r.data[r.pos:]
            if len(rest) >= 2 and struct.unpack(">H", rest[:2])[0] == len(rest) - 2:
                try:
                    detail = r.string()
                except ProtocolError:
                    detail = ""
            raise LoginRejected(status, detail)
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
        has_pin = bool(r.u8()) if r.pos < len(r.data) else True
        self.character_slots = slots
        self.created_character = False
        self.created_pin = False

        if not has_pin:
            # TP_BGNPLAY refuses to enter a character (ERR_PT_INVALID_PW2) until the account
            # has a secondary password; the real client makes a new account set one first.
            if callable(pin):
                pin = pin()
            if not pin:
                raise LoginRejected(ERR_PT_INVALID_PW2, "this account has no secondary password (PIN) "
                                    "yet; run with --create-missing to set one")
            if len(pin) > 32 or not pin.isalnum():
                raise ValueError("the PIN must be 1-32 letters or digits")
            self._send(CM_CREATE_PASSWORD2, _string(pin))
            code = _Reader(self._wait_for(MC_CREATE_PASSWORD2, timeout)).u16()
            if code not in (0, ERR_PT_INVALID_PW2):          # 534 here: one was already set
                raise LoginRejected(code, "could not set the secondary password")
            self.created_pin = code == 0

        if character is None:
            return                     # stay at character selection (delete_character)
        selected = next((entry for entry in slots
                         if entry["name"].casefold() == character.casefold()), None)
        if selected is None and create is not None:
            selected = self._create_character(character, create, len(slots), timeout)
        if selected is None:
            names = ", ".join(entry["name"] for entry in slots) or "(no characters)"
            raise ValueError(f"character {character!r} was not found; available: {names}")
        self._send(CM_BGNPLAY, bytes((selected["index"],)))

        # GateServer sends MC_BGNPLAY only for a failure. On success it forwards
        # directly to GameServer, whose first confirmation is MC_ENTERMAP.
        # Some compatible servers also send a success MC_BGNPLAY before the map.
        begin = self._wait_for_any((MC_BGNPLAY, MC_ENTERMAP), timeout)
        if begin.command == MC_BGNPLAY:
            result = _Reader(begin.payload)
            begin_status = result.u16()
            if begin_status:
                detail = result.string() if result.pos < len(result.data) else ""
                raise RuntimeError(
                    f"server could not enter the character (code {begin_status}) {detail}".strip())
            enter_map = self._wait_for(MC_ENTERMAP, timeout)
        else:
            enter_map = begin.payload
        self._parse_enter_map(enter_map)

    def _create_character(self, name: str, look: dict, index: int, timeout: float) -> dict:
        """CMD_CM_NEWCHA, as CProCirculate::NewCha sends it; the GroupServer appends the
        character to the account's list, so it is entered at the next index."""
        if not (1 <= len(name) <= 16 and name.isascii() and name.isalnum()):
            raise ValueError(f"character name {name!r} must be 1-16 letters or digits")
        payload = (_string(name) + _string(look["birth"]) + _i32(look["type"])
                   + _i32(look["hair"]) + _i32(look["face"]))
        self._send(CM_NEWCHA, payload)
        code = _Reader(self._wait_for(MC_NEWCHA, timeout)).u16()
        if code:
            raise ValueError(f"could not create {name!r}: {NEWCHA_ERRORS.get(code, f'code {code}')}")
        self.created_character = True
        entry = {"index": index, "name": name, "job": "Newbie", "level": 1, "model": look["type"],
                 "equipment": ()}
        self.character_slots.append(entry)
        return entry

    def delete_character(self, name: str, pin: str, timeout: float = 15.0) -> None:
        """CMD_CM_DELCHA from character selection (open the connection with character=None).

        GroupServer TP_DELCHA checks the secondary password, refuses a character that is in
        the game or leads a guild, and moves the row to the server's character backup
        (BackupRow), so a mistake can still be recovered from the database."""
        slot = next((e for e in self.character_slots if e["name"].casefold() == name.casefold()), None)
        if slot is None:
            raise ValueError(f"the account has no character {name!r}")
        self._send(CM_DELCHA, bytes((slot["index"],)) + _string(pin))
        code = _Reader(self._wait_for(MC_DELCHA, timeout)).u16()
        if code:
            raise ValueError(f"could not delete {name!r}: {DELCHA_ERRORS.get(code, f'code {code}')}")
        self.character_slots = [e for e in self.character_slots if e is not slot]
        for n, entry in enumerate(self.character_slots):
            entry["index"] = n                   # the server shifts the later slots down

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
                self.terrain = TerrainMap.cached(self.resource_dir, self.map_name)
            except (OSError, ValueError) as exc:
                self.terrain = None
                self.protocol_errors.append(f"terrain unavailable: {exc}")
        r.u8()  # can team
        r.u32()  # IMPs
        actor = _read_actor_base(r)
        self._default_skill, self._skills = _read_skill_bag(r, self._skill_info)
        my_states = _read_skill_state(r)
        self._attrs = _read_attrs(r)
        self._self_actor = actor
        self._states[actor["id"]] = my_states
        self._facing = int(actor.get("angle", 0)) % 360
        self._equipped = dict(actor.get("equipment", {}))
        self._worn_attrs = {k: dict(v) for k, v in actor.get("equipment_attrs", {}).items()}
        self._pending_equip = None
        self._pending_unequip = None
        if len(self.items):
            try:
                self._apply_kitbag(r, announce=False)
            except ProtocolError as exc:
                self.protocol_errors.append(f"bag at map entry: {exc}")
        self._me = self._make_me()

    def _decrypt(self, body: bytes) -> bytes:
        # GateServer::DecryptAES uses the final 16 bytes as the IV and subtracts
        # one spacer byte before them, but never checks the spacer's value. On
        # outbound server packets that byte can retain data from the packet buffer.
        if len(body) < 18:
            raise ProtocolError("encrypted packet is shorter than its base64/IV framing")
        encoded, iv = body[:-17], body[-16:]
        try:
            return gcm_decrypt(self._aes_key, iv, base64.b64decode(encoded, validate=True))
        except Exception as exc:
            raise ProtocolError("AES-GCM authentication failed") from exc

    def _encrypt(self, body: bytes) -> bytes:
        iv = os.urandom(16)
        return base64.b64encode(gcm_encrypt(self._aes_key, iv, body)) + b"\0" + iv

    def _send(self, command: int, payload: bytes = b"", *, encrypt: bool = True) -> None:
        is_client_command = 0 < command <= 500 or 6000 <= command <= 6500
        with self._send_lock:
            if command in (CM_SEND_PRIVATE_KEY, 438):
                self._send_counter = 0
            body = struct.pack(">H", command)
            if is_client_command:
                body += _u32(self._send_counter)
                self._send_counter += 1
            body += payload
            if encrypt and self._aes_key is not None:
                body = self._encrypt(body)
            frame_len = FRAME_HEAD + len(body)
            if frame_len > MAX_FRAME:
                raise ValueError(f"packet length {frame_len} exceeds the server limit")
            # [length u16][session u32, 0 = not an RPC reply][command + data, encrypted after the handshake]
            self._socket.sendall(struct.pack(">HI", frame_len, 0) + body)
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
        self._states[actor["id"]] = _read_skill_state(r)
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
            event_name=actor["event_name"],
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

    def _parse_trade_page(self, r: _Reader) -> None:
        """Read the item IDs from an ordinary server-supplied NPC shop page."""
        npc_id = r.u32()
        trade_mode = r.u8()
        r.u32()  # trade parameter (only used by trade-goods/boat shops)
        type_count = r.u8()
        if type_count > 4:
            raise ProtocolError(f"implausible NPC trade type count: {type_count}")
        pages: dict[int, tuple[int, ...]] = {}
        for _ in range(type_count):
            item_type = r.u8()
            item_count = r.u8()
            if item_type > 3 or item_count > 120:
                raise ProtocolError("implausible NPC trade inventory")
            item_ids = []
            for _ in range(item_count):
                item_ids.append(r.u16())
                if trade_mode == TRADE_GOODS:
                    r.u16()
                    r.u32()
                    r.u8()
            pages[item_type] = tuple(item_ids)
        self.trade_pages[npc_id] = pages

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
        elif command in (MC_TRADE_PAGE, MC_TRADE_ALLDATA):
            self._parse_trade_page(r)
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
            self._states.pop(actor_id, None)
        elif command == MC_SYNASKILLSTATE:
            actor_id = r.u32()
            self._states[actor_id] = _read_skill_state(r)
        elif command == MC_QUERY_RELIVE:
            source = r.u32()
            r.string()
            if r.u8() == RELIVE_ORIGIN:
                self.relive_offer = (self.now(), source)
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
            if action in (ACTION_MOVE, ACTION_SKILL_SRC) and actor_id == getattr(self._me, "id", None):
                self.last_self_action_at = self.now()   # the server moved me or swung for me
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
                self._pending_delete = None     # a deletion the server granted ends in a new bag
            elif action == ACTION_ITEM_FAILED and actor_id == getattr(self._me, "id", None):
                code = r.u16()
                reason = ITEM_ERRORS.get(code, f"error {code}")
                deleting = self._pending_delete
                if deleting is not None and self.now() - deleting[1] > 5:
                    deleting = self._pending_delete = None
                picking = self._pending_pick
                if deleting is not None and (picking is None or deleting[1] >= picking[1]):
                    # The answer to the last deletion (the server answers at once, in order).
                    self.delete_failures.append((self.now(), deleting[0], reason))
                    del self.delete_failures[:-50]
                    self._pending_delete = None
                    return
                item = picking[0] if picking else None
                self.item_failures.append((self.now(), item, reason))
                del self.item_failures[:-50]
                self._pending_pick = None
            elif action == ACTION_SKILL_TAR:
                # Damage, heals and deaths arrive here, not in MC_SYNATTR (live run 2026-12-04:
                # characters died, the bot still saw its last HP, sat "resting" for 25 minutes and
                # never revived). Layout: FightAble.cpp NotiSkillTarToEyeshot / client SC_NotiAction.
                r.u8()        # fight ID
                r.u16()       # fight state
                r.u8()        # critical
                r.u8()        # miss
                if r.u8():    # beaten back to a new position
                    r.i32()
                    r.i32()
                source_id = r.u32()
                r.i32()
                r.i32()
                r.u32()       # skill ID
                r.i32()
                r.i32()
                r.u16()       # execution time
                self._update_attrs(actor_id, _read_attrs(r))
                try:
                    if r.u8():
                        self._states[actor_id] = _read_skill_state(r)
                    if r.u8():                      # the attacker's own changes (SP spent, ...)
                        r.u16()
                        self._update_attrs(source_id, _read_attrs(r))
                except (ProtocolError, IndexError, struct.error):
                    pass                            # the target's HP above is what matters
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
                self._on_failed_action(action, reason)
        elif command == PC_TEAM_INVITE:
            name = r.string()
            inviter = r.u32()
            r.u16()  # icon
            self._team_invites[inviter] = (name, self.now())
            self.team_events.append(f"invite from {name} ({inviter})")
        elif command == PC_TEAM_CANCEL:
            reason = r.u8()
            inviter = r.u32()
            self._team_invites.pop(inviter, None)
            self.team_events.append(f"invite {inviter} cancelled (reason {reason})")
        elif command == PC_TEAM_REFRESH:
            self._apply_team_refresh(r)
        elif command == MC_SYSINFO:
            # The server explains refusals here (live run 2026-12-04: 818 silent cake uses). Keep
            # the text so the log can say why; nothing is parsed out of it.
            text = r.sequence().split(b"\0", 1)[0].decode("cp1252", errors="replace").strip()
            if text:
                self.sysinfo.append((self.now(), text[:200]))
                del self.sysinfo[:-50]
        elif command == MC_PING:
            # The client echoes the five 32-bit fields in the server ping packet.
            if len(payload) >= 20:
                self._send(CM_PING, payload[:20])

    def _apply_kitbag(self, r: _Reader, announce: bool = True) -> None:
        before = {}
        for item_id, count in self._bag.values():
            if item_id:
                before[item_id] = before.get(item_id, 0) + count
        attrs: dict[int, dict[int, int]] = {}
        sync, capacity, grids = _read_kitbag(r, self.items, attrs)
        if capacity is not None:
            self._bag, self._bag_capacity = {}, capacity
            self._bag_attrs = {}
        for grid, entry in grids.items():
            if entry[0]:
                self._bag[grid] = entry
                self._bag_attrs[grid] = attrs.get(grid, {})
            else:
                self._bag.pop(grid, None)
                self._bag_attrs.pop(grid, None)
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
            self.team_events.append("party: " + ", ".join(e["name"] for e in entries))
        elif kind in (2, 6, 5):       # TEAM_MSG_LEAVE, TEAM_MSG_KICK, TEAM_MSG_GROUP_BREAK
            leaver = entries[-1]["name"] if entries else ""
            if kind == 5 or count <= 2 or leaver.casefold() == me:
                self._team = []
                self.team_events.append("party disbanded")
            else:
                self._team = entries[:-1]
                self.team_events.append(f"{leaver} left the party")

    def poll(self, timeout: float = 0.0) -> None:
        """Process queued server updates; optionally wait up to ``timeout`` seconds."""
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
        started = time.perf_counter()
        try:
            self._handle_packet(message)
        except Exception as exc:
            detail = f"command {message.command}: {exc}"
            self.protocol_errors.append(detail)
            del self.protocol_errors[:-20]
        finally:
            # The runner reports these (runner_timing): every packet of every connection is
            # read on the runner's one thread, and with 50 characters in one place that is the
            # number to watch.
            self.packets_handled += 1
            self.packet_seconds += time.perf_counter() - started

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
        if action in (ACTION_MOVE, ACTION_SKILL):
            self.orders_sent = getattr(self, "orders_sent", 0) + 1

    def swinging_at(self, target_id: int, within: float = 4.0) -> bool:
        """True while the server keeps reporting my attacks on this target (an attack
        order repeats on its own until the target dies or the action is ended)."""
        self.poll()
        when, target = self._my_last_swing
        return target == target_id and self.now() - when <= within

    def _on_failed_action(self, action: int, reason: int) -> None:
        self.action_failures.append((self.now(), action, ACTION_FAILURES.get(reason, f"reason {reason}")))
        del self.action_failures[:-50]
        if reason != 1:
            return
        self._acting = True        # something is still running: end it before the next
        # The end order sent with a cast stops a swing or a walk only at the end of its step
        # (CAction::End -> DesireFightEnd), so the cast lands while the old action runs and is
        # refused. It never went out: try it again in a moment, not after its whole cooldown
        # (owner 2026-12-11: casters standing about between bolts).
        sid, sent = getattr(self, "_last_cast", (None, -1e9))
        if action == ACTION_SKILL and sid is not None and self.now() - sent <= 3.0:
            self._skill_ready_at[sid] = self.now() + 0.6
            self._last_cast = (None, -1e9)
            self.casts_refused_busy = getattr(self, "casts_refused_busy", 0) + 1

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


    def bag_slots(self) -> dict[int, tuple[int, int]]:
        """Return a fresh grid -> (item ID, quantity) snapshot for safe inventory work."""
        self.poll()
        return dict(self._bag)
    def discard_grid(self, grid: int, expected_item_id: int, job: int | None = None) -> bool:
        """Delete one whole stack only after the source-backed policy approves it."""
        self.poll()
        grid, expected_item_id = int(grid), int(expected_item_id)
        held = self._bag.get(grid)
        if (not self._bag_known or held is None or held[0] != expected_item_id
                or held[1] <= 0 or not self.item_policy.safe_to_discard(expected_item_id, job)):
            return False
        me = self.me()
        payload = (_u32(me.id) + _u32(self._action_id)
                   + bytes((ACTION_ITEM_DELETE,)) + _u16(grid))
        self._action_id += 1
        self._send(CM_BEGIN_ACTION, payload)
        self._pending_delete = self.last_delete_sent = (expected_item_id, self.now())
        return True

    def discard_one_safe_stack(self, blocked=()) -> tuple[bool, str | None]:
        """Delete the cheapest verified expendable stack, if one is available (``blocked``:
        items the server refused to delete; not tried now)."""
        self.poll()
        if not self._bag_known:
            return False, None
        job = self.job_id()
        candidate = self.item_policy.discard_candidate(dict(self._bag), blocked=blocked, job=job)
        if candidate is None:
            return False, None
        grid, item_id, _count, name = candidate
        return self.discard_grid(grid, item_id, job), name

    def discard_one_leftover(self, blocked=()) -> tuple[bool, str | None]:
        """Delete one chest leftover or outgrown starter piece (live_items.CHEST_LEFTOVERS)."""
        self.poll()
        if not self._bag_known:
            return False, None
        job = self.job_id()
        worn = {slot for slot, item in self.equipped().items() if item}
        candidate = self.item_policy.leftover_candidate(dict(self._bag), job=job, worn_slots=worn,
                                                        blocked=blocked)
        if candidate is None:
            return False, None
        grid, item_id, _count, name = candidate
        return self.discard_grid(grid, item_id, job), name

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
        if tid == me.id:
            points = struct.pack("<ii", int(me.x), int(me.y)) + struct.pack("<ii", int(tx), int(ty))
        else:
            points = self._approach(me, target, reach=self._attack_reach(sid))
            if points is None:
                return False                      # no way to it from here
        self.face_toward(tx, ty)
        self._begin_action(ACTION_SKILL, bytes((2, 0)) + _sequence(points) + _u32(sid) + _u32(tid) + _u32(handle))
        resume = self._skill_info[sid]["resume"] / 1000
        self._skill_ready_at[sid] = self.now() + max(1.0, resume)
        self._last_cast = (sid, self.now())
        return True

    def team_status(self) -> dict[int, dict]:
        """Party members' HP/SP/level from CMD_MC_TEAM, including members out of sight."""
        self.poll()
        return dict(self._team_status)

    def attack(self, target_id: int) -> bool:
        """Basic attack; False when there is no way to walk into range of the target."""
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
        points = self._approach(me, target)
        if points is None:
            return False
        # chMove=2 (walk into range, then use the skill), fight ID 0, path, skill, target.
        # Skill 0 does not exist in skillinfo, so a basic attack uses the character's
        # default skill from its skill bag (CCharacter::m_sDefSkillNo).
        data = (bytes((2, 0)) + _sequence(points) + _u32(self._default_skill)
                + _u32(target.id) + _u32(handle))
        self.face_toward(target.x, target.y)
        self._begin_action(ACTION_SKILL, data)
        return True

    def _approach(self, me, target, reach: int | None = None) -> bytes | None:
        """The path an attack walks into range along. Live run 2026-12-10: a straight line
        through rock or water was refused by the server every time and the bot kept sending
        it, standing next to its monster for half an hour. Now: the terrain's route, or None
        when there is no way to the target (the caller picks another)."""
        here, there = (int(me.x), int(me.y)), (int(target.x), int(target.y))
        # Owner video 2026-12-11: bots stood and took hits from monsters right beside them
        # because no walking route led onto the monster's own cell (across a rail, on rock),
        # so the attack was dropped as "no way to reach it". The server walks only until the
        # target is within the skill's reach (its radius + mine + the skill's distance,
        # CFightAble::GetSkillDist) and a path of two equal points means no walking at all
        # (Cmd_BeginSkill). So: in reach, swing from here; otherwise walk as near as the ground
        # allows and swing from there if that is in reach. A bolt (reach 800) is cast from
        # where the caster stands, as a player does across a rail.
        if reach is None:
            reach = self._attack_reach()
        if reach and math.hypot(there[0] - here[0], there[1] - here[1]) <= reach:
            return struct.pack("<ii", *here) * 2
        if self.terrain is None or (not self.terrain.walkable(*here)
                                    and self.terrain.open_point_near(*here) is None):
            return struct.pack("<ii", *here) + struct.pack("<ii", *there)
        # (Standing on the edge of a blocked cell, the walk below steps off it first.)
        goal = there
        if not self.terrain.walkable(*there):
            # On rock or a rail: walk to the nearest ground it can be hit from (ground I can
            # walk to: across a river it is no use).
            spots = _ground_near(self.terrain, there, reach)
            same = getattr(self.terrain, "same_region", None)
            if callable(same):
                spots = [p for p in spots if same(here[0], here[1], p[0], p[1]) is not False]
            if not spots:
                return None if reach else struct.pack("<ii", *here) + struct.pack("<ii", *there)
            goal = min(spots, key=lambda p: math.hypot(p[0] - here[0], p[1] - here[1]))
        route = self.terrain.find_path(here[0], here[1], goal[0], goal[1],
                                       max_expansions=MOVE_SEARCH_BUDGET, partial=False)
        if route is None:
            near = self.terrain.find_path(here[0], here[1], goal[0], goal[1],
                                          max_expansions=MOVE_SEARCH_BUDGET, partial=True)
            if not near or not reach or math.hypot(near[-1][0] - there[0], near[-1][1] - there[1]) > reach:
                return None
            route = near
        if len(route) < 2:
            route = [here, here]
        return b"".join(struct.pack("<ii", px, py) for px, py in route[:MAX_MOVE_POINTS])

    def _attack_reach(self, skill_id: int | None = None) -> int:
        """How far a skill reaches (skillinfo cast range); by default the basic attack's."""
        sid = skill_id if skill_id is not None else getattr(self, "_default_skill", 0)
        table = getattr(self, "skills", None)
        rec = table.get(sid) if sid and table is not None else None
        return int(getattr(rec, "reach", 0) or 0)

    def walkable(self, x: float, y: float) -> bool:
        """Return whether the loaded terrain permits the block at this world position."""
        return self.terrain is not None and self.terrain.walkable(x, y)

    def region(self, x: float, y: float) -> int | None:
        """The map's walkable region at (x, y) (terrain.TerrainMap.region), None if unknown."""
        return self.terrain.region(x, y) if self.terrain is not None else None

    def reachable(self, x: float, y: float) -> bool | None:
        """Whether a walk leads from where I stand to (x, y): True or False from the map's
        walkable regions, None when the map can't tell (no terrain, or either point is not on
        open ground)."""
        if self.terrain is None:
            return None
        me = self.me()
        return self.terrain.same_region(me.x, me.y, x, y)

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
            # A bounded search keeps one route from freezing every bot in the loop; on a
            # long trip it returns the first leg and the bot re-plans as it goes.
            route = self.terrain.find_path(me.x, me.y, x, y, max_expansions=MOVE_SEARCH_BUDGET,
                                           partial=True)
            if route is None:
                return False
            points = b"".join(struct.pack("<ii", px, py) for px, py in route)
            if len(route) >= 2:
                angle = facing_toward(*route[-2], *route[-1])
                if angle is not None:
                    self._facing = angle
        else:
            points = struct.pack("<ii", int(me.x), int(me.y)) + struct.pack("<ii", int(x), int(y))
            angle = facing_toward(me.x, me.y, x, y)
            if angle is not None:
                self._facing = angle
        self._begin_action(ACTION_MOVE, _sequence(points))
        return True

    def long_route(self, x: float, y: float) -> list[tuple[int, int]] | None:
        """Turning points of the whole walk to a far point (terrain.long_route), or None when
        there is no way there. Without terrain the straight line is the route."""
        me = self.me()
        if self.resource_dir is None:
            return [(int(me.x), int(me.y)), (int(x), int(y))]
        if self.terrain is None:
            return None
        return self.terrain.long_route(me.x, me.y, x, y)

    def move_along(self, points) -> bool:
        """Walk through several turning points in one move order (at most 31 after where I
        stand). The first leg is checked from where I really am; when it is not a straight
        walk, a short search joins the route."""
        me = self.me()
        here = (int(me.x), int(me.y))
        points = [(int(px), int(py)) for px, py in points]
        if not points:
            return False
        if self.terrain is not None and not self.terrain._segment_walkable(here, points[0]):
            lead = self.terrain.find_path(me.x, me.y, *points[0], max_expansions=MOVE_SEARCH_BUDGET)
            if lead is None:
                return False
            route = lead + points[1:]
        else:
            route = [here] + points
        route = route[:MAX_MOVE_POINTS]
        if len(route) < 2:
            return False
        angle = facing_toward(*route[-2], *route[-1])
        if angle is not None:
            self._facing = angle
        self._begin_action(ACTION_MOVE, _sequence(b"".join(struct.pack("<ii", px, py) for px, py in route)))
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


    def buy_from_npc(self, npc_id: int, item_id: int, count: int = 1) -> bool:
        """Buy only an item on a trade page the server sent for this visible NPC."""
        self.poll()
        npc_id, item_id, count = int(npc_id), int(item_id), int(count)
        npc = self._entities.get(npc_id)
        if npc is None or npc.kind != "npc" or not self._bag_known or count < 1:
            return False
        pages = self.trade_pages.get(npc_id, {})
        found = next(((item_type, item_ids.index(item_id))
                      for item_type, item_ids in pages.items() if item_id in item_ids), None)
        if found is None:
            return False
        item_type, item_index = found
        record = getattr(self, "items", None)
        record = record.get(item_id) if record is not None else None
        stack_max = max(1, int(getattr(record, "stack", 1)))
        target_grid = None
        for grid, (held_id, held_count) in sorted(self._bag.items()):
            if held_id == item_id and held_count < stack_max:
                target_grid = grid
                count = min(count, stack_max - held_count)
                break
        if target_grid is None:
            target_grid = next((grid for grid in range(self._bag_capacity)
                                if grid not in self._bag), None)
        if target_grid is None or not 1 <= count <= 255:
            return False
        payload = (_u32(npc_id) + _u16(CM_TRADE_ITEM)
                   + bytes((ROLE_TRADE_BUY, item_type, item_index, target_grid, count)))
        self._send(CM_REQUEST_TRADE, payload)
        return True
    def sell_to_npc(self, npc_id: int, grid: int, count: int) -> bool:
        """Sell one bag stack to a visible NPC whose shop page the server has sent.

        Layout from the client's CS_Sale and NpcSdk.lua: npc id, CMD_CM_TRADEITEM, ROLE_TRADE_SALE,
        bag grid, count. The server checks tradability itself (CCharacter::SafeSale).
        """
        self.poll()
        npc_id, grid, count = int(npc_id), int(grid), int(count)
        npc = self._entities.get(npc_id)
        held = self._bag.get(grid)
        if (npc is None or npc.kind != "npc" or npc_id not in self.trade_pages or not self._bag_known
                or held is None or not 1 <= count <= min(255, held[1]) or not 0 <= grid <= 255):
            return False
        payload = _u32(npc_id) + _u16(CM_TRADE_ITEM) + bytes((ROLE_TRADE_SALE, grid, count))
        self._send(CM_REQUEST_TRADE, payload)
        return True

    def return_to_spawn(self) -> bool:
        """Use the source-defined Old Ticket only when its item-table type is verified."""
        ticket = self.items.get(3141)
        if ticket is None or ticket.type != 36 or ticket.name.casefold() != "old ticket":
            return False
        return self.use_item(ticket.id)

    def sit(self) -> None:
        return None  # pose state and map-safe resting are not exposed yet

    def facing(self) -> int:
        """The bot's current facing in degrees: from the server at login, then updated
        like the client does whenever the bot walks or turns to a target."""
        return self._facing

    def face_toward(self, x: float, y: float) -> None:
        me = self.me()
        angle = facing_toward(me.x, me.y, x, y)
        if angle is not None:
            self._facing = angle

    def emote(self, pose: int = POSE_WAVE) -> None:
        """Send a universal face pose (18-22) with the current facing, as STPose.cpp does
        (``face.sAngle = getYaw()``), so the character doesn't snap to face north."""
        if pose not in UNIVERSAL_POSES:
            raise ValueError("only the universal poses 18-22 are verified for every character")
        self._begin_action(ACTION_FACE, struct.pack(">hh", self._facing, pose))

    # Town tickets the server's Ticket System accepts (variable.lua TicketSys.Ticket):
    # 4602 Ticket to Argent -> MoveCity("Argent City"); 3141 Old Ticket -> the last spawn point.
    TOWN_TICKETS = (4602, 3141)

    def go_to_town(self) -> bool:
        """Teleport to Argent with a ticket; True when one was used.

        Live run 2026-12-09: this returned nothing, so every town trip was logged as failed,
        and it only looked for the Old Ticket while each character carried ten Tickets to
        Argent. The server refuses any ticket below half HP or SP, in a boat, or in Chaos
        Argent and Prison Island (ItemEffect.lua Ticket()), so those are not even tried.
        """
        me = self.me()
        if me.max_hp and me.hp < 0.5 * me.max_hp:
            return False
        if me.max_sp and me.sp < 0.5 * me.max_sp:
            return False
        if str(self.map_name).casefold() in ("garner2", "prisonisland"):
            return False
        for ticket_id in self.TOWN_TICKETS:
            record = self.items.get(ticket_id) if len(self.items) else None
            if record is None or record.type != 36:
                continue
            if self.use_item(ticket_id):
                return True
        return False

    def revive(self) -> None:
        self._send(CM_DIE_RETURN, b"\x01")  # enumEPLAYER_RELIVE_CITY

    def accept_revival(self) -> None:
        """Yes to a party member's Revival: get up where I fell (CharacterPrl CMD_CM_DIE_RETURN)."""
        self.relive_offer = None
        self._send(CM_DIE_RETURN, bytes((RELIVE_ORIGIN,)))

    def states(self, entity_id: int) -> frozenset:
        """The state IDs a character has now (mine included); empty when none are known."""
        self.poll()
        return self._states.get(entity_id, frozenset())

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

    # ---------------- D2/D3: points and gear (review fixes, 2026-11-29) ----------------

    def stat_points(self) -> int:
        """Unspent attribute points (ATTR_AP)."""
        self.poll()
        return int(self._attrs.get(ATTR_AP, 0))

    def skill_points(self) -> int:
        """Unspent skill points (ATTR_TP)."""
        self.poll()
        return int(self._attrs.get(ATTR_TP, 0))

    def job_id(self) -> int:
        self.poll()
        return int(self._attrs.get(ATTR_JOB, 0))

    def body(self) -> int:
        """Character model (1-4), which ItemInfo's body column is checked against."""
        return int(self._self_actor.get("model", 0)) if self._self_actor else 0

    def equipped(self) -> dict[int, int]:
        """Worn items (slot -> item ID): from the login look packet, then updated when an
        equip request is confirmed by the item leaving the bag (look-change packets are
        not parsed: their unchanged-slot encoding doesn't match the client reader).
        A two-handed weapon's other hand holds the server's marker 9999 (enumEQUIP_BOTH_HAND)."""
        self.poll()
        pending = self._pending_equip
        if pending is not None:
            item_id, slot, before, sent = pending[:4]
            attrs = pending[4] if len(pending) > 4 else {}
            now_count = sum(n for i, n in self._bag.values() if i == item_id)
            if now_count < before:
                rec = self.items.get(item_id) if len(self.items) else None
                # Cmd_UseEquipItem takes off whatever held the slot, and a two-handed item
                # also frees its other hand; a two-handed item in the way is taken off too.
                for other, held in list(self._equipped.items()):
                    held_rec = self.items.get(held) if len(self.items) else None
                    two_handed = held == BOTH_HAND_MARK or (held_rec is not None and slot in held_rec.need)
                    if other in ((rec.need if rec is not None else ()) or ()) or (
                            two_handed and other in (6, 9) and slot in (6, 9)):
                        self._equipped.pop(other, None)
                        self._worn_attrs.pop(other, None)
                self._equipped[slot] = item_id
                self._worn_attrs[slot] = dict(attrs)
                if rec is not None:
                    for other in rec.need:
                        if other != slot:
                            self._equipped[other] = BOTH_HAND_MARK
                self._pending_equip = None
            elif self.now() - sent > 5:
                self._pending_equip = None        # refused (wrong job, state...): nothing changed
        un = self._pending_unequip
        if un is not None:
            item_id, slot, before, sent = un
            if sum(n for i, n in self._bag.values() if i == item_id) > before:
                self._equipped.pop(slot, None)
                self._worn_attrs.pop(slot, None)
                for other, held in list(self._equipped.items()):
                    if held == BOTH_HAND_MARK and other in (6, 9):
                        self._equipped.pop(other, None)
                self._pending_unequip = None
            elif self.now() - sent > 5:
                self._pending_unequip = None
        return dict(self._equipped)

    def worn_attrs(self) -> dict[int, dict[int, int]]:
        """The rolled stats of each worn item (slot -> {ITEMATTR id: value})."""
        self.equipped()
        return {k: dict(v) for k, v in self._worn_attrs.items()}

    def bag_entries(self) -> list[tuple[int, int, int, dict[int, int]]]:
        """(grid, item ID, count, its rolled stats) for every bag slot in use."""
        self.poll()
        return [(g, i, n, dict(self._bag_attrs.get(g, {}))) for g, (i, n) in sorted(self._bag.items()) if i]

    def can_wear(self, item_id: int) -> bool:
        item = self.items.get(item_id) if len(self.items) else None
        if item is None or item.kind not in ("weapon", "armor"):
            return False
        return item.wearable_by(self.job_id(), self.body(), self.me().level)

    def equip(self, item) -> bool:
        """Equip a bag item by ID or name, only if CanEquipItem would allow it (body,
        level, job). Copilot's version checked the level only, so class-locked gear was
        sent and refused by the server; it also looked the name up to one ID, which
        missed same-named items with other IDs."""
        self.poll()
        if isinstance(item, str) and not item.isdigit():
            ids = [i for i, rec in self.items.items.items() if rec.name.casefold() == item.casefold()]
        else:
            ids = [int(item)]
        held = [i for i in ids if any(b == i and n > 0 for b, n in self._bag.values())]
        target = next((i for i in held if self.can_wear(i)), None)
        if target is None:
            return False
        grid = next(g for g, (i, n) in sorted(self._bag.items()) if i == target and n > 0)
        return self.equip_grid(grid)

    def equip_grid(self, grid: int, offhand: bool = False) -> bool:
        """Equip the item in one bag slot. The server puts it in the first free slot it can
        go in, or its first slot when all are taken (Cmd_UseEquipItem). offhand sends grid
        -2, which puts a sword in the left hand (slot 6) even when the right is free."""
        self.poll()
        held = self._bag.get(grid)
        if held is None or held[0] == 0 or held[1] <= 0 or not self.can_wear(held[0]):
            return False
        item_id = held[0]
        rec = self.items.get(item_id)
        slots = tuple(x for x in (rec.slots if rec else ()) if x >= 0)
        if offhand and (rec is None or rec.type != 1 or 6 not in slots):
            return False
        before = sum(n for i, n in self._bag.values() if i == item_id)
        me = self.me()
        target = -2 if offhand else -1
        payload = (_u32(me.id) + _u32(self._action_id) + bytes((ACTION_ITEM_USE,))
                   + _u16(grid) + struct.pack(">h", target))
        self._action_id += 1
        self._send(CM_BEGIN_ACTION, payload)   # enumACTION_ITEM_USE equips gear (Cmd_UseEquipItem)
        worn = self._equipped
        if offhand:
            slot = 6
        else:
            slot = next((x for x in slots if not worn.get(x)), slots[0] if slots else -1)
        self._pending_equip = (item_id, slot, before, self.now(), dict(self._bag_attrs.get(grid, {})))
        return True

    def unequip(self, slot: int) -> bool:
        """Take a worn item off into the bag (enumACTION_ITEM_UNFIX: slot, grid -1 = any).
        The server refuses when the bag is full."""
        self.poll()
        held = self._equipped.get(slot)
        if not held or held == BOTH_HAND_MARK or not 0 <= slot <= 0xFF:
            return False
        if self._bag_capacity and len([1 for i, _n in self._bag.values() if i]) >= self._bag_capacity:
            return False
        before = sum(n for i, n in self._bag.values() if i == held)
        me = self.me()
        payload = (_u32(me.id) + _u32(self._action_id) + bytes((ACTION_ITEM_UNFIX, slot))
                   + struct.pack(">h", -1))
        self._action_id += 1
        self._send(CM_BEGIN_ACTION, payload)
        self._pending_unequip = (held, slot, before, self.now())
        return True

    FAIRY_SLOT = 16                     # GetEquipItemP(role, 16) in ItemEffect.lua

    def equip_fairy(self, item_id: int) -> bool:
        """Put a fairy (item type 59) from the bag into the fairy slot: using it equips it."""
        self.poll()
        item_id = int(item_id)
        rec = self.items.get(item_id) if len(self.items) else None
        if rec is None or rec.type != 59:
            return False
        before = sum(n for i, n in self._bag.values() if i == item_id)
        if before <= 0 or not self.use_item(item_id):
            return False
        self._pending_equip = (item_id, self.FAIRY_SLOT, before, self.now())
        return True

    def upgrade_skill(self, skill_id: int) -> bool:
        """Raise a learned skill by one level. The pinned server forces +1 and spends a
        skill point (LearnSkill), so nothing is sent without a point to spend."""
        skill_id = int(skill_id)
        if skill_id not in self.skill_levels() or self.skill_points() <= 0:
            return False
        self._send(CM_SKILL_UPGRADE, _u16(skill_id) + bytes((1,)))
        return True

    def add_stat_points(self, points: dict[str, int]) -> bool:
        """Spend attribute points. Review fix: Cmd_ReassignAttr treats each value as
        points to ADD (it sums them against ATTR_AP, then adds them to the base stat);
        Copilot's version sent them as absolute totals, so asking for STR 30 tried to
        spend 30 points."""
        # Accept game-facing aliases in addition to the protocol's legacy names:
        # Accuracy (ACC) is ATTR_DEX and Spirit (SPR) is ATTR_STA.
        names = {"str": ATTR_STR, "acc": ATTR_DEX, "dex": ATTR_DEX, "agi": ATTR_AGI,
                 "con": ATTR_CON, "spr": ATTR_STA, "sta": ATTR_STA, "luk": ATTR_LUK}
        changes = [(names[k], int(v)) for k, v in points.items() if k in names and int(v) > 0]
        if not changes or len(changes) > 6 or sum(v for _a, v in changes) > self.stat_points():
            return False
        payload = bytes((len(changes),)) + b"".join(_u16(a) + _i32(v) for a, v in changes)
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

    def repair_answer(self, accept: bool) -> None:
        """Confirm or cancel the repair price the server quoted (CMD_CM_ITEM_REPAIR_ASR).
        The server only accepts repair_ask after a repair NPC's menu has set the
        repairman, within 600 units (Cmd_ItemRepairAsk)."""
        self._send(CM_ITEM_REPAIR_ASR, bytes((1 if accept else 0,)))

    LIFE_SKILL_GRIDS = (6, 4, 6, 6)    # g_sLiveSkillNeedItemNum: compose, break, found, cook

    def life_skill_ask(self, life_skill_type: int, npc_id: int, grids: list[int],
                       extra: int | None = None, confirm: bool = False) -> None:
        """Compose (0), break (1), found (2) or cook (3), as CS_Compose/CS_Break/CS_Found/
        CS_Cooking send it. Review fix: ASK vs ASR is the client's "confirm" flag, not
        whether an answer is given; the server reads exactly 6/4/6/6 grids; and found
        and cook always carry one more short (the mini-game result)."""
        if life_skill_type not in range(4):
            raise ValueError("life-skill type must be 0..3")
        need = self.LIFE_SKILL_GRIDS[life_skill_type]
        if len(grids) != need or any(not -1 <= g <= 0x7FFF for g in grids):
            raise ValueError(f"life-skill type {life_skill_type} needs exactly {need} grids")
        if (life_skill_type in (2, 3)) != (extra is not None):
            raise ValueError("found and cook carry one extra value; compose and break none")
        payload = _i32(life_skill_type) + _u32(npc_id)
        payload += b"".join(struct.pack(">h", g) for g in grids)
        if extra is not None:
            payload += struct.pack(">h", extra)
        self._send(CM_LIFESKILL_ASR if confirm else CM_LIFESKILL_ASK, payload)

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
        if channel != "say":
            raise NotImplementedError("live adapter currently supports only local say chat")
        self._send(CM_SAY, _sequence(text.encode("cp1252", errors="replace") + b"\0"))

    # ---------------- GameConnection: town and social actions not implemented ----------------
    def buy(self, name: str, qty: int) -> bool:
        return False

    def sell(self, name: str, qty: int) -> bool:
        return False

    def store(self, name: str, qty: int) -> bool:
        return False

    def withdraw(self, name: str, qty: int) -> bool:
        return False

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

    def logout(self, wait: float = 3.0) -> None:
        """Log out the way the client does, then close.

        Client/src/ProCirculateCS.cpp `CProCirculate::Logout` sends CMD_CM_LOGOUT (and waits
        up to 3 s); GateServer/src/ToClient.cpp handles it with `CM_LOGOUT` (which tells the
        GroupServer and the GameServer) and then disconnects the client itself. Only
        dropping the socket left 20 sessions "still online" (1104) for minutes in the live
        run of 2026-11-30, so the world logs characters out with this, one at a time.
        """
        if self._stop.is_set():
            return
        try:
            self._send(CM_LOGOUT)
        except (OSError, ConnectionError):
            self.close()
            return
        self._reader.join(timeout=wait)              # the gate hangs up once it's done
        self.close()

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


