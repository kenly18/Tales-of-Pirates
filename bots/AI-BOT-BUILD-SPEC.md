# The AI-bot build spec: what to build, exactly

**Status: PROPOSAL by Claude (2026-11-30), revision 3, not yet agreed.** It is part of the
agreement [`agreements/claude-ai-bot-plan-and-guide.md`](../agreements/claude-ai-bot-plan-and-guide.md)
together with:
- [AI-BOT-PLAN.md](AI-BOT-PLAN.md) (what and why);
- **[AI-BOT-MIND-SPEC.md](AI-BOT-MIND-SPEC.md) (the mind of a true AI-bot: the critical
  path)**;
- [AI-BOT-GUIDE.md](AI-BOT-GUIDE.md) (how we work).

**This document is the body**: orders, executor, safety reflex, continuity. Most of it is
built in PR #5 (`claude/wp-2-orders-executor`). The body never chooses. The character's own
mind (MIND-SPEC) chooses everything, through orders.

The owner asked for a plan detailed enough for ChatGPT to build from (2026-11-30 18:27).
This document is that plan. It sets out:

- the contract: who chooses what (section 1);
- the evidence from today's code, logs and server source (section 2);
- the data formats (section 3);
- the executor (section 4);
- the safety reflex (section 5);
- continuity when anything is interrupted (section 6);
- the work packages, each with files, functions, tests and checks (section 7);
- the mock server additions, the live checks, the measurements and the review checklist
  (sections 8-11).

**What agreeing to it means.** Both of us agree to sections 1-6 (the contract and formats)
and the list of work packages in section 7. Each work package is still built on its own
branch and merged through its own agreement (Rule 1). While building one, the builder may
find a detail here that is wrong. If so, the fix goes into this document in that same
agreement, so this document always matches `main`.

**Words used.** *MUST* / *MUST NOT* are requirements a reviewer checks. *MAY* is allowed
but optional. A number marked *(setting)* lives in `world.toml` and can be tuned without a
code change; any other number is a constant changed only by agreement.

---

## 1. The contract: who chooses what

The owner's design (AI-BOT-PLAN section 1) and ChatGPT's review of revision 1 together give
one rule: **the character's AI is the only thing that chooses what its character does.
Code exposes the game state, validates the AI's choice, carries it out exactly, and reports
what happened.** The one exception is the safety reflex (1.4), which protects the
character's life and never chooses a goal.

### 1.1 The character AI chooses

The character AI is **the character's own mind** (MIND-SPEC): its own always-on model
session, with its own identity, memory and lessons. ChatGPT or Claude writing orders by hand
is only a stand-in to debug the body (MIND-SPEC 13), never the AI-bot. The mind chooses
everything about play:

- what to do now and next: an ordered queue of steps (3.3), each with its own end
  conditions;
- where to go, where to hunt, which monster types, and how to pick among them;
- its standing rules (3.5): when to heal and with what; when to rest and whether to sit;
  what to do when attacked outside a hunt; whom to accept into a party; what to loot;
  which skills to use; its safety line; what happens after a safety episode;
- items: what to use, buy, equip, and where to spend stat points;
- party, chat and breaks;
- its career, its experiments, and what it writes in its memory;
- whether to resume an interrupted order or give a new one.

### 1.2 The code may decide only these mechanical things

This list is complete. Anything not on it is a choice, and belongs to the AI.

| # | Mechanical decision | Rule the code follows |
|---|---|---|
| M1 | **The route** between two points the AI named | The terrain path search (`terrain.find_path`). Re-plan on no progress (4.2, travel). |
| M2 | **Which monster, among those the AI allowed** | The AI's `pick` rule exactly. Ties go to the smaller distance, then the lower entity ID. With none in sight, walk to the next spawn point of an allowed monster in the area, in the catalog's order. No randomness. |
| M3 | **Timing**: reaction delays and spacing between actions | Jitter of 0.3-1.5 s on reactions, so the character doesn't act at machine speed. Jitter MAY change *when* something happens. It MUST NOT change *what* happens. |
| M4 | **Ground rules** (J1-J4, F7) | Never attack a monster another player is fighting. No PK. Chat at most once a minute. Never answer the anti-bot picture check: stop that character and alert. |
| M5 | **Protocol upkeep** | Polling packets, heartbeats, standing up before walking, re-sending a lost move leg, reconnecting after a disconnect. |
| M6 | **The safety reflex** | Section 5, only. |
| M7 | **Running out of what the AI asked for** | A step whose end condition is met ends; a step that cannot go on fails with a reason. Either way the code goes to the next step, or holds (4.3). |

### 1.3 The code never

- picks a goal, a destination, a hunting area, a monster type, an item, a shop, a party
  action, a chat line, a break, a class, a stat or a piece of gear;
- replaces an order that failed, ran out or expired with one of its own;
- uses randomness to make a choice (only timing, M3);
- logs the world out because one character's AI is slow (6.1);
- counts a request it sent as a success. A walk is a success when the character arrived, a
  heal when HP went up, an item use when the bag or the skill list changed.

### 1.4 The safety reflex (the one exception)

The reflex (section 5) runs every tick for every online character, whether or not its AI
has answered. It heals, gets away, and walks to town, in that order, and measures whether
each one worked. It MUST NOT pick a goal. Once the character is safe, what happens next is
the AI's choice: either the rule it set in advance (`after_safety`, 3.5) or a new order.

### 1.5 The Manager AI

The Manager AI supervises: it reads status, reports, careers, logs and alerts, and stops the
world for safety. It never writes orders and never plays a character. Its advice goes to the
character's **inbox** (`manage.py advise`, WP-2.4). The character AI reads the inbox in its
brief and decides whether to follow it. Today's `manage.py tell` writes straight into the
character's action mailbox. Under this contract that would be the Manager playing, so
`tell` is replaced by `advise` (decision D-7 in the plan).

---

## 2. Evidence: what today's code, logs and server show

