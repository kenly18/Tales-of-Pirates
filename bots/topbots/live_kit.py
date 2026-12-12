"""Potions and class skills for the live game, read from the server's own data.

Sources (pinned Mothanna 35d9e8f):

* Potions: ``script/calculate/variable.lua`` defines ``Server.Restore.Life[ID]`` (HP and
  SP amounts and percentages, cooldown in seconds), which ``ItemMedKit`` in
  ``ItemEffect.lua`` applies. ``ItemMedKit`` refuses any potion at 0 HP or **0 SP**.
  The GameServer also ignores a consumable used within 200 ms of anyone else's
  (``static dwLastTime`` in ``Cmd_UseExpendItem``), so a use is confirmed by the bag.
* Skills: ``skillinfo.txt`` (``CSkillRecordSet``): 1 name, 3 classes ("job,max;..."),
  9 type (1 active, 2 passive), 10 helpful (1) or harmful (0), 15 apply point (1 is a
  character; 2 and 3 are areas), 16 cast range, 17 target (``ESkillType``: 1 self,
  2 team, 4 enemy, 5 anyone, 6 a corpse), 29 the Lua function that applies the effect.
  Heal, buff, debuff or damage is read from that function: a helpful skill that changes
  HP without adding a state heals, one that adds a state buffs; a harmful skill that adds
  a state is a debuff, otherwise damage. Anything else is left alone.
* SP cost and cooldown per skill come from the character's skill bag packet, so they
  match its skill levels.
"""
from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

RESTORE = re.compile(
    r"Server\.Restore\.Life\[\s*(\d+)\s*\]\s*=\s*\{\s*Amount\s*=\s*\{\s*HP\s*=\s*(-?[\d.]+)\s*,\s*SP\s*=\s*(-?[\d.]+)\s*\}"
    r"\s*,\s*Percentage\s*=\s*\{\s*HP\s*=\s*(-?[\d.]+)\s*,\s*SP\s*=\s*(-?[\d.]+)\s*\}.*?Cooldown\s*=\s*(\d+)")
DEALS_DAMAGE = re.compile(r"HP_Red_|Hp_Endure_Dmg|ATTR_HP\b|Atk_Dmg\(")
FUNCTION = re.compile(r"^\s*function\s+([A-Za-z_]\w*)\s*\(", re.M)

TARGET_SELF, TARGET_TEAM, TARGET_ENEMY, TARGET_ANYONE = 1, 2, 4, 5


# ItemMedKit (ItemEffect.lua) refuses every food and potion while SP is 0. Live run 2026-12-05:
# characters spent their SP on skills down to 0, then every cake failed and they died. No skill
# is cast at or below this SP, so food always works.
FOOD_SP_FLOOR = 10.0

# Owner 2026-12-11: once a Voyager, Cleric or Seal Master (or the Explorer / Herbalist before
# them) has its bolt, it fights with the bolt only and stops swinging its weapon.
# skillinfo.txt: 99 Spiritual Bolt (Herbalist, Cleric, Seal Master), 214 Lightning Bolt
# (Explorer, Voyager); both reach 800.
BOLTS = (99, 214)
NEWBIE_STRIKE = 475

# Owner 2026-12-11: Clerics and Seal Masters buff their party and themselves. Who each buff
# helps, from the server's state scripts (skilleffect.lua State_*_Add / the bolt formulas):
WEAPON_BUFFS = {100, 101, 102}   # Spiritual Fire +attack, Tempest Boost +attack/move speed, Tornado Swirl +crit
CASTER_BUFFS = {256}             # Intense Magic: raises Spiritual / Lightning Bolt damage (Cuihua_Mofa)
NEVER_BUFFS = {106, 123, 280}    # Fairy body (280) runs from LiveBooster while hunting. Energy Shield: never expires (a recast toggles it) and damage drains SP,
                                 # and at 0 SP no vial works; it has its own rule (LiveFighter._shield).
                                 # Stealth: only for travel and escape (owner 2026-12-11), never a fight buff.
