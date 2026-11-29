"""Live-adapter tests against the offline MockGate (needs the `cryptography` package).

Run with:  python3 -m unittest discover -s tests   (from the bots folder)
"""
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

try:
    import cryptography  # noqa: F401
except ImportError:  # pragma: no cover
    cryptography = None

if cryptography is not None:
    from mock_gate import DEFAULT_SKILL, ITEMS, MONSTER_ID, MockGate  # noqa: E402
    from topbots.adapter_top import TopConnection  # noqa: E402
    from topbots.live_party import PartyMember, PartySettings  # noqa: E402

ACCOUNTS = {"lead": ("pw-lead", "Ayla"), "f1": ("pw-f1", "Bram"), "f2": ("pw-f2", "Cass"),
            "stranger": ("pw-x", "Zed")}


def _tables() -> str:
    d = tempfile.mkdtemp()
    Path(d, "monsterlist.txt").write_text("//id\tname\n103\tForest Spirit\n", encoding="cp1252")
    Path(d, "npclist.txt").write_text("//id\tname\n1\tShipyard Keeper\n", encoding="cp1252")
    # The real column layout: 0 ID, 1 name, 10 type, 16 tradable, 17 pickable, 20 stack,
    # 22 price, 24 level (see topbots/live_items.py). A '//' comment must be ignored.
    prices = {1: 40, 1847: 20, 3141: 0, 4407: 15, 4999: 0, 5100: 1, 15: 900}
    rows = ["//ID\tName\tIcon ... the header line of the real file is a comment"]
    for item_id, (name, kind) in sorted({**ITEMS, 15: ("Fine Blade", 1)}.items()):
        f = [""] * 30
        f[0], f[1], f[10] = str(item_id), name, str(kind)
        f[16], f[17] = ("0" if kind == 42 else "1"), ("0" if item_id == 5100 else "1")
        f[20], f[22], f[24] = ("99" if kind in (31, 41) else "1"), str(prices[item_id]), "1"
        rows.append("\t".join(f) + "   // trailing comment")
    Path(d, "ItemInfo.txt").write_text("\n".join(rows) + "\n", encoding="cp1252")
    return d