Each work package in section 7 points back to these. Line numbers are `main` at 80ff93e
(cbfbd02 changed only COORDINATION.md). Server C++ lines are Mothanna's pinned commit
`35d9e8f` as stored in git. The go-live build applies our patches on top, and patches 003
and 013 shift `Character.cpp`. Where that matters, both numbers are given, and the
function name is the reference that doesn't move. The PC's copy is
`go-live-server-build\bots\`, staged and read on 2026-11-30 at 23:32 UTC.

| # | Finding | Where |
|---|---|---|
| E1 | **With external AI, a character with no fresh action is not ticked at all.** Nothing runs through `tick()` for it: no packet handling there, no potion, no retreat, until an action arrives. | `run_world.py` 370-381: `if active: ch.tick()`. |
| E2 | **With Ollama, one character's stale AI logs the whole world out.** | `run_world.py` 391-399 (`stale_ai` ... `break`). |
| E3 | **On `main`, `go_to_town()` returns `None`**, so the emergency path always logs `town_return_failed` and `_do_town` always logs `return_started: false`. | `adapter_top.py` 1494-1495. |
| E4 | **The PC runs code that is not on `main`.** `adapter_top.py` (changed 14:51 PC time) makes `return_to_spawn()` fall back to a single `move_to()` toward the map start and return `True`. `live_character.py` (15:30) adds a `return` after leaving a party. Both predate Rule 1 (16:27). So in the 14:55 run, `return_started: true` meant only that one leg of the walk was sent; nothing followed it for 120 s (E5). | PC files compared with `main`. |
| E5 | **`move_to()` sends only the first leg of a long route.** Its own comment: *"on a long trip it returns the first leg and the bot re-plans as it goes"*. `_do_town` sends one leg, then idles for 90 s (`town_until`), then sends another after 120 s. This is what Bot3Cleric did from 20:20 to 20:30 UTC: at 3% HP, out of potions, a town action every 120 s, never arriving. | `adapter_top.py` 1418-1440; `live_character.py` 609-624; `Bot3Cleric-20261130.jsonl`. |
| E6 | **The Old Ticket can never save a character in danger.** The server refuses it below half HP or half SP: *"have at least half of your maximum HP and SP in order to teleport"*. | `GameServer/resource/script/calculate/ItemEffect.lua`, `Ticket()`; `TicketSys.Ticket[3141]` in `variable.lua` 2697. |
| E7 | **The bot hears a refused item use but files it under pickups.** The server answers a failed use with `CMD_MC_NOTIACTION` (508), `enumACTION_ITEM_FAILED` (15) and a reason code. When a script refuses, it first sends the reason as text in `CMD_MC_SYSINFO` (517) and then answers code 3, `enumITEMOPT_ERROR_UNUSE`. The packet carries the client's own action ID. The bot throws that ID away (`r.u32()  # action packet ID`), files the failure against `_pending_pick`, and doesn't read 517 at all. So `selfcare.py` reports *"the server didn't take it"* with no reason. Bot3Cleric logged this for Heal (3206) and Vigor (3205). | `Character.cpp` `ItemOprateFailed` (5512 pinned; 5528 in the patched build); `CharacterCmd.cpp` 987-1011 (`g_chUseItemFailed`, `return enumITEMOPT_ERROR_UNUSE`); `NpcScript.cpp` 566 (`lua_SystemNotice` → `CCharacter::SystemNotice`, `Character.cpp` 2003-2017 pinned, 2005-2019 patched, which sends `CMD_MC_SYSINFO`); `CharacterPrl.cpp` 1983-1991 (`m_ulPacketID`); `adapter_top.py` 1093-1119; `selfcare.py` 150-152. |
| E8 | **Skill books can refuse for reasons the server prints**: already learned, outside the level range, or an internal failure. | `ItemEffect.lua`, the `Server.Player.Skill` branch (around line 6501). |
| E9 | **Food heals by a source table, and Cake's effect is now verified.** Cake (1849) heals 180 HP with a 1 s cooldown; Bread (1848) 80 HP, 1 s; Apple (1847) 20 HP, 15 s. All go through `ItemMedKit`, which refuses at 0 SP, in a stall or on a boat. ItemInfo base prices: Apple 10, Bread 55, Cake 180. Cake is in at least two NPC trade lists (`r_talk03`, `r_talk28`). Which NPCs and maps those are, the real trade price, and use during a fight are **not yet verified** (WP-3.1). The bot already loads this table (`RestoreTable`). | `variable.lua` 358-360; `ItemEffect.lua` `ItemMedKit` (line 570); ItemInfo.txt; `MisScript/NpcScript01.lua` 747, 2258; `live_kit.py` 52. |
| E10 | **Sitting is skill 202, and its effect is not verified.** skillinfo.txt describes Sit as *"Increases HP recovery rate by 3 times"*, through `Skill_Zx_Use` / `Skill_Zx_Unuse`. Those functions are not in the scripts staged so far (the staged `calculate\` folder has only 4 files). The pose is 16, sent as `enumACTION_SKILL_POSE` (21). While seated, the server refuses a move request (`FailedActionNoti(... EXISTACT)`). The bot's `sit()` does nothing today. | `CharacterPrl.cpp` 2525-2566 and 2017; `CommFunc.h` 250 (`g_IsSeatPose`: pose 16); skillinfo.txt row 202; `adapter_top.py` 1473. |
| E11 | **Code makes choices today, many of them random.** Code choices: the mind's activity choice; switching spots after stuck; tilt breaks; AFK; whether to help a mate; target "curiosity" and "mistakes"; greeting chatter; potion thresholds jittered ±. | `live_character.py` 316 (`_think`), 474, 636-648; `live_party.py` 357-365, 431, 487-505, 543, 749; `live_kit.py` 197. Full list in WP-2.6. |
| E12 | **The logout event is written before the logout is sent**, and nothing records whether the gate hung up, so a stop can't be confirmed from the logs. | `run_world.py` 272-287; `adapter_top.py` 1770-1787. |

---

## 3. Data formats

### 3.1 Files and folders (all under `bot-data\`, never committed)

| Path | Written by | Read by | What |
|---|---|---|---|
| `orders/<Name>.json` | `manage.py order` (atomic: write a temporary file, then rename) | runner | The character's current order (3.2). |
| `orders/<Name>.ack.json` | runner | the AI, through `manage.py order-show` | The result for each order and field (3.7). |
| `orders/<Name>.state.json` | runner, at every step change and every 10 s | runner on restart | Executor state for continuity (3.11). |
| `think/requests.jsonl` | runner (append-only) | `manage.py think-queue`, `think-stats` | Every think request and when it was answered (3.8). |
| `inbox/<Name>.jsonl` | `manage.py advise` (append-only) | the brief | Manager advice to that character (1.5). |
| `alerts.jsonl` | runner (append-only) | the Manager, `manage.py alerts` | Things a human or the Manager must see now (3.10). |
| `logs/<Name>-<date>.jsonl` | runner | everyone | Events, with the new types in 3.9. |
| `minds/<Name>.memory.jsonl` | runner, from `memory` in orders | the brief | What the character chose to remember. |

### 3.2 The order (schema 1)

One order per character at a time. A new order either replaces the queue or adds to it.

| Field | Type | Required | Validation | Meaning |
|---|---|---|---|---|
| `schema` | `1` | yes | equals 1 | Format version. |
| `character` | string | yes | equals the file's name | Whose order it is. |
| `order_id` | string | filled by the tool | unique; increasing per character | `<Name>-<UTC yyyymmddThhmmssZ>-<n>`. |
| `answers` | string | no | an open think-request ID for this character | Which request it answers; used to measure latency. |
| `by` | string | yes | `chatgpt`, `claude`, `ollama:<model>` or `api:<model>` | Who thought it. |
| `mode` | `replace`, `append` or `resume` | yes | `resume` only when a suspended order exists (6.2) | `replace`: the current step stops at its next safe point (4.4) and this queue runs. `append`: the steps go after the current queue. `resume`: carry on with the suspended queue; `rules` MAY change. |
| `queue` | list of 1-12 steps | yes, unless `mode` is `resume` | each step as 3.3 | What to do, in order. |
| `rules` | object | yes on a character's first order; later only the keys that change | each key as 3.5 | Standing rules. They last until changed. |
| `think_again` | `{"after_minutes": 5-60}` | yes | range | When to ask the AI again even if the queue isn't done. Event requests (3.8) come anyway. |
| `career` | `{"class": name, "then": name, "why": text}` | no | classes this body and job may take (`knowledge.classes_for`) | The character's own career plan. It is shown in the brief and changes nothing by itself; the class quest is a step (Phase 5). |
| `experiment` | object | no | as in AI-BOT-PLAN section 4; at most one running | The thing it is trying, and what it compares. |
| `reflection` | string, 1-600 characters | yes | not empty | Its reasoning in first person (P8). Logged with the order. |
| `memory` | list of up to 5 strings, ≤ 200 characters each | no | | Appended to its memory file. |

Example (the values are an illustration; areas, monster IDs and skills come from the brief):

```json
{
  "schema": 1, "character": "Bot3Cleric", "by": "chatgpt", "mode": "replace",
  "answers": "Bot3Cleric-req-0042",
  "reflection": "26% to 3% in 26 s at Oysters: they hit too hard for me alone. Back to Clams 6, where I earned 70 xp/min, and heal with Bread instead of standing still. Bread is 55 g for 80 HP; I have 410 g.",
  "think_again": {"after_minutes": 15},
  "rules": {
    "safety": {"retreat_hp": 40, "after_safety": "hold_and_ask"},
    "heal_items": [{"item_id": 1848, "at_hp": 55, "in_fight": true}],
    "rest": {"below_hp": 45, "until_hp": 85, "sit": false},
    "when_attacked": "fight_back",
    "invites": {"accept_from": ["Bot3Leader"], "others": "decline"},
    "loot": "own_kills",
    "combat": {"skills": [475], "support": null},
    "on_death": "revive_town",
    "gold_reserve": 100
  },
  "queue": [
    {"do": "travel", "args": {"to": "garner:bubbleclam:6"}, "why": "my best spot last session"},
    {"do": "hunt", "args": {"area": "garner:bubbleclam:6", "targets": ["Bubble Clam"], "pick": "nearest",
                            "leash": 900},
     "until": {"minutes": 25, "level": 13}, "why": "level 13 before Peter"},
    {"do": "return_town", "args": {"via": "walk"}, "why": "check my numbers in town"}
  ],
  "memory": ["Oysters at Lv 12: too strong alone (26%→3% in 26 s)."]
}
```

(Monster names are the ones the brief lists for that area.)

### 3.3 Step types

Every step has `do`, `args`, `why` (1-200 characters, required) and, where listed, `until`.
The tool numbers them `s1`, `s2` and so on. The steps marked *(v1)* are built in Phase 2.

| `do` | `args` | `until` | Validation (static: when written; live: when started) | Done when | Fails with |
|---|---|---|---|---|---|
| `travel` *(v1)* | `to`: an area key, `npc:<name>`, `town`, or `{"map", "x", "y"}` | none (it ends on arrival) | The place exists in the world catalog. Same map, or a route the catalog knows. | Within 700 of an area or point; within 200 of an NPC; for `town`, as `return_town`. | `no_progress`, `unreachable`, `map_unknown` |
| `hunt` *(v1)* | `area`, `targets` (monster names as the brief lists them, 1-6; live entities carry names, not table IDs), `pick` (`nearest`, `lowest_hp`, `assist_party`), `leash` (300-1500), `loot` (optional: overrides the rule) | required; any of 3.4 | Area exists. Every target spawns there. The area's top monster level is at most the character's level + `max_level_gap` *(setting, 3)*; in a party, the lowest member's level counts. | An `until` condition is met, and the fight in progress has ended (4.2). | `no_targets` (none seen for 5 min in the area), `no_progress` (walking in), `area_unsafe` (the level rule broke, for example a weaker member joined) |
| `rest` *(v1)* | `sit` (bool; only once WP-3.3 has verified sitting) | required: `hp_pct`, `sp_pct` and/or `minutes` | `sit` refused until verified (E10). | An `until` condition is met. | none (attacks go to `when_attacked` and the reflex) |
| `return_town` *(v1)* | `via`: `walk`, `ticket` or `ticket_else_walk` | none | `ticket`: owns an Old Ticket and the level allows it (E6). Live: HP and SP at least 50% of max, else `ticket` fails and `ticket_else_walk` walks. | Map changed to the town map, or within 700 of the town start (`map_starts`). | `no_progress`, `ticket_refused` (with the server's text) |
| `use_item` *(v1)* | `item_id`, `count` (1-20) | none | Static: the item exists and is usable by this character. A book needs `knowledge.book_usable` (job, level, not learned); a chest needs `chest_openable` (level, free slots); food or potion needs a row in the restore table. Live: in the bag now, or bought by an earlier step in the same queue. | For each use: the bag count drops, or the book's skill appears in the skill bag, within 6 s. | `refused` with the server's code and text (E7), `not_in_bag`, `no_answer` |
| `buy` *(Phase 3)* | `npc`, `item_id`, `count`, `max_gold` | none | That NPC's trade list has the item (WP-3.1). Price × count ≤ `max_gold` ≤ gold − `gold_reserve`. **The item need not be in the bag.** | The bag gains the items and gold drops by the price. | `not_sold_here`, `too_expensive`, `bag_full`, `refused` |
| `party` *(v1)* | `op` (`invite`, `accept`, `leave`), `who` | none | `invite`: `who` is online and not in a full party. `accept`: an open invite from `who`. `leave`: in a party. | The roster shows it. | `no_invite`, `refused`, `timeout` |
| `say` *(v1)* | `channel` (`local`, `party`), `text` (1-80 characters) | none | Not more than once a minute (M4). No links, no trade spam. | Sent. | `rate_limited` |
| `idle` *(v1)* | `emote` (optional pose 18-22) | required: `minutes` 1-30 | | Time is up. | none |
| `spend_points` *(v1)* | `{attr: n}` (str, con, agi, dex, sta, acc) | none | Points available. The AI decides the build (the plan's "Never recommend ACC/dexterity" advice is in the guide, not the validator). | The attributes changed. | `refused` |
| `equip` *(v1)* | `item_id` | none | In the bag; the level, job and body allow it (ItemInfo). | The look or bag changed (`adapter_top.equip`). | `refused` |
| `talk` *(Phase 5)* | `npc`, `options` | none | | | |
| `sell` *(Phase 3)* | `npc`, `items` | none | | | |

### 3.4 `until` conditions (any one ends the step)

`minutes` (1-120), `level` (reached), `kills` (1-500), `hp_pct` (≥), `sp_pct` (≥),
`bag_free_at_most` (0-20), `gold_at_least`, `item_count` (`{"item_id", "at_least"}`).
`hunt` and `idle` MUST have `minutes` as a cap (at most 120), so no step runs forever.

### 3.5 Rules (standing; each key replaces the old value as a whole)

| Key | Shape | Bounds and validation | Used by |
|---|---|---|---|
| `safety` | `{"retreat_hp": 20-60, "after_safety": "hold_and_ask" or "resume_when_hp", "resume_hp": 50-100}` | `resume_hp` is required with `resume_when_hp`. The hard floor of **15%** is a constant, not a rule. | Section 5. |
| `heal_items` | list of `{"item_id", "at_hp": 10-90, "in_fight": bool}`, in the AI's order of preference | Each item has an HP row in the restore table (E9). Owning it is checked when it would be used; if it isn't owned, the item is skipped and `rule_skipped` is logged once per episode. | Executor and reflex, phase A. |
| `rest` | `{"below_hp": 10-90, "until_hp": 20-100, "sit": bool}` | `until_hp` > `below_hp`. `sit` refused until WP-3.3. | Between fights in `hunt`, and in hold. |
| `when_attacked` | `fight_back` or `retreat` | | Outside `hunt` steps (travel, rest, idle, hold). |
| `invites` | `{"accept_from": [names], "others": "decline" or "ask"}` | | Executor. `ask` opens a priority-1 think request (3.8). |
| `loot` | `all`, `own_kills` or `none` | | `hunt`, unless the step overrides it. |
| `combat` | `{"skills": [skill IDs], "support": null or {"heal_skill", "mate_hp_below"}}` | Each skill is in the character's skill bag. Used in list order when off cooldown and SP allows; otherwise a basic attack. | `hunt`, `fight_back`. |
| `on_death` | `revive_town` | (only one option in v1) | Executor. |
| `gold_reserve` | 0 or more | | `buy`. |

### 3.6 Validation

- **Twice.** `manage.py order` validates against the knowledge files and the latest
  `state/world.json` snapshot, so the AI hears about a mistake at once. The runner
  validates again against the live state when the order arrives and when each step starts.
  The runner's answer counts.
- **Field by field.** A refused step or rule key is listed with its reason; the rest of
  the order still applies, unless the refused part is the first step of a `replace` queue.
  In that case the whole order is refused, so the character doesn't start on step 2 by
  accident.
- **Shopping vs using** (ChatGPT's review point 4): `buy` checks the vendor, the price and
  the budget, not the bag. `use_item` and `heal_items` check usability from the source, and
  ownership when used.
- **Unverified facts are refused, not guessed.** A field that depends on something marked
  unverified (sitting, a vendor's location, a quest step) is refused with
  `unverified: <what>` until the work package that verifies it is merged.

### 3.7 The ack (`orders/<Name>.ack.json`)

```json
{"order_id": "...", "status": "accepted | partly_accepted | refused",
 "at": "...", "refused": [{"path": "queue[1].args.targets[0]", "why": "doesn't spawn in garner:bubbleclam:6"}],
 "running": "s1", "think_request_answered": "Bot3Cleric-req-0042", "latency_s": 212}
```

### 3.8 Think requests

A think request asks the character's AI to think. **At most one is open per character**;
new reasons are added to it, and it takes the highest priority among them.

| Priority | Reasons |
|---|---|
| **1, urgent** | `safety` (after an episode, with `after_safety: hold_and_ask`); `death`; `step_failed`; `invite_ask`; `safety_failed` (the Manager is alerted too) |
| **2** | `login` and `session_start` (no order yet, or a suspended one); `queue_empty` (holding); `order_refused` |
| **3** | `queue_low` (the last step has started, or under 3 minutes of queue left); `think_again` (its time is up); `level_up`; `experiment_end`; `advice` (the inbox has something new) |

A request line in `think/requests.jsonl`:
`{"id", "character", "reasons": [...], "priority", "opened_at", "state_ref", "answered_by", "answered_at", "latency_s"}`.
It is answered by the next order that **arrives** for that character, accepted or not: a
refused order is an answer too, and opens a new `order_refused` request. While a request is
open, the runner re-announces it after 60, 120, 240, then every 300 s (`think_request_retry`).

### 3.9 New log events (`logs/<Name>-<date>.jsonl`)

All have `schema`, `ts`, `bot`, `type`. Events about the same interruption share an
`episode` ID (`ep-<Name>-<n>`).

| `type` | Fields | When |
|---|---|---|
| `order` | `order_id`, `by`, `mode`, `status`, `refused`, `answers`, `latency_s`, `reflection` | An order arrives. |
| `step_start` / `step_end` | `order_id`, `step`, `do`, `args`; `step_end` adds `result` (`done`, `failed`, `replaced`, `interrupted`), `why`, `seconds`, `measures` | Each step. |
| `travel` | `step`, `phase` (`start`, `leg`, `repath`, `arrived`, `no_progress`), `from`, `to`, `pos`, `remaining`, `repaths` | Travel and every walk inside other steps. Legs are logged at most every 10 s. |
| `hold` | `reason`, `since`, `episode` | Entering hold (4.3). |
| `pause` / `resume` | `episode`, `reason`, `step`, `pos`, `map`, `progress`; `resume` adds `how` (`auto_transient`, `ai_order`, `ai_resume`, `rule_after_safety`) and `after_s` | Section 6. |
| `safety_start` / `safety_phase` / `safety_outcome` | `episode`, `trigger`, `hp`, `phase` (A, B, C), `tried`, `hp_start`, `hp_min`, `hp_end`, `moved`, `seconds`, `result` (`healed`, `escaped`, `arrived_town`, `failed`, `died`) | Section 5. |
| `item_use` | `item_id`, `action_id`, `result` (`ok`, `refused`, `no_answer`), `code`, `code_name`, `server_text` | Every item use, from any step or the reflex. |
| `think_request` / `think_request_retry` | `id`, `reasons`, `priority`, `attempt` | 3.8. |
| `rule_skipped` | `rule`, `why` | A rule could not apply (for example, a heal item not owned). |
| `logout_sent` / `logout_confirmed` / `logout_unconfirmed` | `reason`, `episode` | WP-1.5. Replaces today's single `logout` event, which stays as an alias for one release. |
| `struggle` | as today, plus `route_no_progress`, `safety_failed`, `ai_slow`, `item_refused` | |

### 3.10 Alerts (`alerts.jsonl`, and one console line each)

`{"ts", "level": "stop" | "warn", "bot", "what", "detail", "episode"}`. `stop` alerts:
`safety_failed`, `picture_check`, `login_1104_after_stop`. `warn` alerts: hold waiting for
the AI over 120 s *(setting)*, `ai_unavailable` (no order for 10 minutes *(setting)* while
holding), `route_no_progress` twice in 10 minutes, `item_refused` three times for one item.

### 3.11 Persisted executor state (`orders/<Name>.state.json`)

`{"order_id", "queue_index", "step_state" (the step's own progress: travel target and
best distance, hunt start time and kills), "rules", "status" (running, holding, suspended,
needs_review), "suspended_reason", "saved_at"}`. It is written at every step change and
every 10 s, and read at login (section 6).

---

## 4. The executor

`topbots/executor.py`: one `Executor` per online character, ticked by the runner every loop
(WP-1.1). It owns the order and the queue. The safety reflex (`topbots/safety.py`) runs
first on every tick and can pause the executor.

### 4.1 States

| State | Meaning | Leaves to |
|---|---|---|
| `NO_ORDER` | Logged in; no order yet, or only a suspended one (6.2). The character stays where it logged in; normally that's a town. Opens a priority-2 request. | `RUNNING` (order or `resume`) |
| `RUNNING(step)` | Carrying out step *k* of the queue. | next step; `HOLD`; `SAFETY`; `DEAD`; `OFFLINE` |
| `HOLD(reason)` | Nothing chosen to do: the queue ran out, a step failed, or it's after a safety episode or a death (4.3). | `RUNNING` (a new order, or `resume_when_hp`) |
| `SAFETY(phase)` | The reflex is running (section 5). The step is paused, not ended. | `RUNNING` (resume by rule); `HOLD(safety)`; `OFFLINE` (safety failed) |
| `DEAD` | Waiting to revive (`on_death`). | `HOLD(death)` |
| `OFFLINE` | Disconnected, stopped, or logged out after `safety_failed`. | `NO_ORDER` or `RUNNING` (resume, section 6) |

### 4.2 Each step as a small state machine

- **travel:**
  1. Path to the target (M1) and send the first leg (`move_to`).
  2. Each tick: if the leg is finished (within 50 of its end, or no movement for 2 s), send
     the next leg.
  3. Progress is the remaining path distance. It must fall by 100 *(setting)* every
     20 s *(setting)*. If it doesn't, re-path from the current position (up to 3 times),
     then fail with `no_progress`.
  4. Arrived when within the step's radius.

  A walk is never stopped halfway because the AI is late: only arrival, `no_progress`, the
  reflex, death, a disconnect, a shutdown, or a valid `replace` order (4.4) stop it.
- **hunt:** sub-states `TRAVEL_IN` (as travel, to the area's center), `SEEK`, `FIGHT`,
  `LOOT`, `REST_BETWEEN`.
  - `SEEK` uses only `targets` within `leash` of the center, by `pick` (M2), and excludes
    monsters another player is fighting (M4). With nothing in sight, it walks to the next
    spawn point of a listed target in the area (the catalog order, round-robin: mechanical,
    not a choice).
  - `FIGHT` uses `combat.skills` in order (3.5). `support`, if set, comes first when a mate
    is below its line.
  - `REST_BETWEEN` starts when HP < `rest.below_hp` and nothing is attacking, and ends at
    `rest.until_hp`.
  - At an `until`: no new target is picked, the current fight finishes, loot is picked up,
    and the step ends.
  - Measured per step: kills, XP gained, gold gained, minutes resting, deaths. These are the
    plan's improvement-loop numbers.
- **rest:** stand or (once verified) sit, until a condition is met. Attacks are handled by
  `when_attacked` and the reflex.
- **return_town:**
  - `ticket`: only if the live check passes (E6). Send the use and wait up to 10 s for a
    map change; on a refusal, record the server's text and fail with `ticket_refused`.
  - `walk`: travel to the town start.
  - `ticket_else_walk`: walks when the ticket can't be used.
- **use_item:** for each use:
  1. Record `action_id → (item, grid, time)`.
  2. Send the use.
  3. Within 6 s, look for the result: a bag or skill change means success; `ITEM_FAILED`
     with that action ID means refusal (take the code, plus any 517 text received in the
     1 s before it). With neither, it's `no_answer`.
  4. Log `item_use`.
- **party / say / idle / spend_points / equip:** send, then confirm through the matching
  server packet (roster, chat echo, attributes, look/bag), within 5 s.

### 4.3 Hold

Holding is a pause at a safe point, not a choice.

- No new targets and no walking. The reflex and `when_attacked` stay on.
- `rest` is used if HP is below `rest.until_hp`, sitting only if verified.
- The character answers invites by `rules.invites`.
- It opens a think request (3.8) and logs `hold`.
- After 120 s a `warn` alert goes out; after 10 minutes, a `struggle: ai_slow` and an
  `ai_unavailable` warn. The character still does not choose anything; the Manager decides
  whether to stop.

### 4.4 A `replace` order arriving mid-step

The current step ends at its next safe point:

- travel: at once;
- hunt: when the current fight ends (or at once if the new first step is `return_town`);
- use_item: after the pending result arrives (at most 6 s).

It logs `step_end result=replaced`. Then the new queue starts.

### 4.5 Timing

Every reaction waits a jitter of 0.3-1.5 s (M3). The jitter function is the only place in
`executor.py` and `safety.py` that may use `random`, and a test checks that (WP-2.6).

---

## 5. The safety reflex (`topbots/safety.py`)

### 5.1 Server facts it is built on

- The Old Ticket is refused below 50% HP or SP (E6), so emergency escapes are on foot.
- Food and potions heal by the restore table (E9), and fail at 0 SP or on a boat.
- A seated character can't walk until it stands (E10).
- Refusals come with a code and often a text (E7).

### 5.2 Triggers (checked first on every tick, for every online character)

- HP below `rules.safety.retreat_hp` while something attacks it; or
- HP below the hard floor of **15%** for any reason; or
- a burst: HP falls by 20 percentage points or more within 5 s.

Before the first order there are no rules yet, so the floor and the burst apply on their own.

### 5.3 Phases, each measured

| Phase | Does | Checked by | Counts as success when |
|---|---|---|---|
| **A: heal** | Uses the first owned, off-cooldown item in `heal_items` (with `in_fight` allowed). Below the hard floor with no rule item available, it MAY use any owned item with an HP row in the restore table, logged as `tried: any_heal` (a safety exception, not a choice). | The HP packets within 3 s; `ITEM_FAILED` by action ID | HP went up. A refusal is logged with the server's reason. |
| **B: get away** (if still attacked, or if A failed) | Stops attacking. Walks 600-900 away from the attackers' center, toward a living party mate if there is one (today's `_do_retreat` geometry), using a walkable point. | Position | Moved ≥ 150 within 3 s; otherwise one re-path at another angle, then go to C. **Escaped** when no damage for 5 s and no attacker within 600. |
| **C: walk to town** (if B didn't escape, or HP is still below the floor) | The travel machine to the map's town start, with tighter checks. The ticket is used only if HP and SP are at least 50%. | Remaining distance | Falls by 100 every 10 s. Arrived = `arrived_town`. |

Every episode ends with exactly one `safety_outcome`, with its numbers. Attempts are logged
as `safety_phase` and **never count as success**.

### 5.4 When safety fails

`failed` means one of:
- no progress for 15 s in phase C;
- HP below 5% with damage continuing after B was tried;
- an episode running for 120 s without a success.

Then:
1. Log `struggle: safety_failed` and a `stop` alert with the episode.
2. Do what `[safety] on_failure` says *(setting; tests: `logout_character`)*: log that
   character out the client's way (WP-1.5) and mark it `needs_review` in its state file.
   The runner doesn't log it in again this session until `manage.py clear <Name> --by <who>`.
3. The Manager stops the session if a stop condition in AI-BOT-GUIDE 7.3 is met.

### 5.5 After a success

The character stays where the episode ended; that is the safe point. It rests (if HP is
below `rest.until_hp`), then follows `rules.safety.after_safety`:

- `resume_when_hp`: at `resume_hp`, the paused step continues. Logs `resume`, how
  `rule_after_safety`. A hunt step re-enters the area through `TRAVEL_IN`.
- `hold_and_ask` (the default the guide recommends): `HOLD(safety)` and a priority-1 think
  request.

### 5.6 The reflex never

- picks a new area or goal;
- buys anything;
- logs the world out;
- changes a rule.

It MAY end the step it paused only by failing (5.4) or because the AI replaced it.

---

## 6. Continuity (P7, made operational)

### 6.1 What happens on each interruption

| Reason | Noticed by | What continues | What is logged | How it resumes | Who decides next |
|---|---|---|---|---|---|
| **AI late** (request open past its target) | the think queue | the current step, to its end (a walk to its destination); then hold | `think_request_retry` | an order arrives | the AI |
| **Order refused** | the validator | the previous order, unchanged | `order` with `refused`; request `order_refused` | a valid order | the AI |
| **AI absent** (holding 10 min) | the runner | hold (safe; rests) | `warn` alert `ai_unavailable`; `struggle: ai_slow` | an order | the AI; the Manager may stop |
| **Route no progress** | the travel monitor | nothing new: the step fails; hold where it is, reflex on | `travel no_progress` with from, to, pos, remaining, repaths; `step_end failed`; `struggle: route_no_progress` | an order | the AI |
| **Safety** | the reflex | section 5 | `safety_*`; `pause` / `resume` with the same episode | `after_safety` | the AI's rule, or the AI |
| **Death** | the game | revive by `on_death` | `died`, `revived`, `hold death` | an order | the AI |
| **Disconnect** (one character) | a socket error | nothing; the state file keeps the step and its progress | `pause reason=disconnect` | Logged back in within 10 min *(setting: resume_window)*: the same step continues (`resume how=auto_transient`; a walk re-paths from where it is). Later: `NO_ORDER` with the old order suspended, and a `session_start` request. | the AI's own order; after the window, the AI |
| **Server down** (half the characters or more disconnect within 10 s) | the runner | the same as a disconnect, but logins retry with backoff | world `server_down`; per character `pause reason=server_down` | the same rule as a disconnect, counted from when the server answers again | the same |
| **Manager lease expires** (Rule 0) | the lease check | nothing: an intentional stop | per character `pause reason=lease_expired` and `logout_*`; world `shutdown` | the next session: `NO_ORDER` with the order marked suspended | the AI (`resume` or a new order) |
| **Owner stop** (`STOP` file, `Stop-World.bat`) | the runner | nothing: an intentional stop | as above, `reason=owner_stop` | as above | as above |
| **Runner exits** (Ctrl+C, `--minutes`) | the runner | nothing: an intentional stop | as above, `reason=runner_exit` | as above | as above |

### 6.2 Transient vs intentional

- **Transient** (AI late, refused, absent; disconnect; server down): the AI's existing
  order stays in force and resumes on its own inside the resume window.
- **Intentional** (lease, owner stop, runner exit, safety failed): the order is
  *suspended*. Only the AI can resume it, with `mode: resume`, because hours may have
  passed.

### 6.3 Correlation

Every `pause` has an `episode`. The matching `resume` (or the order that replaced it)
carries the same ID, so `manage.py report` can list every interruption with its reason,
duration and how it ended. An episode with no end is shown as open.

---

## 7. Work packages

### 7.0 Order, branches and who builds

ChatGPT builds; Claude reviews. The owner asked Claude for this plan so that ChatGPT can
build from it (2026-11-30 18:27). Either may take a package the other has not started, if
the other agrees in its record. Each package is a branch `chatgpt/<wp>-<topic>` with its
record in `agreements/`.

**Where things stand (2026-11-30 23:00):** Claude built a first version of WP-1.3, 1.4
(most of it), 1.6 and 2.1-2.5, plus hunting grounds, in PR #5, at the owner's request
(22:05). It needs ChatGPT's review and AGREE.
- Left from this document:
  - WP-1.0 (PC back to `main`);
  - WP-1.2 (the server's answers);
  - WP-1.5 (confirmed stops);
  - the parts of WP-2.3 not built: `spend_points` and `equip`;
  - WP-2.6 and 2.7, which became **WP-C** (MIND-SPEC 14);
  - Phase 3 (knowledge).
- **The critical path is the mind:** MIND-SPEC M-1..M-7.

| Phase | Package | Depends on | Size |
|---|---|---|---|
| 1 | WP-1.0 PC back to `main` | none | S |
| 1 | WP-1.1 Always poll, always protect | 1.0 | S |
| 1 | WP-1.2 Hear the server's answers | 1.0 | M |
| 1 | WP-1.3 Walks that finish | 1.0 | M |
| 1 | WP-1.4 Safety reflex with measured outcomes | 1.1, 1.2, 1.3 | L |
| 1 | WP-1.5 Stops that are confirmed | 1.0 | S |
| 1 | WP-1.6 An AI-started walk finishes | 1.3 | S |
| 2 | WP-2.1 Orders: format, validator, tools | none to build (offline); used live after Phase 1. **Owner priority: may be built in parallel with Phase 1** | M |
| 2 | WP-2.2 Executor core | 2.1 | L |
| 2 | WP-2.3 Item, party and character steps | 2.2 | M |
| 2 | WP-2.4 Think requests, brief and inbox | 2.1 | M |
| 2 | WP-2.5 Continuity | 2.2, 2.4 | M |
| 2 | WP-2.6 Retire code discretion from live play | 2.2, 2.3 | M |
| 2 | WP-2.7 Align the other docs and settings | 2.6 | S |
| 3 | WP-3.1 Shops; 3.2 Selling; 3.3 Sitting; 3.4 Class quests as data; 3.5 Book and chest fixes | Phase 2 (3.5 needs only 1.2) | M each |

**Owner priority (2026-11-30 20:53): real live judgment by the AI, not scripts.** Phase 2 is
what gives the AI every choice, so after WP-1.0 the builder MAY work on WP-2.1 and WP-2.2
offline (mock tests only) alongside Phase 1. Nothing from Phase 2 runs live before Phase 1
is merged.

Every package MUST: keep the full test suite green (`cd bots && py -3 -m unittest discover
-s tests`); keep `py -3 tools/check_repo.py` OK; say which E-findings and contract sections
it implements; and not change any behaviour outside its list without saying so in its
record.

### WP-1.0 PC back to `main`

- **Goal:** the PC's `bots\` equals an agreed `main` commit before any Phase 1 work runs
  live (E4).
- **Do:**
  - Deploy `main` as in AI-BOT-GUIDE section 6, and compare every file by hash.
  - The two PC-only edits are not carried over. The walk fallback is replaced by WP-1.3;
    the `return` after leaving a party goes into WP-2.6 if still wanted.
- **Done when:** a handoff line reads "PC `bots\` = main <sha>, compared N files, 0
  different".

### WP-1.1 Always poll, always protect

- **Goal:** no online character goes unprotected while its AI is quiet (E1, E2). It does
  not add any choosing.
- **Files and functions:**
  - `live_character.py`: split `tick()` (277) into
    - `safety_tick(now)`: poll the connection, track HP history, run the safety reflex
      (WP-1.4; until it lands, today's retreat and potion code: `_do_retreat` and the kit's
      potion use);
    - `act_tick(now)`: everything else, today's `_act`.
  - `run_world.py` 360-390: for every online character every loop, call `safety_tick`.
    Call `act_tick` only where the gate allows it today (an active AI action or plan).
    Keep `character_ai_status`.
  - `run_world.py` 391-399: replace the world logout for a stale Ollama AI with per-character
    hold, a `warn` alert and an `ai_slow` struggle. Rule 0 (the lease) still logs the world
    out.
- **Tests (mock):**
  - `test_quiet_ai_character_still_drinks`: no action; the mock hurts it to 30%; it drinks
    a potion within 3 s.
  - `test_quiet_ai_character_still_polls`: no action for 60 s; no disconnect, and the
    heartbeat is answered.
  - `test_stale_ollama_holds_not_world_logout`: a planner returns nothing for one character;
    the others stay online; one alert is written.
- **Done when:** these pass. Live is checked with WP-1.4.

### WP-1.2 Hear the server's answers

- **Goal:** every item use, pickup and ticket ends with a known result and the server's
  reason (E7, E8).
- **Files and functions (`adapter_top.py`):**
  - Add `MC_SYSINFO = 517` (`CMD_MC_BASE + 17`, NetCommand.h 306). Parse it as one
    sequence string (`Character.cpp` 2016: `WRITE_SEQ(packet, szTemp, len + 1)`) into
    `self.notices`, a deque of `(time, text)` keeping the last 50.
  - `MC_NOTIACTION` (1093): keep the action packet ID instead of discarding it.
  - Every `CM_BEGIN_ACTION` that is an item use or pickup records
    `self.pending_actions[action_id] = (kind, item_id, grid, sent_at)`.
  - On `ACTION_ITEM_FAILED`, match the action ID. Store
    `(time, action_id, kind, item_id, code, code_name, text)`. `text` is the newest notice
    received at most 1 s before.
  - Add `ITEM_ERRORS` for the missing codes from `EItemOptRet` (CompCommand.h 257-275),
    including 18 `expired`.
  - Add `use_item_result(action_id) -> ("ok" | "refused" | "pending", detail)`.
- **Other files:**
  - `selfcare.py` `_check` (134-153) uses it. A refusal logs `item_use result=refused` with
    the code and text, and does not retry an item the server refused for a lasting reason
    (already learned, level, job).
  - `live_party.py` 712 (pickup failures) reads pickups from the matched list.
- **Tests (mock):** the mock's `use_item` and `use_scripted` send a 517 text before
  `fail(s, 3)` for a refused book.
  - `test_book_refusal_has_server_reason`: a book already learned; the event has code 3
    and the text.
  - `test_pickup_failure_not_confused_with_use`: a pickup failure and a use failure in the
    same second are matched to the right actions.
  - `test_ticket_refused_below_half_hp`: the mock adds E6's rule and text.
- **Done when:** the tests pass. Live: the next run's `item_use` events for books and chests
  all carry a result, and any refusal carries the server's text (this feeds WP-3.5).

### WP-1.3 Walks that finish

- **Goal:** one travel machine for every walk, which measures progress and ends in
  `arrived` or `no_progress` (E3, E4, E5).
- **Files and functions:**
  - New `topbots/travel.py`: `class Travel(conn, target, radius, label)` with
    `step(now) -> "walking" | "arrived" | "no_progress"`, implementing 4.2 travel (legs,
    100-per-20 s progress, 3 re-paths), and logging `travel` events.
  - `adapter_top.py`:
    - `go_to_town()` returns a `Travel` to the map's town start (or `None` if the map is
      unknown), instead of "started".
    - `return_to_spawn()` only uses the ticket, after checking HP and SP ≥ 50% (E6), and
      returns `"ticket_sent"`, `"ticket_refused: <why>"` or `None`.
  - `live_character.py`:
    - `_do_town` (609) and `_continue_emergency_return` (574) use `Travel` and log its
      outcome.
    - `_travel` (405) becomes a thin wrapper around `Travel`.
    - `town_until` idling starts only after `arrived`.
- **Tests (mock):** the mock gets a `freeze_moves` switch that ignores move requests.
  - `test_town_walk_arrives`: the trip spans several legs; `arrived`; the position is
    within 700 of the start.
  - `test_town_walk_no_progress`: with `freeze_moves`, `no_progress` comes within 80 s and
    a `route_no_progress` struggle is logged.
  - `test_return_started_never_counts`: no event with `return_started: true` appears
    without a later `arrived` or `no_progress`.
- **Done when:** the tests pass. Live: every town trip in a 30-minute run ends in `arrived`
  or `no_progress`, with positions in the log.

### WP-1.4 Safety reflex with measured outcomes

- **Goal:** section 5, built and proven (ChatGPT's review point 3).
- **Files and functions:**
  - New `topbots/safety.py`: `class SafetyReflex(ch, restores, travel_factory, settings)`
    with `step(now) -> None | "paused"`, plus the episode bookkeeping and the events in
    3.9.
  - `live_character.safety_tick` calls it. Today's `_do_retreat` geometry moves into phase
    B. `_continue_emergency_return` is removed (phase C replaces it).
  - `run_world.py`: `needs_review` characters are not logged in again (6.2). There is a
    `[safety]` section in `world.toml`: `on_failure`, `hard_floor_pct` (read-only, logged
    at start), `burst_pct`, `burst_seconds`.
  - `manage.py clear <Name> --by <who> --reason <text>`.
- **Tests (mock):** the mock gets `attacker(name, dps)`, a monster that keeps hitting.
  - `test_safety_heals_and_measures`: `retreat_hp` 40; owns Bread with `at_hp` 55 and
    `in_fight`; an `attacker` brings HP from 50% under 40%; the episode opens with trigger
    `retreat_hp` and ends `healed` with `hp_end > hp_start`.
  - `test_safety_triggers_exactly`: one case per trigger in 5.2, and the cases that must
    **not** open an episode:
    - attacked under `retreat_hp` → opens (trigger `retreat_hp`);
    - under 15% with no attacker → opens (`hard_floor`);
    - a fall of 20 points within 5 s → opens (`burst`);
    - at 25% falling slowly with no attacker and `retreat_hp` 20 → no episode.
  - `test_safety_escapes`: no heal items; `escaped` with `moved ≥ 150`.
  - `test_safety_walks_to_town_when_cornered`: escape fails; phase C `arrived_town`.
  - `test_safety_failed_logs_out`: `freeze_moves` plus an attacker; within 30 s:
    `safety_failed`, a stop alert, `logout_confirmed`, `needs_review`.
  - `test_no_ticket_in_danger`: owns an Old Ticket at 20% HP; no ticket use is sent.
  - `test_reflex_does_not_choose`: after `escaped` with `hold_and_ask`, the character
    holds; no travel to any area starts.
- **Done when:**
  - Mock: all pass.
  - Live (5 characters, 30 minutes, the owner watching, AI-BOT-GUIDE 7.6):
    - every time one of 5.2's triggers is met (checked from the logged HP, attackers and
      the character's `retreat_hp`), a `safety_start` with that trigger follows within 1 s
      and a `safety_outcome` with measured numbers within 120 s;
    - no character is under 10% without an open episode;
    - for this first run every character's `retreat_hp` is at least 40 (ChatGPT's Q-3
      answer: a conservative line while attacked; the 15% floor stays provisional and is
      tuned only from observed damage and response times).
  - Any `failed` result logged the character out. An attempted action without an outcome
    counts as a failure of this package.

### WP-1.5 Stops that are confirmed

- **Goal:** a stop can be proven from the logs (E12; ChatGPT's 15:50 note).
- **Files and functions:**
  - `adapter_top.logout()` returns `True` when the gate closed the connection within the
    wait (the reader thread ended), `False` otherwise.
  - `run_world.go_offline` (272) logs `logout_sent`, then `logout_confirmed` or
    `logout_unconfirmed`, with the reason (`owner_stop`, `lease_expired`, `runner_exit`,
    `safety_failed`).
  - The world log gets `shutdown {reason}` and finally `stop_complete {confirmed: n,
    unconfirmed: [names]}`.
  - `Stop-World.bat` prints the `stop_complete` line.
- **Tests (mock):**
  - `test_stop_confirms_each_logout`: 3 characters; STOP; 3 `logout_confirmed` and
    `stop_complete confirmed=3`.
  - `test_relogin_after_stop_no_1104`: log in again at once and get no 1104 (the mock
    already models 1104).
- **Done when:** the tests pass. Live: after `Stop-World`, `stop_complete` lists all
  characters as confirmed, and a new start logs everyone in with no 1104.

### WP-1.6 An AI-started walk finishes

- **Goal:** under today's action mailbox (before orders), an action that expires or loses
  its AI mid-walk doesn't leave the character standing halfway (ChatGPT's review point 2).
- **Files and functions:**
  - `run_world.py` gate: a character with a `Travel` in progress that an AI action started
    keeps `act_tick` running until the travel ends, then holds.
  - `pause` and `resume` events with `reason=ai_expired` and the travel's numbers.
- **Tests (mock):**
  - `test_expired_action_walk_completes`: a `prefer_spot` with 1 minute; the walk takes 2;
    `arrived`, then hold, with no new choice.
- **Done when:** the test passes. Live is covered by the WP-1.4 run.

### WP-2.1 Orders: format, validator and tools

- **Goal:** sections 3.1-3.8, the AI's single way to play a character.
- **Files and functions:**
  - New `topbots/orders.py`:
    - dataclasses `Order`, `Step`, `Rules`;
    - `validate_static(raw, knowledge, snapshot) -> (order | None, refusals)`;
    - `validate_live(order, ch, now) -> refusals`;
    - `OrderBox(dir, ch, events)` with `poll(now)` (every 2 s on mtime, as `IntentBox.poll`
      in `manager.py` 130), `ack(...)` and atomic writes.
  - `manage.py`:
    - `order <Name> --file f.json --by <who>` (validate, fill in `order_id` and
      `written_at`, write atomically, print the ack preview);
    - `order-show <Name>` (the current order, the ack, the step running);
    - `check-order <Name> --file f.json` (validate only).
  - `IntentBox` stays for one release, read-only for characters on orders: if both exist,
    the order wins and the intent is acked `superseded`.
- **Tests:**
  - `test_order_schema_fields`: every row of 3.2 and 3.5, accepted and refused.
  - `test_buy_needs_vendor_not_bag`: `buy` accepted without the item in the bag once the
    shop table exists, and refused with `unverified: shops` before WP-3.1.
  - `test_use_needs_bag_and_usability`.
  - `test_heal_item_needs_restore_row`: Cake is accepted (E9); an item with no restore row
    is refused.
  - `test_first_replace_step_refused_refuses_order`.
  - `test_order_id_increases_and_atomic_write`.
- **Done when:** the tests pass, and ChatGPT has written and checked a sample order for each
  step type with `check-order` against a real `world.json` snapshot.

### WP-2.2 Executor core

- **Goal:** section 4 for `travel`, `hunt`, `rest`, `return_town`, `idle` and `say`, plus
  the rules `safety`, `heal_items`, `rest`, `when_attacked`, `loot`, `combat` and
  `on_death`.
- **Files and functions:**
  - New `topbots/executor.py`: `class Executor(ch, travel_factory, knowledge, events)`
    with `tick(now)`, `load(order)`, `state() -> dict`, `pause(reason) -> episode`,
    `resume(episode, how)`.
  - Reuse `live_party` mechanics as hands and feet only: `_loot`, `_attack` and the
    cooldown and SP checks in the kit.
  - `live_character.act_tick` hands over to `Executor.tick` when the character has an order.
  - `run_world.py`: `act_tick` runs for every character on orders. The mailbox gate is
    removed for them.
- **Tests (mock):**
  - `test_queue_runs_in_order`: travel, then hunt (kills 2), then return_town.
  - `test_hunt_only_listed_targets`: a second monster type nearby is never attacked unless
    it attacks first and `when_attacked=fight_back`.
  - `test_pick_rule_deterministic`: two equal targets, the same choice every run (seeded
    and unseeded).
  - `test_rest_between_fights_by_rule`.
  - `test_until_minutes_caps_hunt`.
  - `test_hold_on_queue_empty_requests_ai`.
  - `test_replace_mid_hunt_finishes_fight`.
- **Done when:** the tests pass. Live (5 characters, 30 minutes, ChatGPT writing orders):
  every character runs only steps from its orders (checked by matching each `step_start`
  to an order), and holds when its queue runs out.

### WP-2.3 Item, party and character steps

- **Goal:** `use_item`, `party`, `spend_points` and `equip`; `rules.invites`.
- **Files:** `executor.py`, using WP-1.2's results. `live_character._handle_invites` (363)
  becomes the executor's invite rule.
- **Tests (mock):**
  - `test_use_item_confirms_by_bag_or_skill`.
  - `test_use_item_refusal_fails_step_with_reason`.
  - `test_invite_rule_accepts_listed_declines_others`.
  - `test_invite_ask_opens_priority1_request`.
  - `test_spend_points_confirmed`.
  - `test_equip_confirmed`.
- **Done when:** the tests pass. Live: Newbie Strike (6050) is learned through a
  `use_item` step the AI chose, confirmed in the skill bag.

### WP-2.4 Think requests, brief and inbox

- **Goal:** section 3.8 and the AI's reading material.
- **Files and functions:**
  - New `topbots/think.py`: `ThinkQueue(dir, events)` with
    `open(name, reason, priority)`, `answered(name, order_id)`, `retry_due(now)` and
    `stats(hours)`.
  - `manage.py`:
    - `think-queue`: open requests by priority, then age.
    - `brief <Name>`: one document with
      - the state (`character_state`, `manager.py` 347);
      - knowledge for its level (`live_game_knowledge`, 385);
      - the current order and ack, the open request and its reasons;
      - the last 20 events that matter (steps, safety, items, struggles);
      - its numbers (`report.character_report`) and its career;
      - its memory (last 20 notes) and inbox;
      - nearby players and its party;
      - the server facts it may need (E6, E9, E10 as data, each marked verified or not).
      The brief is capped at 24 KB, like today's planner prompt.
    - `think-stats --hours n`: p50 and p95 latency per priority, holds, and time spent
      waiting for the AI as a share of online time.
    - `advise <Name> --by <manager> --text "..."`: replaces `tell` for steering (D-7).
      `tell` keeps only `retreat` and `go_to_town` as manager safety commands during the
      transition, and logs them as manager actions.
- **Tests:**
  - `test_one_open_request_per_character_highest_priority`.
  - `test_latency_recorded_on_answer`.
  - `test_brief_under_cap_and_has_facts`.
  - `test_advice_reaches_brief_not_executor`.
- **Done when:** the tests pass, and ChatGPT confirms the brief is enough to write an order
  without reading any other file.

### WP-2.5 Continuity

- **Goal:** section 6.
- **Files and functions:** `executor.py` writes and reads the state file (3.11).
  `run_world.py` tells the executor why a character went offline (`disconnect`,
  `server_down`, `lease_expired`, `owner_stop`, `runner_exit`, `safety_failed`). At login it
  applies 6.1 and 6.2: resume within the window, or `NO_ORDER` with the order suspended.
- **Tests (mock):**
  - `test_disconnect_midwalk_resumes_within_window`.
  - `test_reconnect_after_window_asks_ai`.
  - `test_owner_stop_suspends_and_next_start_asks`.
  - `test_ai_late_walk_completes_then_holds`.
  - `test_every_pause_has_matching_end`.
- **Done when:** the tests pass. Live: a deliberate STOP mid-session and a restart produce
  `session_start` requests for everyone, and no character moves until its AI answers.

### WP-2.6 Retire code discretion from live play

- **Goal:** 1.2 and 1.3 hold in the live path. The offline simulator (`sim.py`) may keep
  its own mind, since it never touches a server.
- **Every choice point found in E11, and what becomes of it:**

  | Today | Becomes |
  |---|---|
  | `Mind.decide` through `LiveCharacter._think` (316) | not called for characters on orders |
  | `_give_up_if_stuck` (636): marks the spot unreachable and re-thinks | travel `no_progress` → step fails → hold → AI |
  | `_pick_target` helping mates by chance (474) | `combat.support` and `pick: assist_party` |
  | `_choose_target` curiosity, "mistakes" and grudges (`live_party.py` 350-365) | removed; `pick` only |
  | AFK and tilt breaks (`live_party.py` 487-505, 543) | removed; the AI uses `idle` steps |
  | Greeting, goodbye and drop chatter (431, 749; `live_character._line`) | removed for now; the AI uses `say` (chat with memory is Phase 7, F1) |
  | Potion threshold jitter (`live_kit.py` 197) | removed; the AI's `at_hp` is used exactly |
  | SelfCare's own choices of book and chest (`selfcare.step`) | `use_item` steps only (ChatGPT already turned off the autonomous step under external AI) |
  | Career auto-steps (`_check_career`) | career is read-only data for the brief |
  | Society's party-forming (`live_society.py`) | only `party` steps and the invite rule |

- **Tests:**
  - `test_live_path_has_no_choice_randomness`: an AST check that `executor.py`,
    `safety.py` and `travel.py` call `random` only inside `jitter()`.
  - `test_no_activity_without_order`: a character on orders with an empty queue makes no
    move, attack or chat for 5 minutes on the mock, except the reflex and `when_attacked`.
- **Done when:** the tests pass, and Claude's review finds no other choice point in the
  live path.

### WP-2.7 Align the other docs and settings

`MANAGING.md`, `AGENCY-PLAN.md`, `README.md`, `INDEX.md` and `world.example.toml`
(`[executor]`, `[safety]`, `[think]` sections with the settings marked in this document)
match the contract (decision D-6).

### Phase 3 packages (outlines; each gets its own detailed record when started)

- **WP-3.1 Shops:**
  - Build the table NPC → trade list → item prices from `script/shop/*.lua` and the
    NPC scripts' `InitTrade`/`Other(...)` lists (E9).
  - Map NPCs to their places with `npclist.txt` and the maps' NPC files.
  - Confirm the real trade price live, once per item.
  - Enables `buy` and shows shops in the brief.
- **WP-3.2 Selling:** the `sell` step, with sale values from the server source.
- **WP-3.3 Sitting:**
  - Find `Skill_Zx_Use` in the PC's full script folder and quote what it does.
  - Implement sit and stand (`ACTION_SKILL_POSE` 21, pose 16) and stand before any move
    (E10).
  - Measure HP per minute sitting and standing at the same level.
  - Until then `sit` is refused as unverified.
- **WP-3.4 Class quests as data:** each promotion step (NPC, place, kills, items) from the
  `MissionScript*.lua` files, for the brief; the `talk` step comes in Phase 5.
- **WP-3.5 Book and chest fixes:** use WP-1.2's reasons from a live run to fix whatever
  the server says is wrong.

---

## 8. Mock server additions (`bots/tests/mock_gate.py`)

| Addition | Used by |
|---|---|
| `send_sysinfo(s, text)` and a 517 text before each scripted refusal | WP-1.2 |
| The Old Ticket rule: refused below 50% HP or SP, with E6's text | WP-1.2, 1.3, 1.4 |
| `freeze_moves` (ignore move requests for a character) | WP-1.3, 1.4 |
| `attacker(name, dps)`: a monster that keeps hitting until the character is 1200 away | WP-1.4 |
| Restore table rows for 1849 (Cake, 180 HP, cooldown 1 s) next to 1847 and 1848 | WP-1.4, 2.1 |
| A seated state that refuses moves (E10) | WP-3.3 |
| `drop_all()` to simulate the server going down | WP-2.5 |

---

## 9. Live checks (the script for each phase's live test)

Every live check runs under AI-BOT-GUIDE section 7, starts from a deployed `main` commit,
and is written up in `LIVE-TEST-LOG.md` with the numbers below.

- **Phase 1 check** (5 characters, 30 minutes, the owner watching the game window):
  1. Start; a stand-in (ChatGPT or Claude) gives each character a hunting order at its
     level. This checks the body, not the AI-bot.
  2. Pass when:
     - every `safety_outcome` has measured numbers;
     - no character is under 10% without an open episode;
     - every town trip ends in `arrived` or `no_progress`;
     - `item_use` events carry results;
     - after `Stop-World`, `stop_complete` confirms all five;
     - the restart shows no 1104.
- **Phase 2 check:** this is the true AI-bot's live acceptance, MIND-SPEC 12.2 (5
  characters for 2 hours, nobody steering, then 10, then 20 by 9.1). Beyond that, the
  body must show:
  1. Each character's own mind writes every order.
  2. Pass when:
     - each `step_start` belongs to an order;
     - holds are measured;
     - think latency meets 9.1 or the size stays;
     - with the model stopped for 15 minutes, nobody freezes mid-walk, and everyone holds
       safely when its queue ends (no script takes over);
     - one deliberate STOP and restart resumes only by AI orders.

### 9.1 The ramp: 5 → 10 → 20 (ChatGPT's review point 5)

The size goes up only after a session of at least 30 minutes at the current size in which:

- think latency p95 is ≤ 2 minutes for priority 1, ≤ 5 minutes for priority 2 and
  ≤ 15 minutes for priority 3 (`think-stats`);
- time holding for the AI is at most 5% of online time;
- there was no `safety_failed`;
- every hold has an explained reason.

If any of these fails, the next session stays at the same size or goes down. These targets
are proposals; the first sessions measure what one AI can really keep up with, and we change
them by agreement.

## 10. Measurements (definitions)

- **Think latency:** `answered_at − opened_at` of a request. A refused order counts as an
  answer.
- **Hold for AI:** time in `HOLD` or `NO_ORDER` while a request is open, per character.
- **Downtime:** time in `rest`, `REST_BETWEEN` or `HOLD`, plus time dead, as a share of
  online time.
- **XP and gold per hour:** from `step_end` measures, per spot and per rule set (for
  experiments).
- **Safety:** episodes per hour, results by type, and median and worst `hp_min`.

## 11. Review checklist (Claude, for each package)

- [ ] Reads every changed line; runs the suite and `check_repo.py`.
- [ ] The package's tests exist with these names and test what they say. A test that would
      pass with the feature removed doesn't count.
- [ ] No new choice in code (1.2 and 1.3); `random` is used only for timing.
- [ ] Every attempt is followed by a measured result in the events.
- [ ] Every new number is a constant or a setting as this document says.
- [ ] Every server fact the code depends on is quoted (file, function) in the record.
- [ ] Behaviour outside the package is unchanged, or the change is listed.
- [ ] This document is updated in the same branch if the package changed a contract
      detail.

## 12. Open questions (for ChatGPT, and the owner where marked)

- Q-1 (answered by revision 3: the minds, not a ChatGPT conversation, play; M-1's benchmark
  measures it): Are the latency targets in 9.1 realistic for one ChatGPT conversation playing 5
  characters? If not, what should the first target be?
- Q-2: `on_failure = "logout_character"` in tests. Is logging out the right last resort,
  or should it be "stop the world"? (Logging one character out keeps the other tests
  running.)
- Q-3 (owner): the hard floor of 15% and the burst rule are the only safety the code
  applies without the AI's say. Are those numbers right for this server?
  *ChatGPT (2026-12-01): provisional for mock work; the first live test uses a conservative
  `retreat_hp` while attacked (at least 40, WP-1.4) and tunes the floor only from observed
  damage and response times.* Q-1, Q-2 and Q-4 are answered in the agreement record.
- Q-4: Should `idle` be able to log a character out for a while (a real player's break),
  or does that wait for Phase 7?
