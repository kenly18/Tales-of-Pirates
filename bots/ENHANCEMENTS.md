# Bot enhancement backlog: making the bots play like people

**Started:** 2026-11-29 by Claude, from research and the pinned Mothanna source.
**For:** the owner, Claude and ChatGPT. Anyone may take an item: claim it in
[`../COORDINATION.md`](../COORDINATION.md) under **In progress** using its ID (for
example `B1 reaction times`), push the claim first, and mark the item *done* here, with
the commit, when it lands. Add new ideas at the end of the right section with the next
free ID.

**The goal:** bots that the owner could mistake for real players, not bots that play
optimally. Everything here stays on the owner's private server, with ordinary (GM level
0) accounts.

Each item says **why** (research or game rule), **how** (the packets, tables or code to
use; every packet is quoted from the pinned source before code depends on it), a size
(**S** under a day, **M** a few days, **L** a week or more) and what it needs first.

---

## 1. What the research says "natural" means

These principles decide between designs when items conflict.

1. **Believable beats optimal.** In the 2012 BotPrize, a Turing test for game bots, the
   winners were judged *more* human than about half the human players. One winner
   replayed recorded human movement to navigate and to get unstuck, and copied human
   quirks such as chasing a grudge target "even when it's not in their interests".
2. **Bots are spotted by how they live, not by single actions.** A study of an
   NCSoft MMORPG's banned accounts found bots play up to 24 hours straight while humans
   rarely play during working hours; bots focus on profit, sit to recover more often,
   stay in parties far longer (80% over 4 h 10 min against 80% of humans under
   2 h 20 min), mostly befriend other bots, and spread their time over far fewer kinds
   of activity (interaction entropy 0.43 against 0.84 for humans). A classifier on 62
   such features caught banned bots with 96% accuracy. **Our bots should score like
   humans on those same measures.**
3. **Imperfection, idle play and limits.** A 2025 survey of human-like agents lists the
   giveaways: superhuman reactions, no idle or playful actions, using hidden
   information too well, repeating the same patterns or mistakes, and weak social
   norms. It recommends realistic reaction, attention and memory limits, controlled
   unpredictability, non-goal behaviour such as roaming, a hybrid of utility-based
   choices and search, and using a bot-vs-human classifier as an automatic quality
   check.
4. **Memory, reflection and plans make characters consistent.** Stanford's
   "Generative Agents" (25 LLM-driven characters in a small town) store everything they
   observe, reflect on it, and plan their day; removing any of observation, planning or
   reflection made them less believable.
5. **Curricula and skill libraries.** Voyager (an LLM agent in Minecraft) proposes its
   own next goals, keeps a library of verified routines, and checks its own results —
   a pattern that fits "think about what a regular player would do next".
6. **Players differ by motivation.** Nick Yee's survey of 3,000 MMORPG players found
   three nearly independent drives — achievement (advancement, mechanics, competition),
   social (socializing, relationships, teamwork) and immersion (discovery, role-play,
   customization, escapism). A population of bots should mix them.
7. **Timing has a shape.** Human reaction times are usually modelled with an
   ex-Gaussian distribution (a normal part plus an exponential tail), not a fixed delay;
   play sessions are long-tailed (one game trace fitted a Weibull with shape 0.5), and
   populations follow a prime-time daily cycle.
