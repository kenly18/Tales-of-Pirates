#!/usr/bin/env python3
"""Run the bots in the simulator: ten players and a stand-in for you.

    python3 run_sim.py                        # an hour of game time, rules only, takes seconds
    python3 run_sim.py --minutes 180 --seed 7
    python3 run_sim.py --verbose              # also every decision each bot makes
    python3 run_sim.py --brain ollama         # on ai01: the model advises (takes real time)

"You" are played by a small script: you play your own class path, invite your loyal
bot friends into your party, and now and then ask a question in party chat ("!ai ...").
The other bots play their own game: they hunt, form parties, do their class quests,
trade, sell, store and shop, the way players do.
"""
from __future__ import annotations

import argparse
import random
import sys
from collections import Counter
from pathlib import Path

from topbots import catalog as K
from topbots import config
from topbots.brain import Advisor, Ollama
from topbots.market import Market, Merchant
from topbots.player import Personality, Player, area_of
from topbots.sim import SimConnection, World
from topbots.society import Society

HERE = Path(__file__).resolve().parent
QUESTIONS = {900: "where should I hunt at my level?", 2100: "do we need potions?", 3300: "how are the class quests going?"}
TRAITS = ("caution", "aggression", "sociability", "greed", "loyalty")


def build(cfg, seed, brain_kind, log):
    max_party = cfg.get("game", {}).get("max_party_size", 5)
    world = World(seed=seed, max_party=max_party)
    bc = cfg.get("brain", {})
    ai = Ollama(bc.get("url", "http://127.0.0.1:11434"), bc.get("model", "llama3.2:3b"),
                bc.get("timeout_seconds", 90)) if brain_kind == "ollama" else None
    # In the simulator the world waits while the AI thinks (blocking), so a slow model
    # doesn't change what happens. With the real game it thinks in the background.
    advisor = Advisor(ai, plan_every=bc.get("plan_every_seconds", 180), chat_share=bc.get("chat_share", 0.3),
                      blocking=True, log=log)
    y = cfg["you"]
    you = Player(y["name"], y["model"], y["path"], SimConnection(world, world.add_char(y["name"], y["model"])),
                 Personality(caution=0.5, aggression=0.5, sociability=0.0), random.Random(seed), log=log, stand_in=True)
    bots = []
    for i, b in enumerate(cfg["bot"]):
        conn = SimConnection(world, world.add_char(b["name"], b["model"]))
        persona = Personality(**{t: b.get(t, 0.5 if t != "loyalty" else 0.0) for t in TRAITS})
        bots.append(Player(b["name"], b["model"], b["path"], conn, persona, random.Random(seed * 100 + i),
                           advisor=advisor, log=log))
    society = Society(bots, you, log=log, max_party=max_party)
    market = Market()
    merchants = []
    with_alt = [(p, b) for p, b in zip(bots, cfg["bot"]) if b.get("alt", True)]
    _, tx, ty, _ = K.TOWN
    for i, (p, b) in enumerate(with_alt):
        angle = 2 * 3.14159 * i / max(1, len(with_alt))
        spot = (tx + 6 * __import__("math").cos(angle), ty + 6 * __import__("math").sin(angle))
        alt_char = world.add_char(b["name"] + "Trade", b["model"])
        alt_char.bag, alt_char.gold = {}, 0                 # an alt starts with nothing to sell
        alt_conn = SimConnection(world, alt_char)
        p.alt = Merchant(p, alt_conn, market, spot, log=log)
        p.items.has_stall = True
        merchants.append(p.alt)
    for p in bots:
        if p.alt is None:
            p.items.has_stall = False
    return world, you, bots, society, advisor, merchants, market


def your_turn(t, world, you, bots, society, advisor):
    """What the stand-in for you does besides playing: invite friends, ask questions."""
    me = you.conn.me()
    if int(t) % 120 == 20:
        for b in bots:
            bm = b.conn.me()
            if b.p.loyalty >= 0.5 and bm.party_id is None and not bm.dead:
                you.conn.invite(bm.id)
    if t in QUESTIONS:
        you.conn.say("party", "!ai " + QUESTIONS[t])
        mates = [b for b in bots if b.conn.me().party_id == me.party_id and me.party_id is not None]
        if mates:
            helper = max(mates, key=lambda b: b.p.loyalty)
            party = []
            for b in mates:
                bm = b.conn.me()
                quest = None
                if bm.quest:
                    left = {**{m: n - bm.quest["kills"].get(m, 0) for m, n in bm.quest["need_kills"].items()},
                            **{i: n - bm.count(i) for i, n in bm.quest["need_items"].items()}}
                    left = {k: v for k, v in left.items() if v > 0}
                    quest = f"{bm.quest['job']} quest, still needs {left}" if left else f"{bm.quest['job']} quest done, handing in"
                party.append({"name": bm.name, "class": bm.job, "level": bm.level,
                              "potions": bm.count("Health Potion"), "quest": quest})
            facts = {"you": {"level": me.level, "class": me.job, "where": area_of(me)}, "party": party,
                     "areas": {a: "%d-%d" % K.area_levels(a) for a in K.AREAS}}
            helper.conn.say("party", advisor.answer(QUESTIONS[t], facts, t))


