"""Live run 2026-12-11: only party 10 of the 50-character world logged in all day. The loop
that sorts characters into parties reused the world's list of names, which then held only the
last party's five. The party sorting now lives in run_world.set_parties."""
from __future__ import annotations

import tomllib
import unittest
from pathlib import Path

import run_world

EXAMPLE = Path(__file__).resolve().parent.parent / "world-50.example.toml"


class EveryPartyIsSet(unittest.TestCase):
    def test_all_fifty_are_in_their_parties_leader_first(self):
        bots = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))["bot"]
        parties, party_of = run_world.set_parties(bots)
        self.assertEqual(len(parties), 10)
        self.assertEqual(sorted(n for members in parties.values() for n in members),
                         sorted(b["character"] for b in bots))
        self.assertEqual(len(party_of), 50)
        for b in bots:
            if b.get("leader"):
                self.assertEqual(parties[str(b["party"])][0], b["character"])

    def test_the_leader_moves_to_the_front_and_the_others_keep_their_order(self):
        bots = [{"character": "A", "party": 1}, {"character": "B", "party": 1, "leader": True},
                {"character": "C", "party": 1}, {"character": "D", "party": 2},
                {"character": "E"}]
        parties, party_of = run_world.set_parties(bots)
        self.assertEqual(parties, {"1": ["B", "A", "C"], "2": ["D"]})
        self.assertEqual(party_of, {"A": "1", "B": "1", "C": "1", "D": "2"})


if __name__ == "__main__":
    unittest.main()
