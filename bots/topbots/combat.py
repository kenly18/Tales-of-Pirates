"""How a bot fights with its whole class kit, every second.

Every class attacks. On top of that each one uses what its class has, in this order:

  1. heal     the worst-hurt friend (Herbalists and Clerics; Group Heal when 2+ are hurt)
  2. buff     the party before and during a fight (Blessing, Holy Might, Fair Wind),
              or itself (Concentration, Guard)
  3. taunt    a monster that's hitting someone else (anyone with Taunt; tanks first)
  4. debuff   the target (Seal, Curse, Crippling Shot) if it isn't already
  5. area     attack when three or more monsters are bunched up
  6. skill    its strongest damage skill that's ready
  7. attack   with its weapon

Healers keep a reserve of spirit for healing, so a Cleric attacks with Spirit Bolt and
its staff when nobody needs it, and stops attacking when the party needs heals.
"""
from __future__ import annotations

from . import catalog as K
from .game import Entity, Me, dist


def has(me: Me, skill: str) -> bool:
    return skill in me.skills


class Fighter:
    def __init__(self, conn, heal_at: float = 65.0):
        self.conn, self.heal_at = conn, heal_at

    def _ready(self, me, name):
        return has(me, name) and self.conn.skill_ready(name)

    def _reserve(self, me) -> float:
        healer = has(me, "Heal")
        return me.max_sp * (0.35 if healer else 0.15)

    def heal(self, me: Me, friends: list[Entity]) -> str | None:
        """Healing comes first, in or out of a fight."""
        if not has(me, "Heal"):
            return None
        people = [f for f in friends if f.hp > 0] + [me]
        hurt = [f for f in people if f.hp_pct() < self.heal_at]
        if not hurt:
            return None
        if len(hurt) >= 2 and self._ready(me, "Group Heal") and self.conn.cast("Group Heal", me.id):
            return f"Group Heal on {len(hurt)}"
        worst = min(hurt, key=lambda f: f.hp_pct())
        if dist(me, worst) > K.SKILLS["Heal"].reach:
            self.conn.move_to(worst.x, worst.y)
            return f"moving to heal {worst.name}"
        if self._ready(me, "Heal") and self.conn.cast("Heal", worst.id):
            return f"Heal on {worst.name}"
        return None

    def buff(self, me: Me, friends: list[Entity], fighting: bool) -> str | None:
        for name in ("Holy Might", "Blessing", "Fair Wind"):
            s = K.SKILLS[name]
            if not self._ready(me, name) or me.sp - s.sp < self._reserve(me) * 0.5:
                continue
            near = [f for f in friends if dist(f, me) <= s.reach] + [me]
            missing = [f for f in near if s.kind not in f.effects]
            if (fighting or len(near) >= 3) and len(missing) * 2 >= len(near):
                if self.conn.cast(name, me.id):
                    return f"{name} on the party"
        if fighting:
            for name in ("Concentration", "Guard"):
                s = K.SKILLS[name]
                if self._ready(me, name) and s.kind not in me.effects and self.conn.cast(name, me.id):
                    return name
        return None

    def fight(self, me: Me, target: Entity, monsters: list[Entity], role: str) -> str:
        c = self.conn
        if has(me, "Taunt") and target.target_id not in (None, me.id) and (role == "tank" or me.hp_pct() > 70):
            if self._ready(me, "Taunt") and c.cast("Taunt", target.id):
                return f"Taunt on {target.name}"
        spare = me.sp - self._reserve(me)
        for name in ("Seal", "Curse", "Crippling Shot"):
            s = K.SKILLS[name]
            if self._ready(me, name) and s.effect not in target.effects and spare > s.sp and c.cast(name, target.id):
                return f"{name} on {target.name}"
        bunched = [m for m in monsters if dist(m, target) <= 3.5]
        if len(bunched) >= 3:
            for name in ("Whirlwind", "Sea Storm"):
                if self._ready(me, name) and spare > K.SKILLS[name].sp and c.cast(name, target.id):
                    return f"{name} on {len(bunched)} monsters"
        damage = sorted((n for n in me.skills if K.SKILLS[n].kind == "damage"), key=lambda n: -K.SKILLS[n].power)
        for name in damage:
            if self._ready(me, name) and spare > K.SKILLS[name].sp and c.cast(name, target.id):
                return f"{name} on {target.name}"
        c.attack(target.id)
        return f"attacking {target.name}"