def table(world, you, bots):
    print(f"  {'name':<10} {'class':<12} {'lvl':>3} {'hp%':>4} {'gold':>5} {'pots':>4} {'bag':>3}  {'party':<9} doing")
    for p in [you] + bots:
        me = p.conn.me()
        if p.alt is not None:
            me = me.__class__(**{**me.__dict__, "gold": me.gold + p.alt.conn.me().gold})
        lead = world.chars[me.party_leader_id].name if me.party_leader_id else "-"
        hp = "dead" if me.dead else f"{me.hp_pct():.0f}"
        print(f"  {me.name:<10} {me.job:<12} {me.level:>3} {hp:>4} {me.gold:>5} {me.count('Health Potion'):>4} "
              f"{me.slots_used():>3}  {lead:<9} {p.status[:38]}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path)
    ap.add_argument("--brain", choices=["rules", "ollama"])
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--every", type=int, default=900, help="print the table every N seconds of game time")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--quiet", action="store_true", help="only the final summary")
    ap.add_argument("--verbose", action="store_true", help="also every activity decision")
    a = ap.parse_args(argv)

    path = a.config or (HERE / "bots.toml" if (HERE / "bots.toml").exists() else HERE / "bots.example.toml")
    try:
        cfg = config.load(path)
    except config.ConfigError as e:
        print(e, file=sys.stderr)
        return 2
    brain_kind = a.brain or cfg.get("brain", {}).get("kind", "rules")

    def show(t, text):
        if not a.quiet:
            print(f"[{int(t) // 3600}:{int(t) % 3600 // 60:02d}:{int(t) % 60:02d}] {text}")

    def log(t, text):
        if ": hunt " in text or ": town" in text or ": rest" in text or ": follow" in text or ": idle" in text:
            if a.verbose:
                show(t, text)
            return
        show(t, text)

    world, you, bots, society, advisor, merchants, market = build(cfg, a.seed, brain_kind, log)
    print(f"Simulating {a.minutes:g} minutes: you and {len(bots)} bots, brain: {brain_kind}, settings: {path.name}")
    seen_ev = seen_chat = 0
    demand = Counter()
    for _ in range(int(a.minutes * 60)):
        t = world.t
        you.step(t)
        your_turn(t, world, you, bots, society, advisor)
        society.step(t)
        for b in bots:
            b.step(t)
        if int(t) % 10 == 0:
            demand = society.demand()
        for m in merchants:
            m.step(t, demand)
        world.tick()
        for et, text in world.events[seen_ev:]:
            plain_level = "reached level" in text and "learned" not in text
            if not plain_level or text.endswith(("level 5", "level 10", "level 15", "level 20", "level 25", "level 30")):
                log(et, text)
        seen_ev = len(world.events)
        for ct, ch, party, name, text in world.chat[seen_chat:]:
            log(ct, f"({ch}) {name}: {text}")
        seen_chat = len(world.chat)
        if not a.quiet and int(world.t) % a.every == 0:
            table(world, you, bots)

    print("\nSummary")
    table(world, you, bots)
    ev = [e for _, e in world.events]
    count = Counter()
    for e in ev:
        for key in ("died", "became a", "joined", "gave", "found a"):
            if key in e:
                count[key] += 1
    print(f"  {world.kills} kills, {count['died']} deaths, {count['became a']} class changes, {count['joined']} party joins")
    sold = Counter()
    for st, seller, buyer, item, qty, price in world.sales:
        sold[item] += qty
    total = sum(q * p for _, _, _, _, q, p in world.sales)
    print(f"  stalls: {len(world.sales)} sales worth {total} gold; most traded: "
          + ", ".join(f"{n} x{q} (~{market.recent_price(n, world.t) or '?'}g)" for n, q in sold.most_common(5)))
    stock = Counter()
    for m in merchants:
        for n, q in m.conn.me().bag.items():
            stock[n] += q
    print(f"  still on stalls: " + (", ".join(f"{n} x{q}" for n, q in stock.most_common(6)) or "nothing"))
    if brain_kind == "ollama":
        print(f"  AI: asked {advisor.asked}, used {advisor.used}, rejected {advisor.rejected}, failed {advisor.failed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
