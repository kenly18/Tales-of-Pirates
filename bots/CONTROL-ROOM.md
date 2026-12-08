# Local Bot Control Room

Double-click `Start-Control-Room.bat` on the server PC. It opens a local browser page at
`http://127.0.0.1:8501`. The PC's `ai-training/.venv` needs `streamlit` from
`requirements-control-room.txt`. For 50 existing characters, first start the game
services, then double-click `Start-World-50.bat`. Leave its window open. It starts the
owner-supervised 50-character world. Next double-click `Start-Control-Room.bat` to
monitor and direct them. The Owner lease lasts until that world window is stopped.
The control room uses `world-50.toml` when present and otherwise uses `world.toml`.

The page refreshes live state every three seconds. Its 50-character overview sorts
alerts first and has a text filter. It shows each character's level, HP,
position, bag, current activity and reason; the selected character's recent events,
career and command acknowledgments; and HP/XP/position history when `rl_trace = true`.
The **One-hour fleet review** button scans the bot logs on demand and shows hunting,
resting, deaths, stuck events, and levels for each character. A JSON download preserves
that report. The **Saved owner observations** section shows recent corrections for the
selected character.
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
