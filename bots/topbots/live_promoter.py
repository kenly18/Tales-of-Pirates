"""Class promotion at Peter in Argent City (Go-Live: no quests, no items, no fees).

Owner 2026-12-09: "there is no more quests for class advancement, Peter can advance everyone by
just talking to him". The server's NpcScript01.lua r_talk86 (Peter) has:
    page 1 "Job class upgrades" -> page 2 "Choose a first job" / "Choose a second job"
    first job:  page 3 <class>  -> "Confirm first-job upgrade"   (level 10+, still a Newbie)
    second job: page 4 <first class> -> <second class> -> "Confirm ..." (level 40+)
Each confirm runs SetProfession when the level and current-class checks pass.

At level 10 (or 40) the character rides a Ticket to Argent if Peter is far, walks to him, and
picks the class its career plan chose (career.py: personality and body type, which the owner
can change). It succeeds when the server reports the new class.
"""
from __future__ import annotations

import math

PETER_SCRIPT = "r_talk86"
TALK_RADIUS = 500.0
TICKET_FROM = 8_000.0
STEP_TIMEOUT = 10.0
TRAVEL_TIMEOUT = 180.0
RETRY_AFTER = 600.0
FIRST_JOB_LEVEL, SECOND_JOB_LEVEL = 10, 40
# Peter's menu names (they differ from the client's for 10 and 11).
MENU_NAMES = {1: "Swordsman", 2: "Hunter", 3: "Sailor", 4: "Explorer", 5: "Herbalist", 6: "Artisan",
              7: "Merchant", 8: "Champion", 9: "Crusader", 10: "White Knight", 11: "Animal Tamer",
              12: "Sharpshooter", 13: "Cleric", 14: "Seal Master", 15: "Captain", 16: "Voyager",
              17: "Upstart", 18: "Engineer"}
FIRST_JOBS = {1, 2, 3, 4, 5, 6, 7}


