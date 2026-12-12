"""Knowing yourself: what any player does with their own bag between fights.

Owner, live run 2026-11-30: "when we first log in we get a skill book called Newbie Strike;
you should, as the AI, know you need to learn that skill to kill mobs faster." Nothing did
that, so Newbies fought with plain hits and kept dropping to 10% HP.

Out of a fight, a moment apart like clicks through the bag:

1. **Open newbie chests** as soon as they can be opened (level, class, free slots; the
   `NewbieChest` script). Chest 436 at Lv 5 holds the Newbie Strike book and chest 437.
2. **Read skill books** whose skill can be learned now (`AddPlayerSkill` and
   `CanLearnSkill`, plus what the book's own description says).

Each try is checked against what the server then reports: a chest must leave the bag, a
book's skill must appear in the skill bag. Two failed tries and the item is left alone and
logged as a struggle, so a problem shows up in the logs instead of a loop. Items that
can't be used *yet* are listed with the reason (`waiting`), for the career plan and the
manager ("Concentration: a Swordsman book").
"""
from __future__ import annotations

import random
from dataclasses import dataclass

CHECK_AFTER = 6.0          # seconds to see the result of a use
MAX_TRIES = 2
# Owner 2026-12-11: "some herbalist are still doing melee and not using bolt ... same for
# explorers" (Cleric03). A class change gives one skill point and each level one more, and a
# book costs a point. Books were read in item order, so Vigor or Diligence (from the promotion
# chest), Heal, Current and Conch Armor came first and the bolt book waited in the bag for up to
# an hour while the caster fought with its staff or dagger. The bolt (and what it needs first:
# Lightning Bolt needs Diligence Lv 1) now comes first, and the point is kept for it.
BOLT_SKILLS = (99, 214)    # Spiritual Bolt, Lightning Bolt (live_kit.BOLTS)
BOLT_HOLD_MAX = 1800.0     # longest a point waits for a bolt book that isn't in the bag yet


@dataclass
class _Try:
    kind: str              # "chest" or "book"
    item_id: int
    name: str
    count_before: int
    skill_id: int | None
    sent: float


