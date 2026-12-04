"""Potions and class skills for the live game, read from the server's own data.

Sources (pinned Mothanna 35d9e8f):

* Potions: ``script/calculate/variable.lua`` defines ``Server.Restore.Life[ID]`` (HP and
  SP amounts and percentages, cooldown in seconds), which ``ItemMedKit`` in
  ``ItemEffect.lua`` applies. Ordinary restores are refused at 0 HP or **0 SP**; the
  custom Ditto Cake (10000) is allowed at 0 SP so the survival item still works.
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
FUNCTION = re.compile(r"^\s*function\s+([A-Za-z_]\w*)\s*\(", re.M)

TARGET_SELF, TARGET_TEAM, TARGET_ENEMY, TARGET_ANYONE = 1, 2, 4, 5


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
        """Only skills aimed at one character (self, a friend, an enemy) are used."""
        return (self.active and self.apply == 1 and self.kind != "other"
                and self.target in (TARGET_SELF, TARGET_TEAM, TARGET_ENEMY, TARGET_ANYONE))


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
    return "debuff" if adds_state else "damage"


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
@dataclass
class KitSettings:
    potion_hp_pct: float = 45         # drink below this
    potion_sp_pct: float = 15
    heal_pct: float = 60              # heal a party member below this
    sp_reserve_pct: float = 35        # healers keep this much SP for healing
    buff_every: float = 45            # recast a buff on the same character after this long
    use_confirm: float = 1.5          # seconds to wait for the bag to show a potion was used
    potion_jitter_pct: float = 6      # B3: each time a bot gets low it drinks a little early or late


@dataclass
class _KitState:
    buffed: dict = field(default_factory=dict)        # (skill, target) -> time
    debuffed: dict = field(default_factory=dict)      # (skill, target) -> time
    drinking: tuple | None = None                     # (item ID, count before, time)
    potion_ready: dict = field(default_factory=dict)  # item ID -> time
    notes: list = field(default_factory=list)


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

    # ---- potions ----
    def drink_if_needed(self, now: float) -> bool:
        c, st, me = self.conn, self.state, self.conn.me()
        if st.drinking:
            item, before, when = st.drinking
            if me.bag_ids.get(item, 0) < before:
                st.drinking = None                         # it went down: the potion worked
            elif now - when < self.s.use_confirm:
                return True
            else:
                st.drinking = None                         # ignored (the 200 ms throttle): try again
        # The server rejects every ItemMedKit use at 0 SP, including Cake.
        if me.sp <= 0:
            return False
        # Ditto's Cake is the early-game safety net, but burning one for a tiny scratch
        # wastes the bag and creates repeated item actions. Use it when its restore will
        # matter or when HP is low; ordinary restore items retain their own thresholds.
        cake_id = 10000
        cake = self.restores.get(cake_id)
        bag = dict(getattr(me, "bag_ids", None) or {})
        missing_hp = max(0, me.max_hp - me.hp)
        cake_heal = max(0.0, cake.heals(me.max_hp)) if cake is not None else 0.0
        cake_worth_using = (me.max_hp > 0 and (
            100 * me.hp / me.max_hp <= 70
            or missing_hp >= max(60.0, cake_heal * 0.6)
        ))
        if (cake is not None and cake_worth_using and bag.get(cake_id, 0) > 0
                and now >= st.potion_ready.get(cake_id, 0)):
            if c.use_item(cake_id):
                st.drinking = (cake_id, bag[cake_id], now)
                st.potion_ready[cake_id] = now + max(1, cake.cooldown)
                self._triggers.pop("hp", None)
                return True
        need_hp = me.max_hp and 100 * me.hp / me.max_hp < self._trigger("hp", self.s.potion_hp_pct)
        need_sp = me.max_sp and 100 * me.sp / me.max_sp < self._trigger("sp", self.s.potion_sp_pct)
        if not (need_hp or need_sp):
            return False
        best = None
        for item, qty in me.bag_ids.items():
            r = self.restores.get(item)
            if not r or qty <= 0 or now < st.potion_ready.get(item, 0):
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
            st.potion_ready[item] = now + max(1, r.cooldown)
            self._triggers.pop("hp" if need_hp else "sp", None)   # a new trigger next time
            return True
        return False

    # ---- skills ----
    def _cast(self, skill: LiveSkill, target_id: int | None) -> bool:
        return bool(self.conn.cast(skill.id, target_id))

    def act(self, enemy, allies: list, now: float) -> str | None:
        """Use the best skill now; returns what was done, or None for the basic attack."""
        c, me, st = self.conn, self.conn.me(), self.state
        sp_pct = 100 * me.sp / me.max_sp if me.max_sp else 0
        healer = self.is_healer()
        friends = [me] + [a for a in allies if a.hp > 0]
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
        if enemy is None:
            return None
        reserve = self.s.sp_reserve_pct if healer else 0
        # 2. buffs, in a fight, on me or a friend, not too often
        for skill in self.my_skills("buff"):
            targets = [me] if skill.target == TARGET_SELF else friends
            for a in targets:
                if now - st.buffed.get((skill.id, a.id), -1e9) < self.s.buff_every:
                    continue
                if a is not me and math.hypot(a.x - me.x, a.y - me.y) > skill.reach + 50:
                    continue
                if sp_pct > reserve and c.skill_ready(skill.id) and self._cast(skill, None if a is me else a.id):
                    st.buffed[(skill.id, a.id)] = now
                    return f"buff {a.name} with {skill.name}"
        # 3. one debuff per enemy
        for skill in self.my_skills("debuff"):
            if (skill.id, enemy.id) in st.debuffed:
                continue
            if sp_pct > reserve and c.skill_ready(skill.id) and self._cast(skill, enemy.id):
                st.debuffed[(skill.id, enemy.id)] = now
                return f"{skill.name} on {enemy.name}"
        # 4. the strongest-reaching damage skill that is ready
        for skill in sorted(self.my_skills("damage"), key=lambda k: -k.reach):
            if sp_pct > reserve and c.skill_ready(skill.id) and self._cast(skill, enemy.id):
                return f"{skill.name} on {enemy.name}"
        return None
