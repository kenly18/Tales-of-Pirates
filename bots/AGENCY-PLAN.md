# From a scripted party to players with minds — Claude, 2026-11-30

The owner's verdict after the first live runs: the bots work, but they act like bots.
One leader picks targets and everyone else follows. Regular players don't do that. This
document reviews why, and proposes how the live bots and the AI manager should work.
It builds on `ENHANCEMENTS.md` (sections F, G, L) and the research summary there.

## 1. What is running today, and why it feels scripted

| Layer | Today (live) | Effect |
|---|---|---|
| Who leads | Fixed in `party.toml` (`leader = ...`) | The same bot leads forever. |
| Who joins | Followers accept only the configured leader's invite and refuse everyone else | A party never forms or breaks up; it simply exists. |
| What followers do | Copy the leader's target, walk back to within 350 units of it, loot | Five bodies moving as one. Nobody has a reason of their own. |
| Where to go | One shared hunt route on one map; the leader rotates spots on a timer or when quiet | Same loop all session. ChatGPT's operator file can only pick a spot index. |
| Personal life | Reaction times, AFK, tilt, emotes, schedules (B/C items) | Good texture, but layered on top of "follow the leader". |
| Decisions with reasons | None logged; status is positions, HP and targets | A manager (AI or person) can't see *why* a bot does anything. |

The important finding: **the "mind" already exists, but only in the simulator.**
`player.py` has personalities (caution, aggression, sociability, greed, loyalty), memory
of spots (exp/min, deaths), and a chooser that picks an activity (hunt, town, rest,
follow, quest) with reasons. `society.py` forms parties by level and role, lets bots
decline invites, and makes members leave when levels drift. `brain.py` lets the AI advise
on where to hunt, with validation and a rules fallback. None of it is wired to the live
game. The live code (`live_party.py`) was written separately as "the minimum for a party
that plays together", and backlog item K1 (one shared brain for sim and live) was never
done. That gap is the whole problem.

### Live safety bug found in this review (ChatGPT's pilot, party 3 stuck at low HP)

`PartyMember._hunt` returns early when HP is under the floor. It doesn't clear the target,
step back, drink, rest or regroup. `_in_fight()` is true whenever the remembered target is
alive and visible, so the party counts as "in a fight" indefinitely. ChatGPT's retreat
order waited for the fight to end, so it never applied. The bots stood still at 16–72 HP
with targets set. Fixed first (phase 0 below).

## 2. The design: four layers, each with one job

```
  Manager AI (ai01, Llama)      minutes-hours   goals, daily plans, reflection, chat voice, log review
        │  intents (validated)    ▲ decision log + memory summaries
        ▼                         │
  Society (rules, in-process)   ~15 s           looking for group, invites, parties that form and dissolve,
        │                                       friends, etiquette, who is where
        ▼
  Mind (rules, one per bot)     ~3-10 s         "what do I want to do now and why": activity + reason
        │
        ▼
  Body (rules, one per bot)     every tick      survive, fight, heal, loot, move, travel (exists today)
```

**Body** is what `live_party.py`, `live_kit.py` and `adapter_top.py` already do well:
potions, skills, healing, looting, pathing, reaction times. It is refactored into
*capabilities* the mind calls (`fight_here`, `rest`, `retreat_to`, `travel_to`, `loot`,
`stay_near(group)`, `go_to_town`, `emote`, `say`), not one hard-coded leader/follower loop.

**Mind** (new `topbots/mind.py`, ported from `player.py` so sim and live share it, K1).
Every bot decides for itself, every few seconds, from:

- *Motivation* (G1, Yee): achievement, social, immersion weights, plus style modifiers
  (caution, aggression, greed). Stable per bot, seeded from its name, saved to its profile.
- *Needs:* HP/SP, potions left, bag space, gold, session time and fatigue, time since it
  last talked to anyone, boredom (same activity too long).
- *Goals:* level target, next class (quest), better gear, money for something, a map it
  hasn't seen, a person it likes who is online. Goals come from rules, and the manager AI
  can suggest them (layer 4).