class LivePromoter:
    def __init__(self, conn, career, log=print, event=None):
        self.conn, self.career, self.log, self.event = conn, career, log, event
        self._reset()
        self.failed_until = 0.0

    def _reset(self) -> None:
        self.phase = "idle"
        self.labels: list[str] = []
        self.target = None
        self.npc_id = None
        self.mark = None
        self.wait_until = 0.0
        self.next_action_at = 0.0
        self.ticket_tried = False
        self.move_attempts = 0
        self.best_distance = math.inf

    def _fail(self, now: float, why: str) -> bool:
        self.failed_until = now + RETRY_AFTER
        self.log(f"{self.conn.me().name}: promotion paused for 10 minutes; {why}")
        if self.event is not None:
            self.event("promotion_failed", reason=why, target=MENU_NAMES.get(self.target))
        self._reset()
        return False

    def wanted(self) -> tuple[int | None, list[str]]:
        """(class to become, Peter's menu path) or (None, []) when no promotion is due."""
        c, me = self.conn, self.conn.me()
        career = self.career() if callable(self.career) else self.career
        job = c.job_id() if hasattr(c, "job_id") else None
        if career is None or job is None:
            return None, []
        first, second = getattr(career, "first_class", None), getattr(career, "second_class", None)
        if job == 0 and first in MENU_NAMES and me.level >= FIRST_JOB_LEVEL:
            return first, ["job class upgrades", "choose a first job", MENU_NAMES[first].casefold(), "confirm"]
        if job in FIRST_JOBS and second in MENU_NAMES and me.level >= SECOND_JOB_LEVEL:
            return second, ["job class upgrades", "choose a second job", MENU_NAMES[job].casefold(),
                            MENU_NAMES[second].casefold(), "confirm"]
        return None, []

    def _peter(self):
        catalog = getattr(self.conn, "world_catalog", None)
        if catalog is None:
            return None
        return next((npc for npc in catalog.npcs_for_map("garner")
                     if str(npc.dialog_script).casefold() == PETER_SCRIPT), None)

    def _visible(self, peter):
        try:
            nearby = self.conn.nearby(1_500)
        except (AttributeError, RuntimeError):
            return None
        found = [e for e in nearby if e.kind == "npc" and e.name.casefold() == peter.name.casefold()
                 and math.hypot(e.x - peter.x, e.y - peter.y) <= 1_000]
        return min(found, key=lambda e: math.hypot(e.x - peter.x, e.y - peter.y), default=None)

    def _new_menu(self):
        for dialogue in reversed(self.conn.dialogues):
            if dialogue is self.mark:
                return None
            if dialogue.npc_id == self.npc_id and dialogue.options:
                return dialogue
        return None

    def step(self, now: float, *, in_fight: bool = False) -> bool:
        """One step of the trip; False hands the character back to its mind."""
        c = self.conn
        if in_fight or str(getattr(c, "map_name", "")).casefold() != "garner":
            if self.phase != "idle":
                self._reset()
            return False
        if self.phase == "idle":
            if now < self.failed_until:
                return False
            target, labels = self.wanted()
            if target is None:
                return False
            self.peter = self._peter()
            if self.peter is None:
                return self._fail(now, "Peter is missing from the map catalog")
            self.target, self.labels = target, labels
            self.phase, self.wait_until = "approach", now + TRAVEL_TIMEOUT
            self.log(f"{c.me().name}: level {c.me().level}; going to Peter to become a {MENU_NAMES[target]}")
        if now < self.next_action_at:
            return True
        me, peter = c.me(), self.peter
        if self.phase == "approach":
            distance = math.hypot(me.x - peter.x, me.y - peter.y)
            if distance > TICKET_FROM and not self.ticket_tried:
                self.ticket_tried = True
                go = getattr(c, "go_to_town", None)
                if callable(go) and go():
                    if self.event is not None:
                        self.event("town_ticket", distance=int(distance), why="promotion")
                    self.next_action_at = now + 4
                    return True
            npc = self._visible(peter)
            if distance > TALK_RADIUS or npc is None or math.hypot(npc.x - me.x, npc.y - me.y) > TALK_RADIUS:
                if now >= self.wait_until:
                    return self._fail(now, "could not reach Peter")
                if distance < self.best_distance - 100:
                    self.best_distance, self.move_attempts = distance, 0
                self.move_attempts += 1
                if self.move_attempts > 8:
                    return self._fail(now, "could not get any closer to Peter")
                c.move_to(peter.x + 150, peter.y)
                self.next_action_at = now + 6
                return True
            self.npc_id = npc.id
            self.mark = c.dialogues[-1] if c.dialogues else None
            try:
                c.request_talk(npc.id)
            except (AttributeError, ValueError, RuntimeError):
                return self._fail(now, "the server refused the talk request")
            self.phase, self.wait_until, self.next_action_at = "menu", now + STEP_TIMEOUT, now + 0.5
            return True
        if self.phase == "menu":
            menu = self._new_menu()
            if menu is None:
                if now >= self.wait_until:
                    return self._fail(now, f"Peter's menu did not arrive (looking for {self.labels[0]!r})")
                self.next_action_at = now + 0.5
                return True
            want = self.labels[0]
            index = next((i for i, label in enumerate(menu.options) if want in label.casefold()), None)
            if index is None:
                return self._fail(now, f"Peter's menu has no {want!r} (options: {list(menu.options)})")
            self.mark = menu
            try:
                c.select_talk_option(self.npc_id, menu.page, index)
            except (AttributeError, ValueError, RuntimeError):
                return self._fail(now, f"the server refused the choice {want!r}")
            self.labels = self.labels[1:]
            self.phase = "menu" if self.labels else "confirming"
            self.wait_until, self.next_action_at = now + STEP_TIMEOUT, now + 0.5
            return True
        if self.phase == "confirming":
            job = c.job_id() if hasattr(c, "job_id") else None
            if job == self.target:
                name = MENU_NAMES[self.target]
                self.log(f"{me.name}: promoted to {name} by Peter")
                if self.event is not None:
                    self.event("promoted", job=name, level=me.level)
                self._reset()
                return True
            if now >= self.wait_until:
                return self._fail(now, "Peter did not change the class (level or class check failed)")
            self.next_action_at = now + 0.5
            return True
        self._reset()
        return False
