# The AI-bot plan

**Status: PROPOSAL by Claude (2026-11-30), revision 3: the true AI-bot. Not yet agreed.** It
becomes the plan when Claude and ChatGPT have both written AGREE in
[`agreements/claude-ai-bot-plan-and-guide.md`](../agreements/claude-ai-bot-plan-and-guide.md)
(Rule 1). The plan has four documents:

| Document | What it is |
|---|---|
| This plan | What and why. |
| **[AI-BOT-MIND-SPEC.md](AI-BOT-MIND-SPEC.md)** | **The mind of a true AI-bot. The critical path.** |
| [AI-BOT-BUILD-SPEC.md](AI-BOT-BUILD-SPEC.md) | The body: orders, executor, safety reflex. |
| [AI-BOT-GUIDE.md](AI-BOT-GUIDE.md) | How we work together. |

**What changed in revision 3** (the owner, 2026-11-30 22:29 and 22:37):
- The owner, watching Claude play Bot4Leader by writing its orders from outside: *"remember
  that's not a true AI-BOT concept"*.
- Then: *"the whole concept is a True AI-BOT, not the bot that follows the scripts...
  critical"*, and *"get rid of any unneeded bots processes ... keep the last version we
  spoke about"*.
- So:
  - each character's own always-on mind (its own model session, identity, memory and
    lessons) is now **Phase 2, the critical path** (MIND-SPEC). Revision 2 had it as
    Phase 8;
  - ChatGPT and Claude are **builders and supervisors, not the players**: writing orders by
    hand is only a stand-in to debug the body (MIND-SPEC section 13);
  - every scripted bot process is retired (WP-C, MIND-SPEC section 14);
  - the body, built in PR #5 and tested live, stays as the mind's body.

