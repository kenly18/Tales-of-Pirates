# Bot system

This repository contains an offline Tales of Pirates simulator and a source-specific Mothanna DX9 live character system. The simulator uses Python 3.11+ standard library; the live GateServer adapter also needs the optional dependency in `requirements-live.txt`.

The approved live runner is `run_world.py`: each character has its own local-model AI planner, one-second mind, memory, and goals. The AI supervisor checks the world through a lease and intervenes only when needed. The owner’s Rule 0 prohibits live play without AI management. On 2026-11-30, all 20 configured test characters logged out cleanly and logged back in without a 1104 refusal. That run confirms session cleanup and relogin; it does not certify every behavior, map transition, shop, party scenario, or the local-model AI.

Use [`INDEX.md`](INDEX.md) to find the right guide, code area, tests, and current evidence. [`COORDINATION.md`](../COORDINATION.md) records active work ownership.

## Run it

From this folder, on your laptop or on ai01:

```
python3 run_sim.py                       # one hour of game time, rules only: takes seconds
python3 run_sim.py --minutes 180 --seed 4
python3 run_sim.py --verbose             # also every decision: where each bot goes, and why
python3 -m unittest discover -s tests    # the tests
```

### Legacy direct protocol tool

`run_live.py` is retained for explicit protocol diagnostics. It is not the managed bot world and must not be used to run live bot characters under Rule 0. Keep live character sessions on `run_world.py` with an active AI-manager lease. Offline adapter behavior is covered by the mock GateServer tests; the live session evidence is recorded in [`LIVE-TEST-LOG.md`](LIVE-TEST-LOG.md).

### A world of characters with their own minds (the way forward)

`run_world.py` replaces the fixed leader-and-followers party (see `AGENCY-PLAN.md`). Every
character in `world.toml` has its own personality (achiever, socializer or explorer,
careful or bold), memory, career, and local-model AI. Its fast mind re-evaluates every
second, while its own Ollama advisor asynchronously proposes a new plan about once a
minute using live server data and curated guides. It decides for itself what to do: hunt where it
likes, rest, retreat when hurt, go to town, explore, or hang around. Characters that want
company say "lfg" and invite people who fit; each one accepts or turns an invite down by
its own mind. A party agrees on where to hunt by everyone's vote (safe for its weakest
member), members cover whoever is attacked and don't steal other players' monsters, and
each leaves when it has had enough. Nobody is told who leads.

**Rule 0 (owner, 2026-11-30): a character without active AI management does not run.**
The world lets characters play only while a supervisor AI holds an active check-in and
the configured per-character Ollama model is ready. The live runner refuses to start
when the model is disabled or missing. With no supervisor check-in, or when one runs out,
every character says goodbye and logs off.

On the server machine, from `bots\`:

1. Copy `world.example.toml` to `world.toml` and set `resource_dir`.
2. Double-click **`Start-World.bat`** (it reads `bot-accounts.toml` if present), or run
   `py run_world.py world.toml --secrets bot-accounts.toml`.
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

The local model must be available at [manager] ollama_url, and its exact name must match
model. plan_seconds controls each character's asynchronous strategy review (60 seconds by
default); meaningful level, class, map, party or learned-skill changes can request a fresh
review sooner. think_every_seconds controls its fast one-second mind. The runner spreads
initial plans across the interval, shows each bot's AI state and last suggestion in
`manage.py status`, and logs out if any online character receives no first model response
within five minutes or goes without its own response for three planning intervals.
ChatGPT or Claude supervises and holds the check-in; each character AI makes that
character's strategic choices, while its fast mind and body handle immediate play.

#### What a character knows and where it is going

`run_world.py` loads this server's own game data (`topbots/knowledge.py`): skills and
their rules, the 72 skill books, the newbie chests, the class quests and the NPCs. With it:

- **First minute, and after every level-up**, between fights, a character opens its newbie
  chests and reads every skill book it can learn. The Lv 5 Newbie Chest holds the Newbie
  Strike book, so Newbie Strike gets learned and used in fights.
- **Every character has a career**: a class chosen by its personality among the ones its
  body type may take, and the steps to get there and beyond (chests, class quest, skill
  books, level phases, second class). `py manage.py career <Name>` shows it; struggles
  (blocked steps, slow levelling, dying a lot) go to its log.
- **`py manage.py report --hours 2`** shows, per character: time hunting/resting, party
  share, spots, deaths per hour, levels, skills learned and struggles. Use it to see whether
  a change made them play more like people.

Class quests aren't automated yet, so a Newbie's career shows the promotion step as
*blocked* from level 9 (AGENCY-PLAN.md section 7).

### Retired: the leader/follow party runner

`run_party.py` used to log in a fixed party where four bots followed a leader. It had no AI
managing anyone, so under Rule 0 it no longer runs (it only prints the rule). `Start-Bots.bat`
is retired too and only prints Rule 0. The login helpers remain because `run_world.py` uses
them. `party*.toml` files on the server machine can be deleted; `make_bot_accounts.py` reads
`world.toml` too.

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

## Navigation

The categorized file map lives in [`INDEX.md`](INDEX.md). This page stays focused on setup, Rule 0 operations, and simulation examples.

## Try these

Change `bots.toml` (copy it from `bots.example.toml`), run, compare:

1. Set every bot's sociability to 0.1. Who still changes class, and how fast?
2. Give Fathom loyalty 0.9. It joins you; does your party level faster?
3. Set `alt = false` on half the bots. What happens to stall prices and their gold?
4. Make one Cleric very cautious (1.0) and one reckless (0.0). Compare deaths and potions.
5. On ai01, run with `--brain ollama --verbose` and read where the AI sends parties.

## Live verification limits

The 2026-11-30 live check verified that all 20 test characters could log out cleanly and relog without error 1104. Low HP at login remains open; Newbie Strike book learning/use and longer GateServer log-rate monitoring also need follow-up. Map travel, shops, and long-session party behavior should be treated as unverified unless a dated entry in [`LIVE-TEST-LOG.md`](LIVE-TEST-LOG.md) says otherwise. Capability boundaries are in [`LIVE-ADAPTER-STATUS.md`](LIVE-ADAPTER-STATUS.md).


