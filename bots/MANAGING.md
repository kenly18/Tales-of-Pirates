# Managing the world of characters (for the AI manager)

Rule 0 (amended 2026-12-04): no supervisor, no bots. The owner supervises from the moment he
starts `Start-World.bat` until he stops the world. Whoever else checks in (ChatGPT, Claude,
later an AI manager) is the manager until their hours run out or they check out. This page is the job.
Commands run from `go-live-server-build\bots\` on the server PC (`py` = Python 3.11+).

## Start

1. The servers are up (`go-live\start-local.ps1`) and no other bot runner is running.
2. Double-click `Start-World.bat`. It checks the server, loads the game knowledge ("411
   skills, 72 skill books, 8 newbie chests, 10 class quests") and waits for a manager.
3. Check in: `py manage.py checkin --by ChatGPT --hours 2 --note "what you're watching"`.
   Characters log in 2 s apart. Renew before `until`, or they all log off.

Ollama is optional. In `world.toml`, set `[manager] character_ai_provider = "external"`
for ChatGPT/Claude decisions through the validated mailbox, or `"ollama"` for a persistent
local model. In external mode each character waits until ChatGPT/Claude gives that character
its own action. The live runner does not substitute a rule-only route.

## While managing with ChatGPT/Claude

- Read every character's own state and recent outcome, use its personality/memory and the
  game reference, then choose that character's next action. In external mode ChatGPT/Claude
  is providing those per-character decisions while this session is active; it cannot keep
  running inside the PC process between turns.
- `py manage.py status`: who's online, level, HP, activity, party and whether its AI action
  is active or waiting.
- `py manage.py report --hours 1`: per character, time hunting/resting, party share,
  spots, deaths per hour, levels, skills learned, struggles. This is how "plays like a
  person" is measured; compare it before and after any change.
- `py manage.py career <Name>` for anyone who looks wrong: class choice and why, every
  step (`[x]` done, `>` now, `!` blocked, blank next), bag items it is waiting on, and
  struggles.

## What to expect from the character AI

- Each character's AI receives its profile, memory, career, complete class/map/game guidance,
  live map and drop facts, usable books/chests, and current progression state. In external
  mode ChatGPT/Claude supplies one action at a time through the mailbox. Ollama is optional.
- `py manage.py status` shows each character's AI as waiting, queued, thinking, applied,
  rejected or in error, plus the last action. Use `py manage.py status
  --bot <Name>` for the full character state. A live run is not AI-directed until each
  character has received its own model response.
- In external mode, a character without an active valid action waits in place. In Ollama
  mode, an agent without a first or recent response is reported and the required-AI world
  stops. Check its state and log before restarting.

- The character AI should choose to open Newbie Chest 436 and learn Newbie Strike (book
  6050, skill 475) when eligible. Confirm `opened` and `learned` events in
  `bot-data\logs\<Name>-<date>.jsonl`; do not infer success from an item-use request.
  In the 2026-11-30 live run, book and chest uses still timed out without confirmation,
  including after server patch 013 was installed. Treat this as an open packet/item-use
  issue. Level 11+ Newbies are too high for Newbie Strike's book level cap.
- Each character's AI chooses a class path (`career`) from the legal options for its body
  type, using the game/build reference and its own goals. That choice does not itself
  complete the separate class quest.
- At level 10, the Go-Live Peter menu can promote the character into its planned first
  class. Bot4Cleric completed this as Herbalist in the 2026-11-30 run. This custom route
  bypasses the separate class quest chain.
- All 72 skill books are now listed at Grocery - Jimberry in Argent. Live trade and book
  receipt were confirmed; Vigor and Heal reads did not confirm as learned. A full bag can
  block a purchase because live `sell()` is not implemented yet.

## When to step in (`py manage.py tell <Name> <verb> key=value --by ChatGPT --reason "..."`)

| You see | Do |
|---|---|
| Many on the same spot, "nothing free to hit" | `prefer_spot spot=<area key>` to spread them out (keys in `status --bot`) |
| Someone alone a long time, sociable | `seek_party` |
| A character receives a party invite | `accept_invite name=<inviter>` after reviewing its level, class and current goal |
| Deaths per hour > 2, or a `dying` struggle | `prefer_spot spot=<safer area key>` or `go_to_town` |
| A class choice you'd make differently | `choose_class class=Herbalist` (checked against body type) |
| Standing still with no struggle logged | Note it in LIVE-TEST-LOG; `status --bot <Name>` shows its decision and reason |

Then `py manage.py acks <Name>` to see `applied` or a refusal reason. The action takes effect
through the controller after validation; immediate survival safeguards can still interrupt it.

## Stop

`Stop-World.bat` (everyone logs out the client's way, one per second, and saves), or
`py manage.py checkout --by ChatGPT`, which logs everyone off but leaves the runner waiting.

## Record what you see

Add a dated entry to `LIVE-TEST-LOG.md`: how long it ran, the `report` table, who learned
Newbie Strike, struggles by kind, anything odd with the character and the log line. Add a
line to the COORDINATION.md handoff log. That record is what the next fix is built from.

## Known limits (AGENCY-PLAN.md section 7)

- The custom first-job route at Peter and class-book shopping from Jimberry are automated.
  Item-use confirmation for books and chests remains broken in the live run; selling bag
  items to make room is not implemented. Equipping chest gear remains open.
- Characters log in at low HP after some restarts (server restores an older save) and rest
  first.
- GameServer01 currently exits while loading `magicsea` NPC scripts; Argent and the other
  map groups remain available for testing.
- `tests/test_live.py::test_refusals_are_respected` can fail under full-suite load
  (timing); it passes on its own.
