# topbots

Ten bots that play Tales of Pirates like people: each has a class path, a personality
and a memory; they level, change class, form their own parties, judge their loot, run
stalls on their own alt characters, and keep their own money. Your loyal bot friends
join you when you invite them; the AI on ai01 advises where it helps.

Plain Python 3.11 or newer, standard library only: nothing to install.

The bot decision system still runs in a **simulator** of the game. A separate,
source-specific Mothanna DX9 live adapter connects characters to the local GateServer,
and `run_party.py` runs a first live party (leader invites, followers accept, follow and
assist). With `--resource-dir`, live movement routes around blocked terrain; without it,
movement remains direct. It is not yet wired into the autonomous `Player` loop. It
passes offline tests against a mock GateServer built from the same source, but no session
against the real server has been verified yet.
See [`LIVE-ADAPTER-STATUS.md`](LIVE-ADAPTER-STATUS.md) for implemented features and
limits. With a full Mothanna resource folder, the adapter also loads a source-backed world
catalog; simulator defaults remain separate and unchanged.

## Run it

From this folder, on your laptop or on ai01:

```
python3 run_sim.py                       # one hour of game time, rules only: takes seconds
python3 run_sim.py --minutes 180 --seed 4
python3 run_sim.py --verbose             # also every decision: where each bot goes, and why
python3 -m unittest discover -s tests    # the tests
```

### Mothanna DX9 live connection (experimental)

This is a separate manual connection tool for the local Mothanna DX9 server, not the
simulated autonomous bot loop. From the `bots/` folder:

```sh
python -m pip install -r requirements-live.txt
python run_live.py --account YOUR_ACCOUNT --character "Your Character"
```

The password is requested in a hidden prompt. The default endpoint is localhost on
port 1973. Stop the normal game client for that account before connecting. The tool can
list visible entities and send explicit basic attacks, movement, item pickup, revive,
and local chat requests. Optional `--auto-hunt --resource-dir <server-resource-folder>`
repeats basic attacks against table-matched monsters; it does not heal, loot, or route.
The connection and gameplay have not yet been verified against the running server.

### A world of characters with their own minds (the way forward)

`run_world.py` replaces the fixed leader-and-followers party (see `AGENCY-PLAN.md`). Every
character in `world.toml` has its own personality (achiever, socializer or explorer,
careful or bold), memory and goals, and decides for itself what to do: hunt where it
likes, rest, retreat when hurt, go to town, explore, or hang around. Characters that want
company say "lfg" and invite people who fit; each one accepts or turns an invite down by
its own mind. A party agrees on where to hunt by everyone's vote (safe for its weakest
member), members cover whoever is attacked and don't steal other players' monsters, and
each leaves when it has had enough. Nobody is told who leads.

On the server machine, from `bots\`:

1. Copy `world.example.toml` to `world.toml` and set `resource_dir` (same as the party file).
2. Double-click **`Start-World.bat`** (it uses `bot-accounts.toml` if present, like
   `Start-Bots.bat`), or run `py run_world.py world.toml --secrets bot-accounts.toml`.
3. Every 30 seconds the window shows each character's level, HP, party and what it is
   doing and why. Ctrl+C logs everyone out and saves their memories.

Everything a manager needs is under `bots\bot-data\` (git-ignored):

- `state\<Name>.json` and `state\world.json`: what each character is doing and why, the
  parties and their plans, and the hunting areas (with keys) on each map.
- `logs\<Name>-YYYYMMDD.jsonl`: every decision with its reason, invites, party changes, deaths.
- `intents\<Name>.json`: suggestions from the manager AI, ChatGPT or you, for example
  `{"intents": [{"seq": 1, "verb": "prefer_spot", "args": {"spot": "garner:bubbleclam:3"},
  "reason": "quest drop", "source": "chatgpt", "minutes": 30}]}`. Each is checked first
  (unknown areas, areas too strong for the weakest member, chat with commands and unknown
  verbs are refused), and the answer goes to `intents\<Name>.ack.json`. Verbs: `set_goal`,
  `prefer_spot`, `avoid_spot`, `seek_party`, `leave_party`, `go_to_town`, `retreat`, `say`,
  `take_break` (details in `topbots/manager.py`).
- `minds\<Name>.mind.json`: personality and memory, kept between sessions.

With `[manager] ollama_url` set, the Llama model on ai01 reads each character's state every
`plan_minutes` and makes the same kind of suggestions, through the same checks. Without it,
the characters play on their own minds.

### Testing a party of 5 bots on the local server

Do this on the Windows machine that runs the Go-Live server, from the `bots\` folder.
You need Python 3.11 or newer.

1. **Install the one extra package:** `py -m pip install -r requirements-live.txt`
2. **Make your party file:** copy `party.example.toml` to `party.toml` and set
   `resource_dir` to the GameServer's resource folder
   (`..\builds\go-live\runtime-local\GameServer\resource`). The five accounts and
   character names in the example can stay as they are. `party.toml` is never committed.
3. **Create the five accounts** (ordinary players, GM level 0) in the local SQL Server:
   `py make_bot_accounts.py party.toml` shows what it will do; add `--apply` to do it
   (add `--same-password` to type one password for all five). Accounts that already exist
   are left alone.
4. **Check before logging in:** `py run_party.py party.toml --check` confirms the game files,
   the names and that the GateServer answers on port 1973.
5. **First run:** `py run_party.py party.toml --same-password --create-missing --minutes 15`
   It asks for the account password and, once, for a secondary password (PIN) to give any
   account that doesn't have one yet, then creates any character that doesn't exist, the
   same way the game client does. After that, run it without `--create-missing`.
6. **Watch them:** the leader logs in first and invites the other four, and every 15 seconds
   the runner prints each bot's HP, bag, gold and party. Ctrl+C logs them all out.

For a live test party that should leave its spawn point, set `hunt_map`, `hunt_x`, and
`hunt_y` under `[settings]`. The starting point anchors a shared route through nearby,
walkable, level-appropriate monster spawn clusters from the server's world tables. The
leader reaches each spot before hunting there; the party advances when the area stays quiet
or the maximum stay expires after a fight. Followers rally to the current shared spot when
they cannot see the leader, which keeps a distant member from idling at the original
waypoint. Defaults are an 8-spot route within 35,000 world units, 30 seconds minimum at a
spot, 20 seconds quiet before advancing, and 120 seconds maximum. Routes remain on the
current map and do not guess portal destinations.

### ChatGPT-supervised live steering pilot

The optional `--operator-file` flag lets ChatGPT or a human choose the next route spot while
the live party runner still handles movement, combat, healing, and looting. The control file
can select only a waypoint the runner already loaded from this server's walkable, level-checked
spawn catalog; it cannot provide arbitrary coordinates, switch maps, or issue game commands.
Orders wait until the party is out of combat and are revalidated before they apply. The runner
publishes current route options and member health/positions to a sibling `.status.json` file.

For a single-party pilot, from the `bots` folder:

```
py -3 run_party.py party3.toml --same-password --create-missing --secrets bot-accounts.toml `
  --operator-file logs/party3.order.json
```

