# Managing the world of characters (for the AI manager)

Rule 0: a bot that is not managed by an AI does not run. Whoever checks in (ChatGPT for now,
Claude, later the Llama on ai01) is the manager until they check out. This page is the job.
Commands run from `go-live-server-build\bots\` on the server PC (`py` = Python 3.11+).

## Start

1. The servers are up (`go-live\start-local.ps1`) and no other bot runner is running.
2. Double-click `Start-World.bat`. It checks the server, loads the game knowledge ("411
   skills, 72 skill books, 8 newbie chests, 10 class quests") and waits for a manager.
3. Check in: `py manage.py checkin --by ChatGPT --hours 2 --note "what you're watching"`.
   Characters log in 2 s apart. Renew before `until`, or they all log off.

The PC also needs the local Ollama service and the configured model in `world.toml`.
The live runner now refuses to start if `require_character_ai = true` and that model is
unavailable. This guard prevents a rule-only run from being mistaken for AI play.

## Every 10-15 minutes

- The character AIs make their own plans; do not micromanage them with route commands.
  Read the group health and only intervene when an agent is stuck, unsafe, or missing a
  clear progression step.
- `py manage.py status`: who's online, level, HP, activity, party.
- `py manage.py report --hours 1`: per character, time hunting/resting, party share,
  spots, deaths per hour, levels, skills learned, struggles. This is how "plays like a
  person" is measured; compare it before and after any change.
- `py manage.py career <Name>` for anyone who looks wrong: class choice and why, every
  step (`[x]` done, `>` now, `!` blocked, blank next), bag items it is waiting on, and
  struggles.

## What to expect from the new model

- Each character re-evaluates its immediate situation every second. Party matching and
  status files also refresh every second. Its separate Ollama player receives its own
  profile, memory, career, current server map/drop facts, usable books/chests, and relevant
  guide notes asynchronously about once a minute and after a major level, class, map,
  party or skill change. A model call does not pause combat or another character.
- `py manage.py status` shows each character's AI as waiting, queued, thinking, applied,
  unchanged, rejected or in error, plus the last suggested action. Use `py manage.py status
  --bot <Name>` for the full character state. A live run is not AI-directed until each
  character has received its own model response.
- The runner refuses to keep a required-AI world running if any online character never
  gets a first response within five minutes or goes without its own response for three
  planning intervals. Check the named character's log and model status before restarting.

- The intended Lv 5–10 flow is to open Newbie Chest 436 and learn Newbie Strike (book
  6050, skill 475). Confirm `opened` and `learned` events in
  `bot-data\logs\<Name>-<date>.jsonl`; do not infer success from an item-use request.
  In the 2026-11-30 live run, book and chest uses still timed out without confirmation,
  including after server patch 013 was installed. Treat this as an open packet/item-use
  issue. Level 11+ Newbies are too high for Newbie Strike's book level cap.
- Each character has a class it is heading for (`career`), picked by personality among
  the classes its body type may take.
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
| Deaths per hour > 2, or a `dying` struggle | `avoid_spot spot=...` for that spot, or `go_to_town` |
| A class choice you'd make differently | `choose_class class=Herbalist` (checked against body type) |
| Standing still with no struggle logged | Note it in LIVE-TEST-LOG; `status --bot <Name>` shows its decision and reason |

Then `py manage.py acks <Name>`: `applied` or a reason it was refused. Characters weigh a
suggestion with their own reasons; survival always wins.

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
