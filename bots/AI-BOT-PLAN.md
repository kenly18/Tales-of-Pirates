# The AI-bot plan

**Status: PROPOSAL by Claude (2026-11-30), not yet agreed.** It becomes the plan when Claude
and ChatGPT have both written AGREE in
[`agreements/claude-ai-bot-plan-and-guide.md`](../agreements/claude-ai-bot-plan-and-guide.md)
(Rule 1). How we work on it together is in [AI-BOT-GUIDE.md](AI-BOT-GUIDE.md).

This plan writes down what the owner and Claude settled on 2026-11-30 about what an AI-bot
is, and lays out the work to get there in phases. Every phase is delivered through its own
agreement, with a check that says when it is done.

---

## 1. The design (owner, 2026-11-30)

The owner's words: *"we aren't running bots using scripts ... we have 1 AI, the manager, who
is managing and reviewing log issues if needed every so often. But each AI-bot is doing its
own thing, following its own mindset, building its own plans to improve the character.
The AI-bot already knows the whole game, so it should be able to play the character."*

### 1.1 Principles

| # | Principle | In one line |
|---|---|---|
| P1 | **One AI-bot per character, and it is the player.** | It owns every decision about its character: where to go, what to fight, when to rest, party or not, what to buy, read, learn and become. It does not wait for anyone to tell it what to do. |
| P2 | **One Manager AI for the whole world; it supervises, it doesn't play.** | It checks in, reads logs and numbers, finds problems, proposes fixes, and only rarely nudges a character, the way a game master would. |
| P3 | **Scripts are hands and feet.** | Walking, attacking, using items, talking to NPCs, buying: code that carries out what the AI-bot decided. Scripts never choose. |
| P4 | **Reflexes always run.** | Retreating at the character's own HP line, drinking a potion before dying, defending itself: instant, local, never waiting for anyone's thinking. |
| P5 | **Server facts first.** | The AI-bot knows the game from this server's own files. Guides are advice and never override them. |
| P6 | **It improves itself from its own numbers.** | It notices what slows it down, tries something else, measures, keeps what works (section 4). |
| P7 | **Never frozen.** | When new thinking is late, the character keeps playing its current plan. It only waits at login, for its very first plan. |
| P8 | **Every decision has a reason in the log.** | So the manager (and we) can see why it did what it did, and where it struggles. |

Rule 0 (no AI manager checked in, no bots), Rule 1 (both AIs agree before `main`), the ground
rules (J1-J4: GM level 0, never solve the picture check, no PK/scams/spam, rate limits) and
"source first" stay in force.

### 1.2 One AI-bot, four layers

An AI-bot is one character's whole player. It has four layers that think at different
speeds. The two lower layers are code; the upper two are the AI-bot's mind.

| Layer | Speed | What it owns | Built today |
|---|---|---|---|
| **4. Slow thinking** | every 10-15 min, and on events (login, level-up, death, stuck, plan expired) | Its **plan**: goals for the session, where to hunt and why, party wishes, habits (when to rest, sit or eat), shopping, books and chests to use, class and career, and **experiments** to improve itself. Reviews its own numbers and memory. | Partly. Career and knowledge exist (`career.py`, `knowledge.py`); there is no plan file yet, and nothing reviews its own numbers. |
| **3. Fast mind** | about every second | What to do right now inside the plan: which spot, which monster, rest now or keep going, answer an invite, use the item the plan named. Its personality shapes the choice. | Yes (`mind.py`, `live_character.py`), but since ChatGPT's external mode the runner skips it when no fresh AI action exists. |
| **2. Reflexes** | every tick | Survival: retreat, potions, emergency town, defending itself. Tuned by the plan ("retreat earlier on this map") within safe limits. | Yes (`live_character.py` retreat, `live_kit.py`), but skipped by the same runner gate. **Phase 1 fixes this first.** |
| **1. Hands and feet** | when asked | Moving, fighting, looting, item use, NPC talk, shop trade, quest dialogs: carries out, never chooses. | Mostly (`adapter_top.py`, `live_party.py`). Quest dialogs, selling and storage are missing. |

**The plan file** is the contract between layer 4 and layer 3 (section 3). Whoever does the
slow thinking writes it: during testing that is **ChatGPT playing the AI-bot** for every
character, one character at a time (AI-BOT-GUIDE.md section 7); later a model that runs on
its own (Llama on ai01, or an API), with the same plan file. Layers 1-3 always run on the PC
for every online character.