8. **Norms matter.** MMO communities police kill-stealing ("the mob belongs to whoever
   hit it first") and ninja-looting; bots that break these read as bots or as griefers.

Sources are listed at the end.

## 2. Where we are (2026-11-29)

- **Simulator** (`topbots/sim.py`, `player.py`, `society.py`, `market.py`, `brain.py`):
  personalities, needs, spot memory, class changes, parties, appraisal, alt stalls,
  market prices, AI advice. All of it runs on invented world data.
- **Live** (`adapter_top.py`, `live_party.py`, `live_items.py`, `live_kit.py`,
  `live_catalog.py`): login, see, move (terrain-aware, smoothed paths), attack, skills
  (heal, buff, debuff, damage),
  potions, party invite/accept/follow/assist, party HP, loot with the server's refusals,
  the bag, item verdicts (logged only). Tested against `tests/mock_gate.py`; not yet run
  on the real server.
- **Data**: `ItemInfo.txt`, `skillinfo.txt`, `CharacterInfo.txt`, spawn scripts,
  per-map NPC placement tables and `variable.lua` are read; `live_catalog.py` exposes
  source-backed maps/spots/NPCs to the adapter, and `tools/drop_audit.py` audits drops.

## 3. The backlog

### A. Foundations the rest depends on

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| A1 | **Terrain reader — done** (`c8a81b5`) | Straight-line moves walk into walls and water; nothing natural is possible without knowing the ground. | Implemented `topbots/terrain.py`: reads Mothanna `<map>/<map>.blk` obstacles and `.atr` attribute/island records, exposes `walkable(x, y)`, `area(x, y)`, and `area_info(x, y)`; live `move_to()` rejects blocked/out-of-bounds targets. Synthetic and pinned-Garner format tests pass. | M | — |
| A2 | **Pathfinding with human-looking paths — core implemented** (`8d3382e`, `32d9fa3`) | Optimal A* paths are piecewise-straight with sharp turns, which reads as robotic; believable movement uses smoothed, slightly imperfect routes. | Implemented bounded A* on the block grid, land/bridge-aware traversal, no diagonal corner cuts, string-pulling and collision-checked quadratic corner rounding. Live packets stay within the source's 32-point limit and fail closed without a safe route. Follow-up: add POI detours and target stopping distance once route intent/catalog data exists; neither is guessed yet. | M | A1 |
| A3 | **Live world catalog — core implemented** (`a7410e5`) | The simulator's maps, monsters and items are invented. | `topbots/live_catalog.py` reads mapinfo, CharacterInfo, ItemInfo, skillinfo, map `*monster_conf.lua` static `CreateCha` calls, and map `*npc.txt` placement records (NPC Lua files define behavior, not locations). It clusters ordinary monsters by map, ID/level and proximity, exposes the existing `MonsterType` and area tuple shapes without replacing simulator globals, and reuses the loaded live item/skill tables. The adapter loads it from `--resource-dir`; dynamic Lua-generated spawns and autonomous goal selection are not implemented. | M | — |
| A4 | **Travel between maps and towns** | Players walk, take teleporters and sail; bots currently can't leave a map. | Implemented visible-NPC talk/menu selection from `CMD_CM_REQUESTTALK`/`CMD_CM_TALKPAGE` (301/302), map-entry refresh, and Old Ticket return-to-spawn (ItemInfo ID 3141, type 36). Menu options are server-provided; autonomous multi-hop routing, sailing and real-server verification remain open. | M | A3 |
| A5 | **Supervisor and reconnect** | Real players drop and come back; a dropped bot should not stay gone or crash the party. | Implemented in `run_party.py`: retain prompted credentials in process memory only, reconnect serially with capped exponential backoff and five bounded attempts, then rebuild party state and re-invite/rejoin. `MaxIpLogin` is respected; no live reconnect has been performed. | S | — |
| A6 | **Stuck detection — refusal recovery implemented** | The BotPrize winner gave getting unstuck the highest priority and used human traces for it. | Implemented bounded 2/4/8/16/30-second backoff only for server-reported move refusals (`FAILEDACTION` reasons “bad path” or “can't move”), then re-issue the normal movement request through A2 pathfinding. Position-based stuck detection, random recovery steps, and human traces (H2) remain open because the move notification does not provide authoritative progress. No real-server recovery was performed. | S | A2 |

### B. Human timing and imperfection

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| B1 | **Reaction times — implemented** | Fixed 0.25 s ticks and instant responses are the clearest bot tell. | Each live decision is gated by a per-bot ex-Gaussian delay (μ 300 ms, σ 50 ms, τ 150 ms), capped at 5 s; recent movement/combat stretches the delay. Chat reactions are not implemented because live chat parsing is not wired into the party controller. | S | — |
| B2 | **Attention and perception — partial** | Using information a player couldn't notice reads as cheating. | Combat, follow and loot decisions are limited to server-visible entities within a configurable 1,200-unit perception radius. Newly seen drops are noticed after a randomized 0.5–2 s. Hidden party status and player/boss curiosity are not synthesized. | S | B1 |
| B3 | **Small, varied mistakes — safe subset implemented** | Perfect play repeated identically is easy to spot; mistakes must vary and not repeat. | At a 3% default chance, choose the second-closest candidate only from the already-visible, alive, level-eligible monsters; the same monster type is not selected for successive mistakes. No deliberately late potions, overshoots, or wrong NPC actions are introduced. | S | B1 |
| B4 | **Mood — death caution implemented** | Frustration ("tilt") visibly changes how people play. | A death raises the HP floor by 10 percentage points, decaying over three minutes. Rare-drop excitement, chat, and early logout remain open because the live item table has no verified rarity field and the controller has no schedule system. | S | — |
| B5 | **Idle and playful actions — wave implemented** | Humans do things for fun; goal-only bots never do. | In idle periods, send a source-verified wave (`enumACTION_FACE` / `POSE_WAVE`) on a randomized 10–30 minute cadence. Sitting needs pose/height data not available to the adapter; wandering and stall inspection remain open. | S | A2 |
| B6 | **Grudges and curiosity — safe subset implemented** | BotPrize: people chase a specific enemy against their own interest. | Remember the last engaged monster type when a death is observed (a suspect, not a confirmed killer), then prioritize that type only when the character is stronger. Occasionally prefer a previously unseen monster type among otherwise eligible visible targets. Looking for players, bosses, or crowds remains open. | S | — |
| B7 | **No fixed rhythms — party timers jittered** | Equal intervals (every 3 s, every 15 s) show up in logs. | Decision cadence is randomized; invite, move, attack, loot, and revive intervals vary by ±15% per attempt. Source-defined consumable and skill cooldowns remain authoritative and are never shortened. | S | — |

### C. Sessions and a daily life

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| C1 | **Play schedules — runner implemented** | Bots play 24/7; humans play evenings and weekends, in long-tailed sessions. | `topbots/daily_life.PlaySchedule` provides evening, weekend and night-owl local-time windows, 90-minute to 5-hour long-tailed session bounds, and owner-pinned `always_on`. `run_party.py` refuses an initial login outside the window unless testing with `--minutes`. Re-login behavior remains bounded by A5. | S | A5 |
| C2 | **Arrivals, departures, AFK — bounded AFK implemented** | People say hi, go "brb", come back, say bye. | Party members take 5–20-minute AFK breaks on a randomized 30–90-minute cadence and temporarily pause actions. Login greetings, “brb”/“bye” chat, town-standing verification and logoff-at-bedtime decisions remain open until F1 and in-town state are verified. | S | C1, F1 |
| C3 | **Daily routines — bag check implemented** | A real session has errands: repair, restock, storage, stall. | The live party periodically checks bag capacity and, when full, calls the existing source-gated spawn return and pauses before unsupported restock/sell/storage actions. Potion and skill routines already come from A3/B1. Durability, NPC shops, storage and stall routines remain open under D4/E1/E2/E3. | M | E1, E2 |
| C4 | **Offline stalls — source only, not automated** | Alts that sit at a stall forever, online, are obvious. | The pinned client sends `CMD_CM_OFFLINE_MODE` 358 and the GameServer gate checks config `stall_offline`/`offline_stall`, alive state, savable position and boat state. No packet or stall setup is sent until E3 stall state and server configuration can be verified end to end. | S | E3 |
| C5 | **Anti-addiction awareness — deliberately no opt-in** | This build halves XP and drops after long play, but only for clients that opt in (`CMD_CM_ANTIINDULGENCE` sets the flag; `GetExpState` feeds `Check_Baoliao`). | Bots never send `CMD_CM_ANTIINDULGENCE`; C1 controls ordinary session length instead. No opt-in code is added unless the owner explicitly enables it. | S | — |

### D. Progress like a player

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| D1 | **Quests and class changes — log request only** | The simulator does class quests; live bots can't talk to NPCs yet. | A4 provides source-backed NPC/menu dialogue. The adapter can now request the mission log (`CMD_CM_MISLOG` 325). Mission selection, class-change quest state, `MISSION`/`MISSIONLIST`/`MISSIONTALK` parsing and script execution remain open until `MisScript/*.lua` and server replies are parsed safely. | L | A4 |
| D2 | **Stat and skill points — explicit packet support** | Players spend points by build; a bot's build is part of its personality. | Added explicit `upgrade_skill()` (`CMD_CM_SKILLUPGRADE` 11; learned skill and server-forced +1 only) and `reassign_stats()` (`CMD_CM_SYNATTR` 8; absolute STR/DEX/AGI/CON/STA/LUK values). Automatic personality/build spending is not performed and no stat-point balance is guessed. | M | — |
| D3 | **Gear upgrades — explicit equip support** | Keeping starter gear forever is a tell, and the live appraiser can't judge upgrades yet. | `equip(name)` now uses source ItemInfo and only sends `enumACTION_ITEM_USE` for weapon/armor when the item level is no more than the character level. There is no automatic replacement or class-limit comparison yet; the live appraiser's `later` gear verdict remains open. | M | — |
| D4 | **Repair, forging, gems — repair packet only** | Gear upkeep and upgrades are a big part of real play. | Added explicit repair-ask support (`CMD_CM_ITEM_REPAIR_ASK` 23). Forge groups, confirmation packets (`25/26/335`) and gem rules remain open until `DROPS-GEMS-AND-RATES.md` and server forge replies are modeled safely. | M | E1 |
| D5 | **Life skills — packet API only** | Fishing, salvage, woodcutting and mining make a world feel lived in. | Added life-skill ASK/answer packet methods for types 0–3 (`CMD_CM_LIFESKILL_ASK/ASR` 81/80) with NPC and bag-grid payloads. Target-node discovery and action loops remain open under A3 until skill-node behavior is parsed and safety-tested. | M | A3 |
| D6 | **Ships and sailing — launch packet only** | Sailing is core to this game; bots never leave land. | Added `select_boat(npc_id,index)` (`CMD_CM_BOAT_LUANCH` 341). Boat creation/select/list packets and sea route planning remain open until ship deed, berth and `.atr` state are modeled safely. | L | A1, A4 |
| D7 | **Mazes and events — no automation** | Forsaken City, Dark Swamp and Demonic World runs are social highlights. | Entry scripts, schedules, party entry and chest rules are not yet parsed into live state. No maze or event packet is sent; D1/D4/D6 dependencies remain open. | M | D1, A4 |
| D8 | **Fairy pets — targeted item-use support** | Collecting and feeding fairies is a visible, personal hobby. | Added `use_item_on_grid(item,target_grid)` because feeding uses the second grid field in `enumACTION_ITEM_USE`; `EudemonScript.lua` quest acquisition, fairy inventory and feeding-loop state remain open. | M | — |

### E. Economy

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| E1 | **NPC shops — bounded packet API** | Sell the appraiser's "sell" items, buy potions. | Added visible-NPC sale/buy methods using `CMD_CM_REQUESTTRADE` 308/`TRADEITEM` 309 and ItemInfo prices. Automatic restock/sell loops remain open until trade reply data and bag-index state are parsed. | M | A4 |
| E2 | **Storage — no live automation yet** | "store" verdicts need the bank. | Bank open/close and move packets were not guessed. The appraiser may continue to return `store`, but no live bank transaction is sent. | M | A4 |
| E3 | **Real stalls — bounded packet API** | The simulator's market moves to the live game. | Added stall open/buy/close/search and all-data packet methods (`330`–`333`, `87`) plus source bounds. Market listing setup and stall-sales replies remain open until bag/grid reply formats are verified. | L | E2 |
| E4 | **Trading with you — explicit owner safety remains open** | Swapping items with the owner is what friends do. | Added character-trade request/accept/reject/cancel envelopes (`312`–`315`). Owner allowlisting and item/money validate packets remain open; no trade with strangers is accepted. | M | — |
| E5 | **Economic memory — local history added** | Players remember prices and grumble about them. | Added bounded memory-stream and stall-search hooks. The existing simulator `Market` remains separate; live stall price replies are not persisted until E3 reply packets are modeled. | S | E3, F1 |

### F. Social life

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| F1 | **Chat with a persona and memory — bounded foundation** | Generative Agents: memory, reflection and plans make characters consistent. | Existing `brain.py` validates AI plans/chat; live chat now supports local, world, trade, party, guild and whisper channels. `social_life.MemoryStream` stores bounded recent events, not hidden facts. G1 personality wiring remains open. | L | G3 |
| F2 | **Typing like a person — bounded line typing** | Instant, perfect sentences read as a bot. | Live `say`/`whisper` trims and caps text and existing persona timing applies. Typo/correction simulation, no-answer behavior and chat length pacing remain open. | S | F1 |
| F3 | **Friends — packet APIs** | Bots that only befriend bots are a known tell. | Added source-bounded friend invite/accept/refuse/delete commands (`6011`–`6014`) and bounded memory. Automatic selection of human friends and greetings remain open. | S | — |
| F4 | **Guild — no live automation yet** | Guilds are where MMO social life happens. | Guild chat sends through the source channel 6405, but guild create/rank/bank packets are not guessed. No bot guild is created automatically. | M | F1 |
| F5 | **Mentors and apprentices — no live automation yet** | Higher-level bots helping new characters is natural and useful. | Master/apprentice packet constants remain undocumented until their payloads and state replies are modeled; no mentor action is sent. | S | F3 |
| F6 | **Human-like parties — duration limit** | Bot parties last hours; human ones usually under about two. | Parties start a randomized 30–120-minute goal timer and can leave by the existing party protocol at goal completion. Looking-for-group chat and owner/human invitation preference remain open. | S | F1 |
| F7 | **Etiquette — kill-steal avoidance** | Kill-stealing and ninja-looting are the classic norm violations. | Live hunting excludes monsters whose current target is another visible player. Loot owner/protection remains handled by the source bag protocol and refusal rules. Ninja trade is not accepted by the owner allowlist (open). | S | — |
| F8 | **Listening to the owner — rule parser** | The owner should be able to talk to bots like friends. | Added owner-only parsing for follow me, go sell/restock, come to <town>, hold/stay, and what is your plan. The live chat source is read only; AI free-text owner replies remain under F1. | M | F1 |
| F9 | **Variety of activity — activity telemetry** | Bots' interaction entropy was about half of humans'. | Added `ActivityTracker` percentages and memory, with live leader/follower/hunt/follow/idle hooks. Nudge planning and quest/trade/chat/craft sampling remain open under I1. | S | I1 |

### G. Personalities and minds

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| G1 | **Motivation profiles** | Yee's three drives are independent, so mixes should vary. | Replace ad-hoc traits with achievement (advancement, mechanics, competition), social (socializing, relationships, teamwork) and immersion (discovery, role-play, customization, escapism) weights per bot; keep caution and greed as play-style modifiers. | S | — |
| G2 | **Styles that follow from motivation** | Explorers roam, socializers chat, achievers grind and optimize. | The planner weighs activities by motivation: discovery → new maps and sightseeing; customization → apparel from the Argent vendors, hair (`CMD_CM_UPDATEHAIR` 20); competition → arena and rank. | M | G1 |
| G3 | **Memory and reflection** | The memory, reflection and planning loop is what made Generative Agents believable. | A memory stream per bot (events with importance), a nightly reflection ("I keep dying to X", "Ayla always helps me"), opinions about players and places. Persist to disk. | M | — |
| G4 | **Daily plans** | Plans give sessions shape: "today: finish the Cleric quest, then sell". | At login, plan the session (rules first; the AI may suggest, always validated); revise when something happens. | M | G3, D1 |
| G5 | **Own goals and a routine library** | Voyager-style: propose the next goal, keep verified routines, check results. | Goals from the bot's state ("no Cleric yet", "bag full of fangs"); routines (sell run, maze run, fishing hour) stored once they work in the live game; self-check against the outcome. | L | G4 |

### H. Learning from the owner's own play

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| H1 | **Record human play** | Imitation from human data gives the most human-looking behaviour; the BotPrize winner used recorded human traces. | Record the owner's sessions from the server side (the GameServer's per-character action logs, or a recording proxy in front of the GateServer for the owner's own account). Keep moves, targets, timings and chat timing, no passwords. | M | — |
| H2 | **Replay human traces** | Movement and "getting unstuck" looked most human when copied from people. | Index recorded paths by place; when a bot walks the same area, follow a nearby human path with small changes. | M | H1, A2 |
| H3 | **Fit timing to the owner** | Reaction, potion and chat delays tuned to real data. | Fit B1's distributions to the recordings. | S | H1, B1 |

### I. Measuring how natural they are

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| I1 | **A bot-likeness score** | The 2025 survey recommends a bot-vs-human classifier as automatic quality assurance. | From server logs, compute the features the NCSoft study used: hours played and time of day, items gathered per day, share of profit actions, sitting frequency, party durations, friend and party network shape, activity entropy. Compare each bot with the owner. | M | — |
| I2 | **Weekly report** | Track progress, not hunches. | A table per bot: score, the most bot-like feature, what changed. Push to the repo or the homelab dashboard. | S | I1 |
| I3 | **Blind review by the owner** | The real test. | The owner watches two characters for ten minutes, one bot and one played by a friend or a replay, and guesses. | S | — |

### J. Safety and fair play

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| J1 | **Never solve the picture check** | The build has a picture-answer anti-bot check (`CCharacter::CheatRun`, `CMD_MC_CHEAT_CHECK`); it is **commented out** in `CharacterRun.cpp` and its picture set is not loaded. | If it is ever enabled, exempt bot accounts on the server (the owner's call); bots must never try to solve it. | S | — |
| J2 | **Ground rules** | Bots exist to make the world fun for the owner. | No PK against the owner unless asked; no scams; no world-chat spam; trades only with the owner or party; obey the owner's "stop" at once. | S | — |
| J3 | **Server limits** | The GateServer counts commands per second and drops floods. | Central rate limiter per connection, under `CheckWaring`/`CheckError`; stay under `MaxIpLogin`. | S | A5 |
| J4 | **Kill switch and visibility** | The owner must be able to see and stop everything. | One command or file stops all bots; a status page lists each bot's goal, mood and last 10 decisions. | S | A5 |

### K. Engineering

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| K1 | **Shared brain for sim and live** | Two copies of the decision logic drift apart. | Make `player.Player` drive a `TopConnection` through `GameConnection`; the simulator becomes the fast test bed for live behaviour. | L | A3 |
| K2 | **Mock server grows with every packet** | Every live feature so far was tested against `tests/mock_gate.py` before the real server. | Each new packet gets a mock rule and a test, including the server's quirks. | ongoing | — |
| K3 | **Metrics** | Long runs need numbers. | Per-bot counters (kills, deaths, gold/hour, party time, chat lines) exported for the homelab monitoring. | S | — |
| K4 | **Server-side helpers (patches)** | Some things are better fixed on the server. | Candidates: per-character consumable throttle (today one `static` for the whole server in `Cmd_UseExpendItem`); a script hook for monster gold scaled by level. Register patch numbers in `COORDINATION.md`. | S each | — |

### L. Logs and the Llama manager (ai01)

The owner's plan: the bots will eventually be managed by the Llama server (ai01). It
reviews every bot's logs for errors and input delays, and the logs are uploaded to
GitHub so the owner, Claude and ChatGPT can all keep reviewing them. These items make
that possible and keep it safe. The rule from the simulator still holds: **the AI
reviews and proposes; it never moves, fights or trades by itself**, and its proposals
are checked before they change anything.

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| L1 | **One structured log format** | A reviewer (AI or person) needs the same fields from every bot. | JSON Lines, one event per line, with a `schema` version: UTC time, bot, session, map, position, event type (`decision`, `action`, `server_reply`, `refusal`, `protocol_error`, `chat`, `party`, `loot`, `death`, `login`, `logout`), and the reason for each decision ("heal Ayla: 38% HP"). Written by the adapter and the party code; no `print` parsing. | S | — |
| L2 | **Input-delay telemetry** | "Input delay" has two causes that must not be confused: delay the bot *chose* (B1 reaction time) and delay it *suffered*. | Per action, log `decided_at`, the intended human delay, `sent_at`, and when the server answered (`MC_NOTIACTION` for the bot's own action, an attribute sync, or a refusal). Also log ping RTT (`CMD_MC_PING`), decision-loop lag (tick overruns), and send-queue depth. Then `sent − decided − intended` is real lag, and `answered − sent` is network plus server. | S | L1 |
| L3 | **Server-side logs** | Some errors only show on the server (refused packets, WPE or DDoS kicks, Lua errors). | Collect selected GameServer/GateServer log lines for bot characters: disconnect reasons, `WPE detected`, `ddos suspected`, `lua_err`, skill and item refusals. Map them to the same event types. | M | L1 |
| L4 | **Redaction before anything leaves the lab** | Logs uploaded to GitHub must not carry secrets or private data. | Passwords are never logged (they are prompt-only today). Drop IP addresses and MACs, replace account names with bot names, keep the owner's own chat out unless the owner turns it on. A redaction check (like `tools/check_repo.py`) fails the upload if anything slips through. | S | L1 |
| L5 | **Upload pipeline and a separate logs repository** | GitHub blocks files over 100 MiB and recommends small repositories; raw logs from 10+ bots grow every day and would bloat this code repository. | A private `Tales-of-Pirates-logs` repository (or similar): a nightly job on the lab side rotates logs, writes a **daily rollup** per bot (errors, refusals, deaths, p50/p95 delays, activity mix), and commits the rollups plus compressed raw shards kept under a set size (for example 20 MB each) and a retention window (for example 30 days). Large archives go to GitHub Releases or lab storage, not into git history. | M | L1, L4 |
| L6 | **The Llama reviewer on ai01** | The owner's goal: constant review across all bots. | Reads each day's rollups (not raw logs first: they won't fit a context window), compares with previous days, and writes a dated review note to the logs repository: new errors, rising delays per bot or per action, stuck or looping bots, unusual deaths, bot-like patterns (I1). It links to the raw lines it bases each claim on, so people can check it. | M | L5 |
| L7 | **Proposals, not changes** | An AI that edits running bots can break them quietly. | The reviewer proposes fixes as a file in the logs repository (a settings change, a backlog item, a suspected bug with evidence). The owner, Claude or ChatGPT reviews and applies them through the normal coordination rules; the GitHub checks run first. Later, low-risk tuning (for example a potion threshold within a fixed range) can be auto-applied, with a log entry and an easy rollback. | S | L6 |
| L8 | **Checks on the logs repository** | The same safety net as the code repository. | A GitHub Action on the logs repository validates the schema, re-runs the redaction check, and enforces file-size and retention limits. | S | L5 |
| L9 | **Alerts** | Some problems shouldn't wait for the nightly review. | The supervisor (A5) raises an immediate alert to the owner for bursts of disconnects, protocol errors, or a bot stuck for minutes; the nightly review covers the rest. | S | A5, L1 |

## 4. A sensible order

0. **Logs first** (everything else is easier to debug and review with them): L1, L2, L4.
1. **Move and look natural:** A1, A2, A5, A6, B1, B7, J2, J3, J4.
2. **A day in the life:** C1, C2, A3, A4, E1, E2, C3, B5.
3. **Grow up:** D3, D2, D1, D4.
4. **Be social:** F7, F6, F3, G1, F1, F2, F8, G3.
5. **Measure and learn:** I1, I2, H1, H2, H3, F9, and the Llama manager: L3, L5, L6, L7, L8, L9.
6. **The rest of the world:** E3, C4, D5, D6, D7, D8, F4, F5, G4, G5, K1.

## 5. Sources

Research:
- Hingston, "A Turing Test for Computer Game Bots", IEEE TCIAIG 2009 — the BotPrize.
- University of Texas news, 2012: UT^2 and MirrorBot judged more human than half the humans; human grudges — https://www.utexas.edu/news/2012/09/26/artificially-intelligent-game-bots-pass-the-turing-test-on-turing%E2%80%99s-centenary/
- Schrum, Karpov, Miikkulainen, "UT^2: Human-like Behavior via Neuroevolution of Combat Behavior and Replay of Human Traces" — https://nn.cs.utexas.edu/downloads/papers/schrum.cig11competition.pdf ; BotPrize 2012 poster — https://people.southwestern.edu/~schrum2/AAAI-BotPrizePoster.pdf
- Kang, Jeong, Mohaisen, Kim, "Multimodal Game Bot Detection using User Behavioral Characteristics", SpringerPlus 2016 — https://arxiv.org/abs/1606.01426
- Świechowski, Ślęzak, "The Many Challenges of Human-Like Agents in Virtual Game Environments", 2025 — https://arxiv.org/abs/2505.20011
- Park et al., "Generative Agents: Interactive Simulacra of Human Behavior", UIST 2023 — https://arxiv.org/abs/2304.03442
- Wang et al., "Voyager: An Open-Ended Embodied Agent with Large Language Models", 2023 — https://arxiv.org/abs/2305.16291
- Yee, "Motivations for Play in Online Games", CyberPsychology & Behavior 2006 — https://dl.digra.org/index.php/dl/article/view/239
- Reaction-time distributions (ex-Gaussian): ExGUtils paper — https://pmc.ncbi.nlm.nih.gov/articles/PMC5939052
- Session lengths: Chambers et al., IMC 2005 (Weibull fit) — https://www.usenix.org/legacy/event/imc05/tech/full_papers/chambers/chambers_html/node5.html ; Pittman & GauthierDickey on MMO populations — https://www.cs.du.edu/~chrisg/publications/pittman-mmm10.pdf
- Norms: Achterbosch et al., "Ganking, corpse camping and ninja looting…", 2013; social norms in Everquest — https://dl.digra.org/index.php/dl/article/download/212/212
- Believable movement: Recast/A* with smoothing — https://arxiv.org/html/2602.04130v1
- Imitation learning for human-like play — https://arxiv.org/abs/2501.00078
- GitHub size limits (100 MiB per file; keep repositories small; large files via LFS or Releases) — https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github

Game source (pinned Mothanna 35d9e8f): `Libraries/common/include/NetCommand.h` (all
command numbers above), `CompCommand.h`, `SkillRecord.h`; GameServer `CharacterPrl.cpp`,
`CharacterCmd.cpp`, `CharacterRun.cpp` (`CheatRun`), `GameAppNet.cpp` (anti-addiction),
`MapRes.cpp`; GateServer `ToClient.cpp`; `Libraries/Util/include/util2.h` (blocks); the
server resource tables and scripts.