FIGHT_ONLY_BUFFS = {255}         # Crystalline Blessing: lasts 10-28 s, not worth casting before a fight
CASTER_JOBS = {"Explorer", "Herbalist", "Cleric", "Seal Master", "Voyager"}
# Seconds each buff lasts at skill level lv (the skills' statetime in skilleffect.lua).
BUFF_SECONDS = {100: lambda lv: 180 + 18 * lv, 101: lambda lv: 180 + 18 * lv, 102: lambda lv: 33 + 3 * lv,
                103: lambda lv: 33 + 3 * lv, 225: lambda lv: 180, 255: lambda lv: 8 + 2 * lv,
                256: lambda lv: 90 + 90 * lv}
PREBUFF_MIN_SECONDS = 120        # out of a fight, only buffs that last at least this long

# Owner 2026-12-11 (level 55 plan): "Clerics cast Revival on dead party members ... Recover on
# anyone silenced or slowed", "Energy Shield on during fights, dropped when SP gets low", "Tanks
# use Taunt when a monster hits someone else ... but not in boss fights", "Stealth only for travel
# or escape". IDs, items and states from skillinfo.txt, skilleffect.lua and variable.lua.
REVIVAL, RECOVER, ENERGY_SHIELD, TAUNT, STEALTH, SHADOW_SLASH = 124, 98, 106, 242, 123, 86
REVIVAL_CLOVER = 3143            # Skill_Fh_Begin: Revival needs one (ITEM_RELIFE) and uses it up
REVIVE_AGAIN = 30.0              # the same fallen mate is offered Revival again after this long
SHIELD_STATE = 83                # STATE_MFD, Magical Shield (Skill_Xlpz_End, no end time)
SHIELD_ON_SP, SHIELD_OFF_SP = 50.0, 25.0
CONCEAL_STATE = 43               # STATE_YS, Conceal (Stealth)
# Rem_State_Unnormal (what Recover takes off), less Counterguard and Blood Fury: Cursed Fire,
# Poisoned, Abyss Mire, Skill Forbidden (silence), Cripple, Numb, Attack forbidden, Enfeeble,
# Frozen Arrow, Lair, Earthquake, Death Shriek, Corpse Poison, Fascinate, Black Dragon Terror and
# Roar, Crab Binding.
CURABLE_STATES = frozenset({3, 4, 7, 26, 39, 46, 65, 68, 81, 94, 95, 98, 114, 115, 116, 117, 118, 125})
STUN_STATES = frozenset({45, 46})          # Blackout (Shadow Slash), Numb (Lightning Bolt)
SLOW_STATES = frozenset({39, 81})          # Cripple, Frozen Arrow
# Bosses: every boss the owner named has 25,000+ HP (CharacterInfo.txt: Master Swamp Bog 25,000,
# Master Swamp Watcher 40,000, Swamp Champion 50,000, Death Knight 400,000, Huge Mud Monster
# 600,000); ordinary monsters to level 60 stay under 18,500 (Swamp Warden 17,200).
BOSS_HP = 22000
BOSS_NAMES = frozenset({"master swamp bog", "swamp champion", "master swamp watcher",
                        "huge mud monster", "death knight"})


def is_boss(enemy) -> bool:
    if enemy is None:
        return False
    return (str(getattr(enemy, "name", "")).casefold() in BOSS_NAMES
            or int(getattr(enemy, "max_hp", 0) or 0) >= BOSS_HP)


def _job_name(job) -> str:
    """Party members carry the job number as text ("13"); the character itself, the name."""
    from .live_items import JOB_NAMES
    text = str(job or "").strip()
    return JOB_NAMES.get(int(text), text) if text.isdigit() else text


def buff_fits(skill_id: int, job) -> bool:
    """Whether a buff helps a character of this job (unknown job: yes)."""
    if skill_id in NEVER_BUFFS:
        return False
    name = _job_name(job)
    if not name:
        return True
    if skill_id in WEAPON_BUFFS:
        return name not in CASTER_JOBS
    if skill_id in CASTER_BUFFS:
        return name in CASTER_JOBS
    return True

@dataclass(frozen=True)
class Restore:
    item_id: int
    hp: float
    sp: float
    hp_pct: float
    sp_pct: float
    cooldown: int

    def heals(self, max_hp: int) -> float:
        return self.hp + self.hp_pct * max_hp

    def refills(self, max_sp: int) -> float:
        return self.sp + self.sp_pct * max_sp