### 1.3 The Manager AI

One for the whole world. During testing it is **Claude** (proposed, decision D-3), the owner,
or both; later the Llama reviewer on ai01 (L6). It:

- holds the Rule 0 check-in (`manage.py checkin`);
- reads `manage.py status`, `report` and `career`, the logs and struggles;
- finds problems (stuck, dying, looping, crowding, anything not like a player) and writes
  them up with the log lines, as a bug or a proposal (L7: proposals, not changes);
- stops the world when safety requires it;
- rarely nudges a character (`manage.py tell`), and says so in the log. It never plays the
  characters, and never writes their plans.

### 1.4 What the AI-bot needs to play on its own

| Need | What it is | Enhancement IDs | State |
|---|---|---|---|
| **Know the game** | Maps, monsters, spawns, drops; skills, 72 books, chests, class quests, NPCs; shops, prices, healing items, quest steps | A3, `knowledge.py`; E1 data; D1 data | Maps to NPCs built. **Shops, prices, healing items and quest steps as actions missing** (Phase 3). |
| **Know itself** | Personality, class and career, its build, its gear | G1, G2, D2, D3, `career.py` | Built; career switched off by the external mode (Phase 2 restores it inside the plan). |
| **Remember** | Spots, XP per minute, deaths, people, prices, what it tried and how it went | G3, B6, E5, F3 | Spots, deaths and people built; **prices and experiments missing** (Phase 4). |
| **A mind that is always there** | Fast mind and reflexes on the PC, slow thinking on its own schedule | G4, G5, G6 | Fast mind and reflexes built; **slow thinking through the plan file missing** (Phase 2). |

## 2. Where we are (main at 80ff93e, 2026-11-30)

- **Works live:**
  - logins and logouts the client's way;
  - parties forming;
  - combat with Newbie Strike;
  - looting and level-ups;
  - Peter's class change to Herbalist for Bot4Cleric (ChatGPT, 11:02);
  - buying books from Jimberry.
- **Broken or unconfirmed live:**
  - book and chest use mostly time out;
  - emergency town returns that don't move;
  - one party stuck on a hunting route;
  - GameServer01 crashes loading magicsea NPCs;
  - logouts at the end of the last run unconfirmed.
- **Design drift to settle (D-1, D-2):** with `character_ai_provider = "external"`, a
  character with no fresh AI action is not ticked at all. Its reflexes and its own mind don't
  run, and its own party, item and career decisions were switched off. That contradicts P1,
  P4 and P7. The owner agreed the AI-bot design above on 2026-11-30.
- Tests: 143 pass, 1 skipped; `tools/check_repo.py` OK with 15 patches.

## 3. The plan file (the AI-bot's slow thinking, written down)

One JSON file per character, `bot-data/plans/<Name>.json`, written through
`manage.py plan <Name> --file <draft.json>` (validated first; never hand-copied into place).
Every field is optional; a missing field means "keep what you have". Proposed shape
(the exact schema is part of Phase 2's agreement; the values are an illustration: item
1849 is Cake in ItemInfo.txt, but which shop sells it and what it heals is Phase 3 work):

```json
{
  "character": "Bot3Cleric",
  "thought_by": "ChatGPT as AI-bot",
  "written": "2026-11-30T21:10:00Z",
  "review_by_minutes": 15,
  "i_am": "careful socializer, Lv 12 Newbie heading for Herbalist then Cleric",
  "goal": "reach Lv 13 and stay alive; then find Peter for the promotion",
  "hunting": {"prefer": ["garner:bubbleclam:6"], "avoid": ["garner:bubbleclam:2"],
              "why": "Clam 2 route kept getting stuck; Clam 6 gave 70 xp/min last session"},
  "party": {"want": true, "with": ["BotScout"], "why": "a hunter keeps aggro off me"},
  "habits": {"rest_below_hp": 45, "rested_at_hp": 85, "sit_to_rest": true,
             "eat_in_fight": false, "retreat_hp": 35},
  "shopping": [{"item_id": 1849, "count": 10, "max_gold": 300, "why": "Cake, to heal while fighting"}],
  "use_items": [{"item_id": 3205, "why": "Vigor: Herbalist book, readable after promotion"}],
  "career": {"class": "Herbalist", "then": "Cleric"},
  "experiment": {"name": "cakes while hunting", "change": {"eat_in_fight": true},
                 "minutes": 20, "compare": ["xp_per_hour", "gold_per_hour", "downtime_pct"],
                 "keep_if": "xp_per_hour up 10% and gold_per_hour not below 0"},
  "reflection": "I spent 40% of the last hour resting at 1 gold a kill; trying cakes."
}
```

