# Local Bot Control Room

Double-click `Start-Control-Room.bat` on the server PC. It opens a local browser page at
`http://127.0.0.1:8501`. The PC's `ai-training/.venv` needs `streamlit` from
`requirements-control-room.txt`. For 50 existing characters, first start the game
services, then double-click `Start-World-50.bat`. Leave its window open. It starts the
owner-supervised 50-character world. Next double-click `Start-Control-Room.bat` to
monitor and direct them. The Owner lease lasts until that world window is stopped.
The control room uses `world-50.toml` when present and otherwise uses `world.toml`.

The top of the page refreshes every three seconds: world status, the manager lease and the
roster of all characters, with red flags sorted first and a text filter. Flags: dead, low HP,
full bag, no basic attack, idle 60 s, back and forth between two grounds, HP not
recovering, repeated deaths or stuck, unspent points, and a rejected order.

Below it, the **Character** tab shows one character as a snapshot (press **Refresh this
character** for its latest). The header has level, class, HP, SP, cakes, gold, bag, map, an
XP bar, its flags and what it is doing now and why. Its tabs:

- **Who**: personality in plain words, class plan, career steps, goals, best grounds,
  friends, the AI's status and recent memories.
- **Stats & skills**: the six stats, unspent stat points, free and reserved skill points,
  and every learned skill as "level / max for its class".
- **Equipment & bag**: each slot with its item, a warning when the weapon gives no attack,
  and every bag item with its count and what it is (cake, junk that sells, skill book,
  chest, keep), filterable.
- **Today**: from its own log: time online, levels, share of time hunting, resting, in town
  and so on, deaths, stuck, grounds hunted, time in a party, cakes bought, junk sold,
  skills learned, chests opened, career steps, what held it back, HP stalls and your orders.
- **Timeline**: every event in plain words, newest first, in local time, filterable by kind
  (decisions, fights and danger, stuck and problems, town and items, party, session) and
  searchable.
- **Raw log**: the last 50–500 log lines exactly as written, with a download button.
- **Teach & guide**: save a correction tied to a specific event, send an order, and see
  the answers to your orders.

The **Map** tab shows a map's hunting grounds and where each character is, coloured by
activity, with a table of who is at each ground.

The world badge shows STOPPED / STALE if its state file is more than ten seconds old.

The owner can use an active `Owner` or `Kenly` lease. If Claude or another manager
holds the lease, the page remains read-only. The owner can save observations (stuck,
wrong target, unsafe route, inventory, good decision, other) with the character's state
and recent events. These local records go to `bot-data/owner-feedback/<Name>.jsonl`.
They provide exact examples for later code fixes; saving one does not automatically
change the bot's policy.

Validated steering uses `manage.py tell`: prefer or avoid a listed area, go to town,
retreat, seek a party, or leave a party. The live character validates each command;
the page displays its acknowledgment on refresh. Checking out ends the owner's manager
lease, which makes the world runner log out its characters under Rule 0.

The dashboard binds to `127.0.0.1` so only the PC itself can open it by default. It
does not read account passwords or write directly to game-server databases.

To stop the bots, use **Check out and stop the characters** in the page and wait for
the 50 logouts. Close the world window afterward. Closing the Control Room browser
does not stop the world; the owner lease remains active while that window runs.
