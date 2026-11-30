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

## 2. Where we are (2026-11-30)

- **Simulator** (`topbots/sim.py`, `player.py`, `society.py`, `market.py`, `brain.py`): personalities, needs, spot memory, class changes, parties, appraisal, alt stalls, market prices, and AI advice on invented world data.
- **Managed live world** (`run_world.py`, `live_character.py`, `mind.py`, `live_society.py`, `manager.py`): characters choose goals, hunt or rest, form and leave parties, and respond to validated manager intents. Rule 0 requires an active AI-manager lease for every live run.
- **Live session check (2026-11-30):** all 20 test characters logged out through the client logout command and then logged back in without error 1104 after the local server restart. This confirms the session cleanup and relogin path only; it was not a full verification of movement, party formation, travel, shops, or long-session behavior.
- **Open live observations:** several characters logged in at low HP and rested; learning and using the Newbie Strike book remains unverified. Claude's earlier GateServer log-growth report (755 MB in 40 minutes) was not reproduced by the brief follow-up; longer monitoring is still needed.
- **Source-backed data** (`live_catalog.py`): reads `ItemInfo.txt`, `skillinfo.txt`, `CharacterInfo.txt`, static spawn scripts, per-map NPC placement tables, and `variable.lua`; dynamic Lua spawns are not inferred.

[AGENCY-PLAN.md](AGENCY-PLAN.md) defines the one AI-player design: each character's AI chooses its own action; controller code safely executes it. The same character design can receive decisions from ChatGPT/Claude through the validated mailbox or an optional persistent local model. The remaining feature backlog continues below; current operations and file navigation are summarized in [README.md](README.md) and [INDEX.md](INDEX.md).

## 3. The backlog