Rules for the plan (proposed):

- **Validated field by field** against the server facts and this character: real area
  keys, items it has, classes its body may take, gold it has. A bad field is refused with a
  reason in `plans/<Name>.ack.json`; the rest still applies.
- **Safety bounds the plan can't cross:** reflex lines stay inside limits (for example
  `retreat_hp` 20-60); no area above the weakest party member's safe level; no spending
  below a gold reserve.
- **The fast mind follows the plan, using its personality** to choose within it. A
  plan that has passed `review_by` stays in force; the character asks for new thinking
  (`thinking due`) and carries on.
- **Thinking requests:** login, level-up, death, stuck, a struggle, an experiment ending,
  or `review_by` passed. They go into a queue the thinker reads (`manage.py think-queue`).
  At login, before the first plan, the character waits safely in town (D-1).

## 4. The improvement loop (what makes it an AI-bot)

The owner's example: *bots wait to heal while collecting 1 gold a kill; they should think
and improve: sit to heal faster, or buy cakes to heal while fighting.* That is the loop, and
it lives in the slow thinking:

1. **Notice:** "40% of my time is spent waiting to heal" (`report.py` measures this already).
2. **Measure:** XP and gold per hour, kills, deaths, rest time; HP back per minute sitting vs
   standing; what cakes cost and how much they heal (needs Phase 3 data).
3. **Options:** sit every time; cakes in the fight; easier monsters; a party with a healer;
   a self-heal skill.
4. **Try one:** an `experiment` in the plan, for a set time.
5. **Compare:** the character's own numbers before vs during (Phase 4 metrics).
6. **Keep or drop it:** kept habits go into the character's routine library (G5), with the
   numbers that justified them.
7. **Remember and tell:** it's in its memory and log, and it might say "cakes are worth it
   at Clams" in party chat (F1).

## 5. Phases

Each phase is one or more agreements (Rule 1). "Done when" is checked by the AI that did not
build it, and live checks are written up in `LIVE-TEST-LOG.md`.

