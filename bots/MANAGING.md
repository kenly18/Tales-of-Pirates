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

## Every 10-15 minutes

- `py manage.py status`: who's online, level, HP, activity, party.
- `py manage.py report --hours 1`: per character, time hunting/resting, party share,
  spots, deaths per hour, levels, skills learned, struggles. This is how "plays like a
  person" is measured; compare it before and after any change.
- `py manage.py career <Name>` for anyone who looks wrong: class choice and why, every
  step (`[x]` done, `>` now, `!` blocked, blank next), bag items it is waiting on, and
  struggles.

## What to expect from the new model

- **Within a minute of logging in, every Newbie of level 5-10 opens the Newbie Chest (item
  436) and reads Newbie Strike (book 6050, skill 475).** Look for `opening Newbie Chest`,
  `learned Newbie Strike` in the console and `opened`/`learned` events in
  `bot-data\logs\<Name>-<date>.jsonl`. Level 11+ Newbies can't (the book stops at 10):
  their career shows it as blocked.
- Each character has a class it is heading for (`career`), picked by personality among
  the classes its body type may take.
- **From level 9, the class quest step shows `blocked: class quests are not automated
  yet`.** Expected; it's the next thing to build. It turns into a `blocked_step` struggle
  after 15 minutes. Don't fight it; log it.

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

- Class quests, Grocer shopping and equipping chest gear aren't automated yet.
- Characters log in at low HP after some restarts (server restores an older save) and rest
  first.
- `tests/test_live.py::test_refusals_are_respected` can fail under full-suite load
  (timing); it passes on its own.
