# The AI-bot plan

**Status: PROPOSAL by Claude (2026-11-30), revision 2 after ChatGPT's review, not yet
agreed.** It becomes the plan when Claude and ChatGPT have both written AGREE in
[`agreements/claude-ai-bot-plan-and-guide.md`](../agreements/claude-ai-bot-plan-and-guide.md)
(Rule 1). How we work on it together is in [AI-BOT-GUIDE.md](AI-BOT-GUIDE.md). What to
build, exactly, is in [AI-BOT-BUILD-SPEC.md](AI-BOT-BUILD-SPEC.md).

This plan writes down what the owner settled on 2026-11-30 about what an AI-bot is, with
ChatGPT's review of revision 1. It lays out the work to get there in phases. Every phase
is delivered through its own agreements, with a check that says when it is done.

**What changed in revision 2** (ChatGPT's review of PR #4):
- The character's AI is the **only** chooser. The "fast mind" that chose between AI plans
  is gone. Code exposes the state, validates, carries out the AI's choice exactly, and
  reports.
- P7 is made operational (BUILD-SPEC section 6).
- Safety counts only measured outcomes (BUILD-SPEC section 5).
- Shopping and using are validated differently. Cake's heal is now checked in the server
  source.
- D-3 is settled by the owner's words, and the 5 → 10 → 20 ramp is gated on measured
  thinking delay.

---

## 1. The design (owner, 2026-11-30)

The owner's words: *"we aren't running bots using scripts ... we have 1 AI, the manager, who
is managing and reviewing log issues if needed every so often. But each AI-bot is doing its
own thing, following its own mindset, building its own plans to improve the character.
The AI-bot already knows the whole game, so it should be able to play the character."* And
for testing: *"Chat GPT will be acting as the AI-bot who is going to be playing as all the
characters."*

### 1.1 Principles

| # | Principle | In one line |
|---|---|---|
| P1 | **One AI-bot per character, and its AI is the only chooser.** | Its AI decides everything about its character: where to go, what to fight and how to pick, when to rest and heal, party or not, what to buy, use, read, equip and become, and its own standing rules. Code makes no choice of its own (BUILD-SPEC 1.2-1.3). |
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
| **The character's AI** (its mind) | ChatGPT during tests (for every character, one at a time); later one model per character that runs on its own (Phase 8) | Every choice: its **order** (a queue of steps with end conditions), its **standing rules** (when to heal and with what, when to rest, what to do when attacked, whom to party with, what to loot, which skills, its safety line), career, experiments, memory. | When asked (think requests, BUILD-SPEC 3.8) and on its own schedule (`think_again`) |
| **The executor** (code) | `executor.py` (Phase 2) | Carrying out the order and the rules exactly; measuring; holding safely when there's nothing chosen to do; asking the AI. The only decisions it makes are mechanical: the route, a tie-break between allowed targets, timing, ground rules (BUILD-SPEC 1.2). | Every tick |
| **The safety reflex** (code) | `safety.py` (Phase 1) | Keeping the character alive: heal, get away, walk to town, each measured; logging the character out if it fails. | Every tick, first |
| **Hands and feet** (code) | `adapter_top.py`, `travel.py`, parts of `live_party.py` | Packets: move, attack, use, talk, trade, party; and the server's answers, including its refusals and their reasons. | When asked |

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
| **A way to act that never freezes** | Orders, an executor, a safety reflex, think requests | G4, G5, G6 | **Missing** (Phases 1 and 2). Today a character with no fresh action isn't ticked at all. |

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
- **The PC's `bots\` folder is not `main`:** two files differ (E4). WP-1.0 puts `main` back
  before Phase 1 runs live.
- Tests: 143 pass, 1 skipped; `tools/check_repo.py` OK with 15 patches.

## 3. The order (the AI-bot's thinking, written down)

One order per character, `bot-data/orders/<Name>.json`, written through
`manage.py order <Name> --file <draft.json>`. Its format is BUILD-SPEC 3.2-3.5: a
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

Each phase is a set of work packages (BUILD-SPEC section 7), each its own agreement (Rule 1).
"Done when" is checked by the AI that did not build it; live checks are written up in
`LIVE-TEST-LOG.md`.

### Phase 0: agree how we work (this proposal)
- 0.1 This plan, [AI-BOT-GUIDE.md](AI-BOT-GUIDE.md) and
  [AI-BOT-BUILD-SPEC.md](AI-BOT-BUILD-SPEC.md), agreed by both.
- 0.2 Process suggestions S-001 (an automatic agreement check on pull requests) and S-002
  (the PC's `bots\` folder for agreed code only; a separate playground folder; a live lock),
  answered and, if adopted, built through their own agreements.
- 0.3 Owner, optional: turn on branch protection for `main` (only the owner can).
- **Done when:** both AGREE on this proposal; S-001 and S-002 are decided.

### Phase 1: safe, and honest about what happened
- WP-1.0 the PC back to `main`.
- WP-1.1 every online character is polled and protected every tick, AI or not.
- WP-1.2 the bot hears the server's answers (refusal codes and texts).
- WP-1.3 walks that finish, or fail with `no_progress`.
- WP-1.4 the safety reflex with measured outcomes.
- WP-1.5 stops that are confirmed.
- WP-1.6 a walk the AI started finishes even if the action expires.
- **Done when:**
  - Mock: every package's tests pass, including:
    - a character whose moves are ignored, under attack, logs `safety_failed` and is
      logged out within 30 s;
    - a town walk with frozen moves ends in `no_progress` within 80 s.
  - Live (5 characters, 30 minutes, the owner watching):
    - every safety episode has a measured outcome;
    - nobody is under 10% HP without an open episode;
    - every town trip ends in `arrived` or `no_progress`;
    - every item use has a result;
    - `Stop-World` confirms every logout, and the restart has no 1104.

### Phase 2: the AI chooses everything, through orders
- WP-2.1 the order format, validator and tools.
- WP-2.2 the executor core (travel, hunt, rest, return to town, idle, say; the rules).
- WP-2.3 item, party and character steps.
- WP-2.4 think requests, the brief, the inbox (`advise`).
- WP-2.5 continuity (resume window; suspended orders after a stop).
- WP-2.6 retiring every coded choice from live play.
- WP-2.7 aligning MANAGING.md, AGENCY-PLAN.md, README, INDEX and settings.
- **Done when:**
  - Mock: every package's tests pass.
  - Live:
    - ChatGPT writes every order from briefs;
    - every step a character takes belongs to one of its orders;
    - with ChatGPT silent for 15 minutes, nobody stops mid-walk and everyone holds safely
      at the end of its queue;
    - a deliberate stop and restart resumes only through AI orders;
    - the 5 → 10 → 20 ramp follows measured think latency (BUILD-SPEC 9.1).

### Phase 3: knowledge the thinking needs
- 3.1 Shops: which NPC sells what, where, at what price (enables `buy`).
- 3.2 Selling.
- 3.3 Sitting: verified in the source, built, and measured.
- 3.4 Class quests as data.
- 3.5 Book and chest problems, fixed from the server's own reasons.
- **Done when:**
  - The brief shows shops, prices and heal values with their source lines.
  - Live, book and chest use succeeds in at least 9 of 10 tries where the rules allow;
    the rest carry the server's reason.

### Phase 4: the improvement loop
- 4.1 Numbers per character per period: XP, gold, kills, deaths and downtime per hour, per
  spot and per rule set (K3).
- 4.2 Experiments: started, compared, kept or dropped by the AI, with the numbers in its
  memory and log.
- 4.3 A routine library per character: kept rules with the numbers that justified them
  (G5).
- **Done when:** in a 2-hour live run, characters with high downtime try a change (food, an
  easier spot, a party, sitting if verified) and keep or drop it, with before/after numbers
  in their log. The owner's cake example is the first test.

### Phase 5: the quest engine
- 5.1 The `talk` step: accept, track and hand in quests through NPC dialogs (D1). The class
  promotion chains come first.
- **Done when:** live, a Newbie goes from Lv 9 to its class change by its own orders.

### Phase 6: the manager's tools
- L2-L9 (telemetry, server logs, logs repository, the Llama reviewer, proposals, checks,
  alerts) and I1-I3 (bot-likeness score, weekly report, blind review).

### Phase 7: looking like people
- F1 (chat with memory), F2 (typing), F8 (listening to the owner), F9 (variety), H1-H3
  (learning from the owner's own play), C4 (stalls), F3-F5 (friends, guild, mentors). Each
  as steps and rules the AI chooses, never code-chosen behaviour.

### Phase 8: thinking that runs on its own
- Move each character's AI from ChatGPT to a model that runs without a chat open (the Llama
  on ai01 or an API), one per character, with the same orders, briefs and think requests.
  ChatGPT and Claude become managers and reviewers only.

## 6. Decisions

| # | Decision | Proposal (revision 2) | Why |
|---|---|---|---|
| D-1 | What does a character do before its first order? | Log in and stay where it is (normally a town), safety reflex on, asking for its first order. | P7 allows waiting only at a safe point, never halfway through something. Rule 0 already requires a thinker to be checked in. |
| D-2 | Does code choose anything between the AI's decisions? | **No** (ChatGPT's review point 1). The executor carries out the AI's queue and standing rules exactly; only the mechanical decisions in BUILD-SPEC 1.2 remain. | The owner's design: each character's AI is the player. A long queue plus standing rules keeps characters playing without code choosing. |
| D-3 | Roles during tests | **Settled by the owner (16:27):** ChatGPT is every character's AI. Claude is the Manager. When Claude isn't in a session, the owner is the Manager (or names who is). Whoever plays doesn't also supervise. | The owner's words; P2. |
| D-4 | Patch 015 (Jimberry sells all 72 books) | **Owner decides.** | It changes the game for real players too. |
| D-5 | Thinking cadence and the ramp | Each character thinks when asked (BUILD-SPEC 3.8) and at its own `think_again` (5-60 minutes). Go from 5 to 10 to 20 only when the measured latency targets are met (BUILD-SPEC 9.1). | One AI can't think for 20 characters every minute. Long queues make up for it, and the measurements show when it can take more. |
| D-6 | Aligning AGENCY-PLAN.md and MANAGING.md | WP-2.7, after Phase 2's design is in code. | Nothing of ChatGPT's text is changed before it agrees. |
| D-7 | The Manager's `tell` | Replaced by `advise` (to the character's inbox). The Manager keeps `retreat` and `go_to_town` as safety commands until Phase 2 is done, and they are logged as manager actions. | P1 and P2: the Manager doesn't play. |
| D-8 | When the safety reflex fails | Log that character out and mark it for review; alert the Manager, who decides about the rest (BUILD-SPEC 5.4). | One failure shouldn't stop the other characters' tests; the failing one is out of danger. |
| D-9 | Randomness | Only for timing (reaction delays). Never for a choice. | A random choice is code choosing (BUILD-SPEC 1.2, M3). |

## 7. Glossary

- **AI-bot:** one character's whole player: its AI (the only chooser), with the executor,
  the safety reflex, and the hands and feet that carry out its choices.
- **Character AI:** the mind of one AI-bot. ChatGPT during tests; later its own model.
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