class SelfCare:
    def __init__(self, conn, knowledge, rng: random.Random | None = None, event=None):
        self.conn = conn
        self.k = knowledge
        # Skill names (casefolded) the owner's guide orders for this character's build; their
        # books are read by the server's rules, not the description's advice (knowledge.py).
        self.guide_skills = lambda: set()
        self.guide_order = lambda: []           # the same names in the guide's order
        self.rng = rng or random.Random()
        self.event = event or (lambda kind, **f: None)
        self.pending: _Try | None = None
        self.next_at = 0.0
        self.failures: dict[int, int] = {}
        self.gave_up: dict[int, str] = {}
        self.waiting: dict[int, str] = {}       # item -> why it can't be used yet
        self.done: list[str] = []               # what it has done, newest last
        self.bolt_hold_since: float | None = None   # since when a point is kept for the bolt

    # ------------------------------------------------------------------
    def choose_item(self, item: int, now: float, busy: bool = False) -> str | None:
        """Use one specific item chosen by the character AI, after checking server rules."""
        if self.k is None or busy or self.pending is not None or now < self.next_at:
            return None
        try:
            item = int(item)
        except (TypeError, ValueError):
            return None
        c, me = self.conn, self.conn.me()
        bag = dict(getattr(me, "bag_ids", None) or {})
        if not getattr(me, "bag_known", True) or bag.get(item, 0) <= 0:
            return None
        job, level = c.job_id(), me.level
        known = dict(c.skill_levels())
        free = max(0, int(getattr(me, "bag_size", 0)) - int(me.slots_used()))
        if item in self.k.chests:
            ok, _ = self.k.chest_openable(item, job, level, free)
            if not ok:
                return None
            return self._use("chest", item, self.k.chests[item].name, bag[item], None, now)
        if item in self.k.books:
            book = self.k.books[item]
            ok, _ = self.k.book_usable(item, job, level, known, follow_advice=not self._in_guide(book))
            if not ok or not self._has_skill_point():
                return None
            first = self._bolt_first(job, level, known, now)
            if first and book.skill_id not in first:
                return None                         # the point is kept for the bolt
            return self._use("book", item, book.name, bag[item], book.skill_id, now)
        return None

    def _in_guide(self, book) -> bool:
        skill = self.k.skills.get(book.skill_id) if self.k is not None else None
        try:
            guide = self.guide_skills() or set()
        except Exception:
            guide = set()
        return skill is not None and skill.name.casefold() in guide

    def check_pending(self, now: float) -> str | None:
        """Observe the result of the AI's last item choice; never select another item."""
        if self.pending is None:
            return None
        return self._check(now)

    # ------------------------------------------------------------------
    def step(self, now: float, busy: bool) -> str | None:
        """One action at most; returns what it did (for the console), or None."""
        if self.k is None:
            return None
        if self.pending is not None:
            return self._check(now)
        if busy or now < self.next_at:
            return None
        self.next_at = now + self.rng.uniform(1.5, 4.0)
        c = self.conn
        me = c.me()
        bag = dict(getattr(me, "bag_ids", None) or {})
        if not bag or not getattr(me, "bag_known", True):
            return None
        job, level = c.job_id(), me.level
        known = dict(c.skill_levels())
        free = max(0, int(getattr(me, "bag_size", 0)) - int(me.slots_used()))
        self.waiting = {}
        room = 0
        for item in sorted(bag):
            if item in self.gave_up or bag[item] <= 0:
                continue
            if item in self.k.chests:
                ok, why = self.k.chest_openable(item, job, level, free)
                if ok:
                    self._want_room(0)
                    return self._use("chest", item, self.k.chests[item].name, bag[item], None, now)
                self.waiting[item] = why
                chest = self.k.chests[item]
                if free < chest.free_slots and level >= chest.min_level and not (chest.needs_class and job == 0):
                    room = max(room, int(chest.free_slots))   # only bag space is missing
        # Live run 2026-12-05: a Winged Chest waited all evening for 9 free slots while the bag
        # stayed full. Ask the Ditto errand to sell junk until there is room.
        self._want_room(room)
        wanted = 0
        first = self._bolt_first(job, level, known, now)
        books = [item for item in bag
                 if item not in self.gave_up and bag[item] > 0 and item in self.k.books]
        for item in sorted(books, key=lambda i: (self._book_rank(self.k.books[i], first), i)):
            book = self.k.books[item]
            ok, why = self.k.book_usable(item, job, level, known, follow_advice=not self._in_guide(book))
            if ok and first and book.skill_id not in first:
                bolt = self.k.skills.get(min(first & set(BOLT_SKILLS)))
                self.waiting[item] = f"keeping the skill point for {getattr(bolt, 'name', 'the bolt')}"
                continue
            if ok and not self._has_skill_point():
                # A book costs one skill point (skillinfo "Skill Points Consumption" = 1). Live run
                # 2026-12-04: 13 characters read books with no points left and were refused each
                # login. Wait for a level-up point, and ask the point-spender to keep one for it.
                wanted += 1
                self.waiting[item] = "needs a free skill point"
                continue
            if ok:
                self._reserve(wanted + 1)
                return self._use("book", item, book.name, bag[item], book.skill_id, now)
            if not why.startswith("already know"):
                self.waiting[item] = why
        # Keep a point for a bolt book still to be bought, so no Vigor or Diligence level takes it.
        self._reserve(max(wanted, 1) if first else wanted)
        return None

    def _guide_names(self) -> set:
        try:
            return set(self.guide_skills() or set())
        except Exception:
            return set()

    def _bolt_first(self, job, level: int, known: dict, now: float) -> set:
        """The skills to learn before anything else: the guide's bolt this character can learn
        now but doesn't know, and the skills it needs first. Empty when there is none, or after
        BOLT_HOLD_MAX of waiting (a book that can't be had doesn't hold every point forever)."""
        skills = getattr(self.k, "skills", None) or {}
        guide = self._guide_names()
        if any(known.get(b, 0) > 0 for b in BOLT_SKILLS):
            self.bolt_hold_since = None
            return set()
        for sid in BOLT_SKILLS:
            s = skills.get(sid)
            if s is None or str(s.name).casefold() not in guide:
                continue
            if not s.job_allows(job, 1) or s.level_demand > level:
                continue
            if self.bolt_hold_since is None:
                self.bolt_hold_since = now
            if now - self.bolt_hold_since > BOLT_HOLD_MAX:
                return set()
            out = {sid}
            for pre, _lv in s.prereqs:
                if pre < 0:
                    break
                if known.get(pre, 0) <= 0:
                    out.add(pre)
            return out
        return set()

    def _book_rank(self, book, first: set) -> int:
        """Bolt first, then the owner's guide order, then any other book."""
        if book.skill_id in first:
            return 0 if book.skill_id not in BOLT_SKILLS else 1   # Diligence before Lightning Bolt
        skill = self.k.skills.get(book.skill_id)
        name = str(getattr(skill, "name", "")).casefold()
        order = getattr(self, "guide_order", None)
        try:
            names = list(order()) if callable(order) else []
        except Exception:
            names = []
        return 2 + names.index(name) if name in names else 1000

    def _want_room(self, slots: int) -> None:
        try:
            self.conn.wanted_free_slots = max(0, int(slots))
        except AttributeError:
            pass

    def _has_skill_point(self) -> bool:
        points = getattr(self.conn, "skill_points", None)
        return points is None or int(points()) >= 1

    def _reserve(self, books: int) -> None:
        """Tell the skill-point spender how many points to keep for books waiting in the bag."""
        try:
            self.conn.reserved_skill_points = max(0, int(books))
        except AttributeError:
            pass

    # ------------------------------------------------------------------
    def _use(self, kind: str, item: int, name: str, count: int, skill: int | None, now: float) -> str | None:
        if not self.conn.use_item(item):
            self._failed(item, name, "the bag didn't have it after all")
            return None
        self.pending = _Try(kind, item, name, count, skill, now)
        self.next_at = now + self.rng.uniform(1.5, 4.0)
        return f"{'opening' if kind == 'chest' else 'reading'} {name}"

    def _check(self, now: float) -> str | None:
        t, c = self.pending, self.conn
        me = c.me()
        if t.kind == "book" and c.skill_levels().get(t.skill_id, 0) > 0:
            self.pending = None
            skill = self.k.skills.get(t.skill_id)
            text = f"learned {skill.name if skill else t.name}"
            self.done.append(text)
            self.event("learned", item=t.item_id, book=t.name, skill=t.skill_id)
            return text
        if t.kind == "chest" and (me.bag_ids or {}).get(t.item_id, 0) < t.count_before:
            self.pending = None
            text = f"opened {t.name}"
            self.done.append(text)
            self.event("opened", item=t.item_id, chest=t.name)
            return text
        if now - t.sent >= CHECK_AFTER:
            self.pending = None
            self._failed(t.item_id, t.name, "the server didn't take it")
        return None

    def _failed(self, item: int, name: str, why: str) -> None:
        n = self.failures[item] = self.failures.get(item, 0) + 1
        if n >= MAX_TRIES:
            self.gave_up[item] = why
            self.event("struggle", what="use_item", item=item, name=name, why=why, tries=n)
        self.next_at = 0.0

    def summary(self) -> dict:
        names = self.k.item_names if self.k is not None else {}
        return {"done": self.done[-10:],
                "waiting": {names.get(i, str(i)): why for i, why in self.waiting.items()},
                "pending_confirmation": ({"kind": self.pending.kind, "item": self.pending.name}
                                         if self.pending else None),
                "gave_up": {names.get(i, str(i)): why for i, why in self.gave_up.items()}}
