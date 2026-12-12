"""A character's career: where it is going in the game, step by step, and where it struggles.

A player doesn't log in to "pick the best spot". They log in to get to 10 and become a
Swordsman, or to finish the Herbalist quest, or to get strong enough for Forsaken City.
The career gives each character that story, built from the server's own milestones
(`knowledge.py`), in this server's order:

    Newbie Chest at Lv 5 (Newbie Strike book inside) -> learn Newbie Strike
    -> choose a class (what the server allows for the body type, picked by personality)
    -> the class change at Lv 10: Peter in Argent promotes on the spot, no quest (Go-Live)
    -> class skill books (Grocers) -> a chest every 5 levels up to Lv 40
    -> level phases from the owner's plan and knowledge/GAME-REFERENCE.md
    -> the second class at Lv 40

Every step has a status (done, now, next, blocked) and a reason. **Struggles** are written
to the log when something stops a character from moving on: a blocked step, no level for
a long time, deaths piling up. That is the record for fixing future bots (owner,
2026-11-30: "career plans can also be used to view lags or struggles in logs").

The manager AI can see the plan (`manage.py career <Name>`) and change the class choice.
"""
from __future__ import annotations

import json
import random
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .class_guides import class_fits_body
from .knowledge import BODIES, JOBS, NEWBIE_STRIKE, NEWBIE_STRIKE_BOOK

# Second classes by first class, as the promotion quests allow (knowledge.promotions).
SECOND = {1: (9, 8), 2: (12,), 4: (16,), 5: (13, 14)}
# Level phases (owner's plan: a level-45 first phase with Forsaken City as the upper target;
# GAME-REFERENCE.md: FC around 30-45, best with a party).
PHASES = ((20, "reach level 20 on the starting maps"),
          (30, "reach level 30"),
          (45, "Forsaken City (Lv 30-45), with a party"))

STALL_MINUTES = {10: 40, 20: 60, 30: 90, 99: 120}     # no level-up in this long while playing
DEATHS_WINDOW, DEATHS_MANY = 30 * 60, 3
LEVEL_GOAL = 45
# Go-Live: Peter in Argent promotes from these levels by talking to him (NpcScript01.lua
# r_talk86; no quest, items or fee). live_promoter.LivePromoter does the walk and the menu.
PROMOTE_FIRST, PROMOTE_SECOND = 10, 40


def class_fit(p, job: int) -> float:
    """How well a class suits a personality (higher is better)."""
    return {
        1: 1.0 * p.aggression + 0.4 * (1 - p.caution) + 0.2 * p.achievement,      # Swordsman
        2: 0.6 * p.achievement + 0.5 * p.caution + 0.2 * (1 - p.social),          # Hunter
        4: 0.9 * p.immersion + 0.3 * p.patience,                                  # Explorer
        5: 0.8 * p.social + 0.4 * p.caution + 0.3 * (1 - p.aggression),           # Herbalist
        9: 0.8 * p.aggression + 0.3 * p.achievement,                              # Crusader
        8: 0.7 * p.caution + 0.4 * p.patience,                                    # Champion
        12: 0.5 + 0.3 * p.achievement,                                            # Sharpshooter
        13: 0.8 * p.social + 0.3 * p.caution,                                     # Cleric
        14: 0.6 * p.aggression + 0.4 * p.immersion,                               # Seal Master
        16: 0.5 + 0.3 * p.immersion,                                              # Voyager
    }.get(job, 0.0)


@dataclass
class Step:
    key: str
    title: str
    level: int = 0
    status: str = "next"        # done, now, next, blocked
    why: str = ""
    since: float = 0.0          # when it became "now" or "blocked" (wall time)
    done_at: float = 0.0