class RestoreTable:
    def __init__(self, rows: dict[int, Restore] | None = None):
        self.rows = rows or {}

    @classmethod
    def load(cls, resource_dir: str | Path) -> "RestoreTable":
        path = Path(resource_dir) / "script" / "calculate" / "variable.lua"
        rows = {}
        if path.is_file():
            for line in path.read_text(encoding="cp1252", errors="replace").splitlines():
                code = line.split("--", 1)[0]
                m = RESTORE.search(code)
                if m:
                    i = int(m.group(1))
                    rows[i] = Restore(i, float(m.group(2)), float(m.group(3)), float(m.group(4)),
                                      float(m.group(5)), int(m.group(6)))
        return cls(rows)

    def get(self, item_id: int) -> Restore | None:
        return self.rows.get(item_id)

    def __len__(self) -> int:
        return len(self.rows)


@dataclass(frozen=True)
class LiveSkill:
    id: int
    name: str
    jobs: frozenset
    active: bool
    helpful: bool
    apply: int
    target: int
    reach: int
    effect_fn: str
    kind: str          # heal, buff, debuff, damage, other

    @property
    def usable(self) -> bool:
        """Skills aimed at one character (self, a friend, an enemy) are used, and attacks that
        are aimed at a monster and also hit those around it (apply point 3: Illusion Slash,
        Dual Shot, Frozen Arrow, Meteor Shower...). Skills aimed at a spot on the ground
        (apply point 2) are not."""
        if not self.active or self.kind == "other":
            return False
        if self.apply == 3:
            return self.kind == "damage" and self.target == TARGET_ENEMY
        return self.apply == 1 and self.target in (TARGET_SELF, TARGET_TEAM, TARGET_ENEMY, TARGET_ANYONE)


def _lua_functions(script_dir: Path) -> dict[str, str]:
    """Function name -> body, for every .lua under script/ (a later definition wins)."""
    bodies: dict[str, str] = {}
    for path in sorted(script_dir.rglob("*.lua")):
        text = path.read_text(encoding="cp1252", errors="replace")
        marks = list(FUNCTION.finditer(text))
        for n, m in enumerate(marks):
            end = marks[n + 1].start() if n + 1 < len(marks) else len(text)
            bodies[m.group(1)] = text[m.start():end]
    return bodies


def classify(helpful: bool, body: str | None) -> str:
    if body is None:
        return "damage" if not helpful else "other"
    adds_state = "AddState" in body
    changes_hp = bool(re.search(r"Hp_Endure_Dmg|ATTR_HP\b", body))
    if helpful:
        if adds_state:
            return "buff"
        return "heal" if changes_hp else "other"
    # Owner 2026-12-11: every attack skill as often as it is ready. A harmful skill that deals
    # damage is an attack even when it also adds a state (Lightning Bolt stuns, Frozen Arrow
    # slows, Primal Rage, Cripple, Conch Ray...); only a skill that adds a state and deals no
    # damage (Seal of Elder, Shadow Insignia, Taunt) is a once-per-monster debuff.
    if adds_state and not DEALS_DAMAGE.search(body):
        return "debuff"
    return "damage"


class SkillTable:
    def __init__(self, skills: dict[int, LiveSkill] | None = None):
        self.skills = skills or {}

    @classmethod
    def load(cls, resource_dir: str | Path) -> "SkillTable":
        root = Path(resource_dir)
        bodies = _lua_functions(root / "script") if (root / "script").is_dir() else {}
        skills = {}
        path = root / "skillinfo.txt"
        if not path.is_file():
            return cls()
        for raw in path.read_text(encoding="cp1252", errors="replace").splitlines():
            f = raw.split("//", 1)[0].split("\t")
            if len(f) < 30 or not f[0].strip().isdigit():
                continue

            def num(i, default=0):
                try:
                    return int(f[i].strip())
                except (ValueError, IndexError):
                    return default
            jobs = frozenset(int(p.split(",")[0]) for p in f[3].split(";") if p.split(",")[0].strip().isdigit())
            helpful = num(10) == 1
            fn = f[29].strip()
            body = bodies.get(fn) if fn and fn != "0" else None
            sid = num(0)
            skills[sid] = LiveSkill(sid, f[1].strip(), jobs, num(9) == 1, helpful, num(15), num(17),
                                    num(16), fn, classify(helpful, body) if fn and fn != "0" else
                                    ("damage" if not helpful and num(17) == TARGET_ENEMY else "other"))
        return cls(skills)

    def get(self, skill_id: int) -> LiveSkill | None:
        return self.skills.get(skill_id)

    def __len__(self) -> int:
        return len(self.skills)


