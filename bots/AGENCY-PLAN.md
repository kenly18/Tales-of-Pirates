# From a scripted party to players with minds — Claude, 2026-11-30

The owner's verdict after the first live runs: the bots work, but they act like bots.
One leader picks targets and everyone else follows. Regular players don't do that. This
document reviews why, and proposes how the live bots and the AI manager should work.
It builds on `ENHANCEMENTS.md` (sections F, G, L) and the research summary there.

## 1. Why the first live runs felt scripted (historical baseline)

This table describes the original leader/follower runner before the live mind and Society
were connected. It is not the current `run_world.py` design; current behavior and remaining
live blockers are recorded in sections 7 and 8 and in `LIVE-TEST-LOG.md`.

| Layer | Today (live) | Effect |
|---|---|---|
| Who leads | Fixed in `party.toml` (`leader = ...`) | The same bot leads forever. |
| Who joins | Followers accept only the configured leader's invite and refuse everyone else | A party never forms or breaks up; it simply exists. |
| What followers do | Copy the leader's target, walk back to within 350 units of it, loot | Five bodies moving as one. Nobody has a reason of their own. |
| Where to go | One shared hunt route on one map; the leader rotates spots on a timer or when quiet | Same loop all session. ChatGPT's operator file can only pick a spot index. |
| Personal life | Reaction times, AFK, tilt, emotes, schedules (B/C items) | Good texture, but layered on top of "follow the leader". |
| Decisions with reasons | None logged; status is positions, HP and targets | A manager (AI or person) can't see *why* a bot does anything. |

The important finding at the time: **the "mind" existed only in the simulator.**
`player.py` has personalities (caution, aggression, sociability, greed, loyalty), memory
of spots (exp/min, deaths), and a chooser that picks an activity (hunt, town, rest,
follow, quest) with reasons. `society.py` forms parties by level and role, lets bots
decline invites, and makes members leave when levels drift. The later `run_world.py`
implementation connects per-character minds and Society to live play; the current issue
is making the individual local-model planner active and checking its choices in a live run.

### Live safety bug found in this review (ChatGPT's pilot, party 3 stuck at low HP)

`PartyMember._hunt` returns early when HP is under the floor. It doesn't clear the target,
step back, drink, rest or regroup. `_in_fight()` is true whenever the remembered target is
alive and visible, so the party counts as "in a fight" indefinitely. ChatGPT's retreat
order waited for the fight to end, so it never applied. The bots stood still at 16–72 HP
with targets set. Fixed first (phase 0 below).

## 2. The one AI-player design (owner requirement, 2026-11-30)

```
  Game/world facts + each character's memory and goals
                             │
                             ▼
  That character's AI player chooses its next action
       (local Ollama, or ChatGPT/Claude through the validated mailbox)
                             │ one checked action
                             ▼
  Game controller sends movement, combat, item and dialogue controls
       immediate safety rules may interrupt for survival
                             │ observed result
                             └──────────────> character memory and next decision
```

**The character AI is the player.** Each character gets the full curated game reference
and the Go-Live server's loaded tables: every map and its monster ranges, legal class paths,
class skill books, current-area spawns and drops, usable inventory, progression rules,
and that character's memory and recent outcomes. Its response must select one direct,
validated action. It should use observed XP, deaths, crowding, travel failures, party history
and item results to keep or change its plan.

**There is no rule-only player fallback.** With `character_ai_provider = "external"`,
`run_world.py` waits until ChatGPT or Claude writes that character's action through
`manage.py tell`; without an active character action, that character does not move. ChatGPT
can play while this session is active, but this conversation cannot be called by the PC
process or keep thinking between turns. For unattended play, configure a persistent model
provider. Ollama is an option, not a requirement of the design.

The controller translates a chosen action into game packets, handles timing/pathing, checks
server rules, logs what happened and can interrupt for immediate survival. It does not pick
a backup route when an AI action is missing, stale, invalid or exhausted. The shared Society
layer handles invitations and party coordination after characters choose to seek or leave a
party. Each result is returned to that character's memory and next decision.

