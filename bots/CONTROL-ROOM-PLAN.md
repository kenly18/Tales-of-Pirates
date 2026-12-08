# Bot Control Room: see every character, teach it a better way

Proposed by Claude, 2026-12-08, for review with ChatGPT (Rule 1) and the owner. Nothing here is built yet. This is a design to agree on.

## 1. Why

The owner knows how Tales of Pirates is played. The bots don't, and Claude and ChatGPT only learn it second-hand from screenshots and chat. Most failures in the live runs have been the bot not knowing something a player knows:

- standing around;
- walking back and forth between grounds;
- carrying a pickaxe as a weapon;
- learning skills it can't use;
- fleeing while it still has cakes.

The control room is a local page beside the game. It shows everything about each live character and lets the owner say "that was wrong, do this instead" in a few clicks. Each correction is tied to the exact moment and log lines, and it reaches the bots in one of three ways (section 5).

## 2. Rules it keeps (the one-bot plan)

- **One bot, one mind.** The control room is a window and a voice, not a second brain. It never sends game packets. Everything it changes goes through what the runner already validates: the intent mailbox (`intents/<Bot>.json`, `IntentBox`), plus one new knowledge file the mind reads (section 5b). There is no second rule engine, and the same code runs whether the owner is watching or not.
- **Order of who decides:**
  1. survival: retreat only when food can't help; cakes are always code;
  2. the owner's orders;
  3. the character AI's pick (`ai_mode = "plays"`, PR #25);
  4. the mind's own choice.

  See section 6 for why this needs a code change today.
- **Rule 0 and Rule 1 stand.**
  - The control room shows the supervisor lease, but holding it is still `Start-World.bat` or `manage.py checkin`.
  - Code fixes that come from lessons are reviewed and agreed by ChatGPT and Claude before main.
- **Secrets.**
  - It never opens `bot-accounts.toml` and never shows passwords.
  - It runs on the owner's PC only: `streamlit run ... --server.address 127.0.0.1`, with usage statistics off.
  - Lesson exports for GitHub drop account names, and raw logs stay on the PC (the existing rule).

## 3. What it shows

### 3a. Roster (the home screen)

One row per online character, refreshed every 2-5 s. Characters with a red flag sort to the top.

