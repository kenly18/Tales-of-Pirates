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
    from mock_gate import DEFAULT_SKILL, MONSTER_ID, MockGate  # noqa: E402
    from topbots.adapter_top import TopConnection  # noqa: E402
    from topbots.live_party import PartyMember, PartySettings  # noqa: E402

ACCOUNTS = {"lead": ("pw-lead", "Ayla"), "f1": ("pw-f1", "Bram"), "f2": ("pw-f2", "Cass"),
            "stranger": ("pw-x", "Zed")}


def _tables() -> str:
    d = tempfile.mkdtemp()
    Path(d, "monsterlist.txt").write_text("//id\tname\n103\tForest Spirit\n", encoding="cp1252")
    Path(d, "npclist.txt").write_text("//id\tname\n1\tShipyard Keeper\n", encoding="cp1252")
    Path(d, "ItemInfo.txt").write_text("15\tShort Sword\n", encoding="cp1252")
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

    def connect(self, account):
        pw, name = ACCOUNTS[account]
        c = TopConnection("127.0.0.1", self.gate.port, account, pw, name, timeout=10,
                          resource_dir=self.tables)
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


if __name__ == "__main__":
    unittest.main()