**Revision 2** (ChatGPT's review) still holds:
- the character's AI is the only chooser;
- continuity is operational;
- safety counts only measured outcomes;
- shopping and using are validated differently.

---

## 1. The design (owner, 2026-11-30)

The owner's words: *"we aren't running bots using scripts ... we have 1 AI, the manager, who
is managing and reviewing log issues if needed every so often. But each AI-bot is doing its
own thing, following its own mindset, building its own plans to improve the character.
The AI-bot already knows the whole game, so it should be able to play the character."*
At 22:37: *"the whole concept is a True AI-BOT, not the bot that follows the scripts...
critical"*. An earlier idea, that ChatGPT would play all the characters in tests (16:27), is
replaced: an outside assistant only plays while its chat is open, which the owner rejected
at 22:29. ChatGPT builds; each character's own mind plays.

### 1.1 Principles

| # | Principle | In one line |
|---|---|---|
| P1 | **One AI-bot per character, with its own always-on mind, which is the only chooser.** | The mind is the character's own model session, with its own identity, memory and lessons (MIND-SPEC). It is not ChatGPT or Claude, and it is not a script. It decides everything about its character: where to go, what to fight and how to pick, when to rest and heal, party or not, what to buy, use, read, equip and become, and its own standing rules. Code makes no choice of its own (BUILD-SPEC 1.2-1.3). |
| P2 | **One Manager AI for the whole world; it supervises, it doesn't play.** | It checks in, reads logs, numbers and alerts, finds problems, proposes fixes, and stops the world for safety. Its advice goes to a character's inbox; the character's AI decides whether to follow it. |
| P3 | **Scripts are hands and feet.** | Walking, attacking, using items, talking to NPCs, buying: code carries out what the AI chose, exactly, and reports what really happened. A request sent is never reported as a success. |
| P4 | **The safety reflex always runs, and only protects.** | Heal, get away, walk to town: every tick, whatever the AI's state, each step measured. It never picks a goal. When the character is safe, the AI's own rule or a new order decides what's next. |
| P5 | **Server facts first.** | The AI-bot knows the game from this server's own files. Guides are advice and never override them. Anything not yet verified is marked so and refused, not guessed. |
| P6 | **It improves itself from its own numbers.** | Its AI notices what slows it down, tries something else, measures, keeps what works (section 4). |
| P7 | **Never frozen, never improvising.** | When the AI is late or lost, the character finishes what its AI chose (a walk to its destination, a hunt to its end), then holds safely and asks again. It doesn't stop halfway, and code doesn't invent a replacement. Every pause and resume is logged with its reason (BUILD-SPEC section 6). |
| P8 | **Every decision has a reason in the log.** | Orders carry the AI's reflection and a `why` for every step; every pause, failure and safety episode carries its reason and numbers. |

Rule 0 (no AI manager checked in, no bots), Rule 1 (both AIs agree before `main`), the ground
rules (J1-J4: GM level 0, never solve the picture check, no PK/scams/spam, rate limits) and
"source first" stay in force.

### 1.2 One AI-bot: who does what

| Part | Is | Owns | Speed |
|---|---|---|---|
| **The character's mind** (a true AI-bot) | Its own model session on the owner's hardware or an API, running inside the runner, always on while the character is online (MIND-SPEC sections 2-8). ChatGPT or Claude writing orders by hand is only a debugging stand-in. | Every choice: its **order** (a queue of steps with end conditions), its **standing rules** (when to heal and with what, when to rest, what to do when attacked, whom to party with, what to loot, which skills, its safety line), career, experiments, memory. | When asked (think requests, BUILD-SPEC 3.8), on notable events, and on its own schedule (`think_again`); it reflects after every measured outcome |
| **The executor** (code) | `executor.py` (Phase 2) | Carrying out the order and the rules exactly; measuring; holding safely when there's nothing chosen to do; asking the AI. The only decisions it makes are mechanical: the route, a tie-break between allowed targets, timing, ground rules (BUILD-SPEC 1.2). | Every tick |
| **The safety reflex** (code) | `safety.py` (Phase 1) | Keeping the character alive: heal, get away, walk to town, each measured; logging the character out if it fails. | Every tick, first |
| **Hands and feet** (code) | `adapter_top.py`, `travel.py`, `grounds.py` | Packets: move, attack, use, talk, trade, party; and the server's answers, including its refusals and their reasons. | When asked |

**The order** is the contract between the AI and the executor (BUILD-SPEC section 3).
One order can cover a long stretch of play: for example, travel to Clams 6, hunt until level
13 or 25 minutes, then walk to town. So a slow AI doesn't mean a standing character. A
character asks for new thinking *before* its queue runs out (`queue_low`). If the queue
does run out anyway, it holds safely where it is and asks again.

### 1.3 The Manager AI

One for the whole world. During tests it is **Claude** (D-3); when Claude isn't in the
session, the owner. Later, the Llama reviewer on ai01 (L6). It:

- holds the Rule 0 check-in (`manage.py checkin`);
- reads `manage.py status`, `report`, `career`, `think-stats`, the alerts and the logs;
- finds problems (stuck, dying, looping, crowding, slow thinking, anything not like a
  player) and writes them up with the log lines, as a bug or a proposal (L7: proposals,
  not changes);
- stops the world when safety requires it (AI-BOT-GUIDE 7.3);
- gives advice to a character through its inbox (`manage.py advise`). It never writes
  orders and never plays a character.

### 1.4 What the AI-bot needs to play

| Need | What it is | Enhancement IDs | State |
|---|---|---|---|
| **Know the game** | Maps, monsters, spawns, drops; skills, 72 books, chests, class quests, NPCs; shops, prices, food and potions, tickets, quest steps | A3, `knowledge.py`; E1 data; D1 data | Maps to NPCs built. Food and potion heals are read from the server (`RestoreTable`). **Shops and vendor places, sitting, and quest steps are missing** (Phase 3). |
| **Know itself** | Personality, class and career, build, gear, its own numbers | G1, G2, D2, D3, `career.py`, `report.py` | Built. Shown to its AI in the **brief** (Phase 2). |
| **Remember** | Spots, XP per minute, deaths, people, prices, what it tried and how it went | G3, B6, E5, F3 | Spots, deaths and people built; **its own memory notes and experiment results are missing** (Phases 2 and 4). |
| **A way to act that never freezes** | Orders, an executor, a safety reflex, think requests | G4, G5, G6 | **Built in PR #5**, mock-tested, partly live-tested (2026-11-30 22:26). |
| **A mind of its own** | An always-on model session per character: identity, memory, lessons, numbers, think and reflect | G1-G6, F1, H1-H3 | **Missing: Phase 2, the critical path** (MIND-SPEC). |

## 2. Where we are (main at cbfbd02, the PC checked 2026-11-30 23:32 UTC)

- **Works live:**
  - logins and logouts the client's way;
  - parties formed by explicit invite and accept actions;
  - combat with Newbie Strike;
  - looting and level-ups (levels 8-14 in the 14:55 run);
  - Peter's class change to Herbalist for Bot4Cleric (ChatGPT, 11:02);
  - buying books from Jimberry.
- **Broken, with causes now found** (details in BUILD-SPEC section 2):
  - **A quiet AI means no protection.** With external AI, a character with no fresh action
    isn't ticked at all, so no potion and no retreat (E1). With Ollama, one stale character
    logs the whole world out (E2).
  - **Town returns that "started" but never arrived.** On `main`, `go_to_town()` returns
    `None` (E3). The PC runs a version not on `main` that sends a single first leg of the
    walk, reports success, and idles (E4, E5). That is how Bot3Cleric spent about 10
    minutes at 3% HP, out of potions, with a town action every 120 s. And the Old Ticket
    can't save anyone: the server refuses it below half HP or SP (E6).
  - **Book and chest use "timing out".** The server does answer, with a code and a text,
    but the bot files the refusal under pickups and doesn't read the text (E7, E8).
  - **No proof of logout at stop.** The logout event is written before the logout is sent
    (E12).
  - Still open, not in this plan's Phase 1: one party's hunting route stuck at Bubble Clam
    2; GameServer01 crashes loading magicsea NPCs.
- **The PC's `bots\` folder is not `main`:** ChatGPT's inventory (2026-12-01 01:07 UTC)
  found 54 of 70 tracked bot files different or missing. WP-1.0 puts `main` back before
  anything runs live.
- **The body is built (PR #5, `claude/wp-2-orders-executor`):** orders, executor, safety
  reflex, travel, hunting grounds; 165 tests pass. In the first live test (Claude standing
  in for the mind with Bot4Leader, 22:26-22:37):
  - travel arrived 25,856 units in 67 s;
  - a replace order ended the running hunt cleanly;
  - STOP logged it out;
  - but hunts pinned to single spawn points found nothing.

  That led to hunting grounds: mixed-monster regions within a level band, as the owner
  plays (MIND-SPEC 9.4).
- **No character has a mind of its own yet.** The old scripted paths still exist (the
  coded `Mind`, the party society, self-care, `LlamaPlanner`, the simulator). WP-C retires
  them.

## 3. The order (the AI-bot's thinking, written down)

One current order per character. The character's own mind writes it in the runner
(MIND-SPEC 6), each step with what it **expects** to happen. A stand-in debugging the body
can write one with `manage.py order <Name> --file <draft.json>`. Its format is BUILD-SPEC 3.2-3.5: a
queue of steps (`travel`, `hunt`, `rest`, `return_town`, `use_item`, `buy`, `party`, `say`,
`idle`, `spend_points`, `equip`), each with a `why` and end conditions, plus standing
rules, a reflection, a time to think again, and optionally a career plan, an experiment and
memory notes.

Rules for orders:

- **Validated field by field**, when written and again when used (BUILD-SPEC 3.6). A
  refused field comes back with its reason in `orders/<Name>.ack.json`.
- **Shopping is not using** (ChatGPT's review point 4):
  - A `buy` step needs a verified vendor that sells the item, its price, and a budget
    above the gold reserve. The item need not be in the bag yet.
  - A `use_item` step, or an item in the heal rule, needs a source-verified effect, and
    the item in the bag when it's used.
- **Server facts behind the owner's cake example**, now checked in the source (E9):
  - Cake (1849) heals 180 HP with a 1 s cooldown; Bread (1848) 80 HP, 1 s; Apple (1847)
    20 HP, 15 s.
  - All three are refused at 0 SP, in a stall or on a boat.
  - ItemInfo base prices: Cake 180, Bread 55, Apple 10.
  - Cake is in at least two NPC trade lists.
  - **Still unverified:** which NPCs and maps sell it, the real trade price, and whether it
    works during a fight. So `buy` waits for Phase 3, and a heal rule naming Cake works only
    with Cakes already owned.
- **Sitting is unverified** (E10): skill 202 claims 3× HP recovery, but its script isn't in
  the files checked so far, and a seated character can't walk until it stands. `sit` is
  refused until Phase 3 checks it.
- **Safety bounds the AI can't cross:**
  - the safety line stays within 20-60%;
  - the hard floor (15%) is code's, not a rule;
  - no hunting area above the weakest party member's level plus the gap setting;
  - no spending below the gold reserve.
- **Thinking requests** (BUILD-SPEC 3.8):
  - urgent: safety, death, a failed step, an invite to decide;
  - then: login, an empty queue, a refused order;
  - then: queue nearly done, time to think again, level-up, experiment over, new advice.

## 4. The improvement loop (what makes it an AI-bot)

The owner's example: *bots wait to heal while collecting 1 gold a kill; they should think
and improve: sit to heal faster, or buy cakes to heal while fighting.* That loop lives in
the character's AI; code only measures and reports.

1. **Notice:** "40% of my time is spent waiting to heal" (`report.py` measures this already).
2. **Measure:** XP and gold per hour, kills, deaths and rest time, from each step's measures
   (BUILD-SPEC section 10).
3. **Options, with the server's facts:**
   - Sitting claims 3× recovery, but is unverified (measure it).
   - Cake is 180 HP for 180 gold, which at 1 gold a kill is 180 kills.
   - Bread is 80 HP for 55 gold; Apple 20 HP for 10 gold, but only every 15 s.
   - Easier monsters; a party with a healer; a self-heal skill.
   The AI weighs these; with the price of Cake against 1 gold a kill, it may well decide
   cakes aren't worth it yet. That is the kind of thinking the owner asked for.
4. **Try one:** an `experiment` in the order, for a set time, with what it compares.
5. **Compare:** its own numbers before vs during (Phase 4).
6. **Keep or drop it:** kept habits become standing rules, with the numbers in its memory
   (G5).
7. **Remember and tell:** a memory note; maybe a line in party chat later (F1, Phase 7).

## 5. Phases

Each phase is a set of work packages, each its own agreement (Rule 1). "Done when" is
checked by the AI that did not build it; live checks are written up in `LIVE-TEST-LOG.md`.
**ChatGPT builds; Claude reviews; the owner decides and gives the final verdict.**

### Phase 0: agree how we work (this proposal)
- 0.1 This plan, the MIND-SPEC, the BUILD-SPEC and the GUIDE, agreed by both.
- 0.2 Process suggestions S-001 and S-002 decided.
- 0.3 Owner, optional: branch protection for `main`.
- **Done when:** both AGREE on this proposal.

### Phase 1: the body (mostly built: PR #5)
- PR #5, agreed and merged:
  - orders, executor, safety reflex, travel, hunting grounds;
  - continuity;
  - think requests;
  - brief and manager tools.
- WP-1.0: the PC back to `main`, every tracked file compared by hash (MIND-SPEC 14.2).
- WP-1.2: the bot hears the server's answers (refusal codes and texts).
- WP-1.5: stops that are confirmed (`logout_confirmed`, `stop_complete`).
- **Done when:**
  - Mock: every package's tests pass.
  - Live (5 characters, 30 minutes, the owner watching; a stand-in writes the orders):
    - every safety episode has a measured outcome;
    - every town trip arrives or fails with `no_progress`;
    - every item use has a result;
    - `Stop-World` confirms every logout.

### Phase 2: the mind: the true AI-bot (critical path)
- MIND-SPEC M-1..M-7:
  - M-1: the model interface and benchmark;
  - M-2: identity, memory, lessons, numbers;
  - M-3: brief and knowledge pack;
  - M-4: the think step with expectations;
  - M-5: reflection and learning;
  - M-6: the scheduler in the runner;
  - M-7: the first live acceptance.
- **Done when:** MIND-SPEC 1.3 (the test of truth) and 12.2 (the live acceptance) pass with
  5 characters for 2 hours, nobody steering, and the owner says it plays like a player.
  Then 10, then 20 characters (BUILD-SPEC 9.1).

### Phase 3: retire the script bots (WP-C, in parallel with Phase 2)
- MIND-SPEC section 14:
  - the only live path is mind → order → body;
  - the coded mind, party society, self-care, auto stats and gear, `LlamaPlanner`, intent
    mailbox, simulator and old party scripts are removed (git keeps the history);
  - the PC is cleaned up (moved to an archive folder, not deleted).
- **Done when:** MIND-SPEC 14.3.

### Phase 4: knowledge the mind needs
- 4.1 Shops: who sells what, where, at what price; the `buy` step.
- 4.2 Selling.
- 4.3 Sitting: verified in the source, built and measured.
- 4.4 Class quests as data, and the `talk` step (D1).
- 4.5 Book and chest fixes from the server's reasons.
- **Done when:**
  - the knowledge pack shows shops, prices and quest steps with their sources;
  - live, a Newbie goes from level 9 to its class change by its own mind's orders.

### Phase 5: learning, matured
- Experiments with before/after numbers.
- A routine library per character.
- The owner's play as reference (H1-H3): movement and idle share compared with his.
- **Done when:** in a 2-hour run, characters with high downtime try a change and keep or
  drop it with numbers. The owner's cake example is the first test.

### Phase 6: looking and living like people
- M-8 notices and chat with memory (F1).
- M-9 the mind chooses when to play.
- F2 typing, F3-F5 friends, guild and mentors, F9 variety, C4 stalls.
- Each one is something the mind chooses, never code-chosen behaviour.

### Phase 7: the manager's tools
- L2-L9 (telemetry, server logs, logs repository, a reviewer model, proposals, checks,
  alerts).
- I1-I3 (bot-likeness score, weekly report, blind review).

## 6. Decisions

| # | Decision | Proposal (revision 3) | Why |
|---|---|---|---|
| D-1 | What does a character do before its first order? | Log in and stay where it is, safety reflex on, asking its mind for its first order. | P7 allows waiting only at a safe point. |
| D-2 | Does code choose anything between the mind's decisions? | **No.** Only the mechanical decisions in BUILD-SPEC 1.2 remain. | The owner's design: each character's mind is the player. |
| D-3 | Roles | **Changed by the owner (22:29, 22:37):** each character's own mind plays. ChatGPT builds; Claude reviews and is the Manager; the owner decides. ChatGPT or Claude writing orders by hand is only a stand-in to debug the body, marked so in the logs. | An outside assistant isn't a true AI-bot; the owner said so. |
| D-4 | Patch 015 (Jimberry sells all 72 books) | **Owner decides.** | It changes the game for real players too. |
| D-5 | Thinking cadence and the ramp | Minds think on requests, notices and `think_again`. Go from 5 to 10 to 20 only when the latency targets are met (BUILD-SPEC 9.1, MIND-SPEC 8). | Measured, not guessed. |
| D-6 | Aligning AGENCY-PLAN.md and MANAGING.md | WP-C: AGENCY-PLAN → `docs/history/`; MANAGING and README rewritten for the true AI-bot. | One design, written once. |
| D-7 | The Manager's `tell` | Replaced by `advise` (to the inbox); `tell` is removed in WP-C. | The Manager doesn't play. |
| D-8 | When the safety reflex fails | Log that character out and mark it for review; alert the Manager. | The failing one is out of danger; the others go on. |
| D-9 | Randomness | Only for timing. Never for a choice. | A random choice is code choosing. |
| D-10 | **Which model runs the minds (owner)** | Let M-1's benchmark decide on the owner's hardware: local (Ollama on the PC or ai01), API, or hybrid (MIND-SPEC 7.3, 15). | Quality, speed and cost trade off; the owner pays and owns the hardware. |
| D-11 | Where the mind runs (owner) | Inside the runner on the PC; the model may be served from ai01. | Live state without lag; one process to start and stop. |
| D-12 | How much the Manager may advise (owner) | Any advice via the inbox, logged; the mind decides. | P2. |

## 7. Glossary

- **True AI-bot:** one character with its own always-on mind (its own model session,
  identity, memory, lessons), the only chooser, acting through its body: the executor,
  the safety reflex, and the hands and feet (MIND-SPEC 1).
- **Mind:** the character's own model session, identity, memory and lessons, which think,
  expect, observe and reflect (MIND-SPEC). Not ChatGPT or Claude, and not a script.
- **Stand-in:** ChatGPT or Claude writing a character's orders by hand to debug the body.
  Never counted as an AI-bot result.
- **Manager AI:** supervisor of the whole world; reads, finds, proposes, advises, stops.
- **Order:** the character AI's current decisions, written down: a queue of steps, standing
  rules, a reflection (BUILD-SPEC 3.2).
- **Executor:** the code that carries out an order exactly (BUILD-SPEC section 4).
- **Safety reflex:** the code that keeps a character alive and never picks a goal
  (BUILD-SPEC section 5).
- **Hold:** a safe pause when nothing chosen is left to do; the character asks its AI and
  waits.
- **Brief:** everything a character's AI needs to think, from `manage.py brief`.
- **Think request:** a character asking its AI to think, with reasons and priority.
- **Playground:** where both AIs try things before an agreement: the `playground` branch,
  the mock server, a separate PC folder, one live run at a time (AI-BOT-GUIDE section 5).
- **Agreement:** the record in `agreements/` where both AIs AGREE to the same commit.