- *Memory* (G3): spots (exp/min, deaths, crowding), people (time together, who healed me,
  who left mid-fight), places visited. Persisted per bot.

It scores activities with utility plus inertia (don't switch every tick) plus noise
(people aren't optimal):

| Activity | Pushed up by |
|---|---|
| Hunt solo / with my party | achievement, a level or quest goal, good memory of a spot |
| Rest (sit) | low HP/SP, caution; cheap and very human |
| Town run (sell, store, potions, repair) | bag nearly full, potions low, gear worn |
| Look for a party / invite people | social weight, being alone a while, a spot too hard solo |
| Help someone (heal, buff, assist a struggler) | social weight, a friend or low-level player nearby |
| Explore (walk to a new place, sightsee) | immersion weight, boredom, a map not yet seen |
| Chat / hang around town | social weight, after a run, friends online |
| Quest / class change | achievement, the next job is available |
| Short AFK, log off | session length, fatigue, schedule (C1/C2) |

Each decision is logged with its reason ("town: bag 46/48, 2 potions"), which is exactly
what the manager and the owner need to see (L1).

**Society** (port `society.py` to live): no fixed leaders. A bot that wants company says
"LF party" in chat and invites nearby players near its level, preferring roles it lacks.
Others accept or decline by personality and goal. Parties have a *purpose* ("hunt
Bubble Clams", "Herbalist quest", "go to Shaitan") and break up when it's done or after
30–120 minutes (F6; human parties rarely last over two hours). Members still have minds:
one says "brb" and walks to town, one leaves when its bag is full, the healer stays a few
steps back, and a member who disagrees with the spot can say so and leave. Inside a party,
movement is loose: stay in the same area, each picks its own target, and everyone helps
whoever is attacked. Nobody trails one leader at a fixed distance. Friends (F3) come from
time spent together, and the owner is invited too (F8). Etiquette (F7): don't steal another
player's monster, don't loot their drops.

**Manager AI** (Llama on ai01) is the slow, thoughtful layer. It does what a language
model is good at, and stays out of what it is bad at (fast, exact, safe control):

1. **Daily plans and goals (G4/G5).** At login and every hour or so, per bot: "today:
   reach level 15 and start the Herbalist quest; sell the conch fragments; party with Ayla
   if she's on." Output is a short list of *intents*, never moves or clicks.
2. **Reflection (G3).** Nightly, from each bot's memory: "I keep dying at the Oyster spot",
   "BotCleric always heals me". These become opinions the mind uses.
3. **Voice (F1/F2).** Turns the mind's draft lines ("LF party lv 12 Swordsman") into
   in-character chat, and answers the owner in party chat or whispers.
4. **Review and proposals (L6/L7).** Reads the daily decision logs and rollups, finds
   stuck bots, rising delays, repetitive patterns and bot-like statistics, and proposes
   setting changes as files for review.
5. **Population director.** Keeps the world believable as a whole: not all 20 bots on
   one map, a spread of activities and play times, a few new characters now and then.

The ChatGPT operator file from the pilot becomes one client of the same intent mailbox.

### The intent mailbox: how AI suggestions reach a bot safely

One small file or queue per bot (`intents/<bot>.json`). Each entry has `seq`, `verb`,
arguments, `reason`, `expires_at` and `source` (`llama`, `chatgpt`, `owner`). Allowed verbs
only:

| Verb | Example | Checked against |
|---|---|---|
| `set_goal` | level 15 / class Herbalist / gold 5000 | known goal types, achievable from the current state |
| `prefer_area` | garner, Bubble Clam spawn | spawn catalog; monster level vs the *weakest* member's level and HP |
| `seek_party` / `leave_party` | with BotCleric | online, level gap, not mid-fight |
| `say` | a line for local/party chat | `brain.clean_line`, length, no command characters, rate limit, never world spam |
| `take_break` / `log_off` | 10 min | schedule and session bounds |
| `retreat` | now | always allowed; the body runs it at once (emergency) |

The mind treats intents as strong preferences, not commands: it still refuses a spot that
is too dangerous, and ignores expired or invalid intents (logged as rejected, with the
reason). If the AI is slow, down, or wrong, the bots keep playing on rules (the existing
`brain.Advisor` principle). The AI never moves, fights, trades or uses GM commands itself
(ENHANCEMENTS J1/J2, L7).

**Why not let the AI drive each action?** A small model on ai01 takes seconds per answer;
20 bots needing a choice every few seconds would build a long queue, and one wrong answer could
walk a bot into a level-40 mob or spam chat. Players also don't think about each click;
they think about goals and react by habit. So: rules for reflexes and moment-to-moment
choices, AI for goals, meaning and words.

## 3. Use the simulator as the test bench

The simulator already runs bots for hours in seconds. Once the mind and society are shared
code (K1), every change can be judged in the sim before going live, against the measures
from the research (ENHANCEMENTS section 1 and I1):

- party durations: median under 2 h, few over 4 h;
- activity spread: interaction entropy near humans' 0.84 (bots measured 0.43);
- no bot online over about 6 h, play concentrated in evenings and weekends;
- bots spread over maps and spots, not one pile;
- deaths per hour and "stuck" incidents (target set, no damage, no movement): near zero.

Then live runs confirm it, with the same numbers computed from the decision log.

## 4. Order of work

| Phase | What | Done when |
|---|---|---|
| 0. Safety now | Low-HP behaviour: clear a stale target, step back toward the party/town, drink or rest, regroup; emergency retreat that doesn't wait for "out of combat"; judge spot danger by the weakest member; status shows target name, level and HP; stuck detector (target set, no HP change, no movement for N s) | ChatGPT's party-3 situation can't recur; covered by tests on the mock gate |
| 1. Decision log (L1) | JSON Lines per bot: every decision with its reason, every action, refusals, deaths, chat | The owner can read why each bot did what it did |
| 2. Mind, solo | `mind.py` shared with the sim; profiles (motivation, memory) saved per bot; bots hunt, rest, move between spots and go to town on their own | 20 bots logged in, none in a fixed party, each with different choices and reasons |
| 3. Society | Looking-for-group, invites, parties with a purpose that dissolve, loose party movement, friends, etiquette, owner invites | Parties form and break up during an evening; durations look human in the log |
| 4. Manager AI | Intent mailbox and validator; Llama daily plans, reflection, chat voice; ChatGPT operator moved onto the mailbox | Bots follow plausible plans; an AI outage changes nothing but flavour |
| 5. Director and review | Population spread, nightly review with proposals, bot-likeness score | A weekly report shows numbers moving toward the human ranges |

Blockers to plan around: town errands need NPC shops and storage (E1/E2) and map travel
(A4); class quests need D1. Until those land, the mind's town run is "go to town, rest,
come back", and its goals stay on the current map. Each of those items gives the mind
more real choices, so they rise in priority.

## 5. What stays the same

- Rules decide; the AI suggests. Everything it says is validated, with a fallback.
- Secrets stay local (`bot-accounts.toml`); logs uploaded to GitHub are redacted (L4).
- GM level 0 accounts, never the picture check, never PK the owner (J1/J2).
- Copilot builds, Claude verifies, review notes in `ENHANCEMENTS.md`, per the owner's process.

## 6. Status (2026-11-30, Claude)

Built on branch `claude/minds` and merged after tests:

| Phase | State |
|---|---|
| 0. Safety | Done for the new characters: the body stops fighting exactly where the mind starts retreating (no gap, so no freeze), a retreat drops the target and walks away toward mates or away from the threats, an Old Ticket home as the last resort; danger is judged by the weakest member; Newbies count as weaker. |
| 1. Decision log | Done: `bot-data/logs/<Name>-YYYYMMDD.jsonl` (decisions with reasons and scores, invites, party changes, plans, deaths, intents). |
| 2. Mind | Done: `topbots/mind.py` (profile, needs, memory, goals, activity choice); `topbots/live_character.py` (body driven by the mind). Not yet used by the simulator (K1). |
| 3. Society | Done: `topbots/live_society.py` (looking for group, invites by fit and liking, a shared plan by everyone's vote, re-planning when quiet or stale, leaving by each member's mind); etiquette (don't take another player's monster). |
| 4. Manager AI | Done: `topbots/manager.py` (intent mailbox with validation and acks, state files, Llama planner). Needs ai01 to try the planner for real. |
| 5. Director and review | Not started. |

Verified on the mock server only (tests/test_world.py, tests/test_mind.py), plus the
minds' choices on the real Garner spawn data. **Not yet run on the live server.**

## 7. "Know yourself" and a career (owner, live run 2026-11-30) — built 2026-11-30, mock-tested

The owner's point after the first live run: the characters still acted like bots. They
chose between five activities with no idea of the game: nobody read the Newbie Strike
book, nobody was heading anywhere. Three new pieces, all from the server's own files:

1. **Knowledge** (`topbots/knowledge.py`), loaded once by `run_world.py` from
   `resource_dir`: 411 skills with the `CanLearnSkill` rules (Character.cpp); 72 skill books
   (`Server.Player.Skill` in variable.lua; book 6050 = Newbie Strike, skill 475, Lv 1-10,
   0 points); the newbie chest chain (`NewbieChest` in ItemEffect.lua: 436 at Lv 5 gives the
   book and chest 437; then 437-443 every 5 levels to Lv 40, needing a class and free
   slots); the 10 class promotion quests (`SetProfession` missions: level, from-job, body
   types, and the quest steps players see); 482 NPCs (npclist.txt).
2. **Self-care** (`topbots/selfcare.py`): between fights, open chests that can be opened and
   read books whose skill can be learned now (the server's rules plus what the book says).
   Every use is checked against what the server reports (chest leaves the bag; skill appears
   in the skill bag); two failures and it stops and logs a struggle. Combat already casts
   learned damage skills (live_kit), so Newbie Strike is used once known.
3. **Career** (`topbots/career.py`): a class picked by personality among what the server
   allows for the body type, a second class, and steps in the server's order (chest, Newbie
   Strike, first-class promotion at Peter from Lv 10, class books, chests to Lv 40, level
   phases to Forsaken City at 30-45, second class at 40). Each step is done, now, next or blocked, with a
   reason. **Struggles** (a step blocked 15+ minutes, no level-up for longer than the usual
   pace, 3+ deaths in 30 minutes) go to the log at most once an hour each. The plan gives
   the mind a levelling goal, and the character chats about it now and then. Saved as
   `minds/<Name>.career.json`; shown in the state file.

The manager sees and steers it: `manage.py career <Name>`, `manage.py tell <Name>
choose_class class=Herbalist` (validated against the body type and current job), and
`manage.py report --hours N` (`topbots/report.py`): time per activity, resting share,
spots, party share, deaths and retreats per hour, levels, skills learned, struggles.

**Honest limits, next in this order:**

- **(a) Item use.** The bots open Jimberry's trade and can receive books, and Peter's
  custom Lv 10 first-job promotion was confirmed live. However, book and chest uses still
  time out without skill or chest confirmation, even after patch 013 was installed. A
  full bag also blocks book purchases; live selling is not implemented.
- **(b) Quest engine.** NPC talk works, but accepting and handing in the separate class
  quests is not automated. Peter's custom Go-Live route bypasses that quest chain.
- **(c) Gear.** Equipping chest gear by class (live_progress has the start of it).
- **(d) Map group.** GameServer01 exits while loading `magicsea` NPC scripts. Check its
  `exception.txt`; three other map groups stayed up in the latest run.
- **(e) Live check.** Continue under Rule 0 and compare `manage.py report` before and after
  the item-use fix. Record successful `learned` events, not merely book receipts.