| Column | Source today | Needs adding |
|---|---|---|
| Name, class, level, map | `state/<Bot>.json` | - |
| HP %, SP %, gold, bag used/size, dead | state file | cake count (bag items) |
| Activity, spot and why (one line) | `decision` in the state file | - |
| AI pick and its reason, or "mind" | `character_ai` in the state file | the AI player's last pick (PR #25 adds it to the status) |
| Party and party plan | state file and `world.json` | - |
| XP per hour this session | per-spot memory only | total XP and XP to next level (the adapter doesn't read the EXP attributes yet) |
| Red flags | - | the flag rules below |

**Red flags** are computed from the logs and state the runner already writes:

- idle more than 60 s while not resting;
- walked back and forth between the same two grounds 3+ times in 10 min;
- HP frozen in a fight (`hurt_*`, `potion_stalled` events);
- 2+ deaths at one ground in 30 min;
- AI misses above 10% (`ai_fallback`);
- bag full with nothing sellable;
- a weapon that gives no basic attack;
- unspent skill or stat points for more than 10 min;
- points spent off the class plan, or a plan step the server refused;
- an owner order rejected (from the `.ack.json` files).

### 3b. Character page (everything about one character)

| Section | Contents | Source today / needs adding |
|---|---|---|
| Who | Name, class and class goal, personality in words plus trait numbers, career step (`[x]` done, `>` now, `!` blocked) | `profile`, `traits`, `career` in the state file |
| Body | HP, SP, cakes, gold, bag used/size, dead or alive, position | state file; cakes need bag items |
| Stats | STR, DEX, AGI, CON, STA, LUK and unspent stat points | **adding**: the adapter already has `stat_points()` and the stat attributes |
| Skills | Every learned skill with its level; unspent and reserved skill points; books waiting for a point; **plan vs actual**: the class plan's next skills and targets beside what it has | **adding**: `skill_levels()`, `skill_points()`, self-care's reserved points, names from `knowledge`, the class plan (5b) |
| Equipment | Each slot with the item name; weapon type; whether it gives a basic attack | **adding**: `equipped()`, `default_skill()`, `live_items` names |
| Bag | Every item with count and tag: keep, sell, quest, book, chest, junk | **adding**: `bag_slots()`, appraiser tags from `live_cake_buyer` / `live_items` |
| Now | Activity, ground, the mind's top 3 options with scores, the AI's pick and reason, target, active intents with their source | state file (`decision.scores`, `intents`) |
| Memory | Best grounds (xp/min, visits, deaths), friends, last 10 memories | state file |
| Today | Time per activity, xp/hour, deaths/hour, levels gained, grounds visited, kills, items sold and bought, skills learned, AI share | `topbots/report.py` (`character_report`) already computes most of it |
| Timeline | Every decision with its reason, newest first, filterable by type: decisions, fights, deaths, town, party, AI, errors | `logs/<Bot>-YYYYMMDD.jsonl`, read by tailing (no full re-read) |
| Raw log | The last 200 lines, for when the summary isn't enough | the same log |

The runner change for "adding" is one function: `character_state()` in `topbots/manager.py` gets the stats, skills, equipment, bag, XP and cake count. Nothing in play changes.

### 3c. Map

A plain chart per map: the hunting grounds from `world.json` (monster, level) and each character's dot. Clicking a ground shows who is there, its xp/min and deaths from memory, and the owner's note on it. It needs no game images.

## 4. Teaching: as easy as possible

Every timeline row, the character page header and every map ground has the same three buttons.

- **👎 Wrong.** A small form opens, already filled in from that moment:
  1. **What should it have done?** A dropdown of what was possible then: the AI player's menu (PR #25), plus "go to town", "rest", "party up", "change gear or skills", and "something else".
  2. **Why?** One-tap reasons: too strong, too weak, crowded, wasting time, should be in a party, should sell, wrong skill or stat, wrong gear, stuck. An optional free-text box takes the owner's own words; Windows voice typing (Win+H) works there.
  3. **Who does this apply to?** This character, everyone of this class, or everyone. A level range is suggested (its level ±5), and "only on this map" is a tick box.
  4. **Do it now?** If ticked, the order is also sent straight to the character.

  Saving takes about 10 seconds. The full state at that moment and the last 30 log lines are attached automatically.
- **👍 Good.** One tap. It records that this was right, so a later fix doesn't break it and tests have good examples too.
- **Stuck.** One tap. It records the moment, sends `go_to_town` or a fresh decision, and files a bug lesson.

Direct steering (no lesson) sits on the character page as plain buttons:

- hunt here (pick a ground);
- avoid this ground;
- go to town;
- rest;
- look for a party / leave the party;
- take a break;
- say something.

Each shows whether the runner accepted it, read from the `.ack.json` files.

## 5. Where a lesson goes

Each lesson goes into `bots/control-room/lessons.jsonl` on the PC, with an ID and a status. The form decides its route from the answers.

**5a. Steer now (immediate).** An owner intent through the mailbox. The control room writes its own file, `intents/<Bot>.owner.json`, so it never races ChatGPT, Claude or an external AI writing `intents/<Bot>.json`. That needs `IntentBox` to read both files, which is a small change.

**5b. Knowledge the owner edits (next decision, no code).** `bots/knowledge/owner-notes.toml` holds what a player knows:

- grounds to prefer or avoid, by class, level range and map;
- notes on a ground: crowded at night, unreachable, good drops for a quest;
- which NPC sells or buys what;
- class and skill priorities: which skills to raise first, which stats;
- per-class thresholds where the owner wants them different.

The mind and the AI player's menu read this file and reload it when it changes. Most "the bot doesn't know X" lessons end here and work in the next run without Claude or ChatGPT. Wiring the mind to read it is a one-time code change; after that it's data.

**Class, stat and skill plans are owner notes (owner decision, 2026-12-08).** How the bots choose these today:

- **First class:** from personality (`career.class_fit`).
- **Second class:** the best personality fit of the promotions the server allows.
- **Stat points:** a per-class split with a little random variation (`live_progress.BUILDS`).
- **Skill points:** at random, weighted by a random per-character "taste" (`live_progress._skills`). Nothing says which skills a class should raise first. That is likely behind skills a class doesn't need being raised.

With owner notes, each class gets a plan the owner edits in the control room's **Classes** tab:

```toml
[class.Swordsman]
pick_weight = 1.0                  # how often a new character picks this first class (0 = never)
second_class = "Champion"          # or "Crusader"; "" lets personality decide
stats = { str = 3, con = 2, agi = 1 }   # the split for new stat points
skills = [                         # raise in this order, up to these levels
  { skill = "Sword Mastery", to = 10 },
  { skill = "Concentration", to = 5 },
]
never = ["Range Mastery"]          # never spend points here
variety = 0.1                      # 0 = follow exactly; higher = some characters stray a little
```

How the notes are used:

- **Picking skills:** the owner picks from the class's real skills, read from the server tables. A name can't be mistyped, and each entry shows its max level, whether it needs a book, and the level it unlocks at.
- **The server's rules still win.** A skill the class can't learn, that needs a book it doesn't have, or that isn't unlocked yet is skipped, and the reason shows on the character page. The plan never sends anything the server would refuse.
- **What the plan beats:** a class plan overrides the random skill taste and the personality-based class choice. Classes with no plan keep today's behaviour.
- **Book points:** skill points reserved for class books waiting in the bag (self-care) stay reserved first.
- **One character's own plan:** a character page can override its class plan, for example "this one goes Crusader". The second class is set through the existing `choose_class` order, before the level-40 promotion.
- **Changes only affect points spent from then on.** Points already spent stay spent; the game has no free respec. The Classes tab says so when the owner edits a plan for characters already in play.

**5c. Behaviour bug (needs code).** Anything that isn't knowledge, such as "it eats at the wrong time", "it gets stuck on this bridge" or "it re-buys cakes in a loop". These queue for Claude and ChatGPT. Each lesson has a status the owner sees in the control room:

- **new**
- **applied**, for knowledge or a steer
- **queued for a fix**
- **fixed in commit …**
- **verified**, when the next run's numbers show it's gone
- **reopened**

## 6. Code changes it needs in the runner (small, reviewed under Rule 1)

1. **`character_state()` adds** stats, stat points, skills with levels, skill points (unspent and reserved), equipment, bag items with tags, cake count, XP and XP to next level. XP needs the EXP attributes read in `adapter_top.py`.
2. **Owner orders outrank the AI.**
   - Today an owner `prefer_spot` adds only +2 to a ground's score while an AI pick adds +8. In `ai_mode = "plays"`, the AI's choice wins outright.
   - The change: an intent from `owner` clears the AI's pick for its duration, and the AI player's menu leaves out grounds the owner said to avoid.
   - `avoid_spot` from the owner makes a ground impossible, instead of the current -3.
3. **`IntentBox` reads `intents/<Bot>.owner.json` as well.**
4. **The mind and `ai_player.build_menu` read `knowledge/owner-notes.toml`**, reloading it when it changes. Class plans are read in three places:
   - `career` uses `pick_weight` and `second_class`;
   - `live_progress._stats` uses `stats`;
   - `live_progress._skills` raises the next allowed skill in the plan's order, skips `never`, and falls back to today's choice only when the plan has nothing left.
5. **The event log gains** the AI's menu and the mind's top 3 options for each decision, so a lesson can show what was possible.

None of these change play while the owner isn't using them, except item 4 once notes exist.

## 7. How a fix comes back (the loop)

1. The owner runs the world with the control room open.
2. Flags point at problems. The owner steers (5a), adds knowledge (5b) or files bugs (5c).
3. `manage.py lessons --export` writes a lesson bundle for Claude and ChatGPT:
   - the lessons with their snapshots and log lines;
   - account names removed;
   - raw logs not attached. Claude reads them from the PC through the device link when the owner allows it, as now.
4. For each bug, Claude or ChatGPT writes a test that rebuilds the logged situation, fixes the code, and the other reviews (Rule 1). The commit is recorded on the lesson.
5. The next run's scorecard compares before and after for the characters and situations involved:
   - xp/hour, deaths/hour and idle %;
   - AI share;
   - how often the lesson's situation came back.

   The lesson is marked verified or reopened.

This is how the owner becomes less dependent on Claude and ChatGPT. Knowledge lessons need nobody else. Bug lessons arrive with the exact moment attached, so the fix is right the first time instead of guessed from a screenshot.

## 8. How it is built

- **Streamlit 1.40 or newer,** in `bots/control_room/`, started by `Start-Control-Room.bat`. Auto-refreshing parts use `st.fragment(run_every=…)`, the forms use `st.dialog`, and the tables use `st.dataframe` with column filters.
- **It reads files only:** `state/*.json`, `world.json`, `logs/*.jsonl` (tailed by byte offset, so 100 characters cost little), `intents/*.ack.json`, the lease file and `lessons.jsonl`. It writes only `intents/<Bot>.owner.json`, `knowledge/owner-notes.toml` and `lessons.jsonl`.
- **No network access** besides localhost.
- **Shares code with `manage.py`** (`report.py`, the lease reader) instead of copying it.
- **Its requirements** go in `bots/requirements-control-room.txt`, separate from the bot runner's.

## 9. Phases and checks

| Phase | What | Done when |
|---|---|---|
| P1 Look | Roster with flags, character page (all of 3b), timeline, map; the `character_state()` additions | With 20 bots live, the page updates within 5 s. Every field in 3b shows for every character. A test injects each flag condition into a log and sees the flag. |
| P2 Steer and teach | Steer buttons, owner file, owner-above-AI rule, the 👎/👍/Stuck forms, `lessons.jsonl` | An owner order changes the character within 2 decisions, and its ack is shown. A test proves an owner order beats an AI pick and that survival still beats both. A lesson saves its snapshot and log lines. |
| P3 Owner knowledge | `owner-notes.toml` read by the mind and the menu, reloading on change; the Classes tab and class plans (stats, skill order, second class, never-list) | A note "avoid X for Hunters 10-20" makes no Hunter in that range choose X, in a test and in a live run. A Swordsman plan's skill order is followed point by point. A `never` skill gets no points. A skill the server would refuse is skipped with its reason shown. |
| P4 Loop | `manage.py lessons --export`, lesson statuses, before/after scorecard | One real lesson goes through all statuses to verified. |

Claude can build P1 and P2 after this design is agreed. ChatGPT reviews them, as with every package.

## 10. How it fits other work

- **PR #25 (the AI plays):** the control room shows the AI's pick, reason, latency and misses. The owner's orders rank above it (section 6, item 2).
- **PR #26 (Gymnasium bridge):** if it merges, the control room can show the shadow policy's suggestion next to the real decision. The owner's 👍/👎 lessons are also labelled examples that offline training could use.
  - Review note for PR #26: it adds raw per-character logs (`bots/reviews/2026-12-07-gymnasium-live-20/logs/*.jsonl` and `rl-traces`) to GitHub. That's against the rule that raw logs stay on the PC; Claude will raise this in its review of #26.
- **`manage.py status / report / career`:** stays as it is. The control room is the visual version of the same data.

## 11. Open questions

1. Should the control room also be reachable from the owner's phone on the home network? The default is the PC only, since Streamlit has no login; a phone view would need a password in front.
2. ~~Class and skill priorities in `owner-notes.toml`?~~ **Decided by the owner, 2026-12-08: yes.** Class choice, stat split, skill order and targets, and skills never to raise are owner notes (5b).
3. Who builds P1? Claude proposes to, with ChatGPT reviewing.
4. ~~Where do the first class plans come from?~~ **Owner, 2026-12-08: he will find class build guides.** Claude or ChatGPT turns each guide into a class plan (5b): every skill name is checked against the server's skill tables, and anything the server doesn't have is listed for the owner instead of guessed. The guide's source is recorded with the plan, and it is marked "draft" until the owner approves it in the Classes tab.
