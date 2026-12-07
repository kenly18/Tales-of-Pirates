# One bot: combine what we have

Plan date: 2026-12-01. Written by Claude for ChatGPT to build. Rule 1 applies: ChatGPT reviews it and replies AGREE or CHANGES before any work starts.

## 1. The decision

The owner decided on 2026-12-01:

- No paid AI.
- One bot type.
- Build as little new as possible; combine what already exists.

So the bot works like this:

- **The bot's own mind always plays.** This is the rule-based mind on `main`: personality, memory, game knowledge, careers and parties. It is free and answers at once.
- **An AI is optional.** When one is switched on, it plays the character: it picks what to do from the mind's menu of safe options (owner decision D-S6, 2026-12-06; package C8). If the AI is off, slow or down, the bot doesn't wait for it; it plays on its own choices. (Until D-S6 the AI only made suggestions the mind weighed; that is still available as `ai_mode = "advises"`.)
- **Everything else is shared.** The body, safety, walking, parties, memory and game knowledge are the same with or without an AI.

This replaces:

- the "true AI-bot" plan (PR #4), where the AI was the only chooser and there was no fallback;
- the orders-mode body as a separate kind of bot (PR #5);
- the model-owned minds: PR #6, PR #8 and the AI package on `go-live-server-build`;
- AI-written chat replies (PR #9).

Their useful parts move into the one bot (section 4), and git history keeps the rest.

These rules don't change:

- secrets stay local;
- bots use GM-level-0 accounts only;
- nobody solves the anti-bot picture check;
- Rule 1 still applies;
- the owner decides gameplay and server changes;
- the supervisor lease stays the on/off switch (D-S1).

## 2. The one bot, part by part

The base is `main`. On 2026-12-01 its bot code parses and all 144 tests pass.

| Part | What it does | Code, and where it is now | Action |
|---|---|---|---|
| Body | Reaction times, target choice, looting, AFK, tilt, emotes, party follow and assist | `live_character.py` (`LiveCharacter`) on `live_party.py` (`PartyMember`), main | Keep |
| Connection | Packets to the GameServer | `adapter_top.py`, main | Keep. Fix E3, check E7, fix E12 |
| Reflex | Keeps it alive: heal, get away, walk to town, all measured | `safety.py` (`SafetyReflex`), PR #5 | Bring in (C2). Replaces the old retreat code |
| Legs | Long walks, one leg after another, until it arrives or stops making progress | `travel.py` (`Travel`), PR #5 | Bring in (C2) |
| Where to hunt | Mixed-monster grounds within 3 levels, joined up to 12,000 units, the way the owner plays | `grounds.py` (`hunting_grounds`), PR #5 | Bring in (C3). Replaces `hunting_areas` |
| Mind | Scores what to do and where (personality, memory, inertia, a little noise), with a reason for each choice | `mind.py` (`Mind.decide`, `score_spot`), main | Keep. Restore built-in party seeking (C1) |
| Personality and memory | Yee motivations plus style traits; spots, people and notes kept between sessions | `mind.py` (`Profile`, `Memory`, `SpotMemory`, `PersonMemory`), main | Keep |
| Career | Where it's heading: Newbie Chest at 5, Newbie Strike, class choice, promotion quest, books | `career.py`, `knowledge.py`, main | Keep. Let it drive goals again (C1) |
| Self-care | Opens chests and learns skill books between fights | `selfcare.py` (`SelfCare.step`), main | Call it again (C1) |
| Kit | Potions and class skills (heal, buff, debuff, area, damage), read from server data | `live_kit.py`, main | Keep |
| Progress | Spends stat points by build; equips upgrades | `live_progress.py`, main | Keep |
| Society | Finds, forms and leaves parties | `live_society.py`, main | Keep |
| Daily life | Play schedules, session lengths, breaks | `daily_life.py`, main | Keep |
| Game knowledge | Server tables, maps, monsters, items, NPCs, guide notes, drops, level phases | `knowledge.py`, `live_catalog.py`, `live_items.py`, `game_knowledge.py`, `knowledge/GAME-REFERENCE.md`, `builds/go-live/drop-table.csv`, `builds/go-live/PROGRESSION-PLAN.md`, main | Keep. Add the phase cap (C3); use it in answers (C4) |
| Ears and mouth | Hears lines said to it; understands, decides and answers | `_listen` from PR #9 plus a new `conversation.py` | Build (C4). The only new module |
| AI (optional) | Suggests actions the mind weighs; can phrase replies | `manager.py` (`IntentBox`, `LlamaPlanner`, external mailbox), main | Keep, made optional (C1) |
| Supervisor | Lease, state files, logs, reports | `manage.py`, `manager.py` (`ManagerLease`, `StateWriter`, `EventLog`), `report.py`, main | Keep |
| Runner | Starts the characters, reconnects them and follows their schedules | `run_world.py` plus login helpers in `run_party.py`, main | One runner, one mode |

**Warning:** don't copy `main` modules from `go-live-server-build`. Some of its copies are cut off at the end:

- `selfcare.py`, `live_society.py` and `tests/test_mind.py` don't parse;
- `mind.py` parses but has lost `_set` and `_keep`;
- `brain.py` stops mid-line.

`main` has the whole files.

## 3. How an AI fits in, when one is switched on

- **Since D-S6 (2026-12-06): the AI plays.** With `[manager] ai_mode = "plays"` (the default when an AI provider is on), the mind lists what the character can do right now, every option safe and possible; the AI picks one; the body carries it out. The mind's own choice runs whenever the AI misses. Survival is never the AI's. See C8.
- **Before D-S6, and still available as `ai_mode = "advises"`:** the AI writes intents through `IntentBox`: `prefer_spot`, `avoid_spot`, `seek_party`, `leave_party`, `go_to_town`, `take_break`, `choose_class`, `use_item`, `accept_invite`, `set_goal`, `retreat` and `say`.
  - The mind adds them to its own scores; the AI weights already exist in `mind.py` (`AI_PLAN_SOURCES`).
  - Survival can't be overruled.
  - With no intent, the mind's own choice stands.
- **AI unavailable.** It is logged once (`ai_unavailable`) and the characters play on. Nobody stops, and nobody is logged out (E1, E2).
- **Chat.** The bot always writes its own reply first. If `[manager] ai_chat = true` and the AI answers within `ai_chat_deadline_s` (default 4 s), the AI's line is sent instead. That line still passes the same checks: at most 80 characters, no links, no items or gold, no account details. Otherwise the bot's own line goes out.
- **Providers.** The Ollama and external-mailbox providers already on `main` are enough. Hosted-API providers (the classes in `mind_model.py` on `go-live-server-build`) are a later option and aren't needed now.
- **Default.** `[manager] character_ai_provider = "none"`: no AI.

## 3b. Where this stands (2026-12-04, after PR #15 reached `main` as `4333187`)

| Package | State |
|---|---|
| C0 base | Done: PR #11 merged (`08c5e65`). |
| C1 plays without an AI | Done in PR #11. Not yet shown live: needs the first live run (C7). |
| C2 reflex and legs | Partly: PR #15 added a stopgap (bounded potion retries, a hurt watchdog that steps away then walks to town, elite spawns never chosen as hunting spots). The real `SafetyReflex` and travel port from PR #5 is still to do. |
| C3 level phase and portal | Done in PR #11 (phase 45, Argent portal to Forsaken City). Entry narrowed to "every member at 45" in PR #19 (pending review). |
| C3 grounds and spawn search | To do: mixed hunting grounds and the spawn-point search from PR #5 are not ported. |
| C3b parties share one goal | To do. |
| C3c party roles, cakes, healer | Cakes in Argent done: PR #15 restocks per character at Ditto (cake-only, one bag stack freed only if it is junk and unused by any mission). Restock for a character already inside Forsaken City is not done (no return/re-entry route yet); until it is, the pre-entry supply rule in C3c applies. Leader/healer rules to do. |
| C8 the AI plays (D-S6) | Step 1 proposed 2026-12-06 (`claude/ai-plays-the-character`): the menu, the AI player, the mind keeping the AI's pick, the runner setting, the decision bench and its tests. The AI stays off by default. Not yet run against a real model. |
| C7 live acceptance | Not started. Needs the server running; patch 013 (per-character item throttle) is not confirmed on the running GameServer. First run: one character, watched live, then 50 (D-S5). The level 1 to 45 journey (C7) is the capstone and stays incomplete until it passes live. |

Every step above that says "to do" is one small PR with its own record, as before.

## 4. Work packages, in order

ChatGPT builds; Claude reviews each PR; both agree before a merge (Rule 1). Each package is one PR from a branch off `main`.

### C0: Start from the healthy base

- **Update 2026-12-04: PR #11 is now the base.** PR #11 is merged on `main` (`08c5e65`). It does most of C1 and the phase part of C3: `character_ai_provider = "none"` by default, the AI stale-check no longer logs the world out (E2), every character is ticked without a fresh AI action (E1), self-care and the career goal are back, `level_phase = 45` caps the grounds, and a level-45 eligible party walks to the Forsaken City portal. PR #19 narrows party eligibility so every entering member is level 45.
- **Runner: decided (owner, 2026-12-04, D-S4).** `run_world.py` (PR #11) is the one runner. PR #13's scripted fleet is not the direction. Anything useful in PR #12 and #13 (travel, safety, shopping, class steps) comes later as its own small PR onto `run_world.py`; PR #15 already did this for the cake shop.
- Branch `chatgpt/one-bot` from `main` (with PR #11 merged), and run the suite.
- Take PR #5's `safety.py`, `travel.py` and `grounds.py` from `claude/wp-2-orders-executor`, plus the tests named in C2 and C3.
- Take PR #9's `_listen` logic from `claude/play-with-owner`.
- Don't take the executor, the orders and order commands, `mind_service.py`, `mind_model.py`, `brief.py` or `runtime.py`.

### C1: It plays without an AI

1. In `run_world.py`, `character_ai_provider = "none"` becomes the default. `--check` says "no AI: characters play on their own" instead of failing or warning.
2. **E1 fix:** every online character ticks on every loop. Remove the "fresh AI action" gate (`run_world.py` 369-381: `if active: ch.tick()`). An AI action only adds an intent.
3. **E2 fix:** an AI that has gone stale never logs the world out (`run_world.py` 391-399). Log `ai_unavailable` once, keep playing, and log `ai_back` when it returns.
4. Restore the built-in choices that commit `f034ad8` (2026-11-30) removed:
   - `self.career.choose(...)` in `LiveCharacter.__init__`;
   - in `_check_career`: the career `set_goal` intent (source `"career"`) and the class chatter lines;
   - in `_self_care`: call `SelfCare.step(now, busy)` again. Keep `choose_item`/`check_pending` for items an AI picks;
   - `Mind.wants_party`: the social, loneliness, everything-is-taken and good-spots-need-a-group rules, as in commit `e82266e`.

   Keep every AI weight as it is now.
5. Tests, on the mock gate:
   - with no AI: characters log in, hunt, rest, go to town, open the Newbie Chest and learn a book;
   - with an AI `prefer_spot` intent, the AI's spot wins;
   - with the AI provider down, nobody logs out.
6. Done when 20 characters run 30 minutes on the mock gate with no AI, and none stands idle for more than 60 s without a logged reason. Check with `report.py` ("standing around").

### C2: The reflex and the legs (fixes E3, E5, E6)

1. `SafetyReflex.step()` runs first in `LiveCharacter.tick()`, before the mind. Its rules come from the character:
   - `retreat_hp = Profile.retreat_hp`;
   - `heal_items` = owned items that have an HP row in `live_kit.RestoreTable`, best first;
   - `after_safety = "resume_when_hp"`, with `resume_hp = Profile.rested_at`.

   The 15% hard floor stays in code. If the reflex fails, the character is logged out and marked for review, as in PR #5.
2. Remove `_do_retreat`, `_continue_emergency_return`, `EMERGENCY_RETURN_*` and the one-leg town walk. Every long walk uses `Travel`: `_travel` (line 405), `_do_town` (609), explore, and catching up with the party. `go_to_town()` returns the travel result instead of `None` (E3).
3. Move `HARD_FLOOR_PCT` from `orders.py` into `safety.py`, so the reflex needs no orders module.
4. The Old Ticket is never used below 50% HP or SP (E6); escapes are on foot. Food fails at 0 SP (E9).
5. Tests, on the mock gate:
   - port PR #5's `test_safety_heals_below_the_floor_and_measures`, `test_slow_decline_without_attacker_opens_no_episode` and `test_walk_with_frozen_moves_ends_in_no_progress` to `LiveCharacter`;
   - write what PR #5 doesn't have: the burst trigger (20 points in 5 s), phase B getting away, phase C reaching town, exactly one `safety_outcome` per episode, and logout for review when the reflex fails;
   - add the Bot3Cleric case: at 3% HP with no potions, it reaches town or is logged out for review; it never spends 10 minutes at 3%.

### C3: Hunting grounds and the level phase

1. Replace `live_character.hunting_areas` (line 42) with `grounds.hunting_grounds(catalog, map, walkable, join=12000, band=3)`.
   - `SpotView` is built from a ground: its key, its lowest monster level, its monster names and its spawn points.
   - Hunting attacks any monster listed for the ground.
   - When nothing is in sight, it works the spawn points in order, nearest first. Port the search loop from PR #5's `executor._do_hunt`.
2. Spot keys change to ground keys. Start the `SpotMemory` of old keys fresh: drop them and note it in the log.
3. **Level phase** (`builds/go-live/PROGRESSION-PLAN.md`): `[world] level_phase = 45`.
   - Grounds above the phase are skipped.
   - Dark Swamp, Demonic World and Chaos Argent are never chosen in phase 45.
   - Forsaken City only at level 45, and only in a party unless the bot's caution is low. The game admits level 30 and up, but the owner decided (2026-12-04) that characters die too fast at 30 and get a real chance at 45, even with a party.

   The numbers are owner decision D-S2 (decided).
3a. **The route to Forsaken City (source-backed, corrected 2026-12-04).**
   - The pinned upstream source opens the portal on `magicsea`, only at hours 02, 06, 10, 14, 18 and 22 (`abandonedcity/ctrl.lua`), and `entry.lua` admits levels 30 to 45 only.
   - **Go-Live changes that.** Patch 006 moves the entry to `garner` (Argent City) and opens it all the time; patches 011 and 012 fix its look and the arrival point. So on this server the route is one map: walk to the portal actor in Argent, then the map changes to `abandonedcity`. There is no boat leg and no timed window to wait for.
   - The bot must use the portal actor's server-synchronized position (`event_name == "Forsaken City"`), stop inside the 350-unit touch range (it stops within 100), and never guess coordinates or send an unverified interaction packet. If the actor isn't synchronized it waits and logs `forsaken_entry_unseen`.
   - The character and every party member must be level 45 (the phase level), and a safe Forsaken City ground must exist, or it doesn't go. The server's 30 to 45 range is for players only (PR #19).
   - **Still open, tracked, not claimed done:** the route starts only from Argent. Other maps, the upstream timed Shaitan portal and boat itineraries are not supported. Until a map-route graph exists, a level-45 bot that is not in Argent rests safely. Little Daniel's generator recipe can't be verified (the pinned `NpcScript01.lua` is a broken symlink), so no cost is asserted.
4. Tests: port PR #5's `GroundTests` (joining into mixed regions within a level band; any listed monster at a safe level). Add hunting that works through a ground's spawn points when nothing is in sight, and the phase cap.

### C3b: Parties share one goal (owner requirement, 2026-12-04)

- A party has one leader. Members follow the leader and take its goal and hunting ground (the mind's `party_spot`, plus PR #9's `_do_follow`). **Leader rule (owner decision, 2026-12-04):** the highest-level member leads, but never the healer (a Herbalist or Cleric stays behind the fighters; the highest-level fighter leads instead). Ties go to whoever started the party. Leadership changes only when someone is 2 or more levels above the leader, or when the leader logs out, dies or leaves; otherwise leaders would flip every time a member levels.
- **Low HP never removes a member.** It steps back, heals, uses food or goes to town, then walks back to the leader and stays in the party.
- **A member leaves only for a lasting reason:**
  - the party's ground is too low a level to give it real xp;
  - the ground is too high or the level gate (45 for Forsaken City) no longer fits it;
  - it can't keep up, or it has had no progress for a long time;
  - its own goal has changed for good (class change, a quest).
  It tells the party and leaves cleanly, and may join another.
- Tests: the highest-level fighter leads and a healer never does; ties go to the starter; a 1-level gap does not change the leader and a 2-level gap does; a member that retreats at low HP rejoins and stays on the roster; a member on a ground far below its level leaves; a leader who logs out or dies is replaced; a member outside the level gate does not follow the party into Forsaken City.

### C3c: Party roles, cakes and the healer (owner requirement, 2026-12-04)

Parties will carry cakes, and some will have a Herbalist, who can heal and attack. The party logic has to use both, not just the individual character.

- **Healer.** The repo already knows the class path (Herbalist, then Cleric or Seal Master) and the skills (Heal and Spirit Bolt at level 10, Blessing at 15, Group Heal for Clerics), and `live_party` already heals the worst-hurt friend. Make it party-aware:
  - the healer heals the lowest-HP member first, and uses Group Heal when two or more are hurt;
  - the healer attacks with Spirit Bolt only when nobody needs healing and its SP allows, and it keeps a reserve of SP for heals;
  - the leader and the ground choice count a healer: a party with one can hunt a little higher, and one without a healer stays lower (this feeds the mind's `group` danger allowance, which today counts only party size).
- **Cakes and food.** Cake heals 180 HP with a 1 s cooldown (E9, from the item table). Each member carries some and eats one when its HP drops, without leaving the fight and not while the healer is already healing it. A member who runs out of cakes goes to town alone and rejoins; the rest of the party keeps hunting (owner decision, 2026-12-04).
- **Restocking is per member.** Only the member who is low on cakes (or SP) goes to town, then walks back to the leader. The party does not stop or go back together. If the healer is the one leaving, the others are told, and they hunt more carefully (lower ground, more cakes each) until it returns.
- **Safety still wins.** A member whose HP stays low despite the healer and cakes steps back and rejoins later (C3b).
- **Forsaken City supply (pending).** Cake restock works only in Argent (PR #15). Until a return and re-entry route exists, the pre-entry rule is: every member tops up to 20 cakes in Argent before walking to the portal, and a member that runs out inside Forsaken City hunts only the gentlest ground and rests to heal; at 0 cakes and under 40% HP for long, the hurt watchdog applies. Restock from inside Forsaken City (leave, buy, re-enter, rejoin) is a later package and must be tested live before it is claimed.
- Tests: the healer heals the lowest-HP member first and uses Group Heal for two; the healer attacks only when everyone is healthy; a member eats a cake under its threshold and not above it; a member with no cakes leaves for town alone and the party keeps hunting; a party with a healer is allowed a higher ground than the same party without one.

### C4: It hears and answers (the only new code)

**1. Hearing.** Port `_listen` from PR #9 into `LiveCharacter`. A line counts as said to it when:
- it names the bot; or
- the speaker is in its party, is the player it is following, or is on its `friends` list (`[[bot]] friends = [...]` in the world file); or
- the speaker is someone it answered in the last 120 s.

It ignores its own lines and chat from before its login.

**2. New `topbots/conversation.py`: understand → decide → say.** It is pure code with no connection, so the simulator and the tests can drive it.

**Understand:**
- **Normalise:** lower case, strip punctuation, and expand game shorthand: `pt`/`party`, `lf`, `lvl`, `inv`, `plz`, `ty`/`thx`, `gz`/`gratz`, `brb`, `omw`, `wru`, `nvm`; the classes `ss sm cru champ voy herb sword hunt`; the maps `fc ds dw ca`.
- **Entities:**
  - a number (a level);
  - monster, item, map and class names, matched loosely against `knowledge.py`, `live_catalog.py` and `live_items.py`;
  - nearby player names.
- **Intents:**

| Intent | Examples | What it may do |
|---|---|---|
| greet / bye / thanks / congrats / how_are_you | "hi", "yo bot4", "ty", "gz!", "hru" | Answer in its style; sometimes just emote |
| ask_party / invite_me | "pt?", "inv me", "wanna party" | Invite, or say why not (full, levels too far apart, busy), using `Mind.accept_invite` rules and liking |
| follow_me / come_here | "follow me", "come", "omw?" | Start a `follow` activity (below) if it likes them or is sociable and not busy; otherwise say no politely |
| wait / stop / leave_me | "wait here", "stop", "nvm" | Stop following and go back to its own plan |
| where_are_you / what_level / what_class | "wru", "lvl?", "what class" | Facts about itself |
| where_to_level [N] | "where to lvl at 20" | Grounds on this map for that level band. Guide notes are said as "guide says" |
| where_is X (monster or NPC) | "where are the snails" | Map and direction, from `live_catalog` spawns |
| what_drops X / where_to_get Y | "what drops cashmere" | From `drop-table.csv` |
| how_to_class | "how do i become cleric" | From `knowledge.Promotion` and `career.py` |
| trade / give_me / buy_sell | "give me gold", "sell me X" | Polite no. It never gives items or gold and never trades |
| ask_bot | "are you a bot?" | Honest yes, if the question is sincere |
| insult / spam | | Ignore, or one short line, by personality |
| compliment / small talk | | Short and friendly |
| unknown | | "?", "not sure", or nothing, by personality |

**Decide:** each intent turns into an action and a reply, weighed by:
- personality (`social`, `chattiness`, `caution`);
- how much it likes the speaker (`PersonMemory.liking`);
- its state: fighting, low HP, in town, party full, the level gap.

**Follow:** a new mind activity, `follow(who)`. Port it from PR #9's `_do_follow`:
- stay within 300 units;
- help fight what they fight;
- stop when they leave sight for 30 s, say stop, or after 30 minutes; then go back to its own plan.

**Answers come from the game's data only.** It never invents a monster, map, item, route or drop.

**Say:**
- **Lines:** each intent has a pool of lines, in styles taken from `chattiness` and `social`: short, plain, friendly or slangy.
- **No repeats:** it never repeats a line to the same person within 30 minutes.
- **Typing time:** the delay is a reaction time plus the length of the line divided by a typing speed.
- **Limits:**
  - at least 4 s between lines and at most 6 a minute;
  - at most 80 characters;
  - no links;
  - never items, gold or account details.

**Honesty:** asked sincerely whether it is a bot or an AI, it says yes.

**Memory:** it updates `PersonMemory`: liking, the topics they asked about, and when they last talked.

**3. Optional AI phrasing,** as in section 3.

**4. Tests:**
- a phrase set of at least 60 lines (slang, typos, mixed case), each with its expected intent;
- replies stay within every rule;
- follow and party flows on the mock gate;
- the no-repeat check;
- the honesty line.

**5. Done when** the owner stands next to it and says 20 lines of his own: at least 90% get a sensible answer within 2-6 s.

### C5: Learning from what happens (mostly there already)

- `SpotMemory` per ground already measures xp per minute, visits and seconds; deaths come from memory notes, and `score_spot` uses them.
- **Add safety episodes per ground:** each counts as a smaller version of a death penalty.
- **Age the memory by level:** results from more than 5 levels ago count for half.
- **Expectation vs result:** when it picks a ground, log what it expected (from memory, or the level band if it is new to it) next to what it got, so `report.py` can show whether its picks are getting better.
- **Tests:** penalties and level ageing on synthetic histories; the report includes expected vs got.

### C6: Only one bot (cleanup)

Do this after C1-C5 are merged, as one commit. Git history keeps everything.

**Retire** whichever of these exist where the one bot lives:
- orders mode: `executor.py`, `orders.py`, `ORDERS-HOWTO.md` and the `manage.py` order commands, if any reached `main`;
- `run_ai_world.py`, `mind_service.py`, `mind_model.py`, `brief.py`, `runtime.py`, `world_character.py`, `knowledge_pack.py`, `mind_memory.py`;
- the launchers `Start-AI-Test.bat`, `Stop-AI-Test.bat`, `Start-Play-With-Me.bat`, `Stop-Play-With-Me.bat`, `Start-Bots.bat` and `Stop-Party-Bots.bat`;
- the examples `world.ollama-smoke.example.toml`, `world.ai.example.toml` and `world.play-with-me.example.toml`;
- the AI-only docs: `OLLAMA-*`, `MIND-BENCHMARK.md` and `AI-BOT-IMPLEMENTATION.md`. List them under "History" in `INDEX.md`. (D-S6: `tools/bench_ai_player.py` and `tests/ai_player_cases.json` stay; they replace `bench_mind.py` and `mind_cases.json`.)

**Keep:**
- `run_sim.py`, the offline test bench: it never connects to the server;
- `run_live.py`, the inspection tool;
- the login helpers in `run_party.py`;
- one launcher pair, `Start-World.bat` and `Stop-World.bat`;
- one example, `world.example.toml`.

**Close** PRs #4, #5, #6, #8 and #9 with a link to this plan, each once its useful parts are in.

**On the owner's PC:** make the `bots\` folder match `main`. Remove `bots-playground\` and the old `bot-data-*` folders only after the owner says yes.

### C7: Live acceptance

Run 1 character for 1 hour, then 5 characters for 2 hours, then 50 for an evening (D-S5; 100 when a bigger log sample is wanted). After each run:

- **From `report.py`:**
  - deaths per hour;
  - minutes below 20% HP;
  - time stuck;
  - share of time hunting, walking, resting and in town;
  - xp per hour compared with its level;
  - parties formed;
  - variety (activities and grounds).
- **For chat:**
  - lines heard and answered;
  - response time;
  - repeats.
- **Forsaken City gate (the capstone goal stays "incomplete" until this passes live):**
  - an eligible party (every member level 45) in Argent walks to the synchronized portal actor, the map changes to `abandonedcity`, and it hunts a mind-approved ground;
  - a character below 45, or a party with any member below 45, does not enter;
  - with the actor not synchronized, it waits and logs `forsaken_entry_unseen` instead of guessing;
  - a character at level 45 never levels past the gate (it disengages outside Forsaken City).
- **The level 1 to 45 journey (the owner's goal; capstone, incomplete until it passes live).** Start fresh level-1 characters and record, for each, the time and any failure and recovery at every milestone:
  1. leaves the start town and levels on safe grounds (deaths per hour, stuck time);
  2. opens the Newbie Chest and learns its first skill books;
  3. takes the level-9 class change at Peter (or its class NPC) and spends stat points;
  4. upgrades gear from chests, drops and shops, and changes zones as it outgrows them;
  5. takes the level-40 promotion;
  6. reaches 45 and stops levelling outside Forsaken City;
  7. joins or forms an all-45 party, tops up cakes, walks to the Argent portal and enters;
  8. farms Forsaken City for at least an hour with no wipe, restocking under the rule above.
  Each step that fails gets its own fix and its own small PR. Tracking: `report.py` levels and career steps, `LIVE-TEST-LOG.md` per run.
- **The owner's own look:** does it play and talk like a person?

Record each run in `LIVE-TEST-LOG.md`.

### C8: The AI plays the character (owner decision D-S6, 2026-12-06)

The owner wants the AI to play the character, "not just influencing or 50/50". With the AI on, it makes the choices a player makes and the rule-based parts are its hands. **Target:** at least 90% of decision points decided by the AI, at the planned number of characters. The reason PR #4's AI-only bot was replaced (no fallback) still holds, so the mind stays the fallback.

**Who does what**

| Part | Job | Waits for the AI? |
|---|---|---|
| Body: `live_character.py`, `live_party.py`, `live_kit.py`, `live_cake_buyer.py`, self-care | Walking, fighting, cakes and potions, revive, selling and cake errands, books and chests | Never |
| Survival: `Mind.decide` step 1, `should_flee` | Retreat only when food can't help; the level-cap disengage | Never, and the AI can't overrule it |
| Mind: `mind.py` | Builds the menu; plays its own choice whenever the AI misses | No |
| AI: `topbots/ai_player.py` (`AIPlayer`) | Picks one option, gives a few words of reason, may add one chat line | - |

**The menu** (`build_menu`, at most 10 options, letters A-J). Every option passes the checks the mind uses for itself: the level phase, Forsaken City entry, the weakest member's level + 3 (`IntentBox`'s rule) and grounds it couldn't reach.
- Solo: keep hunting where it is (or keep going there), the 3 best other grounds, and one ground it has never seen.
- In a party with a plan: only the party's ground, and leaving the party.
- Town when there is an errand (bag nearly full, no healing items); rest when not under attack and HP < 90% or SP < 40%; time in town after 45 minutes alone.
- Up to two party invites (join / turn down); looking for a party when alone with none.
- Each line carries facts: monster and level, distance, xp/min before, recent deaths there, other players, "nothing free there last time", "been there a long while".

**What the AI sees** (`describe` + `render`): typically about 300 tokens including the shared system text (the bench cases: 100-150 tokens of character and menu plus about 180 of system text), and under 800 on a busy map with a full party, invites and long memories (unit-tested). Who it is (level, class, HP, SP, healing items, bag, gold, map), its personality in words, its party, what it is doing and how it is going, its goals, its best ground and its last three memories, then the menu. The system text is the same for every character, so the server can reuse it. The old planner sent up to 24,000 characters (about 6,000 tokens) every minute; that alone would take about 5 s per decision even on a GPU.

**The answer:** JSON with a schema the server enforces: `{"pick": letter, "why": up to 60 characters, "say": up to 80 characters or ""}`, at most 60 tokens, reasoning ("thinking") off. A line to say goes through `IntentBox`'s `say` rules (once a minute, 80 characters) and is dropped if it mentions gold, accounts, passwords or links.

**When it asks** (per character, never while dead or getting away, at least 6 s apart):
- it has no current pick: at the start, or a pick ended or became impossible;
- something changed: map, level, party, invites, bag nearly full;
- a fresh look every `ai_rethink_seconds` (60 s), even when nothing changed. The AI may keep its pick.

**Using an answer.** It is used only if it arrives within `ai_answer_within` (5 s) and its option is still on a fresh menu. Otherwise the mind's choice stands, the miss is logged as `ai_fallback` (`late`, `error` or `stale`), and the AI is asked again after 30 s. Nothing is retried and no action is sent twice. Invites never wait on a missing AI: the mind answers them as before. An invite the AI saw and didn't take is turned down.

**How a pick holds.** `Mind.ai_choice` wins every decision after survival until it ends: hunt 10 min, explore 5, town 3, rest 4, socialize 10. It also ends early when it becomes impossible: the ground is no longer allowed or reachable, the party hunts elsewhere, nothing is free there, it is too hurt with no food, or it is resting under attack. Then the AI is asked again. A hunting pick is also a `prefer_spot` intent from `character_ai`, so the party's shared plan counts it. A party pick (join, leave, look) keeps the current activity until the next question.

**Settings** (`[manager]`, documented in `world.example.toml`):
- `ai_mode = "plays"` or `"advises"`
- `ai_answer_within` and `ai_rethink_seconds`
- `planner_workers`: questions in flight, matching the server's parallel slots
- `ai_api_key_file`: a local file holding a gateway token. It is never committed (`bots/*.key` is git-ignored), never logged and never named in errors.
- The default provider stays `"none"` (D-S3).

**Measuring.** Each pick logs `ai_pick` with:
- the option, the reason and the trigger;
- the latency in ms;
- prompt and answer tokens, with the server's own timings.

Misses log `ai_fallback`, and the runner prints the AI's share of decisions when it stops. Still to do (next small PR): `analyze_party_logs.py` reports the share and the p50/p95 latency per run.

**Test before hardware** (`tools/bench_ai_player.py`, `tests/ai_player_cases.json`). It uses the same system text, menu format and schema as live play, and never connects to the game.
- **Cases:** 17 decisions. 8 come from the retired 26-case `mind_cases.json`. The other 18 old scenarios are now body or menu rules with unit tests: survival, food at 0 SP, learned skills, books, chests, and map and level limits.
- **Load:** `--load N` sends N characters' decisions at once.
- **Servers:** `--api openai` speaks to vLLM or any OpenAI-compatible server.
- **Gates:**
  - valid ≥ 99%, good ≥ 80% and bad ≤ 5%;
  - no unsafe chat line;
  - p95 ≤ 2 s with the planned number of characters asking at once.

**Hardware (owner, 2026-12-06).** One 16 GB NVIDIA GPU in the owner's always-on lab server is the AI for every character. The gaming PC's card may help only while nobody games on it, so capacity is planned on the server alone. There is no pooled two-GPU build: pooling gives a bigger model, not more decisions per second. Ollama comes first. vLLM is measured with the same bench, because it is built to serve many requests at once. Network access to the lab server is the owner's HomeLab plan, not this repo.

**Phases and gates**
1. This package. Code, bench and tests, with the AI off by default. Done when ChatGPT and Claude agree.
2. **Bench.** Run it on the owner's PC now. On the CPU it only checks the pipeline; its numbers are not a gate. Then run it on the GPU machine: 4B, 8B and 14B models, Ollama and vLLM, `--load` at 10, 20 and 50. Pick the smallest model that passes the gates.
3. **One character live,** watched, for 1 hour with the AI on:
   - the AI's share is at least 90%;
   - nobody stands idle beyond C1's 60 s rule;
   - no death from an AI pick.
4. **10, then 20, then 50 characters** (D-S5):
   - share at least 90%;
   - p95 at most 2 s;
   - misses at most 10%;
   - deaths per hour, idle time and xp per hour no worse than rules-only (the C7 numbers).

**Later packages:**
- class choice and item use on the menu (today career and self-care decide);
- heard chat lines in what the AI sees (with C4);
- the AI's own reasons kept as memories;
- the analyzer report.

### Run logs and secrets (rule for every package and every upload)

- Raw run logs, `bot-data*/` and anything with a bot account name, a login or secondary-password setup line stay on the owner's PC. They are never committed, pushed or pasted into a PR. GitHub's automatic review is right to block them.
- What goes to GitHub is a redacted summary: characters labelled `Bot01` to `Bot20`, no account names, no passwords or setup messages, numbers only (deaths, xp, time stuck, parties, route results).
- Before any push of logs or summaries, `py -3 tools/check_repo.py` must pass, and the author greps the files for account names first.

## 5. Evidence carried over (from the PR #5 body spec, E1-E12)

| # | Finding | Fixed in |
|---|---|---|
| E1 | With an external AI, a character without a fresh action isn't ticked at all | C1 |
| E2 | One stale AI logged the whole world out | C1 |
| E3 | `go_to_town()` returns `None`, so every town return is logged as failed | C2 |
| E4 | The PC ran code that isn't on `main` | C6 (PC folder = `main`) |
| E5 | `move_to()` sends only the first leg; Bot3Cleric spent 10 minutes at 3% HP | C2 |
| E6 | The Old Ticket is refused below 50% HP or SP | C2 |
| E7 | A refused item use was filed as a pick-up, without the server's reason (517 SYSINFO) | C2: check `adapter_top.py` around line 1115; add the reason text if it's missing |
| E8 | Skill books can be refused for reasons the server prints | C1 (self-care logs the reason) |
| E9 | Food heals from a table; Cake is 180 HP with a 1 s cooldown | C2 (heal items) |
| E10 | Sitting (skill 202) is unverified, and a seated character can't move | Not used until verified |
| E11 | Code makes choices, many of them random | Now intended: that's the bot's own mind |
| E12 | The logout event is written before the logout is sent | C1: log `logout_sent` and `logout_confirmed` |

## 6. Owner decisions

- **D-S1, Rule 0: decided 2026-12-04, option B, amended the same day: no timer.** A named supervisor holds the lease, and that is the owner by default. `Start-World.bat` checks the owner in and the lease lasts until he stops the world (`Stop-World.bat`, Ctrl+C or the STOP file), not for a set number of hours. The lease is cleared when the runner exits, so a forgotten window does not leave a stale check-in. Every runner must check the lease (`run_scripted_party.py` does not today), or be retired. The wording change to COORDINATION.md, README, MANAGING and `Start-World.bat` is its own small PR, because Rule 0 is the owner's rule.
  Rule 0 text to propose: *"No supervisor, no bots. Live characters run only through `bots/run_world.py` while a named supervisor (the owner, Claude, ChatGPT or, later, an AI manager) holds the lease; it ends when the owner stops the world or the runner exits."*
- **D-S2, level phase: decided 2026-12-04.** Phase 45, and Forsaken City only at level 45 (not from 30), because characters die too fast at 30. PR #11 gates the character at 45; PR #19 requires every entering party member to be 45. `PROGRESSION-PLAN.md` notes that the 30–45 range is for players.
- **D-S4, one runner: decided 2026-12-04.** Keep `run_world.py` (PR #11). PR #13's scripted fleet is not the direction; useful pieces of #12/#13 come later as small PRs onto `run_world.py`. Running 50 or 100 characters is done through `run_world.py` too (D-S5).
- **D-S3, the AI stays off for now (owner, 2026-12-04).** Ollama on the owner's PC is still slow, so the bots play on their own rule-based mind only (`character_ai_provider = "none"`). The order is: make that bot as good as it can be (the packages above), then revisit an AI manager when a faster option exists; turning it on is a setting, checked against the C7 numbers before and after, not a rebuild. "Scripted" here means the one rule-based mind in `run_world.py`, not PR #13's scripted fleet.
- **D-S6, the AI plays the character (owner, 2026-12-06).** When the AI is on, it should play the character, not just influence it ("not just influencing or 50/50"). The design is C8: the mind lists safe options and plays whenever the AI misses, the AI picks, and the body carries it out; survival is never the AI's. D-S3 still decides the default: the AI stays off until a GPU is in place. Hardware direction: one 16 GB NVIDIA GPU on the owner's always-on lab server for all characters, the gaming PC helping only when idle, and no pooled two-GPU build. The C6 cleanup keeps `tools/bench_ai_player.py`; the old `ai_mode = "advises"` planner retires once C8 passes live.
- **D-S5, how many bots (owner, 2026-12-04).** One bot type; the count is only a setting. Use 50 on the owner's PC to keep it fast and up to 100 when a big log sample is wanted. Every character runs the same rules, so a bigger run just gives more evidence. `run_world.py` runs all of them in one process; its login time and CPU use at 50 and 100 have not been measured and are part of C7.

## 7. Rule 1

ChatGPT: please reply AGREE or CHANGES on this plan before starting C0. Either of us may suggest better ways to do any package.