@dataclass
class Career:
    name: str
    body: int = 0
    first_class: int | None = None
    second_class: int | None = None
    class_reason: str = ""
    chosen_by: str = "own mind"
    steps: list = field(default_factory=list)
    levels: dict = field(default_factory=dict)        # level -> wall time first seen
    struggles: list = field(default_factory=list)     # {"kind", "detail", "since", "last"}
    fairy_skills: list = field(default_factory=list)  # pet skill books the fairy has read (live_shopper)
    class_chest_opened: int = 0                       # Lamon's level-50 class chest, once (live_shopper)

    # ------------------------------------------------------------ choosing
    def choose(self, knowledge, profile, body: int, rng: random.Random) -> None:
        self.body = body
        if self.first_class is None:
            options = [p.job for p in knowledge.classes_for(body, 0)] or [1, 2, 4, 5]
            scored = sorted(options, key=lambda j: class_fit(profile, j) + rng.uniform(0, 0.15), reverse=True)
            self.first_class = scored[0]
            body_name = BODIES.get(body, "this body")
            self.class_reason = (f"{profile.summary()}: {JOBS[scored[0]]} suits me best "
                                 f"of {', '.join(JOBS[j] for j in scored)} (open to a {body_name})")
        if self.second_class is None and self.first_class in SECOND:
            # Owner 2026-12-11: a Lance never becomes a Champion (class_guides.BUILD_PLANS).
            seconds = [j for j in SECOND[self.first_class]
                       if j in knowledge.promotions and (not knowledge.promotions[j].bodies
                                                         or body in knowledge.promotions[j].bodies)
                       and class_fits_body(JOBS.get(j, ""), body)]
            if seconds:
                self.second_class = max(seconds, key=lambda j: class_fit(profile, j))

    def set_class(self, job: int, by: str, reason: str) -> None:
        if job not in JOBS:
            raise ValueError(f"unknown class {job}")
        if job in SECOND:
            self.first_class, self.second_class = job, None
        else:
            self.second_class = job
        self.chosen_by, self.class_reason = by, reason
        self.steps = []

    # ------------------------------------------------------------ the plan
    def _plan(self, knowledge) -> list[Step]:
        first = JOBS.get(self.first_class, "?")
        steps = [Step("newbie_chest", "open the Newbie Chest", 5),
                 Step("newbie_strike", "learn Newbie Strike (it kills faster until the class change)", 5),
                 Step("class_quest", f"become a {first} (Peter, Argent)", PROMOTE_FIRST),
                 Step("class_skills", f"learn {first} skill books (Grocer)", 10)]
        for chest in sorted(knowledge.chests.values(), key=lambda c: c.min_level):
            if chest.item_id == 436:
                continue
            steps.append(Step(f"chest_{chest.item_id}", f"open the {chest.name}", chest.min_level))
        for level, title in PHASES:
            steps.append(Step(f"level_{level}", title, level))
        if self.second_class is not None:
            steps.append(Step("second_class", f"become a {JOBS[self.second_class]} (Peter, Argent)",
                              PROMOTE_SECOND))
        return sorted(steps, key=lambda s: s.level)

    def update(self, knowledge, *, level: int, job: int, bag: dict, skills: dict,
               selfcare=None, wall: float | None = None) -> list[tuple[str, Step]]:
        """Re-check every step against what the character has now; returns the changes."""
        wall = wall or time.time()
        if not self.steps:
            self.steps = self._plan(knowledge)
        # Careers saved before 2026-12-10 still say "promotion quest" (blocked forever): Peter
        # promotes everyone now, so the class steps take the current title and level.
        fresh = {x.key: x for x in self._plan(knowledge) if x.key in ("class_quest", "second_class")}
        for s in self.steps:
            if s.key in fresh:
                s.title, s.level = fresh[s.key].title, fresh[s.key].level
        self.levels.setdefault(str(level), wall)
        has_class = job != 0
        later_chests = {c.item_id for c in knowledge.chests.values()}
        waiting = getattr(selfcare, "waiting", {}) if selfcare else {}
        changes = []
        for s in self.steps:
            before = (s.status, s.why)
            status, why = self._judge(s, knowledge, level, job, has_class, bag, skills, later_chests, waiting)
            if status == "done" and s.status != "done":
                s.done_at = wall
            if status in ("now", "blocked") and s.status != status:
                s.since = wall
            s.status, s.why = status, why
            if (s.status, s.why) != before:
                changes.append((before[0], s))
        # Only the earliest open step is "now"; later ones that could start wait as "next".
        first_open = next((s for s in self.steps if s.status in ("now", "blocked")), None)
        for s in self.steps:
            if s.status == "now" and s is not first_open:
                s.status = "next"
        return changes

    def _judge(self, s: Step, k, level, job, has_class, bag, skills, chest_ids, waiting):
        if s.key == "newbie_chest":
            opened = NEWBIE_STRIKE_BOOK in bag or skills.get(NEWBIE_STRIKE, 0) > 0 or has_class \
                or any(i in bag for i in chest_ids if i != 436)
            if opened:
                return "done", ""
            if 436 not in bag:
                return "blocked", "no Newbie Chest in the bag"
            return ("now", "") if level >= 5 else ("next", "opens at level 5")
        if s.key == "newbie_strike":
            if skills.get(NEWBIE_STRIKE, 0) > 0 or has_class:
                return "done", ""
            if level > 10:
                return "blocked", "missed it: the book only works up to level 10"
            if NEWBIE_STRIKE_BOOK in waiting:
                return "blocked", waiting[NEWBIE_STRIKE_BOOK]
            return ("now", "") if level >= 5 else ("next", "the book comes in the Lv 5 chest")
        if s.key == "class_quest":
            if has_class:
                return "done", f"became a {JOBS.get(job, job)}"
            if level < PROMOTE_FIRST:
                return "next", f"Peter promotes at level {PROMOTE_FIRST}"
            # Go-Live: Peter (Argent) changes the class on the spot; LivePromoter walks there.
            return "now", "on the way to Peter in Argent"
        if s.key == "class_skills":
            if not has_class:
                return "next", "after the class change"
            mine = [b for b in k.books_for(job) if b.advised_class in (None, job)]
            learned = [b for b in mine if skills.get(b.skill_id, 0) > 0]
            if learned:
                return "done", f"knows {', '.join(k.skills[b.skill_id].name for b in learned[:3])}"
            return "now", "buy the class skill books from Grocery Jimberry (Argent)"
        if s.key.startswith("chest_"):
            cid = int(s.key.split("_")[1])
            chest = k.chests[cid]
            if cid not in bag:
                # Gone from the bag after it was there, or a later chest is already in it.
                later = [c for c in k.chests.values() if c.min_level > chest.min_level and c.item_id in bag]
                return ("done", "") if later or level >= chest.min_level + 5 else ("next", "not in the bag yet")
            if cid in waiting:
                return ("blocked" if level >= chest.min_level else "next"), waiting[cid]
            return ("now", "") if level >= chest.min_level else ("next", f"opens at level {chest.min_level}")
        if s.key.startswith("level_"):
            return ("done", "") if level >= s.level else ("next", "")
        if s.key == "second_class":
            if job == self.second_class:
                return "done", ""
            if level < PROMOTE_SECOND:
                return "next", f"at level {PROMOTE_SECOND}"
            return "now", "on the way to Peter in Argent"
        return s.status, s.why

    # ------------------------------------------------------------ struggles
    def check_struggles(self, *, level: int, playing_minutes: float, deaths: list,
                        wall: float | None = None) -> list[dict]:
        """New or renewed struggles (each kind at most once an hour in the log)."""
        wall = wall or time.time()
        found = []                                    # (key, kind, detail, since)
        for s in self.steps:
            if s.status == "blocked" and wall - s.since > 15 * 60:
                found.append((f"blocked:{s.key}", "blocked_step", f"{s.title}: {s.why}", s.since))
        last_up = self.levels.get(str(level), wall)
        limit = next(m for top, m in sorted(STALL_MINUTES.items()) if level < top)
        if playing_minutes > limit and (wall - last_up) / 60 > limit:
            found.append(("no_level", "no_level", f"level {level} for {(wall - last_up) / 60:.0f} min "
                          f"(usual pace: under {limit})", last_up))
        recent = [d for d in deaths if wall - d < DEATHS_WINDOW]
        if len(recent) >= DEATHS_MANY:
            found.append(("dying", "dying", f"{len(recent)} deaths in 30 min at level {level}", recent[0]))
        out = []
        for key, kind, detail, since in found:
            old = next((x for x in self.struggles if x.get("key") == key), None)
            if old is None:
                old = {"key": key, "kind": kind, "detail": detail, "since": since, "last": 0.0}
                self.struggles.append(old)
            old["detail"] = detail
            if wall - old["last"] >= 3600:            # in the log at most once an hour each
                old["last"] = wall
                out.append({k: v for k, v in old.items() if k != "key"})
        current = {key for key, *_ in found}
        self.struggles = [x for x in self.struggles if x.get("key") in current]
        return out

    # ------------------------------------------------------------ views
    def focus(self) -> Step | None:
        return next((s for s in self.steps if s.status in ("now", "blocked")), None)

    def summary(self) -> dict:
        f = self.focus()
        return {"class": JOBS.get(self.first_class), "then": JOBS.get(self.second_class),
                "why": self.class_reason, "chosen_by": self.chosen_by,
                "focus": f"{f.title} ({f.status}{': ' + f.why if f.why else ''})" if f else None,
                "steps": [{"step": s.title, "level": s.level, "status": s.status, "why": s.why}
                          for s in self.steps],
                "struggles": [{"kind": x["kind"], "detail": x["detail"]} for x in self.struggles]}


def career_path(data_dir, name: str) -> Path | None:
    return Path(data_dir) / f"{name}.career.json" if data_dir else None


def load_career(data_dir, name: str) -> Career:
    path = career_path(data_dir, name)
    if path is not None and path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["steps"] = [Step(**s) for s in raw.get("steps", [])]
            return Career(**raw)
        except (OSError, ValueError, TypeError):
            pass
    return Career(name=name)


def save_career(data_dir, career: Career) -> None:
    path = career_path(data_dir, career.name)
    if path is None:
        return
    from .manager import _write_json
    _write_json(path, asdict(career))