# ---------------------------------------------------------------------------------------------
ZERO_SP_FOOD = frozenset({10000})   # the only restore ItemMedKit allows at 0 SP (the Cake)
HP_VIAL, SP_HOLY_WATER, CAKE = 3848, 3099, 10000   # Senna: 800 HP, 150 SP; Ditto: 180 HP


@dataclass
class KitSettings:
    potion_hp_pct: float = 60         # eat/drink below this (owner 2026-12-05: cakes keep them alive)
    potion_sp_pct: float = 30  # SP Holy Water from 30%: at 0 SP the server refuses vials and water
    heal_pct: float = 60              # heal a party member below this
    sp_reserve_pct: float = 35        # healers keep this much SP for healing
    buff_every: float = 45            # recast a buff on the same character after this long
    use_confirm: float = 1.5          # seconds to wait for the bag to show a potion was used
    drink_tries: int = 3              # unconfirmed uses of one item in a row before it is paused
    drink_pause: float = 20.0         # first pause; it doubles on each new strike, up to drink_pause_max
    drink_pause_max: float = 180.0
    potion_jitter_pct: float = 6      # B3: each time a bot gets low it drinks a little early or late


@dataclass
class _KitState:
    buffed: dict = field(default_factory=dict)        # (skill, target) -> time
    debuffed: dict = field(default_factory=dict)      # (skill, target) -> time
    drinking: tuple | None = None                     # (item ID, count before, time)
    drank: list = field(default_factory=list)         # times HP food was used (last 30 s)
    drinking_hp: int = 0                              # HP when the current use was sent
    potion_ready: dict = field(default_factory=dict)  # item ID -> time
    drink_fails: dict = field(default_factory=dict)   # item ID -> unconfirmed uses in a row
    drink_strikes: dict = field(default_factory=dict) # item ID -> times it has been paused
    potion_paused_until: dict = field(default_factory=dict)  # item ID -> time
    stall_events: list = field(default_factory=list)  # (time, item ID, tries, pause) for the log
    notes: list = field(default_factory=list)
    last_cast: tuple | None = None                    # (skill ID, time) of the last cast sent
    benched: dict = field(default_factory=dict)       # skill ID -> time it may be tried again
    hands: tuple | None = None                        # (main hand, off hand) last seen
    revived: dict = field(default_factory=dict)       # fallen mate ID -> when Revival was sent
    cured: dict = field(default_factory=dict)         # character ID -> when Recover was sent
    shield_at: float = -1e9                           # when Energy Shield was last switched
    shield_cast: tuple | None = None                  # (switched on?, when) not yet seen in my states
    shield_blind_until: float = -1e9                  # my states don't show it: leave it alone
    taunted: dict = field(default_factory=dict)       # monster ID -> when Taunt was sent
    concealed_at: float = -1e9                        # when Stealth was last cast


