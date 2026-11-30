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

**Rule 0 (owner, 2026-11-30): a bot that is not managed by an AI does not run.** The world
lets characters play only while an AI manager has checked in (for now Claude or ChatGPT,
later the Llama on ai01). With no check-in, or when one runs out, every character says
goodbye and logs off, and `run_world.py` waits, logged out, for the next check-in.

On the server machine, from `bots\`:

1. Copy `world.example.toml` to `world.toml` and set `resource_dir`.
2. Double-click **`Start-World.bat`** (it uses `bot-accounts.toml` if present, like
   `Start-Bots.bat`), or run `py run_world.py world.toml --secrets bot-accounts.toml`.
3. The managing AI checks in, for at most 12 hours at a time, and renews before it runs
   out: `py manage.py checkin --by ChatGPT --hours 2 --note "what I'm watching for"`.
   Characters start logging in within seconds.
4. Every 30 seconds the window shows each character's level, HP, party and what it is
   doing and why. `Stop-World.bat` (or Ctrl+C) logs everyone out and saves their memories;
   `py manage.py checkout --by ChatGPT` does the same without stopping the runner.

A check-in is a promise to actually manage. The manager reads `py manage.py status` (and
`status --bot <Name>`) now and then, and steers a character that is stuck, bored, in
danger or doing something no player would: `py manage.py tell Bot3Cleric prefer_spot
spot=garner:bubbleclam:2 --by ChatGPT --reason "the Snails are crowded"`, then
`py manage.py acks Bot3Cleric` to see whether she took it. Characters weigh a suggestion
with their own reasons, and survival always comes first.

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

- `manager.json`: the current check-in (who manages, until when). `manage.py` writes it.

With `[manager] ollama_url` set, the Llama model on ai01 reads each character's state every
`plan_minutes` and makes the same kind of suggestions, through the same checks. It does not
yet check in by itself, so until it does, Claude or ChatGPT holds the check-in.

### Retired: the leader/follow party runner

`run_party.py` used to log in a fixed party where four bots followed a leader. It had no AI
managing anyone, so under Rule 0 it no longer runs (it only prints the rule). Its login
helpers stay in the file because `run_world.py` uses them. `party*.toml` files on the
server machine can be deleted; `make_bot_accounts.py` reads `world.toml` too.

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

The optional Llama manager also gets a short class/map guide context from
[`topbots/game_knowledge.py`](topbots/game_knowledge.py). The cited research notes are in
[`knowledge/GAME-REFERENCE.md`](knowledge/GAME-REFERENCE.md). Live server area data and the
owner's progression plan take priority over external guides. The guide context does not
spend stat points; `topbots/live_progress.py` handles live bot stats with class-specific
damage, tank, and hybrid variants. It uses ACC/SPR game-facing names (the protocol aliases
are `dex`/`sta`), and does not allocate Luck.

## Files, in reading order

| File | What it is |
|---|---|
| `topbots/catalog.py` | What the bots know about the game: classes, skills, items, monsters, places, quests. Says which parts are real and which are made up. |
| `topbots/game_knowledge.py`, `knowledge/GAME-REFERENCE.md` | Curated, sourced class-build and map guidance for the optional manager AI. Server tables and owner progression rules take priority. |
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


