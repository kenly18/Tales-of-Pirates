"""Owner 2026-12-09: Peter promotes anyone at level 10/40 by talking; junk may be trashed."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.live_items import ItemTable, LiveAppraiser, LiveItem  # noqa: E402
from topbots.live_promoter import LivePromoter  # noqa: E402

PETER = SimpleNamespace(name="Swordman Mentor - Peter", dialog_script="r_talk86", x=219200, y=276700)
# Peter's real pages (NpcScript01.lua r_talk86), as option lists per page.
PAGES = {1: ["Job class upgrades"], 2: ["Choose a first job", "Choose a second job", "Return"],
         3: ["Swordsman", "Hunter", "Sailor", "Explorer", "Herbalist", "Artisan", "Merchant", "Back"],
         4: ["Swordsman", "Hunter", "Sailor", "Explorer", "Herbalist", "Artisan", "Merchant", "Back"],
         5: ["Champion", "Crusader", "White Knight", "Back"], 9: ["Cleric", "Seal Master", "Back"],
         12: ["Confirm first-job upgrade", "Cancel"], 13: ["Confirm first-job upgrade", "Cancel"],
         15: ["Confirm first-job upgrade", "Cancel"], 16: ["Confirm first-job upgrade", "Cancel"],
         20: ["Confirm second-job upgrade", "Cancel"], 26: ["Confirm second-job upgrade", "Cancel"]}
NEXT = {(1, 0): 2, (2, 0): 3, (2, 1): 4, (3, 0): 12, (3, 1): 13, (3, 3): 15, (3, 4): 16,
        (4, 0): 5, (4, 4): 9, (5, 1): 20, (9, 0): 26}
BECOMES = {12: 1, 13: 2, 15: 4, 16: 5, 20: 9, 26: 13}


class PeterConn:
    def __init__(self, level=10, job=0, far=False):
        self.map_name, self.job, self.dialogues, self.chosen, self.tickets = "garner", job, [], [], 0
        self.me_ = SimpleNamespace(name="Brin", level=level, x=PETER.x + (60_000 if far else 300), y=PETER.y)
        self.world_catalog = SimpleNamespace(npcs_for_map=lambda m: (PETER,))

    def me(self):
        return self.me_

    def job_id(self):
        return self.job

    def nearby(self, radius):
        return [SimpleNamespace(kind="npc", id=9, name=PETER.name, x=PETER.x, y=PETER.y)]

    def go_to_town(self):
        self.tickets += 1
        self.me_.x = PETER.x + 3000
        return True

    def move_to(self, x, y):
        self.me_.x, self.me_.y = x, y
        return True

    def _page(self, page):
        self.dialogues.append(SimpleNamespace(npc_id=9, page=page, text="", options=tuple(PAGES[page])))

    def request_talk(self, npc_id):
        self._page(1)

    def select_talk_option(self, npc_id, page, index):
        self.chosen.append(PAGES[page][index])
        nxt = NEXT.get((page, index))
        if page in BECOMES and index == 0:
            first = BECOMES[page] in (1, 2, 4, 5)
            if (first and self.job == 0 and self.me_.level >= 10) or (not first and self.me_.level >= 40):
                self.job = BECOMES[page]
            return
        if nxt is not None:
            self._page(nxt)


def run(promoter, seconds=120):
    t, out = 0.0, []
    while t < seconds:
        out.append(promoter.step(t))
        t += 0.5
    return out


class Promotion(unittest.TestCase):
    def test_a_level_10_newbie_becomes_its_planned_class_at_peter(self):
        for cls, name in ((1, "Swordsman"), (4, "Explorer"), (5, "Herbalist")):
            conn = PeterConn()
            events = []
            p = LivePromoter(conn, SimpleNamespace(first_class=cls, second_class=None),
                             log=lambda *_: None, event=lambda k, **f: events.append((k, f)))
            run(p)
            self.assertEqual(conn.job, cls)
            self.assertEqual(conn.chosen, ["Job class upgrades", "Choose a first job", name, "Confirm first-job upgrade"])
            self.assertIn(("promoted", {"job": name, "level": 10}), events)

    def test_far_away_it_rides_a_ticket_first(self):
        conn = PeterConn(far=True)
        run(LivePromoter(conn, SimpleNamespace(first_class=2, second_class=None), log=lambda *_: None))
        self.assertEqual((conn.tickets, conn.job), (1, 2))

    def test_second_job_at_40(self):
        conn = PeterConn(level=40, job=5)
        run(LivePromoter(conn, SimpleNamespace(first_class=5, second_class=13), log=lambda *_: None))
        self.assertEqual(conn.job, 13)
        self.assertEqual(conn.chosen, ["Job class upgrades", "Choose a second job", "Herbalist", "Cleric",
                                       "Confirm second-job upgrade"])

    def test_nothing_happens_before_level_10_or_without_a_plan(self):
        for level, plan in ((9, 1), (10, None)):
            conn = PeterConn(level=level)
            out = run(LivePromoter(conn, SimpleNamespace(first_class=plan, second_class=None), log=lambda *_: None), 10)
            self.assertFalse(any(out))
            self.assertEqual(conn.job, 0)

    def test_a_refused_promotion_pauses_and_says_why(self):
        conn = PeterConn()
        conn.select_talk_option = lambda *a: None                   # the menu never moves on
        events = []
        p = LivePromoter(conn, SimpleNamespace(first_class=1, second_class=None), log=lambda *_: None,
                         event=lambda k, **f: events.append(k))
        out = run(p, 60)
        self.assertIn("promotion_failed", events)
        self.assertFalse(out[-1])


class Trash(unittest.TestCase):
    def test_monster_junk_may_be_trashed_but_not_my_quest_item_or_valuables(self):
        def item(i, name, type_=41, price=20, deletable=True):
            return LiveItem(id=i, name=name, type=type_, tradable=True, pickable=True, stack=99,
                            price=price, level=0, deletable=deletable)
        policy = LiveAppraiser(ItemTable({1: item(1, "Octopus Ink"), 2: item(2, "Cashmere"),
                                          3: item(3, "Ticket Manual", price=320), 4: item(4, "Cake", type_=31, price=1),
                                          5: item(5, "Bound Ink", deletable=False)}))
        policy.keep_items = {2: 3}
        self.assertEqual([i for i in range(1, 6) if policy.safe_to_discard(i)], [1])
        self.assertEqual(policy.discard_candidate({0: (4, 50), 1: (2, 3), 2: (1, 9)})[1], 1)


if __name__ == "__main__":
    unittest.main()
