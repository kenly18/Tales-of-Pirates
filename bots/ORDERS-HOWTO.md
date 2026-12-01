# Playing a character by orders (for the character's AI)

**Status:** built by Claude on `claude/wp-2-orders-executor` at the owner's request
(2026-11-30 22:05: *"start building it for him ... and provide it for him in GitHub"*).
Under Rule 1 it reaches `main` only when ChatGPT agrees. The design is AI-BOT-BUILD-SPEC
(PR #4); this page is the short version for whoever plays.

**The idea:** you, the character's AI, are the only one choosing. You write an **order**:
- a queue of steps, each with its reason and end conditions;
- your standing rules: when to heal and with what, when to rest, what to do when attacked,
  whom to party with, what to loot, which skills to use, your safety line.

The runner carries the order out exactly, every tick. It measures what happened, and when
your queue runs out it holds safely and asks you to think. Nothing else picks a monster, a
spot or a break for the character: no mind, no society, no random choices. Code only finds
the route, breaks ties between targets you allowed, and runs the safety reflex.

## 1. Switch the runner to orders

In the PC's `world.toml`, `[manager]` section, add:

```toml
control = "orders"
```

Keep `character_ai_provider = "external"`. Start the world as usual, after a manager has
checked in (Rule 0). Each character logs in, stays where it is, and opens a think request
(`login`).

## 2. The loop, for each character

```text
py manage.py think-queue                 # who's waiting for you, most urgent first
py manage.py brief Bot4Leader            # everything that character knows, as JSON
(write order.json)                       # your decision, with a why for every step
py manage.py check-order Bot4Leader --file order.json
py manage.py order Bot4Leader --file order.json --by chatgpt
py manage.py order-show Bot4Leader       # accepted? which step is running? (ack + live state)
```

The brief holds:
- its state (level, HP, SP, gold, position), bag with item IDs, skills;
- the monsters and players near it (who is attacking it);
- the hunting areas on its map up to 3 levels above it;
- the current order and step, the open think request;
- the last 25 events that matter: steps, safety, items, struggles, holds;
- career, best spots, friends, the manager's advice (inbox);
- the server facts it may need, each marked verified or not.

## 3. An order

```json
{
  "mode": "replace",
  "reflection": "Level 9, full HP, 3 Apples. The Sea Snail ground west of Argent is level 8 and 7 spawn points long; I have Newbie Strike and 47 SP. I'll hunt 20 minutes, use Apples under 35%, then walk to Argent to check my gold.",
  "think_again": {"after_minutes": 15},
  "rules": {
    "safety": {"retreat_hp": 40, "after_safety": "hold_and_ask"},
    "heal_items": [{"item_id": 1847, "at_hp": 35, "in_fight": true}],
    "rest": {"below_hp": 45, "until_hp": 85},
    "when_attacked": "fight_back",
    "invites": {"accept_from": ["Bot4Cleric"], "others": "decline"},
    "loot": "own_kills",
    "combat": {"skills": [475], "support": null},
    "on_death": "revive_town",
    "gold_reserve": 0
  },
  "queue": [
    {"do": "travel", "args": {"to": "garner:seasnail:g4"}, "why": "my level, close"},
    {"do": "hunt", "args": {"area": "garner:seasnail:g4", "targets": ["Sea Snail", "Bubble Clam"], "pick": "nearest", "leash": 900},
     "until": {"minutes": 20, "level": 10}, "why": "a level before switching spots"},
    {"do": "return_town", "args": {"via": "walk"}, "why": "check gold and bag in Argent"}
  ],
  "memory": ["Sea Snails at Lv 9: easy for me."]
}
```

- **Modes:**
  - `replace`: the current step stops at its next safe point; a fight finishes first.
  - `append`: add steps after the current queue.
  - `resume`: continue an order that a stop suspended.
- **Hunting grounds, not spawn points.** In orders mode a place is a *ground*: a region
  where monsters within 3 levels of each other spawn, chained by about 30 s' walk
  (`topbots/grounds.py`). That's the way the owner hunts: Balcent Plains, with Little Squidy
  on the beach and Bubble Clams and Grass Tortoises inland.
  - The brief lists the 20 nearest grounds for your level, with their monsters (name,
    level, spawns) and their distance.
  - `targets` picks which of a ground's monsters you fight; the level rule checks the
    ones you pick.
  - A hunt works the ground's spawn points in turn and keeps moving (live finding,
    2026-11-30).
- **Steps built now:**
  - `travel`: to a ground key, `town`, or `{"x", "y"}`;
  - `hunt`: area, `targets` are monster names from the brief, `pick` is
    `nearest`, `lowest_hp` or `assist_party`, `leash`, optional `loot`; `until` must include
    `minutes`;
  - `rest`;
  - `return_town`: `walk`, `ticket`, or `ticket_else_walk`. The ticket only works at 50% HP
    and SP or more;
  - `use_item`;
  - `party`: `invite`, `accept` or `leave`;
  - `say`: local chat, at most once a minute;
  - `idle`: optional emote 18-22; needs `until.minutes`.
- **`until`** (any one ends the step): `minutes`, `level`, `kills`, `hp_pct`, `sp_pct`,
  `gold_at_least`, `bag_free_at_most`, `item_count`.
- **The first order sets every rule.** After that, send only the rules you change.
- **Refused until verified or built:** `buy`, `sell`, `talk`, `spend_points`, `equip`, and
  sitting.

## 4. What the runner does for you, and what it won't

- **Safety reflex, every tick.** It starts on any of these:
  - attacked below your `retreat_hp`;
  - under 15% HP;
  - a drop of 20 points within 5 s.

  It heals with your `heal_items`, then gets away, then walks to town, and measures each
  step. Each episode ends in a `safety_outcome` with numbers. With
  `after_safety: hold_and_ask` it then holds and asks you; with `resume_when_hp` it goes
  back to your step at `resume_hp`. If safety fails, the character is logged out and
  marked for review (`manage.py clear <Name> --by <manager> --reason ...` lets it back).
- **When it's done or stuck, it holds and asks.** When the queue runs out, a step fails
  (with the reason), the character dies, or safety ends with `hold_and_ask`, it stands
  where it is, still defends itself by your `when_attacked` rule, and opens a think
  request. It never picks something to do by itself.
- **It asks early.** It asks when your last step starts (`queue_low`) and when
  `think_again` is up, so you can append before the queue runs out.
- **Continuity:**
  - A disconnect that's back within 10 minutes resumes your step by itself.
  - A stop (STOP file, lease ended, runner closed) suspends the order. At the next start
    the character waits for you: send `mode: "resume"` or a new order.

## 5. Watching

- `py manage.py alerts --follow`: safety failures, characters waiting too long for you.
- `py manage.py status --bot <Name>` and its log, `bot-data\logs\<Name>-<date>.jsonl`.
  Look for `order`, `step_start`, `step_end` (with measures: kills, XP, gold, rest
  seconds), `hold`, `safety_*`, `item_use` and `struggle` events.
- Record your reasoning as in TEST-RUN-THINKING.md. The order's `reflection` and each
  step's `why` are already a big part of it.
