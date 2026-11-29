# topbots

Ten bots that play Tales of Pirates like people: each has a class path, a personality
and a memory; they level, change class, form their own parties, judge their loot, run
stalls on their own alt characters, and keep their own money. Your loyal bot friends
join you when you invite them; the AI on ai01 advises where it helps.

Plain Python 3.11 or newer. The simulator uses only the standard library.
The optional live connection needs the dependency in `requirements-live.txt`.

The full bot crew currently runs in a **simulator**. A separate first live adapter now
targets the Mothanna DX9 server source: it can connect, log in, inspect the current map,
and send a small set of explicit actions. It is not yet the autonomous ten-bot loop.
See [LIVE-ADAPTER-STATUS.md](LIVE-ADAPTER-STATUS.md) for source compatibility and limits.

## Run it

From this folder, on your laptop or on ai01:

```
python3 run_sim.py                       # one hour of game time, rules only: takes seconds
python3 run_sim.py --minutes 180 --seed 4
python3 run_sim.py --verbose             # also every decision: where each bot goes, and why
python3 -m unittest discover -s tests    # the tests
```

## First live connection: Mothanna DX9

From this `bots` folder:

```
python -m pip install -r requirements-live.txt
python run_live.py --account test --character "Your Character"
```

The runner asks for the password in a hidden prompt. Defaults to `127.0.0.1:1973`;
pass `--host` and `--port` to use another GateServer. It lists visible actors and
items, and offers explicit commands for local chat, direct movement, a single basic
attack request, and item pickup. Without server tables, non-player actors stay
`unknown`; only attack an ID after confirming it is a monster.

To use this server's names and item IDs, add
`--resource-dir "C:\\path\\to\\go-live-server-build\\server\\GameServer\\resource"`.
An optional `--auto-hunt` mode then repeats basic attacks against table-matched monsters
within `--hunt-radius`, and pauses below 35% HP. It does not heal, revive, collect loot,
or route around obstacles. Stop the regular client session for the account before
connecting. No live gameplay run has been performed; see the status document before
using auto-hunt.

With the AI, on ai01 (Ollama only listens on ai01 itself):

```
python3 run_sim.py --brain ollama --minutes 30
```

A two-hour run typically ends with every bot through its first class change, two
parties formed by the bots themselves, dozens of stall sales, and lines like:

```
[0:01:45] (world) Bilge: LF party, lv 3 Newbie, Lamb Meadow
[0:01:46] Cutlass joined Harpoon's party
[0:07:42] Cutlass put 1 Medicated Grass, 1 Attack Gem on CutlassTrade's stall
[0:08:05] Bilge bought 2 Cashmere from JollyTrade's stall for 58 gold
[0:10:25] Jolly collected 75 gold from JollyTrade's stall
[0:15:18] Gull took the Herbalist quest from High Priest Gannon
```

## How a bot plays

Every second, each bot works down this list and does the first thing that applies:

1. **Stay alive**: revive after dying, drink a potion when hurt (careful bots drink earlier).
2. **Fight with the whole class kit** (`combat.py`): heal, buff, taunt, weaken, area
   attacks, skills, then the weapon. A Cleric heals first, buffs the party, and attacks
   with Spirit Bolt and its staff whenever nobody needs healing, keeping some spirit back.
3. **Handle items** (`items.py`): equip upgrades, pick up loot worth having, and make
   room only by dropping junk.