Write an order such as `{"seq":1,"route_index":2,"reason":"try the next nearby spawn"}`
to the specified file. Route indexes are zero-based and must come from the latest status file.
The runner ignores duplicate sequence numbers. This is a supervised route-choice test, not a
model continuously connected to the game; followers and combat remain under the existing
scripted party logic.

Without `--minutes`, the runner follows the `[schedule]` instead: bots log in and out on
their own over the evening, so nothing may happen right away (it says when the next
session starts).

Logins per IP: the Go-Live `GateServer.cfg` now sets `MaxIpLogin = 100`, but the pinned
GateServer source never reads that key, so the rebuilt GateServer has no per-IP cap anyway.
What it does have is a DoS check (`DDoSProtection = 1`): several connections from one IP
less than a second apart put that IP on a blacklist until the GateServer restarts, which
locks out your game client too. The runner therefore waits 2 seconds between logins. If
logins suddenly all fail and the GateServer window shows "DoS suspected", restart the
GateServer.

If a bot can't log in, the others carry on and the reason is printed, for example
"code 1001: no such account", "code 1002: wrong password", "name not allowed" (the
server's name filter refused the character name) or "that character name is taken".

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
| `topbots/adapter_top.py` | Source-backed Mothanna DX9 GateServer protocol bridge; unsupported actions fail closed. |
| `topbots/live_party.py` | Live party behaviour: invite, accept only the leader, follow, assist, fight with skills, drink, heal, loot. |
| `topbots/live_items.py` | The server's `ItemInfo.txt`, job names, and the careful live appraiser. |
| `topbots/live_kit.py` | Potions (`variable.lua`), class skills (`skillinfo.txt` + effect scripts) and the live fighter. |
| `topbots/terrain.py` | Mothanna `.blk` obstacles, `.atr` area attributes, bounded A*, and safe smoothed routes for live movement. |
| `run_live.py` | Manual live login, world view, explicit actions and party commands. |
| `run_party.py`, `party.example.toml` | Logs 2–5 bot accounts in and runs them as one party. |
| `tests/mock_gate.py`, `tests/test_live.py` | Offline GateServer stand-in and live-adapter tests. |
| `LIVE-ADAPTER-REVIEW-2026-11-29.md` | Claude's source review of the adapter: bugs found and fixed. |
| `A1-A6-REVIEW-2026-11-29.md` | Claude's review of Copilot's A1–A6: what was verified, four fixes, what is still open. |
| `ENHANCEMENTS.md` | The backlog for making bots play like people: research, principles, and claimable items. |
| `requirements-live.txt` | Optional `cryptography` dependency for the live protocol layer. |
| `LIVE-ADAPTER-STATUS.md` | Source references, run instructions, verification state, and unsupported features. |
| `run_sim.py` | Runs it all, with a small script playing you. |

## Try these

Change `bots.toml` (copy it from `bots.example.toml`), run, compare:

1. Set every bot's sociability to 0.1. Who still changes class, and how fast?
2. Give Fathom loyalty 0.9. It joins you; does your party level faster?
3. Set `alt = false` on half the bots. What happens to stall prices and their gold?
4. Make one Cleric very cautious (1.0) and one reckless (0.0). Compare deaths and potions.
5. On ai01, run with `--brain ollama --verbose` and read where the AI sends parties.

## What's still needed for the real game

The live adapter still needs a verified connection and gameplay session before it can drive `Player`. It does not yet handle quests, shops, storage, trades, stalls, or the AI advisor. Build the live catalog from the server's real resource tables and integrate only protocol features that have been verified. The exact implemented subset and blockers are in [`LIVE-ADAPTER-STATUS.md`](LIVE-ADAPTER-STATUS.md).