The validated mailbox is the same interface for local model actions and ChatGPT/Claude
actions. It checks area keys and danger against the weakest party member, verifies inventory
items/books and legal class options, rate-limits chat and records accepted/rejected outcomes.
It does not permit raw packets, GM commands or solving anti-bot checks.

### Capability boundary

Combat, movement, healing, travel, looting and item use are controller capabilities, not a
second player design. The AI selects what to do; the controller makes the selected action
safe and executable. If no valid character decision is available, wait and report it. The
one-second loop is for state observation and urgent safety, not a substitute player that
chooses a route while the character AI is unavailable.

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
| 4. Character AI | Intent mailbox and validator; each character has an asynchronous local-model plan informed by server tables and guides; supervisor reviews the group | Every character produces its own validated plan; the fast loop continues without waiting for inference |
| 5. Director and review | Population spread, nightly review with proposals, bot-likeness score | A weekly report shows numbers moving toward the human ranges |

Blockers to plan around: town errands need NPC shops and storage (E1/E2) and map travel
(A4); class quests need D1. Until those land, the mind's town run is "go to town, rest,
come back", and its goals stay on the current map. Each of those items gives the mind
more real choices, so they rise in priority.

## 5. Rules that stay in force

- Each character AI chooses its action. The game controller executes that choice and applies immediate survival safeguards; it does not choose a replacement route when no choice is available.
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
| 4. Character AI | The per-character planner receives server-backed map/drop/book/chest facts and the complete curated class/map guide. The world waits for an accepted character action instead of moving under a rule-only fallback. `character_ai_provider = "external"` lets ChatGPT/Claude act through the validated mailbox; Ollama remains an optional persistent provider. Live confirmation is still required. |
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

## 8. Per-character AI and responsive loop — 2026-11-30

The PC did not have Ollama installed or running. The earlier supervised run therefore mixed
rule-selected activity with occasional ChatGPT direction. That fell short of the owner's
single-design requirement: each character AI must be the player, not a script that sometimes
accepts AI suggestions.

The character action pipeline now supports two ways to provide the same character AI choice:
the local Ollama planner, or the active ChatGPT/Claude session through the external mailbox.
It does not create two character designs:

- Each character receives its own current state, profile, memory, career, party, inventory,
  usable items, legal class and skill-book roadmap, full map/monster index, current-area
  drop facts, and the global class/map/gameplay guide.
- `character_ai_provider = "external"` needs no Ollama. The active ChatGPT/Claude manager
  reads each character's state and sends one direct action via `manage.py tell`. A character
  waits in place until it has its own valid action; the runner has no rule-only route fallback.
- `character_ai_provider = "ollama"` asks each local model asynchronously at the configured
  interval and after important state changes. Inference is staggered and does not block
  another character. A valid action controls the character until it expires.
- The one-second loop handles observation, game controls and urgent safety. It does not
  authorize the local mind or Society heuristics to replace a missing character decision.
- Server tables and observations remain authoritative. Outside-server guides can advise
  on class roles and map tactics but cannot add items, drops, maps, coordinates or access
  rules. Returned intents are checked against the current server and character before use.
- `manager.require_character_ai = true` means no character moves without its own AI choice.
  External mode waits for the active assistant manager; Ollama mode requires the selected
  model and stops the world if an agent goes stale. `manage.py status` shows each character's
  provider, active/waiting state and most recent action.
- The PC's Ollama installation/model is not available, so no local-model or live AI run is
  claimed. The assistant can act through the external mailbox only while this session is
  active; it cannot run continuously inside the PC process between turns.
- Quest dialogue/class promotion and several item/shop flows are still capability gaps. The
  character AI can recognize these needs from server data, but must not claim they completed
  until an observed server result confirms them.