4. **Think** every few seconds about what to do next (`player.py`):
   - **town** when out of potions, the bag is full, a class quest is ready to take or
     hand in, or better gear is affordable
   - **rest** (sit) when health or spirit is low
   - **hunt** in the area that fits: its level (or its party's), its class quest's
     monsters and drops, where it earned well before, where it died, how crowded it is
   - **follow** its party leader, a bot or you
5. **Talk** a little: level-ups, looking for a party, rare finds, "brb, restocking".

Nobody gives orders. Personality (`bots.toml`) shapes each bot: **caution** (potions,
resting), **aggression** (how many monsters it pulls, how high it hunts), **sociability**
(parties, chat; below 0.3 it plays alone), **greed** (loot), **loyalty** (joins you).

## Parties

`society.py` does what players do in world chat: bots post "LF party, lv 9 Herbalist",
party leaders invite players near their level and prefer the roles they lack (a tank,
a healer), and a bot leaves when levels drift too far apart. A party leader picks spots
that also suit its members' class quests. A member stuck on its quest for ten minutes
says so, leaves to finish it, and comes back later.

## Items and the economy

Nothing is given away. For every item a bot asks: can I use it now, soon, or after my
next class? does my class quest need it? is it worth more to players than to a shop?

| Verdict | What happens |
|---|---|
| equip | wear or wield it now |
| later | keep it: usable soon or after the next class change |
| quest | keep it: the class quest needs it (spares are not kept) |
| use | potions, up to a target that rises with caution |
| store | keep in storage: the next class quest will need it |
| stall | the bot's alt sells it to other players: gear for other classes, spare quest items others need, gems, rare finds |
| sell | basic stuff to the shop: junk, materials, cheap gear, spares nobody needs |
| drop | only junk, only to make room for something better |

Gems and rare items are never sold to a shop or dropped.

**Stalls** (`market.py`): every bot has an alt character (`AnchorTrade`, `GullTrade`, …)
standing in Argent City with a stall. On each town trip the bot collects its alt's
takings and hands over what should be sold. The alt prices like a player: never below
what a shop pays, from recent sale prices, higher when many players need it, a little
under the cheapest competing stall, cheaper the longer it sits; after an hour with no
buyer and no demand, the shop takes it. Bots browse the stalls for missing quest items
and gear upgrades and pay up to what those are worth to them. You can buy too.

## The AI is an advisor, on a short leash

`brain.py` asks the model on ai01 three kinds of thing: where a bot or party should
hunt next, how to phrase a chat line in the bot's own voice, and your questions in
party chat ("!ai where should I hunt?"). Every answer is checked: a hunting plan must
name a real area that isn't far above the bot's level, and chat is cut to one short
line with any leading `&` or `/` removed, so it can never become a game-master command.
Anything else is ignored and the bot uses its own rules. The AI never moves, fights,
trades or prices anything. In the simulator the world waits for the AI; with the real
game it thinks in the background.

## Files, in reading order

| File | What it is |
|---|---|
| `topbots/catalog.py` | What the bots know about the game: classes, skills, items, monsters, places, quests. Says which parts are real and which are made up. |
| `topbots/game.py` | What a bot can see and do: the interface every game connection provides. |
| `topbots/sim.py` | The simulated world. |
| `topbots/combat.py` | Fighting with a whole class kit. |
| `topbots/items.py` | Judging items. |
| `topbots/market.py` | Prices, and the alts that run the stalls. |
| `topbots/player.py` | The bot itself: needs, personality, memory, activities, town errands. |
| `topbots/society.py` | Parties, and who needs what (the demand behind prices). |
| `topbots/brain.py` | The AI advisor and its checks. |
| `topbots/config.py` | Reads `bots.toml` and refuses mistakes (a Carsise Cleric, a trait above 1). |
| `topbots/adapter_top.py` | Initial Mothanna DX9 live connection, packet parsing, and explicitly supported actions. |
| `run_sim.py` | Runs the simulator. |\n| `run_live.py` | Opens an interactive connection to the Mothanna DX9 GateServer. |\n| `LIVE-ADAPTER-STATUS.md` | Live compatibility, implemented features, and remaining work. |

## Try these

Change `bots.toml` (copy it from `bots.example.toml`), run, compare:

1. Set every bot's sociability to 0.1. Who still changes class, and how fast?
2. Give Fathom loyalty 0.9. It joins you; does your party level faster?
3. Set `alt = false` on half the bots. What happens to stall prices and their gold?
4. Make one Cleric very cautious (1.0) and one reckless (0.0). Compare deaths and potions.
5. On ai01, run with `--brain ollama --verbose` and read where the AI sends parties.

## What's still needed for full live bots

The client/server source gave us the login and base packet formats. Full autonomous bots
still need server-table mapping for item and skill names, safe monster identification and
navigation, plus the remaining combat, inventory, town, party, quest, and economy packets.
The current live subset is documented in [LIVE-ADAPTER-STATUS.md](LIVE-ADAPTER-STATUS.md).