def _until(pred, seconds=6.0, step=0.05, also=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if also:
            also()
        if pred():
            return True
        time.sleep(step)
    return False


@unittest.skipIf(cryptography is None, "live tests need the cryptography package")
class LiveAdapterTests(unittest.TestCase):
    def setUp(self):
        self.gate = MockGate(ACCOUNTS)
        self.tables = _tables()
        self.conns = []

    def tearDown(self):
        for c in self.conns:
            c.close()
        self.gate.close()

    def connect(self, account, tables=True):
        pw, name = ACCOUNTS[account]
        c = TopConnection("127.0.0.1", self.gate.port, account, pw, name, timeout=10,
                          resource_dir=self.tables if tables else None)
        self.conns.append(c)
        return c

    def test_login_see_and_survive_keepalives(self):
        a = self.connect("lead")
        b = self.connect("f1")
        self.assertEqual(a.me().name, "Ayla")
        self.assertEqual(a.map_name, "garner")
        self.assertTrue(_until(lambda: any(e.name == "Bram" for e in a.nearby(5000))))
        monster = next(e for e in a.nearby(5000) if e.id == MONSTER_ID)
        self.assertEqual(monster.kind, "monster")       # see-type byte + tables
        bram = next(e for e in a.nearby(5000) if e.name == "Bram")
        self.assertEqual((bram.kind, bram.level), ("player", 10))   # 5 instance attrs parsed
        time.sleep(3)                                    # several keep-alive frames and a ping
        self.assertTrue(_until(lambda: self.gate.pings >= 1, also=a.poll))
        self.assertTrue(all(s.alive for s in self.gate.players()))
        self.assertEqual(a.protocol_errors, [])
        self.assertFalse([l for l in self.gate.log if l.startswith("drop")])
        self.assertGreater(sum(s.heartbeats_seen for s in self.gate.players()), 0)

    def test_attack_uses_default_skill(self):
        a = self.connect("lead")
        # Login returns once the map is entered; nearby actors arrive just after.
        self.assertTrue(_until(lambda: any(e.id == MONSTER_ID for e in a.nearby(5000))))
        a.attack(MONSTER_ID)
        self.assertTrue(_until(lambda: ("Ayla", "attack", MONSTER_ID) in self.gate.actions))
        self.assertNotIn(f"skill inexistence: 0", self.gate.log)
        self.assertEqual(a._default_skill, DEFAULT_SKILL)

    def test_party_forms_follows_and_assists(self):
        conns = [self.connect(acc) for acc in ("lead", "f1", "f2")]
        quick = PartySettings(invite_every=1, move_every=0.2, attack_every=0.3, follow_distance=100)
        bots = [PartyMember(c, leader="Ayla", members=["Bram", "Cass"], settings=quick,
                            log=lambda *_: None) for c in conns]

        def step():
            for b in bots:
                b.tick()

        self.assertTrue(_until(lambda: all(len(c.party_roster()) == 3 for c in conns), also=step),
                        self.gate.log)
        self.assertEqual(conns[1].party_leader(), "Ayla")
        self.assertTrue(_until(lambda: any(a[0] == "Bram" and a[1] == "move" for a in self.gate.actions),
                               also=step))
        self.gate.monster.hp = 40          # long enough for the followers to join in
        self.assertTrue(_until(lambda: {"Bram", "Cass"} <= {a[0] for a in self.gate.actions
                                                            if a[1] == "attack"}, also=step),
                        self.gate.actions[-10:])
        self.assertFalse([l for l in self.gate.log if l.startswith(("drop", "skill", "bad target"))])

    def test_follower_ignores_strangers_and_leaving_clears_roster(self):
        lead, f1, zed = self.connect("lead"), self.connect("f1"), self.connect("stranger")
        follower = PartyMember(f1, leader="Ayla", log=lambda *_: None)
        self.assertTrue(zed.invite_name("Bram"))
        self.assertTrue(_until(lambda: "Zed invited Bram" in self.gate.log))
        _until(lambda: False, seconds=0.5, also=follower.tick)     # the follower answers it
        self.assertEqual(f1.invites(), [])                          # refused, not left open
        self.assertEqual(f1.party_roster(), [])
        self.assertNotIn("Bram joined Zed's party", self.gate.log)
        leader = PartyMember(lead, leader="Ayla", members=["Bram"], settings=PartySettings(invite_every=1),
                             log=lambda *_: None)
        self.assertTrue(_until(lambda: f1.party_roster() == ["Ayla", "Bram"],
                               also=lambda: (leader.tick(), follower.tick())))
        f1.leave_party()
        self.assertTrue(_until(lambda: f1.party_roster() == [] and lead.party_roster() == []))

    # ---------------- the bag and looting ----------------
    def test_bag_is_read_at_login_including_a_ship_deed(self):
        a = self.connect("lead")
        me = a.me()
        self.assertTrue(me.bag_known)
        self.assertEqual(me.bag, {"Health Potion": 5, "Ship Deed": 1, "Short Sword": 1})
        self.assertEqual((me.bag_size, me.slots_used(), me.bag_free()), (24, 3, 21))
        self.assertEqual(me.job, "Newbie")
        self.assertEqual(a.protocol_errors, [])     # the deed's extra field was consumed

    def test_without_the_item_table_the_bag_stays_unknown(self):
        a = self.connect("lead", tables=False)
        self.assertFalse(a.me().bag_known)
        self.assertEqual(a.me().bag, {})
        self.assertEqual(a.protocol_errors, [])

    def test_party_loots_its_kill_and_judges_each_item(self):
        lead, f1 = self.connect("lead"), self.connect("f1")
        lines = []
        quick = PartySettings(invite_every=1, move_every=0.2, attack_every=0.3, follow_distance=100,
                              loot_every=0.2)
        bots = [PartyMember(c, leader="Ayla", members=["Bram"], settings=quick, log=lines.append)
                for c in (lead, f1)]

        def step():
            for b in bots:
                b.tick()

        self.assertTrue(_until(lambda: len(lead.party_roster()) == 2, also=step))
        self.gate.monster.hp = 3
        self.assertTrue(_until(lambda: {i for _n, i in self.gate.picks} == {4407, 4999}, seconds=10,
                               also=step), (self.gate.picks, self.gate.log[-5:], lines[-8:]))
        _until(lambda: False, seconds=0.5, also=step)
        got = [l for l in lines if " got " in l]
        self.assertTrue(any("Wolf Fang" in l and "-> sell" in l for l in got), got)
        self.assertTrue(any("Pirate Crest" in l and "-> quest" in l for l in got), got)
        owner = {"Ayla": lead, "Bram": f1}
        for name, item_id in self.gate.picks:
            self.assertGreaterEqual(owner[name].me().bag_ids.get(item_id, 0), 1)

    def test_refusals_are_respected(self):
        lead, zed = self.connect("lead"), self.connect("stranger")
        lines = []
        stranger = PartyMember(zed, leader="Zed", settings=PartySettings(loot_every=0.1), log=lines.append)
        stranger.state.fought[MONSTER_ID] = zed.now()          # pretend Zed fought it too
        self.gate.monster.hp = 0
        self.gate.drop_loot(next(s for s in self.gate.players() if s.actor.name == "Ayla"),
                            extra=[(5100, 1)])
        self.assertTrue(_until(lambda: len([e for e in zed.nearby(3000) if e.kind == "item"]) == 3))
        _until(lambda: False, seconds=2.0, also=stranger.tick)
        tries = stranger.state.loot_tries
        self.assertEqual(self.gate.picks, [])                    # Ayla's drops are protected
        self.assertTrue(stranger.state.loot_skip)                # ...so Zed gave up on them
        self.assertTrue(all(n <= 1 for n in tries.values()), tries)
        rock = next(e for e in zed.nearby(3000) if getattr(e, "item_id", 0) == 5100)
        self.assertNotIn(rock.id, tries)                         # never asked for the unpickable rock

    def test_full_bag_pauses_looting(self):
        a = self.connect("lead")
        sess = next(s for s in self.gate.players() if s.actor.name == "Ayla")
        sess.actor.bag = {g: (1, 1) for g in range(24)}         # full, server side
        bot = PartyMember(a, leader="Ayla", settings=PartySettings(loot_every=0.1), log=lambda *_: None)
        bot.appraiser = None                                     # the bot's own bag view is stale
        bot.state.fought[MONSTER_ID] = a.now()
        self.gate.drop_loot(sess)
        self.assertTrue(_until(lambda: any(e.kind == "item" for e in a.nearby(3000))))
        _until(lambda: False, seconds=1.5, also=bot.tick)
        self.assertGreater(bot.state.bag_full_until, a.now())
        self.assertEqual(sum(bot.state.loot_tries.values()), 1)  # one try, then it waits


if __name__ == "__main__":
    unittest.main()