class LiveFighter:
    """One decision per tick: drink, heal, buff, debuff, skill, or the basic attack.

    The same priorities as the simulator's ``combat.Fighter`` (heal > buff > debuff >
    damage skill > attack, healers keep an SP reserve), using only real data.
    """

    def __init__(self, conn, skills: SkillTable, restores: RestoreTable, settings: KitSettings | None = None):
        self.conn, self.skills, self.restores = conn, skills, restores
        self.s = settings or KitSettings()
        self.state = _KitState()
        self._triggers: dict[str, float] = {}     # "hp"/"sp" -> this episode's trigger %
        self.build = lambda: None                 # the guide build (set by the party member)

    def _trigger(self, kind: str, base: float) -> float:
        if kind not in self._triggers:
            j = self.s.potion_jitter_pct
            self._triggers[kind] = max(1.0, min(95.0, base + random.uniform(-j, j)))
        return self._triggers[kind]

    # ---- what this character has ----
    def my_skills(self, kind: str) -> list[LiveSkill]:
        """Usable learned skills of one kind. The basic attack is itself a skill (the skill
        bag's default skill, 0 SP); it is left to the attack loop, never "cast"."""
        known = getattr(self.conn, "skill_levels", lambda: {})()
        default = getattr(self.conn, "default_skill", lambda: None)()
        cost = getattr(self.conn, "skill_cost", lambda _i: 1)
        out = [self.skills.get(i) for i in known if i != default and cost(i) > 0]
        return [k for k in out if k and k.usable and k.kind == kind]

    def is_healer(self) -> bool:
        return bool(self.my_skills("heal"))

    def knows(self, skill_id: int) -> bool:
        return getattr(self.conn, "skill_levels", lambda: {})().get(skill_id, 0) > 0

    def _states(self, entity_id) -> frozenset | None:
        """A character's states, or None when this connection can't tell."""
        states = getattr(self.conn, "states", None)
        if not callable(states):
            return None
        try:
            return frozenset(states(entity_id))
        except Exception:
            return None

    def _ready(self, skill_id: int) -> LiveSkill | None:
        skill = self.skills.get(skill_id) if self.skills is not None else None
        if skill is None or not self.knows(skill_id) or not self.conn.skill_ready(skill_id):
            return None
        return skill

    # ---- the level 55 plan's special skills ----
    def _revive(self, me, fallen: list, now: float) -> str | None:
        """Revival on a fallen party member; it takes a Revival Clover from my bag."""
        st = self.state
        if not fallen or me.bag_ids.get(REVIVAL_CLOVER, 0) <= 0:
            return None
        skill = self._ready(REVIVAL)
        if skill is None:
            return None
        for a in sorted(fallen, key=lambda a: math.hypot(a.x - me.x, a.y - me.y)):
            if now - st.revived.get(a.id, -1e9) < REVIVE_AGAIN:
                continue
            if self._cast(skill, a.id):
                st.revived[a.id] = now
                return f"Revival on {a.name}"
        return None

    def _cure(self, me, friends: list, now: float) -> str | None:
        """Recover on whoever is silenced, slowed, numbed, poisoned... (me included)."""
        st = self.state
        skill = self._ready(RECOVER)
        if skill is None:
            return None
        for a in friends:
            states = self._states(a.id)
            if not states or not (states & CURABLE_STATES):
                continue
            if now - st.cured.get(a.id, -1e9) < 3.0:
                continue
            if a is not me and math.hypot(a.x - me.x, a.y - me.y) > skill.reach + 50:
                continue
            if self._cast(skill, None if a is me else a.id):
                st.cured[a.id] = now
                return f"Recover on {a.name}"
        return None

    def _shield(self, me, enemy, sp_pct: float, now: float) -> str | None:
        """Energy Shield: switched on in a fight, switched off when SP runs low (damage drains
        SP while it is on, and at 0 SP no vial works). A cast switches it either way."""
        st = self.state
        if not self.knows(ENERGY_SHIELD) or now - st.shield_at < 3.0:
            return None
        states = self._states(me.id)
        if states is None or now < st.shield_blind_until:
            return None                    # can't see whether it is on: leave it alone
        on = SHIELD_STATE in states
        if st.shield_cast is not None:
            wanted, at = st.shield_cast
            if on == wanted:
                st.shield_cast = None
            elif now - at < 8.0:
                return None                # wait for the server to show the switch
            else:
                # The switch never showed in my states: toggling blind would flip it on and off
                # every few seconds. Leave it as it is for a while.
                st.shield_cast = None
                st.shield_blind_until = now + 600.0
                return None
        want = (on and sp_pct > SHIELD_OFF_SP) or (not on and enemy is not None and sp_pct >= SHIELD_ON_SP)
        if want == on:
            return None
        skill = self._ready(ENERGY_SHIELD)
        if skill is not None and self._cast(skill, None):
            st.shield_at = now
            st.shield_cast = (want, now)
            return "Energy Shield on" if want else "Energy Shield off (SP low)"
        return None

    def _taunt(self, me, enemy, friends: list, now: float) -> str | None:
        """A tank pulls a monster that is hitting a party member onto itself; not on bosses."""
        st = self.state
        if enemy is None or is_boss(enemy) or "tank" not in str(self.build() or "").casefold():
            return None
        mates = {a.id for a in friends if a is not me}
        if getattr(enemy, "target_id", None) not in mates:
            return None
        if now - st.taunted.get(enemy.id, -1e9) < 8.0:
            return None
        skill = self._ready(TAUNT)
        if skill is not None and self._cast(skill, enemy.id):
            st.taunted[enemy.id] = now
            return f"Taunt on {enemy.name}"
        return None

    def conceal(self, now: float) -> str | None:
        """Stealth for a long walk or a getaway (owner: only for travel or escape)."""
        st, me = self.state, self.conn.me()
        states = self._states(me.id)
        if now - st.concealed_at < (10.0 if states is not None else 25.0):
            return None
        if states is not None and CONCEAL_STATE in states:
            return None
        skill = self._ready(STEALTH)
        if skill is not None and self._cast(skill, None):
            st.concealed_at = now
            return "Stealth"
        return None

    def bolt(self) -> int | None:
        """The bolt this character has learned (Spiritual or Lightning Bolt), if any."""
        known = getattr(self.conn, "skill_levels", lambda: {})()
        return next((b for b in BOLTS if b in known), None)

    def waits_for_bolt(self, now: float) -> bool:
        """A bolt caster holds its swing while the bolt cools down, or while it is short of SP
        and has SP water to drink. If it has nothing to drink (or the bolt is ready but could
        not be cast, e.g. no way to the target) it falls back to the weapon."""
        bolt = self.bolt()
        if bolt is None:
            return False
        c, me = self.conn, self.conn.me()
        cost = getattr(c, "skill_cost", lambda _i: 0)(bolt)
        sp_pct = 100 * me.sp / me.max_sp if me.max_sp else 100
        if self.state.benched.get(bolt, -1e18) > now:
            return False
        if me.sp >= cost and sp_pct > FOOD_SP_FLOOR:
            return not c.skill_ready(bolt)
        st = self.state
        for item, qty in me.bag_ids.items():
            r = self.restores.get(item)
            if (r and qty > 0 and r.refills(me.max_sp) > 0 and now >= st.potion_paused_until.get(item, 0)
                    and (me.sp > 0 or item in ZERO_SP_FOOD)):
                return True
        return False

    def heal_stalled(self, now: float) -> bool:
        """True while a restore the character owns is paused because its uses never landed."""
        return any(now < t for t in self.state.potion_paused_until.values())

    # ---- potions ----
    def drink_if_needed(self, now: float) -> bool:
        c, st, me = self.conn, self.state, self.conn.me()
        if st.drinking:
            item, before, when = st.drinking
            if me.bag_ids.get(item, 0) < before or me.hp > st.drinking_hp:
                st.drinking = None                         # the bag went down or HP rose: it worked
                st.drink_fails[item] = 0
                st.drink_strikes[item] = 0
            elif now - when < self.s.use_confirm:
                return True
            else:
                # Not confirmed. The server drops a use inside its 200 ms throttle without a word,
                # so one retry is right; but a use that never lands (live run 2026-12-04: 818
                # "Ditto Cake" tries at 6/199 HP, nothing else done for 25 minutes) must not
                # hold the whole tick. After drink_tries misses the item is paused, with a
                # growing pause, and the caller carries on with something else.
                st.drinking = None
                fails = st.drink_fails.get(item, 0) + 1
                st.drink_fails[item] = fails
                if fails >= self.s.drink_tries:
                    strikes = st.drink_strikes.get(item, 0) + 1
                    st.drink_strikes[item] = strikes
                    pause = min(self.s.drink_pause_max, self.s.drink_pause * 2 ** (strikes - 1))
                    st.potion_paused_until[item] = now + pause
                    st.drink_fails[item] = 0
                    st.stall_events.append((now, item, fails, pause))
        # ItemMedKit refuses every restore at 0 SP except the Cake (ID 10000). Live run
        # 2026-12-10: refusing to eat at all at 0 SP, with cakes in the bag, ended in deaths.
        zero_sp = me.sp <= 0
        need_hp = me.max_hp and 100 * me.hp / me.max_hp < self._trigger("hp", self.s.potion_hp_pct)
        need_sp = me.max_sp and 100 * me.sp / me.max_sp < self._trigger("sp", self.s.potion_sp_pct)
        if not (need_hp or need_sp):
            return False
        best = None
        for item, qty in me.bag_ids.items():
            r = self.restores.get(item)
            if not r or qty <= 0 or now < st.potion_ready.get(item, 0):
                continue
            if now < st.potion_paused_until.get(item, 0):
                continue                                   # it keeps not working: try something else
            if zero_sp and item not in ZERO_SP_FOOD:
                continue
            gain = r.heals(me.max_hp) if need_hp else r.refills(me.max_sp)
            if gain <= 0:
                continue
            missing = (me.max_hp - me.hp) if need_hp else (me.max_sp - me.sp)
            waste = max(0.0, gain - missing)
            key = (waste, -gain)                           # smallest waste, then the biggest gain
            if best is None or key < best[0]:
                best = (key, item, r)
        if best is None:
            return False
        _key, item, r = best
        if c.use_item(item):
            st.drinking = (item, me.bag_ids.get(item, 0), now)
            if need_hp:
                st.drank = [t for t in st.drank if now - t <= 30] + [now]
            st.drinking_hp = me.hp
            st.potion_ready[item] = now + max(1, r.cooldown)
            self._triggers.pop("hp" if need_hp else "sp", None)   # a new trigger next time
            return True
        return False

    # ---- skills ----
    def _buff_every(self, skill_id: int) -> float:
        lv = getattr(self.conn, "skill_levels", lambda: {})().get(skill_id, 1) or 1
        seconds = BUFF_SECONDS.get(skill_id)
        return 0.85 * seconds(lv) if seconds else self.s.buff_every

    def _buff(self, me, friends, now: float, sp_pct: float, reserve: float, fighting: bool) -> str | None:
        c, st = self.conn, self.state
        for skill in self.my_skills("buff"):
            if skill.id in NEVER_BUFFS:
                continue
            every = self._buff_every(skill.id)
            if not fighting and (skill.id in FIGHT_ONLY_BUFFS or every < 0.85 * PREBUFF_MIN_SECONDS):
                continue
            targets = [me] if skill.target == TARGET_SELF else friends
            for a in targets:
                if getattr(a, "hp", 1) <= 0 or not buff_fits(skill.id, getattr(a, "job", "")):
                    continue
                if now - st.buffed.get((skill.id, a.id), -1e9) < every:
                    continue
                if a is not me and math.hypot(a.x - me.x, a.y - me.y) > skill.reach + 50:
                    continue
                if sp_pct > reserve and c.skill_ready(skill.id) and self._cast(skill, None if a is me else a.id):
                    st.buffed[(skill.id, a.id)] = now
                    return f"buff {a.name} with {skill.name}"
        return None

    SKILL_BENCH = 600.0      # a skill the server refuses is left alone this long

    def _cast(self, skill: LiveSkill, target_id: int | None) -> bool:
        clock = getattr(self.conn, "now", None)
        t = clock() if callable(clock) else 0.0
        if self.state.benched.get(skill.id, -1e18) > t:
            return False
        if self.conn.cast(skill.id, target_id):
            self.state.last_cast = (skill.id, t)
            return True
        return False

    def skill_refused(self, now: float, reason: str) -> bool:
        """The server refused a skill action. If it was a cast just sent and the reason is the
        skill itself ("no such skill", "wrong caster"), leave that skill alone for a while and
        keep the target (True); otherwise False, and the caller treats it as a refused attack."""
        last = self.state.last_cast
        if last is None or reason not in ("no such skill", "wrong caster") or now - last[1] > 3.0:
            return False
        self.state.benched[last[0]] = now + self.SKILL_BENCH
        self.state.last_cast = None
        return True

    def has_class(self) -> bool:
        """Past the first class advancement (job 0 is the Newbie)."""
        job_id = getattr(self.conn, "job_id", None)
        if callable(job_id):
            try:
                return int(job_id()) != 0
            except (TypeError, ValueError):
                pass
        name = _job_name(getattr(self.conn.me(), "job", "")).casefold()
        return name not in ("", "0", "newbie")

    def _note_weapon(self) -> None:
        """A skill refused for the wrong weapon (Spiritual Bolt needs a staff) is tried again
        as soon as the weapon changes, not after the whole bench time."""
        worn = getattr(self.conn, "equipped", None)
        try:
            hands = (lambda w: (w.get(9), w.get(6)))(worn()) if callable(worn) else None
        except Exception:
            hands = None
        if hands != self.state.hands:
            if self.state.hands is not None:
                self.state.benched.clear()
            self.state.hands = hands

    def act(self, enemy, allies: list, now: float) -> str | None:
        """Use the best skill now; returns what was done, or None for the basic attack."""
        c, me, st = self.conn, self.conn.me(), self.state
        self._note_weapon()
        sp_pct = 100 * me.sp / me.max_sp if me.max_sp else 0
        healer = self.is_healer()
        if me.max_sp and sp_pct <= FOOD_SP_FLOOR:
            return None        # keep the SP that lets food work; the basic attack costs none
        friends = [me] + [a for a in allies if a.hp > 0]
        fallen = [a for a in allies if a.hp <= 0 and a.max_hp]
        # 1. heal the most hurt friend in reach
        hurt = [a for a in friends if a.max_hp and 100 * a.hp / a.max_hp < self.s.heal_pct]
        for skill in sorted(self.my_skills("heal"), key=lambda k: -k.reach):
            for a in sorted(hurt, key=lambda a: a.hp / a.max_hp):
                if a is not me and skill.target == TARGET_SELF:
                    continue
                if a is not me and math.hypot(a.x - me.x, a.y - me.y) > skill.reach + 50:
                    continue
                if c.skill_ready(skill.id) and self._cast(skill, None if a is me else a.id):
                    return f"heal {a.name} with {skill.name}"
        # 1b. a fallen mate back on their feet, then whoever is silenced or slowed
        done = self._revive(me, fallen, now) or self._cure(me, friends, now)
        if done:
            return done
        reserve = max(self.s.sp_reserve_pct if healer else 0.0, FOOD_SP_FLOOR)
        done = self._shield(me, enemy, sp_pct, now)
        if done:
            return done
        # 2. buffs on me and the party, each on whoever it helps, recast just before it runs
        #    out. Out of a fight only the long ones (a pre-buff before the next pull).
        done = self._buff(me, friends, now, sp_pct, reserve, fighting=enemy is not None)
        if done or enemy is None:
            return done
        # 3. Taunt a monster off a mate (tanks), then one debuff per enemy
        done = self._taunt(me, enemy, friends, now)
        if done:
            return done
        if is_boss(enemy) and "crusader" in str(self.build() or "").casefold():
            # Owner: on bosses a Crusader stuns first (Shadow Slash), hits while it lasts.
            skill = self._ready(SHADOW_SLASH)
            if skill is not None and not (self._states(enemy.id) or frozenset()) & STUN_STATES \
                    and sp_pct > FOOD_SP_FLOOR and self._cast(skill, enemy.id):
                return f"{skill.name} on {enemy.name}"
        for skill in self.my_skills("debuff"):
            if (skill.id, enemy.id) in st.debuffed:
                continue
            if sp_pct > reserve and c.skill_ready(skill.id) and self._cast(skill, enemy.id):
                st.debuffed[(skill.id, enemy.id)] = now
                return f"{skill.name} on {enemy.name}"
        # 4. the strongest-reaching attack skill that is ready, every time one is ready, down to
        #    the food floor (owner 2026-12-11: attack skills as much as possible); SP water at
        #    30% refills it. Heals above still come first.
        floor = FOOD_SP_FLOOR
        attacks = sorted(self.my_skills("damage"), key=lambda k: -k.reach)
        if self.has_class():
            # Owner 2026-12-11: "newbie strike i want it to stop after their first class
            # advancement". It is 75 damage from 150 away every 10 s: after the class change it
            # only pulls a caster into melee range (owner video 2026-12-11).
            attacks = [k for k in attacks if k.id != NEWBIE_STRIKE]
        for skill in attacks:
            if sp_pct > floor and c.skill_ready(skill.id) and self._cast(skill, enemy.id):
                return f"{skill.name} on {enemy.name}"
        return None