### A. Foundations the rest depends on

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| A1 | **Terrain reader — done** (`c8a81b5`) | Straight-line moves walk into walls and water; nothing natural is possible without knowing the ground. | Implemented `topbots/terrain.py`: reads Mothanna `<map>/<map>.blk` obstacles and `.atr` attribute/island records, exposes `walkable(x, y)`, `area(x, y)`, and `area_info(x, y)`; live `move_to()` rejects blocked/out-of-bounds targets. Synthetic and pinned-Garner format tests pass. | M | — |
| A2 | **Pathfinding with human-looking paths — core implemented** (`8d3382e`, `32d9fa3`) | Optimal A* paths are piecewise-straight with sharp turns, which reads as robotic; believable movement uses smoothed, slightly imperfect routes. **Review (Claude, 2026-11-29):** routes are correct and now bounded (legs, 40k-cell budget); still the same optimal path for every bot, with invisible corner rounding — the human-looking part is open. See `A1-A6-REVIEW-2026-11-29.md`. | Implemented bounded A* on the block grid, land/bridge-aware traversal, no diagonal corner cuts, string-pulling and collision-checked quadratic corner rounding. Live packets stay within the source's 32-point limit and fail closed without a safe route. Follow-up: add POI detours and target stopping distance once route intent/catalog data exists; neither is guessed yet. | M | A1 |
| A3 | **Live world catalog — core implemented** (`a7410e5`) | The simulator's maps, monsters and items are invented. | `topbots/live_catalog.py` reads mapinfo, CharacterInfo, ItemInfo, skillinfo, map `*monster_conf.lua` static `CreateCha` calls, and map `*npc.txt` placement records (NPC Lua files define behavior, not locations). It clusters ordinary monsters by map, ID/level and proximity, exposes the existing `MonsterType` and area tuple shapes without replacing simulator globals, and reuses the loaded live item/skill tables. The adapter loads it from `--resource-dir`; dynamic Lua-generated spawns and autonomous goal selection are not implemented. | M | — |
| A4 | **Travel between maps and towns** | Players walk, take teleporters and sail; bots currently can't leave a map. **Review:** talk, menus and the Old Ticket verified; no travel planner yet. | Implemented visible-NPC talk/menu selection from `CMD_CM_REQUESTTALK`/`CMD_CM_TALKPAGE` (301/302), map-entry refresh, and Old Ticket return-to-spawn (ItemInfo ID 3141, type 36). Menu options are server-provided; autonomous multi-hop routing, sailing and real-server verification remain open. | M | A3 |
| A5 | **Supervisor and reconnect** | Real players drop and come back; a dropped bot should not stay gone or crash the party. **Review:** fixed so 'account still online' (1104–1106) is retried and only the failing bot stops. | Implemented in `run_party.py`: retain prompted credentials in process memory only, reconnect serially with capped exponential backoff and five bounded attempts, then rebuild party state and re-invite/rejoin. `MaxIpLogin` is respected; no live reconnect has been performed. | S | — |
| A6 | **Stuck detection — refusal recovery implemented** | The BotPrize winner gave getting unstuck the highest priority and used human traces for it. **Review:** also backs off on ACTFORBID now; real stuck detection (position unchanged, sea-edge stop) is open. | Implemented bounded 2/4/8/16/30-second backoff only for server-reported move refusals (`FAILEDACTION` reasons “bad path” or “can't move”), then re-issue the normal movement request through A2 pathfinding. Position-based stuck detection, random recovery steps, and human traces (H2) remain open because the move notification does not provide authoritative progress. No real-server recovery was performed. | S | A2 |

### B. Human timing and imperfection

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| B1 | **Reaction times — implemented, reviewed** | Fixed 0.25 s ticks and instant responses are the clearest bot tell. | Each live decision is gated by an ex-Gaussian delay, capped at 5 s; recent movement/combat stretches it. **Review (Claude, 2026-11-29):** Copilot's version gave every bot the same μ/τ, so all bots shared one timing fingerprint. Now each bot gets its own speed, stable across sessions and seeded from its name: μ ≈ 0.25–0.40 s, τ ≈ 0.10–0.30 s with the defaults (`per_bot_variation`). Chat reactions are still open (no live chat parsing). | S | — |
| B2 | **Attention and perception — implemented, reviewed** | Using information a player couldn't notice reads as cheating. | Decisions use only server-visible entities within a 1,200-unit perception radius; new drops are noticed after 0.5–2 s. **Review (Claude, 2026-11-29):** added the missing piece: a party member's HP drop is only "seen" 0.3–1.5 s later (`ally_notice_min/max`), for heals in both the support and attack paths, so healers no longer react on the same frame as the damage packet. Boss/player curiosity still open (B6). | S | B1 |
| B3 | **Small, varied mistakes — implemented, reviewed** | Perfect play repeated identically is easy to spot; mistakes must vary and not repeat. | 3% chance to pick the second-closest visible, eligible monster, never twice for the same type. **Review (Claude, 2026-11-29):** added the "late potion" half: each time a bot gets low, its HP/SP trigger moves by up to ±6 points (`KitSettings.potion_jitter_pct`), redrawn after every drink, so the drink point varies like a person's. Source cooldowns are unchanged. Overshoots and wrong NPC clicks stay out on purpose. | S | B1 |
| B4 | **Mood — implemented, reviewed** | Frustration ("tilt") visibly changes how people play. | A death raises the HP floor by 10 points, decaying over 3 min. **Review (Claude, 2026-11-29):** added tilt and excitement. Two deaths within 30 min (`tilt_deaths`, `tilt_window`) give a cry emote, an optional short local line and a 10–20 min break in town after reviving; it ends early if the bot is hit. A drop the appraiser values at 1,000+ (`excitement_worth`) gives a jump emote and maybe "nice drop", at most once per 10 min. Copilot was right that ItemInfo has no rarity field, so the appraiser's worth (shop price, ×2 for high-level gear) stands in for it. | S | — |
| B5 | **Idle and playful actions — implemented, reviewed** | Humans do things for fun; goal-only bots never do. | **Review (Claude, 2026-11-29):** verified in the pinned source: `enumACTION_FACE` carries `WriteShort(angle), WriteShort(pose)`, and `CharacterAction.h` marks poses 18–22 (wave, cry, jump, anger, dare) as universal. Copilot always sent angle 0, which snaps the character to face north for everyone watching. The adapter now tracks the real facing (login packet, then each walk, attack and cast, using the client's `FixAngle(180 - atan2(dx, dy))`), and `emote()` accepts the five universal poses. Idle emotes pick from wave/dare/jump. Sitting needs per-scene seat data, so it stays out (pose 16 is refused). Also fixed while testing: routes zig-zagged at both ends (start → its cell centre, last centre → exact target), which also left bots facing backwards; `TerrainMap._smooth` now drops skippable waypoints, with the same diagonal-corner check. | S | A2 |
| B6 | **Grudges and curiosity — safe subset implemented** | BotPrize: people chase a specific enemy against their own interest. | Remember the last engaged monster type when a death is observed (a suspect, not a confirmed killer), then prioritize that type only when the character is stronger. Occasionally prefer a previously unseen monster type among otherwise eligible visible targets. Looking for players, bosses, or crowds remains open. **Review (Claude, 2026-11-29):** checked; fine as is. The grudge is a suspect (the last monster type fought), not a confirmed killer, which is honest about what the client knows. | S | — |
| B7 | **No fixed rhythms — party timers jittered** | Equal intervals (every 3 s, every 15 s) show up in logs. | Decision cadence is randomized; invite, move, attack, loot, and revive intervals vary by ±15% per attempt. Source-defined consumable and skill cooldowns remain authoritative and are never shortened. **Review (Claude, 2026-11-29):** checked; fine. Timer jitter never shortens source cooldowns. | S | — |

### C. Sessions and a daily life

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| C1 | **Play schedules — implemented, reviewed** | Bots play 24/7; humans play evenings and weekends, in long-tailed sessions. | **Review (Claude, 2026-11-29):** Copilot's schedule had three problems: "evening" never played on weekends, every session had the same length (seeded by name only), and the whole party logged in at 18:00 sharp and out together. Rewritten (`topbots/daily_life.py`): each day is drawn from seed + date, so it varies but is reproducible. Evening players start 17:30–20:30 on weekdays and 11:00–21:00 on weekends, with about 15% of weekdays off. Night owls start 21:30–00:30 and sessions cross midnight. Lengths are lognormal (median about 110 min, longer on weekends) plus about 12% quick 15–40 min check-ins, bounded to 15 min–6 h, and some weekends have a second session. Party members join 0–45 min after the leader, about a third leave up to an hour early, about one night in ten they skip, and nobody plays while the leader is offline. `run_party.py` without `--minutes` now stays running and logs each bot in and out on that plan (the leader first, logins queued 1 s+ apart, a wave and "bye" before logging off). `--minutes` and `always_on` keep the old everyone-now test mode. | S | A5 |
| C2 | **Arrivals, departures, AFK — implemented, reviewed** | People say hi, go "brb", come back, say bye. | Party members take 5–20 min AFK breaks every 30–90 min. **Review (Claude, 2026-11-29):** Copilot's AFK could start mid-fight and blocked potions and healing. Now it only starts when safe (no fight for 20 s, HP ≥ 60%), otherwise it is put off 45–120 s, and it ends at once if the bot loses HP while away. Arrival wave plus an optional "hi", "brb"/"back" around AFK, and a wave plus "bye" before a scheduled logout. Lines are local say only, never world chat (`chat_lines` turns them off). Town-standing checks still wait on F1. | S | C1, F1 |
| C3 | **Daily routines — bag check fixed, reviewed** | A real session has errands: repair, restock, storage, stall. | **Review (Claude, 2026-11-29):** two bugs fixed. (1) An unknown bag (no ItemInfo.txt) reports 0 free slots and was treated as full, so the bot froze at once; now only a bag the server described (`bag_known`) can be full. (2) A full bag froze the bot (`routine_paused`) and used another Old Ticket every 5 min. Now it makes one trip to town per full-bag episode (after any fight), then keeps playing without looting until space frees up. Selling, storage, repair and stall still wait on D4/E1/E2/E3. | M | E1, E2 |
| C4 | **Offline stalls — source only, not automated** | Alts that sit at a stall forever, online, are obvious. | The pinned client sends `CMD_CM_OFFLINE_MODE` 358 and the GameServer gate checks config `stall_offline`/`offline_stall`, alive state, savable position and boat state. No packet or stall setup is sent until E3 stall state and server configuration can be verified end to end. **Review (Claude, 2026-11-29):** verified in the pinned source: GateServer `ToClient.cpp:532` forwards `CMD_CM_OFFLINE_MODE` (358) as `CMD_TM_OFFLINE_MODE` only while the player is Playing. The server side exists, but nothing is automated until E3 stalls work, which is the right call. | S | E3 |
| C5 | **Anti-addiction awareness — deliberately no opt-in** | This build halves XP and drops after long play, but only for clients that opt in (`CMD_CM_ANTIINDULGENCE` sets the flag; `GetExpState` feeds `Check_Baoliao`). | Bots never send `CMD_CM_ANTIINDULGENCE`; C1 controls ordinary session length instead. No opt-in code is added unless the owner explicitly enables it. **Review (Claude, 2026-11-29):** checked; agree. Bots never send `CMD_CM_ANTIINDULGENCE`, and C1's session lengths do the job instead. | S | — |

### D. Progress like a player

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| D1 | **Quests and class changes — log request only** | The simulator does class quests; live bots can't talk to NPCs yet. | A4 provides source-backed NPC/menu dialogue. The adapter can now request the mission log (`CMD_CM_MISLOG` 325). Mission selection, class-change quest state, `MISSION`/`MISSIONLIST`/`MISSIONTALK` parsing and script execution remain open until `MisScript/*.lua` and server replies are parsed safely. **Review (Claude, 2026-11-29):** checked against `CharacterPrl.cpp`: `CMD_CM_MISLOG` (325) takes no payload and the server answers with its mission list, which the adapter does not read yet. So this is a request with no reply handling, and "log request only" is accurate. Quest execution is still the real work. | L | A4 |
| D2 | **Stat and skill points — implemented, reviewed** | Players spend points by build; a bot's build is part of its personality. | **Review (Claude, 2026-11-29):** one packet bug fixed, and the spending added. `Cmd_ReassignAttr` treats each value as points to **add** (it sums them against ATTR_AP, then adds them to the base stat). Copilot sent absolute totals, so asking for STR 30 tried to spend 30 points. Now `add_stat_points()` sends deltas and refuses more than `stat_points()` (ATTR_AP 6). `upgrade_skill()` needs a skill point (ATTR_TP 7), because the server's `LearnSkill` spends one. New `topbots/live_progress.py` gives each bot a build seeded from its name within its class's common builds (Swordsman STR/CON, STR/AGI or CON/STR; Hunter DEX/AGI or DEX/CON; Herbalist and Explorer SPR/CON variants; 10% of bots also like LUK). Points wait 15 s–7 min, sometimes a few are saved, and they're spent in batches. Skill points go to learned skills with per-bot favourites (never the basic attack), and a skill the server won't raise is dropped. Nothing happens during a fight. Settings are under `[progress]`. | M | — |
| D3 | **Gear upgrades — implemented (level proxy), reviewed** | Keeping starter gear forever is a tell, and the live appraiser can't judge upgrades yet. | **Review (Claude, 2026-11-29):** `equip()` now checks body type, level and job exactly as `CCharacter::CanEquipItem` does (ItemInfo columns 23/24/25; `LiveItem.wearable_by`). Copilot checked level only, so class-locked gear was sent and refused, and its name lookup missed same-named items with other IDs. Using an equipment item does equip it (`Cmd_UseItem` → `Cmd_UseEquipItem` when `szAbleLink` is set). Worn gear is read from the login look packet. Look-change packets are not parsed, because their unchanged-slot encoding (one short) doesn't match the client reader (always short + long + short), so an equip is confirmed by the item leaving the bag. The live party puts on a bag item it can wear when its required level is higher than what's in that main slot (head, body, gloves, shoes, either hand), 5–60 s after it arrives. Required level stands in for "better" until gear stats are read. Rings and necklaces are left alone. | M | — |
| D4 | **Repair, forging, gems — repair packet only** | Gear upkeep and upgrades are a big part of real play. | Added explicit repair-ask support (`CMD_CM_ITEM_REPAIR_ASK` 23). Forge groups, confirmation packets (`25/26/335`) and gem rules remain open until `DROPS-GEMS-AND-RATES.md` and server forge replies are modeled safely. **Review (Claude, 2026-11-29):** `repair_ask` matches `CS_ItemRepairAsk`. Added `repair_answer()` (`CMD_CM_ITEM_REPAIR_ASR` 24), the confirmation the server waits for. Note that `Cmd_ItemRepairAsk` ignores the NPC ID in the packet: it uses the repairman set when a repair NPC's menu opened, and needs the bot within 600 units. So repair needs the NPC talk first. | M | E1 |
| D5 | **Life skills — packet API only** | Fishing, salvage, woodcutting and mining make a world feel lived in. | Added life-skill ASK/answer packet methods for types 0–3 (`CMD_CM_LIFESKILL_ASK/ASR` 81/80) with NPC and bag-grid payloads. Target-node discovery and action loops remain open under A3 until skill-node behavior is parsed and safety-tested. **Review (Claude, 2026-11-29):** fixed the packet. ASK (81) vs ASR (80) is the client's "confirm" flag, not whether an answer is given. The server reads exactly 6/4/6/6 grids for compose/break/found/cook (`g_sLiveSkillNeedItemNum`), and found and cook always carry one more short (the mini-game result). `life_skill_ask(type, npc, grids, extra, confirm)` now enforces all three. `life_skill_start` matches `CS_LifeSkill`. | M | A3 |
| D6 | **Ships and sailing — launch packet only** | Sailing is core to this game; bots never leave land. | Added `select_boat(npc_id,index)` (`CMD_CM_BOAT_LUANCH` 341). Boat creation/select/list packets and sea route planning remain open until ship deed, berth and `.atr` state are modeled safely. **Review (Claude, 2026-11-29):** `select_boat` matches `CS_SelectBoat`. The server only acts if the NPC passes `IsSailNpc` and no bank window is open, so it needs a sail NPC's menu first. Fine as a primitive. | L | A1, A4 |
| D7 | **Mazes and events — no automation** | Forsaken City, Dark Swamp and Demonic World runs are social highlights. | Entry scripts, schedules, party entry and chest rules are not yet parsed into live state. No maze or event packet is sent; D1/D4/D6 dependencies remain open. **Review (Claude, 2026-11-29):** agree; nothing to send yet. | M | D1, A4 |
| D8 | **Fairy pets — targeted item-use support** | Collecting and feeding fairies is a visible, personal hobby. | Added `use_item_on_grid(item,target_grid)` because feeding uses the second grid field in `enumACTION_ITEM_USE`; `EudemonScript.lua` quest acquisition, fairy inventory and feeding-loop state remain open. **Review (Claude, 2026-11-29):** checked: `enumACTION_ITEM_USE` reads (from grid, to grid) and passes the target grid to `Cmd_UseExpendItem`, so feeding by target grid is the right shape. Fine as a primitive. | M | — |

### E. Economy

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| E1 | **NPC shops** | Sell the appraiser's "sell" items, buy potions. | `CMD_CM_REQUESTTRADE` (308), `TRADEITEM` (309); prices from ItemInfo column 22. | M | A4 |
| E2 | **Storage** | "store" verdicts need the bank. | The bank NPC (`enumACTION_BANK` kitbag updates already arrive in `MC_NOTIACTION`); verify the open/close and move packets. | M | A4 |
| E3 | **Real stalls on alts** | The simulator's market moves to the live game. | `CMD_CM_STALL_OPEN` (331), `STALL_BUY` (332), `STALL_CLOSE` (333), `STALL_ALLDATA` (330), `STALLSEARCH` (87). Price logic from `market.py`. | L | E2 |
| E4 | **Trading with you** | Swapping items with the owner is what friends do. | `CMD_CM_CHARTRADE_*` (312–319). Trade only with the owner or party, never accept unbalanced trades from strangers. | M | — |
| E5 | **Economic memory** | Players remember prices and grumble about them. | Price history per item from stall searches; chat about bargains. | S | E3, F1 |

### F. Social life

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| F1 | **Chat with a persona and memory** | Generative Agents: memory, reflection and plans make characters consistent. | Each bot has a persona (from G1) and a memory stream (what it saw, who it met, what happened); ai01's model writes lines, checked by `brain.validate_plan`/`clean_line`. Channels: local (`CMD_CM_SAY`), world (`CP_SAY2ALL` 6402), trade (6401), party (6404), guild (6405), whisper (6403). | L | G3 |
| F2 | **Typing like a person** | Instant, perfect sentences read as a bot. | Delay proportional to length, lower case, short forms, the occasional typo and correction, sometimes no answer at all. Never spam world chat. | S | F1 |
| F3 | **Friends** | Bots that only befriend bots are a known tell. | `CP_FRND_INVITE/ACCEPT/DELETE` (6011–6014); befriend people they partied with often, including the owner; greet friends on login. | S | — |
| F4 | **Guild** | Guilds are where MMO social life happens. | `CMD_CM_GUILD_*` (401–413), guild chat (6405), guild bank (6414). A bot guild the owner can join, with a leader bot, ranks and a motto. | M | F1 |
| F5 | **Mentors and apprentices** | Higher-level bots helping new characters is natural and useful. | `CMD_CM_MASTER_INVITE` (71) and `PRENTICE_*` (74–76). | S | F3 |
| F6 | **Human-like parties** | Bot parties last hours; human ones usually under about two. | Parties form for a goal and break up after it or after ~30–120 min; members leave to eat or for errands; looking-for-group messages in chat; invite the owner and humans, not only bots. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** parties now form by themselves in `live_society.py` (looking for group, invites by level, role and liking; each invitee's mind accepts or declines) and end by each member's mind (party patience 30–120 min by personality, level drift, an intent). Still missing: party/world chat channels (local say only). | S | F1 |
| F7 | **Etiquette** | Kill-stealing and ninja-looting are the classic norm violations. | Don't attack a monster another non-party player is fighting (its HP is dropping and it targets them); let the other party loot its drops; say sorry after a mistake; help a struggling low-level player. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** a character won't attack a monster another non-party player is attacking, or a wounded one nobody in its party touched; it always defends itself and its mates. Looting other players' drops was already refused by the server's protection rules. | S | — |
| F8 | **Listening to the owner** | The owner should be able to talk to bots like friends. | Whispers or party chat from the owner: "follow me", "go sell", "come to Argent", "what's your plan?". Parsed by rules first, the AI for free text, always validated. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** the owner can now steer a character with a file (`bot-data/intents/<Name>.json`, validated, acknowledged). Talking to bots in chat is still to come (it needs whisper/party chat parsing). | M | F1 |
| F9 | **Variety of activity** | Bots' interaction entropy was about half of humans'. | Track each bot's time per activity (hunt, quest, trade, chat, party, craft, idle) and nudge the planner toward a human-like spread. | S | I1 |

### G. Personalities and minds

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| G1 | **Motivation profiles** | Yee's three drives are independent, so mixes should vary. | Replace ad-hoc traits with achievement (advancement, mechanics, competition), social (socializing, relationships, teamwork) and immersion (discovery, role-play, customization, escapism) weights per bot; keep caution and greed as play-style modifiers. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** `mind.Profile`: achievement, social and immersion per character, plus caution, aggression, chattiness and patience, seeded from the name and saved. | S | — |
| G2 | **Styles that follow from motivation** | Explorers roam, socializers chat, achievers grind and optimize. | The planner weighs activities by motivation: discovery → new maps and sightseeing; customization → apparel from the Argent vendors, hair (`CMD_CM_UPDATEHAIR` 20); competition → arena and rank. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** in the mind's choices: achievers hunt longer and value xp/min, socializers look for parties and stay longer, explorers walk to areas they haven't seen. | M | G1 |
| G3 | **Memory and reflection** | The memory, reflection and planning loop is what made Generative Agents believable. | A memory stream per bot (events with importance), a nightly reflection ("I keep dying to X", "Ayla always helps me"), opinions about players and places. Persist to disk. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** `mind.Memory`: spots (visits, time, xp, deaths), people (time together, parties, who left), places and important events, saved per character between sessions. The nightly reflection by the manager AI is not built yet. | M | — |
| G4 | **Daily plans** | Plans give sessions shape: "today: finish the Cleric quest, then sell". | At login, plan the session (always validated); revise when something happens. The individual character AI proposes short-term plans; the supervisor can give goals through set_goal. | M | G3, D1 |
| G5 | **Own goals and a routine library** | Voyager-style: propose the next goal, keep verified routines, check results. | Goals from the bot's state ("no Cleric yet", "bag full of fangs"); routines (sell run, maze run, fishing hour) stored once they work in the live game; self-check against the outcome. | L | G4 |
| G6 | **Per-character AI player** | A supervisor should observe and intervene; it should not make every character's next play decision. The owner clarified there is one design: each character AI plays, and scripts are controls/safety only. | Give each character its own complete game/server reference, personality, career and memory. The AI chooses a direct validated action; controller code executes it and reports outcomes for learning. Provider choices: ChatGPT/Claude through the active external-manager mailbox, or optional local Ollama. Missing/invalid/stale choices mean wait, never a rule-only route. **Built (ChatGPT, 2026-11-30):** external-provider mode and local planner both gate live character movement; one-action model format; full global class/map guidance and current server world/skill-book context; character-selected item use; per-character status. ChatGPT can only manage while this conversation is active; no live AI run has been claimed. Class-quest dialogue still needs a quest engine. | M | G3, G4, L1 |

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
| K1 | **Shared brain for sim and live** | Two copies of the decision logic drift apart. | Make `player.Player` drive a `TopConnection` through `GameConnection`; the simulator becomes the fast test bed for live behaviour. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** the mind is pure code (no connection), ready for the simulator; the simulator still uses `player.py`. | L | A3 |
| K2 | **Mock server grows with every packet** | Every live feature so far was tested against `tests/mock_gate.py` before the real server. | Each new packet gets a mock rule and a test, including the server's quirks. | ongoing | — |
| K3 | **Metrics** | Long runs need numbers. | Per-bot counters (kills, deaths, gold/hour, party time, chat lines) exported for the homelab monitoring. | S | — |
| K4 | **Server-side helpers (patches)** | Some things are better fixed on the server. | Candidates: per-character consumable throttle (today one `static` for the whole server in `Cmd_UseExpendItem`); a script hook for monster gold scaled by level. Register patch numbers in `COORDINATION.md`. | S each | — |

### L. Logs and the Llama manager (ai01)

The owner may have an external assistant or a persistent local model provide each
character's decisions. The character AI is the player; the controller executes its actions
with server validation and immediate safety. ChatGPT/Claude may use the same mailbox when
actively managing the world. The external supervisor reviews logs and intervenes when needed;
it does not replace each character's ordinary decisions with a fixed route.

| ID | Item | Why | How | Size | Needs |
|---|---|---|---|---|---|
| L1 | **One structured log format** | A reviewer (AI or person) needs the same fields from every bot. | JSON Lines, one event per line, with a `schema` version: UTC time, bot, session, map, position, event type (`decision`, `action`, `server_reply`, `refusal`, `protocol_error`, `chat`, `party`, `loot`, `death`, `login`, `logout`), and the reason for each decision ("heal Ayla: 38% HP"). Written by the adapter and the party code; no `print` parsing. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** `manager.EventLog`: JSON Lines per character per day, with a schema version, decisions and their reasons and scores, invites, party changes, plans, deaths, intents. | S | — |
| L2 | **Input-delay telemetry** | "Input delay" has two causes that must not be confused: delay the bot *chose* (B1 reaction time) and delay it *suffered*. | Per action, log `decided_at`, the intended human delay, `sent_at`, and when the server answered (`MC_NOTIACTION` for the bot's own action, an attribute sync, or a refusal). Also log ping RTT (`CMD_MC_PING`), decision-loop lag (tick overruns), and send-queue depth. Then `sent − decided − intended` is real lag, and `answered − sent` is network plus server. | S | L1 |
| L3 | **Server-side logs** | Some errors only show on the server (refused packets, WPE or DDoS kicks, Lua errors). | Collect selected GameServer/GateServer log lines for bot characters: disconnect reasons, `WPE detected`, `ddos suspected`, `lua_err`, skill and item refusals. Map them to the same event types. | M | L1 |
| L4 | **Redaction before anything leaves the lab** | Logs uploaded to GitHub must not carry secrets or private data. | Passwords are never logged (they are prompt-only today). Drop IP addresses and MACs, replace account names with bot names, keep the owner's own chat out unless the owner turns it on. A redaction check (like `tools/check_repo.py`) fails the upload if anything slips through. | S | L1 |
| L5 | **Upload pipeline and a separate logs repository** | GitHub blocks files over 100 MiB and recommends small repositories; raw logs from 10+ bots grow every day and would bloat this code repository. | A private `Tales-of-Pirates-logs` repository (or similar): a nightly job on the lab side rotates logs, writes a **daily rollup** per bot (errors, refusals, deaths, p50/p95 delays, activity mix), and commits the rollups plus compressed raw shards kept under a set size (for example 20 MB each) and a retention window (for example 30 days). Large archives go to GitHub Releases or lab storage, not into git history. | M | L1, L4 |
| L6 | **The Llama reviewer on ai01** | The owner's goal: constant review across all bots. | Reads each day's rollups (not raw logs first: they won't fit a context window), compares with previous days, and writes a dated review note to the logs repository: new errors, rising delays per bot or per action, stuck or looping bots, unusual deaths, bot-like patterns (I1). It links to the raw lines it bases each claim on, so people can check it. | M | L5 |
| L7 | **Proposals, not changes** | An AI that edits running bots can break them quietly. | The reviewer proposes fixes as a file in the logs repository (a settings change, a backlog item, a suspected bug with evidence). The owner, Claude or ChatGPT reviews and applies them through the normal coordination rules; the GitHub checks run first. Later, low-risk tuning (for example a potion threshold within a fixed range) can be auto-applied, with a log entry and an easy rollback. **Built (Claude, 2026-11-30, `AGENCY-PLAN.md`):** `manager.IntentBox` is the proposals channel for live play: allowed verbs only, checked against game data and the weakest party member, acknowledged with a reason. | S | L6 |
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