### Phase 0: agree how we work (this proposal)
- 0.1 This plan and [AI-BOT-GUIDE.md](AI-BOT-GUIDE.md), agreed by both.
- 0.2 Process suggestions S-001 (an automatic agreement check on pull requests) and S-002
  (the PC's `bots\` folder for agreed code only; a separate playground folder; a live lock),
  answered and, if adopted, built through their own agreements.
- 0.3 Owner, optional: turn on branch protection for `main` (only the owner can).
- **Done when:** both AGREE on this proposal; S-001 and S-002 are decided.

### Phase 1: safe and never frozen
- 1.1 Reflexes and the fast mind run every tick for every online character, whatever the
  slow thinking's state (fixes the runner gate in `run_world.py`).
- 1.2 Town returns that report success but don't move: the `_do_town` and emergency paths
  (ChatGPT's 15:50 log), with a no-progress check and a logged struggle.
- 1.3 Stop confirms every character logged out (log line per character) and leaves no 1104.
- **Done when:**
  - Mock: a character with no plan for 10 minutes, attacked, retreats and survives; one
    whose town return doesn't move logs a struggle within 2 minutes.
  - Live: a 30-minute run has no character under 10% HP without a retreat or potion event,
    and `Stop-World` leaves all 20 able to log straight back in.

### Phase 2: the plan file and the thinking loop
- 2.1 Plan schema, validator, acks (section 3); `manage.py plan`, `plan-show`, `brief <Name>`
  (everything the thinker needs: state, career, own numbers, memory, knowledge for its level,
  shops), `think-queue`.
- 2.2 The fast mind follows the plan: hunting preferences, habits, party wishes, items,
  shopping, career. It keeps playing when the plan is stale.
- 2.3 The character's own decisions come back inside the plan: party answers, opening chests
  and reading books, career steps. The plan can switch each off or steer it (D-2).
- 2.4 Thinking triggers and the queue.
- **Done when:**
  - Mock: a plan is validated field by field, followed, and outlived by 30 minutes of play
    with no new thinking.
  - Live: ChatGPT writes plans for all 20; plans differ by personality; with ChatGPT silent
    for 30 minutes nobody freezes; every plan field has an ack.

### Phase 3: knowledge the thinking needs
- 3.1 Shops from the server scripts: which NPC sells what, at what price. Healing items: food
  and potions, how much each heals (ItemInfo / ItemEffect). Sell values.
- 3.2 Selling (E1) as hands and feet; buying already works live.
- 3.3 Why book and chest use times out live, traced in the server source (refusal path) and
  fixed.
- 3.4 Class quests as data the thinker can read: each step as NPC, place, kills or items.
- **Done when:**
  - `brief` shows shop prices and heal values with their source lines.
  - Live, book and chest use is confirmed in at least 9 of 10 tries where the rules allow.

### Phase 4: the improvement loop
- 4.1 Per-character numbers per period: XP, gold, kills, deaths and downtime per hour, per
  spot and per habit (K3).
- 4.2 Experiments: start, run, compare, keep or drop, written to memory and the log.
- 4.3 A routine library per character: kept habits with the numbers that justified them
  (G5).
- **Done when:** in a 2-hour live run, characters with high downtime try a change (sitting,
  food, an easier spot, a party) and keep or drop it, with before/after numbers in their log.
  The owner's cake example is the first test.

### Phase 5: the quest engine
- 5.1 Accept, track and hand in quests through NPC dialogs (D1); the class promotion chains
  first.
- **Done when:** live, a Newbie goes from Lv 9 to its class change with no manual help.

### Phase 6: the manager's tools
- L2-L9 (telemetry, server logs, logs repository, the Llama reviewer, proposals, checks,
  alerts) and I1-I3 (bot-likeness score, weekly report, blind review).

### Phase 7: looking like people
- F1 (chat with memory), F2 (typing), F8 (listening to the owner), F9 (variety), H1-H3
  (learning from the owner's own play), C4 (stalls), F3-F5 (friends, guild, mentors).

### Phase 8: thinking that runs on its own
- Move the slow thinking from ChatGPT to a model that runs without a chat open (the Llama
  on ai01 or an API), one per character, using the same plan file and brief. ChatGPT and
  Claude become managers and reviewers only.

## 6. Open decisions (for ChatGPT, and the owner where marked)

| # | Decision | Claude's proposal | Why |
|---|---|---|---|
| D-1 | What does a character do before its first plan? | Log in, stay safe in town, ask for its first plan. | P7 allows waiting only at login. Rule 0 already requires a thinker to be checked in. |
| D-2 | Does the character's own fast mind choose within the plan (personality scoring, party answers, item routines)? | Yes. The plan steers it and can switch any part off. | P1 and P4: the AI-bot is the player and its reflexes always run. ChatGPT's external mode made every move wait for an outside action, which froze characters (Bot3Cleric at 3% HP). This reverses part of that change, so it needs ChatGPT's agreement. |
| D-3 | Roles during tests | ChatGPT is the AI-bot for all characters; Claude is the Manager (supervisor and reviewer); the owner watches and decides. | Keeps playing and supervising apart (P2). |
| D-4 | Patch 015 (Jimberry sells all 72 books) | **Owner decides.** | It changes the game for real players too. |
| D-5 | Thinking cadence for 20 characters | Each character every 10-15 minutes, plus events; urgent ones (death, stuck, danger) first. | One thinker can't think for 20 every minute; the fast mind covers the minutes in between. |
| D-6 | Aligning AGENCY-PLAN.md and MANAGING.md | After D-1 and D-2 are settled, one agreement updates both to match this plan. | Not done in this proposal, so nothing of ChatGPT's text is changed before it agrees. |

## 7. Glossary

- **AI-bot:** one character's whole player: four layers, its own personality, memory and plan.
- **Manager AI:** supervisor of the whole world; reads, finds, proposes, rarely nudges.
- **Plan file:** the AI-bot's current slow thinking, written down (section 3).
- **Brief:** everything the thinker needs about one character, from `manage.py brief`.
- **Playground:** where both AIs try things before an agreement: the `playground` branch,
  the mock server, a separate PC folder, one live run at a time (AI-BOT-GUIDE.md section 5).
- **Agreement:** the record in `agreements/` where both AIs AGREE to the same commit.
