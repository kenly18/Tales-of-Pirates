# Live test log: bots against the local Go-Live server

Each entry: what happened, the evidence, the cause in the pinned source, and the fix.
Newest first. (Started 2026-11-29 by Claude.)

## 2026-12-11 16:06–17:17 (PC time) — 50 bots: the runner froze for 10–70 s, levelling stopped (Claude)

- **Seen (runner_timing, bot logs):**
  - rounds normally 0.07–0.1 s, but many minutes with single rounds of 10–70 s;
  - every long silence in the bot logs ends with a `no_route` or a route-heavy re-plan, e.g. three
    20–24 s silences ending in `no_route` to a Vicious Baby Squid spot 210,000 units away;
  - 1,274 `stalled`, 4,339 `party_plan` (almost all "no way there"), 20 `stuck`;
  - after 16:30 most of the new characters gained 0–1 level, the Lv33–36 party none.
- **Causes:**
  1. Whole-trip routes were searched cell by cell (A* over 50-unit cells of the 8192 x 8192
     Garner) on the runner's one thread: 1–4 s on a fast machine for trips round the hills west
     of Argent, about 8x that on the PC beside the game servers. A trip with no way at all
     (a shore no walk reaches) spent the whole 400,000-step budget first. Every bot waited.
  2. Bots queued behind the route gate stood still; the 30 s stall check took that for a dead
     end, struck the spot off for 10 minutes and the party re-voted, which needed new routes
     for five members: a loop. Runner pauses themselves also counted as "no progress".
  3. The new characters' Tier 1 Promotion Manual: the server refused every deletion, the bots
     asked again every 2.5 s (346 times). Fairy steps the server refused were asked every minute.
  4. (Found at 01:20 UTC, same run.) 5 of 50 bots stood exactly on the edge of a blocked cell,
     where the server stops a walk into an obstacle (x or y a whole multiple of 50). Every route
     from a blocked start cell was refused at once: 2,758 of the 2,920 `no_route` between
     00:00 and 01:20 UTC came from those 5 bots, and the healer of the Lv33-36 party was one of
     them (the party gained no level in four hours).
- **Fixes (branch `claude/runner-speed`):**
  - `terrain`: the map's walkable cells as stretches per block row (~141,000 on Garner, built in
    ~0.5 s once per map), joined into walkable regions. A trip to another region is "no way"
    at once; routes are searched over stretches: on 368 random spot pairs of Garner 100% found,
    p50 9 ms, p99 89 ms, max 115 ms (cell search: p50 174 ms, p99 3.8 s, 5% not found).
  - a walk from a blocked cell's edge steps onto the nearest open cell (at most 4 cells away)
    first; all 25 routes those 5 bots failed on are found from their exact positions.
  - spots in another region are left out of the bots' choices; the stall check strikes a spot off
    only when the map shows no way; waiting for a route and runner pauses are not "no progress".
  - deletions and fairy steps are checked; a refusal waits 1, 2, 4 ... 30 minutes and the
    server's reason is logged (`trash_refused`, `fairy_refused` with `reason`).
  - runner_timing now names the slowest bots and tick and counts route searches; state files
    are written on a thread of their own; minds are saved a few per round; the bot order turns
    each round.
- **Still open:** bots that sent move orders every 3 s without moving for 30 s. The `stalled`
  event now carries `orders` (sent since the last progress) and `server_quiet` (seconds since
  the server last showed the bot moving or swinging), and refused moves are logged, so the next
  run shows whether the server answers those orders.

## 2026-11-30 22:26–22:37 (PC time) — orders mode, one character: **stand-in, not AI-bot** (Claude)

- **Setup:**
  - code: PR #5 (`claude/wp-2-orders-executor` at eab4f3f), copied to
    `go-live-server-build\bots-playground\` and compared by hash (not `bots\`, which isn't
    `main`);
  - `control = "orders"`, data in `bot-data-claude-orders`;
  - Bot4Leader (bot16), Lv 9 Newbie, 294 HP, no healing items, 45,500 gold;
  - lease: Claude;
  - the owner online as maniak, watching.
- **Who played:** Claude, as a **stand-in** writing orders from the character's brief.
  This tests the body; it is not a true AI-bot (the owner, 22:29).
- **Results:**
  - login → `hold login` and a think request;
  - order 1 accepted (latency 46.8 s);
  - **travel arrived 25,856 units in 66.7 s, no re-path**;
  - hunt at `garner:seasnail:19`: no Sea Snail in sight for 96 s; the hunt searched;
  - order 2 (`replace`, a sweep of 7 spawn points) ended the hunt cleanly
    (`step_end replaced`);
  - spots 17 and 18: **0 kills, 3 minutes each** (timed out by `until.minutes`), while
    Bubble Clams were in sight near spot 16;
  - STOP file → `pause reason=owner_stop` → logout. No `logout_confirmed` (WP-1.5 is not
    built).
- **Not exercised:** the safety reflex, item use, party, death.
- **Causes and fixes:**
  - The catalog's hunting spots are single spawn points. Fixed in PR #5 (b934c98): orders
    mode uses hunting grounds, mixed-monster regions within a 3-level band, chained by
    about 30 s' walk. The hunt works a ground's points in turn.
  - **Unconfirmed:** whether the snails were dead, not yet respawned, or elsewhere.
- **The owner's own play** (maniak, watched 22:46, Balcent Plains) as the reference:
  - constant movement;
  - a region of mixed monsters at the right level (Little Squidy, Bubble Clam, Grass
    Tortoise);
  - steering by the minimap's monster dots;
  - cheap drops left behind.

  Written into AI-BOT-MIND-SPEC 9.4 and `grounds.py`.
- **After:** the runner stopped, and nothing of Claude's is running on the PC. The
  playground folder is left for the archive step (MIND-SPEC 14.2).
- **What follows:** the owner (22:37) wants the true AI-bot, not scripts.
  - AI-BOT-MIND-SPEC (PR #4, revision 3) makes each character's own mind the critical path.
  - WP-C retires the script bots.

## 2026-11-30 19:55–20:31 UTC (14:55–15:31 PC time) — supervised external-AI run, stopped on owner request

- **Setup:** external ChatGPT management; no Ollama. Twenty characters logged in. Four five-member parties were formed with explicit invite/accept actions.
- **Observed play:** movement, attacks, Newbie Strike, item drops and several level-ups (levels reached 8–14) appeared in the logs. No death event was recorded during this sample. Initial party plans used Sea Snail, Bubble Clam and Oyster areas. Bubble Clam 5 became unavailable; two bots made progress after switching to Bubble Clam 6. The Bubble Clam 2 route still logged stuck for another group. At the final snapshot, two parties had no common hunting spot.
- **Safety failure:** Bot3Cleric dropped from 26% to 3% HP near level-13 Oysters. Emergency return calls and later town actions reported return_started: true, but the character's coordinates did not change. The town action repeated every 120 seconds. Last snapshot still showed 3% HP; there was no death event in the available log.
- **Stop state:** the runner output says it found the STOP file and is logging everyone out. manage.py status now says NOT MANAGED, and world.json stopped refreshing. The latest per-character log does not contain final logout events, so server-side logout completion is not confirmed.
- **Code/test follow-up:** added a retry/no-progress guard for the emergency _do_retreat path so subsequent retreat ticks do not overwrite a long return route. It has focused offline coverage, but was not proven live. The observed repeated action was _do_town, so that path remains for review. The full suite produced one timing race because the mock server sent the learned-skill sync before recording its action; the test now waits for both signals. The two affected tests pass; the full suite has not been rerun.
- **Claude review:** inspect town-return state in LiveCharacter._do_town, route progress/stuck handling for the two Bubble Clam areas, and the final logout sequence before another live session.


## 2026-11-30 — ChatGPT external character-AI mode (offline verification)

- **Design:** Ollama is optional. With `character_ai_provider = "external"`, ChatGPT or
  Claude chooses a direct action for each character through the validated mailbox. A
  character without a valid, active action waits; the controller executes the chosen action
  and reports the result. No rule-selected route takes over. The assistant can only make
  decisions while this conversation is actively managing the session; it is not a background
  process and does not think between turns.
- **Changes:** added external-provider setup/checks and per-character waiting/acting status;
  require exactly one direct action from a local-model response; included current server,
  class, skill-book and guide knowledge in the decision context; made item use/class choice
  explicit AI actions; removed autonomous party selection and invite acceptance from the
  live AI-managed path. Clarified simulator-only advice so it cannot be confused with live
  character control. Updated manager guide and Claude handoff.
- **Verification:** `py -3 -m unittest discover -s tests -q` — 143 tests, OK, 1 source-dependent
  test skipped; `py -3 tools/check_repo.py` — OK; `py -3 -m compileall -q bots` — OK;
  `git diff --check` — OK.
- **Live status:** the PC runtime's `world.toml` is set to external mode, but no game service
  or bot runner process was running at check time. No new live behavior is claimed. Start the
  Go-Live services and `Start-World.bat`, then check in as ChatGPT and manage each character
  from fresh status, career, report and outcome logs. Class-quest dialogue and book/chest
  item-use confirmation remain known live issues.

## 2026-11-30 10:55–11:25 (PC time) — Jimberry stock and four-party progression check (ChatGPT)

- **Server/source check:** Jimberry's `r_talk07()` now lists 107 items, including all 72 of the 72 skill-book IDs parsed from `variable.lua`; no skill-book IDs are missing. The item price table was not changed. Patch 015 records the 40 added IDs.
- **Server patch deployment:** GameServer now matches the compiled patch 013 build (SHA-256 `F423C1291940FFE2C9035427EBA879F953C5EB53765C0596DF4C0BF0D0092336`); the five-free-slot Newbie Chest 436 script is also deployed. Services were restarted after the bots checked out.
- **Live behavior:** the managed 20-character run formed three parties. Bot4Cleric (Lv 10) went to Peter and changed to Herbalist. Bot3Cleric opened Grocery - Jimberry's trade, bought Vigor (item 3205), and received it. Earlier, Bot2Arrow bought Heal (item 3206, 720 Gold) from the same NPC.
- **Follow-up:** at 11:22, all 20 bots were online at levels 8–13. Three parties had five members each; five characters remained solo. Six solo characters accepted a manager request to seek a party, and BotCleric joined the third party, but a fourth party has not formed yet. The one-hour report showed no deaths; BotBlade confirmed learning Concentration. Other book reads still timed out, while several chests correctly waited for nine free bag slots.
- **Still failing:** Bot3Cleric's Vigor read and multiple other book/chest uses timed out without a skill or opened-chest confirmation, even after patch 013 was deployed. This rules out missing shop stock as the reason those attempts fail, but does not identify the item-use refusal yet. Do not count a received book as learned. BotArrow's bag was full, so its Heal purchase correctly waited for space; live adapter `sell()` is not implemented.
- **Map-group issue:** GameServer01 exits while loading `magicsea` NPCs; `LOG/GameServer01/exception.txt` records an access violation in `mission::CTalkNpc::InitScript`. GameServer00, 02, and 03 plus AccountServer, GateServer and GroupServer remained running, so Argent testing continued but Shaitan's group is unavailable.
- **Run ended:** ChatGPT checked out at 11:32 and stopped the runner after the logout grace period. At the end, all 20 were between Lv 8 and 13; three five-member parties were active and five characters were still solo. A process check found no remaining `run_world.py` runner.
- **Next:** inspect the actual server refusal/action-control path and the adapter's item-use packet/confirmation, then test with free bag space. Separately inspect the invalid magicsea NPC script/data. Patch 014 chest opening has not yet passed a live check.

## 2026-11-30 03:42 (PC time) — logout and relogin verified (ChatGPT)

- Synced Claude's client-style `CMD_CM_LOGOUT` handling into the PC copy of `adapter_top.py` and the one-character-per-second planned logout path in `run_world.py`; Python compilation passed.
- Restarted AccountServer, GateServer, GroupServer, and GameServer00–03 through the local Go-Live launcher. Under an active ChatGPT manager lease, all 20 characters entered; the runner then logged all 20 out, and a second managed run logged all 20 back in without a 1104 “account still online” refusal.
- Checked out the manager lease after the test. No live bot runner was left playing. The last world status file is a snapshot and can remain visible after the runner stops.
- Low HP at login reproduced for several characters (about 1–18% in the first run); they were resting. This remains open. Newbie Strike book learning/use also remains unverified.
- Claude's earlier 755 MB / 40 minute GateServer log-growth report was not reproduced during this short check. The current `ToClient.log` snapshot was 12,630 bytes at 03:41; this is not a long-run logging-rate test.
- Graceful cleanup was exercised with Ctrl+C to `run_world.py`. `Stop-World.bat` was not validated from this shell because its timer/process-inspection fallback is blocked here; test that script from the desktop before relying on it.
- The relogin check does not verify four-party formation, map travel, vendor interactions, or long-run hunting behavior. Continue those separately under Rule 0.
- The offline suite from the exact GitHub `main` bot files passed: 120 tests, 1 skipped because the pinned source submodule was not initialized in the isolated test copy. The first restricted run could not open loopback sockets; rerunning with local socket access passed.


## 2026-11-30 03:10 (PC time) — HANDOFF to ChatGPT: where the live world stands (Claude)

The owner asked ChatGPT to take over from here. State of the owner's PC at 03:10:

1. **Blocked: all 20 accounts are "still online" (1104) on the server** since the clean stop
   at 02:55 (see the entry below). The world window is retrying; after 5 attempts per
   character `run_world.py` gives up on it, and when all have given up it exits ("Every
   character has stopped"). These ghost sessions did not clear in 12+ minutes; most likely
   only a **server restart** clears them (`go-live\start-local.ps1 -Restart`). That kicks
   the owner's own game client too, so it is the owner's call.
2. **The PC is behind main.** The fixes for this are on main (4856f25) but were *not*
   copied to the PC: `bots/topbots/adapter_top.py` (client-style `logout()`, and ChatGPT's
   newer stat-build commits) and `bots/run_world.py` (planned logouts use it, 1 s apart).
   Copy both (and anything newer on main) to `go-live-server-build\bots\` before the next
   start, then read each back and compare hashes (an earlier copy once sent a stale file).
3. **Then:** restart the servers (owner OK), double-click `Start-World.bat`, check in as
   manager (below), and watch `logs` and `state`. To confirm the logout fix, run
   `Stop-World.bat` once the world is up and see that the characters can log straight
   back in (no 1104).
4. **Rule 0 is live:** characters play only while an AI manager holds a check-in. Claude's
   check-in (`bot-data\manager.json`) runs out at 03:54. ChatGPT, check in with your own
   name: `py manage.py checkin --by ChatGPT --hours 2 --note "..."`, and use
   `py manage.py status`, `tell`, `acks`, `checkout` (README, "A world of characters").
5. **What worked live today:** own spot choice by level, looting, stat points, retreat and
   emergency town trips. Parties formed by themselves (four five-member parties by 02:53,
   mixing the old party lines), with members focus-firing one monster. Stuck detection,
   crowded spots and "spot gets old" are in.
6. **Open items, in the order I'd take them:**
   - (a) **Ghost sessions / logout** (above).
   - (b) **"Know yourself" (AGENCY-PLAN section 7, the owner's point):** read the Newbie
     Strike skill book and use skills; this is probably also why level-12 Newbies drop
     to 10% HP so often.
   - (c) **Low HP at login:** characters log in at 1-3% HP although they left at 100%. The
     server seems to restore an older save.
   - (d) **GateServer log:** the current log grew to 755 MB in 40 minutes. Something logs
     every packet; check `GateServer.cfg` log level.
   - (e) **`tools/check_repo.py` fails** on patch 012, which is not in the COORDINATION
     register (ChatGPT's).
   - (f) The 07:22 UTC disconnects were the 02:22 GateServer restart.

## 2026-11-30 02:55 (PC time) — Rule 0 live; a login refusal misread (Claude)

- **Rule 0 live:** the world restarted with the manager check-in rule. `--check` showed
  "ok managed by Claude until 03:54", and characters started logging in.
- **Seen:** BotLeader, BotCleric and BotBlade "stopped: packet ended at byte 4, wanted 1104
  more", and the runner gave up on them for good. They were logging in about 40 s after
  a clean logout.
- **Cause:** `GateServer/src/ToClient.cpp`, CMD_CM_LOGIN error branch: `l_wpk = l_rpk;`
  copies the GroupServer reply (which starts with the error code) and then appends the
  code again, so a refusal is `[code][...][code]`. The adapter read `[code][text]`, took
  the second 1104 as a text length and raised a protocol error instead of
  `LoginRejected(1104)` ("account still online"), which is retried. The mock server sent
  `[code][text]` too, so the tests passed.
- **Fix:** read the code, and read a text detail only when the rest really is one. The
  mock now refuses like the real gate. The old parser fails the "still online" test against
  the real shape; the fixed one passes.
- **Then: 1104 for all 20, for 12+ minutes.** The clean stop at 02:55 closed 20 sockets
  within a second without the client's logout command. On a dropped socket the GateServer
  (`ToClient::OnDisconnect` -> `CM_LOGOUT`) makes a *synchronous* call to the GroupServer;
  the GroupServer log shows it still counting 17 players and "requested to kick" on each
  new attempt, yet the sessions stay. (The hard kill at 02:28 did not leave ghosts.)
  **Fix:** planned logouts now send CMD_CM_LOGOUT (432) like
  `CProCirculate::Logout`, let the gate hang up, and go one character per second. The
  ghost sessions already on the server need a server restart (owner's call).

## 2026-11-30 02:15–02:30 (PC time) — first live run of the world of characters (Claude)

- **Setup:** the three party runners still running (party1, 2, 4; party3 had died) were
  hidden background Python processes using the same accounts. Task Manager runs elevated, so
  remote clicks were ignored; `Stop-Party-Bots.bat` (new) ends only Python processes whose
  command line names `run_party` or `pilot`, and logs what it did to
  `logs/stop-party-bots.txt`. Then `Start-World.bat`: `--check` passed, all 20 characters
  logged in 2 s apart, each with its own profile ("easygoing explorer", "careful
  socializer"...). Characters the old parties had left near death sat down to rest first.
- **Worked:** own spot choice by level (Squirts at lv3-5, Snails and Clams at lv8-12),
  looting, stat points, retreat and the emergency town trip (Bot3Leader and Bot2Blade both
  dropped from 100% to ~10% in seconds, got out and rested), state files and JSONL logs.
- **Problem 1, flip-flopping:** Bot2Cleric changed hunting spot 8 times in 3 minutes, once
  to a Snail spot 145,000 units away. Inertia only counted once a bot had *arrived*, so on
  the way every think re-picked among equal "new to me" Snail spots; the distance penalty
  was capped at 0.4, smaller than a spot's personal taste (+-0.35). **Fix:** inertia also
  for the spot being walked to; distance costs up to 2.5.
- **Problem 2, standing around (owner: "Bot3Cleric just sitting here"):** about ten
  level 8-12 bots chose the same two or three Snail/Clam areas; the etiquette rule (don't
  hit a monster another player is fighting) left nothing free, and the "quiet spot, move on"
  check only ran when some other spot already scored higher, so a favourite spot was waited
  at forever (4+ minutes, 0 xp). **Fix:** a spot with nothing free for 45 s (less for
  impatient bots) is marked crowded for 4-9 minutes (-1.2), crowds cost more, and a
  sociable bot at such a spot wants a party ("everything here is taken; let's team up").
- **Problem 3, stuck (owner: "Bot2Blade just standing here"):** Bot2Blade kept ordering a
  move to a Snail spot 29,000 units away; the bounded path search gave no leg that made
  progress, and nothing noticed. **Fix:** no closer for 40 s gives the trip up, the spot is
  "can't find a way there" for 10 minutes (-2.5), and the bot re-thinks.
- **Problem 4, no parties after 3+ minutes:** loneliness grew over 10-50 minutes, so all 20
  stayed solo. **Fix:** 2-14 minutes, driven by social and achievement; real loners (social
  ~0.1) still never ask, but accept invites sometimes.
- **Small:** a lv3 called lv3 Squirts "too strong" (danger line now at least +1 level);
  `Start-World.bat` looked for `bot-accounts.toml` before changing to its own folder.
- **Restart without Ctrl+C:** `run_world.py` now logs everyone out and saves when
  `bot-data/STOP` appears; `Stop-World.bat` (new) writes it and, if the world is still up
  after 40 s (an older copy), ends the process. The world was restarted with the fixes at
  02:29.
- **Owner's point (02:30): they don't know their own kit.** Every new character starts with
  the "Newbie Strike" skill book; any player reads it at once, because it kills mobs much
  faster before the first class change. The minds never look at their bag or skill list, so
  nobody learns it. This is a gap in the *AI*, not the body (`use_item` exists). Planned in
  AGENCY-PLAN.md as "know yourself": learn skill books, use the best skill, equip upgrades,
  and plan the class change.
- **After the 02:29 restart (5 minutes):** the first party formed on its own (Bot2Blade
  invited Bot3Cleric, Bot2Arrow, Bot2Leader; they voted for Bubble Clams); by 02:39 there
  were four self-made parties mixing the old party lines, focus-firing one monster at a
  time. Stuck detection fired as meant (BotLeader gave up a spot 29,929 units away).
- **Problem 5, still flipping (BotArrow, Bot4Scout):** walking *through* another hunting
  area made that area the "current spot", so inertia went to it instead of the destination.
  **Fix:** the spot set out for wins over one passed through.
- **Problem 6, "stuck" 533 units from a spot:** inside the 700-unit arrival radius but not
  closer than 420 (the exact point may be rock). **Fix:** within 700 and no progress for 8 s
  counts as arrived.
- **Problem 7, camping (owner: "BotScout still just camping in the same spot"):** he was
  earning 58 xp/min on lv5 Squidies, but the "bored of it" check, like the quiet check, only
  worked when another spot already scored higher, so a favourite was never left. **Fix:**
  after 2.5x a bot's spot patience the spot is "had enough of it for now" for 5-10 minutes,
  with no inertia; achievers stay longer and mind less.
- **Stop-World.bat ended the world instead of letting it log out** (no "STOP file found"
  line, no logout events). Rewritten: the runner deletes `STOP` when it sees it, so the
  script only ends the process if the file is still there after 15 s.
- **Still to look at:** several bots were disconnected at 07:22:27 UTC (WinError 10054,
  closed by the server) and reconnected a minute later; cause not yet known.

## 2026-11-30 — ChatGPT-supervised live route pilot

### Purpose and boundaries

This pilot checked whether ChatGPT could choose safe high-level destinations for a live party before a local LLM is available. It used Party 3 only (five level-12 Newbies) on the local Go-Live server, map `garner`. At the initial restart check, the other three party runners were still present. The runner performs pathfinding, following, combat, healing and looting; ChatGPT read status snapshots and sent occasional route choices. No continuously running LLM was connected.

The local invocation used `--operator-file logs/chatgpt-pilot-party3-20261130.json` with a local ignored account-secrets file. Credentials and raw runtime logs were not committed.

### Control and route choices

The runner publishes a sibling `.status.json` with the party's map, route, positions, HP, gold, targets and bag counts. An order supplies a sequence number, current map and zero-based route index. The runner revalidates the route point against its generated same-map, walkable spawn route and waits until the party is out of combat before applying it.

1. **Order 1 — route index 2 (spot 3/8):** Sea Snail, level 8, `(198473, 290338)` on `garner`. The runner received and applied the order. The area was reported quiet, and the built-in route later advanced.
2. **Order 2 — route index 4 (spot 5/8):** Bubble Clam, level 9, `(188117, 298891)`. This was selected after the same party had reached and attacked a Bubble Clam at that spawn in the first pass. The second pass logged the leader, archer, blade and cleric attacking target `2952800939`; the scout then joined. Loot appraisal also logged Great Conch Fragment and Flowery Conch. Blade and cleric gold each rose by 1,000 during the session; the telemetry does not tie a particular gold change to a specific kill packet, so treat that as an observation rather than proof of per-kill gold behavior.
3. **Order 3 — route index 4 again (retreat):** After the runner advanced to route index 6 (spot 7/8, the catalog's Oyster level-13 point), party HP became critically low. The order was received but remained queued because the runner still considered the party in combat.

At the last captured status snapshot (1:28:42 AM local), the party was still on `garner`, route index 6, with the retreat order pending. HP was: leader 47/354, scout 16/339, blade 72/312, cleric 64/330, archer 130/285. Four members continued reporting target ID `2952800946`; the status file does not currently publish a target name/level/HP. The last several snapshots repeated the same positions. Recovery was not verified. Claude should treat this as an active safety issue, not as a successful retreat.

### Status-writer failure and fix

On the first Party 3 pilot process, Windows returned `PermissionError: [WinError 5] Access is denied` from `os.replace(temp_name, status_path)` while replacing the telemetry file. Because the exception escaped the status publisher, the runner exited and closed its bot connections during the Bubble Clam fight.

`bots/run_party.py` was changed so an `OSError` while publishing telemetry is reported at most once per minute, the temporary file is cleaned up when possible, and the live bot loop continues to retry status publication. Python compilation and `run_party.py party3.toml --check` both passed before Party 3 was restarted. The restarted stderr file remained empty through the captured pilot logs.

### Review requested

Please review the live steering and safety behavior in [`run_party.py`](https://github.com/kenly18/Tales-of-Pirates/blob/main/bots/run_party.py) and the user-facing notes in [`README.md`](https://github.com/kenly18/Tales-of-Pirates/blob/main/bots/README.md). In particular:

- Add a bounded emergency retreat that can clear or abandon a stale target when party HP crosses a low-health threshold; normal orders should still wait for combat to finish.
- Validate route difficulty against the lowest-level party member and the weakest live HP, rather than relying on the leader's level alone.
- Find why the party remained on the same coordinates with an order pending while target IDs stayed populated; distinguish a live fight from stale target state.
- Publish target name, level and HP in status so an operator can tell whether the route has a safe mob.
- Add focused coverage for a locked status file and for emergency-retreat orders; keep account secrets and live logs out of GitHub.

This was a supervised route-choice proof of concept, not evidence that an unattended AI can safely manage four parties.

## 2026-11-29 — successful character entry waits for map arrival

- **Seen:** after the spacer fix, the configured `BotLeader` account received the public key (943) and login reply (931), then the server sent map packets including `MC_ENTERMAP` (516). The bot timed out waiting for command 933.
- **Cause:** GateServer `ToClient::CM_BGNPLAY` sends `CMD_MC_BGNPLAY` only for error cases. On success it sets the connection to Playing and calls GameServer `EnterMap`; the success signal is `CMD_MC_ENTERMAP`. The mock incorrectly sent an `MC_BGNPLAY` success packet, so the tests hid this mismatch.
- **Fix:** the adapter now accepts either an `MC_BGNPLAY` error or a direct `MC_ENTERMAP` success; the mock no longer sends a success ACK.
- **Verification:** `python -m pytest -q tests/test_live.py --tb=short` — **44 passed in 106.14 s**. Reran the configured party with the merged adapter: all five bots logged into `garner`, and all four followers accepted the leader's party invite. `Start-Bots.bat` remains running for live testing; press Ctrl+C in its window to stop the bots.

## 2026-11-29 — real GateServer reply spacer byte fixed

- **Seen:** `Start-Bots.bat` passed its checks, but each bot stopped with `encrypted packet is missing its base64/IV separator`. A one-connection probe captured a 41-byte encrypted reply with a nonzero spacer byte before the 16-byte IV.
- **Cause:** `ClientConnection::EncryptAES` copies the Base64 ciphertext and then the IV at `cipher.size() + 1` without setting the intervening byte. `DecryptAES` ignores that byte and determines the IV from the final 16 bytes. The adapter incorrectly required the spacer to be NUL; the mock gate always emitted NUL, so tests missed the live wire format.
- **Fix:** the adapter now ignores the spacer value and checks only that the envelope is long enough. The mock emits a nonzero spacer to guard this behavior.
- **Verification:** `python -m pytest -q tests/test_live.py --tb=short` — **44 passed in 106.69 s**. The running GateServer decrypted the reply for a configured account and began map entry; the remaining timeout was the adapter waiting for an MC_BGNPLAY success reply that this GateServer does not send (see the newest entry).

## 2026-11-29 — pytest login timing fixed

- **Cause:** `bots/tests/test_live.py` overrode the adapter's production 1 s handshake wait with 0.1 s. The mock gate starts its 0.05 s key-ready window only when its server thread processes the RSA key packet. Under pytest scheduling, that thread can process the buffered key late, leaving the next encrypted login packet inside the mock's not-ready window; it drops the connection as WPE. A manual login uses the adapter's 1 s default and avoids this race. The earlier 12-byte-tag fix was correct; this was a separate test-only timing race.
- **Fix:** removed the test-only override so the tests exercise the production handshake delay.
- **Verification:** `python -m pytest -q tests/test_live.py --tb=short` — **44 passed in 106.00 s**.

## 2026-11-29 22:26 — Historical snapshot: 12-byte tag fix awaiting test follow-up

- **Seen (22:22 and again 22:26, after a 1 s pause was added):** every bot:
  `ConnectionError: server connection stopped: server closed the connection`. GateServer
  console: `Packet CMD ID: 355` (key accepted), then
  `WPE detected! Packet counter: 794188139, expected: 1, CMD:29773 - Player disconnected!`.
  Disconnect code 268435454 (0xFFFFFFE, the WPE disconnect). Command 29773 = 0x744D = "tM":
  the gate is reading the bot's base64 text, so the login was never decrypted.
- **First guess (wrong):** a race between the gate's receive thread (decrypts) and its
  processing thread (sets `handshakeDone`). A 1 s pause after the key (`HANDSHAKE_SETTLE`)
  changed nothing on the live server. The pause is still in the code and harmless; remove
  it once logins work if it isn't needed.
- **Actual cause:** `ClientConnection::EncryptAES/DecryptAES` (GateServer.cpp) use AES-GCM
  with a **12-byte tag** (`AuthenticatedEncryptionFilter(e, ..., false, 12)` and
  `AuthenticatedDecryptionFilter(d, ..., DEFAULT_FLAGS, 12)`). Python's `AESGCM` always makes
  16-byte tags, so the gate's tag check fails, `DecryptAES` returns false, and the packet is
  processed as plain bytes. The mock gate used `AESGCM` too, so the tests couldn't see it.
- **Fix written (branch `claude/live-login-fixes`):** `gcm_encrypt`/`gcm_decrypt` in
  `topbots/adapter_top.py` use `Cipher(AES, GCM(iv))` with the tag cut to 12 bytes (16-byte
  IV, base64 + `\0` + IV framing unchanged). `tests/mock_gate.py` has its own independent
  12-byte-tag GCM, so a 16-byte tag now fails there as on the real gate.
- **Not finished:** under pytest, 41 live tests fail at login ("server closed the
  connection"), although the same login works when run by hand outside pytest (the two GCM
  implementations were checked to agree). Not yet explained. Next step: print `gate.log`
  inside `LiveAdapterTests.connect` under pytest to see why the mock drops the connection.
  This version has **not** been copied to the owner's PC; the PC still has the 22:24 code
  (session field + pause, 16-byte tag).

## 2026-11-29 22:07 — every login timed out; the server's key was never read

- **Seen:** `login failed (TimeoutError)` for all five bots. GateServer log: each connection
  gets `Public RSA sent`, but no `Packet CMD ID: 355` follows; the bot disconnects after 15 s.
- **Cause:** the gate's `ToClient` is an `RPCMGR`, so every dbc packet is
  `[length u16][session u32][command u16 + data]` (`TcpCommApp::GetPktHead` = len_offset +
  len_size + `RPCMGR::__ses_size`). Only the part after the session field is encrypted
  (`Sender.cpp`/`Receiver.cpp` use `GetDataAddr()`). The adapter had no session field, so
  it read the session bytes as the command and never saw command 943. The mock gate was
  written from the same assumption, so the tests passed.
- **Fix:** adapter frames are `[len][session 0][body]` in both directions; the mock gate
  requires the same layout. Login timeouts now say which step timed out.
- **Also found:** the fixed file did not reach the PC on the first copy (an earlier copy of
  `adapter_top.py` was sent), so the next run still failed the same way. Every copy is now
  checked by reading it back from the PC and comparing hashes.

## 2026-11-29 22:07 — setup worked

- `Start-Bots.bat` found Python 3.11, installed `cryptography`, and `--check` passed (game
  files, names, GateServer on 127.0.0.1:1973). `make_bot_accounts.py` created bot01–bot05
  (GM level 0) through `sqlcmd`.
- The running GateServer is the rebuilt one (SHA-256 `04C3DF95…`), which never reads
  `MaxIpLogin`. Its per-packet DoS check (`DDoSProtection = 1`: more than 40 non-action
  commands in 2 s, or over 1 KB/s) is still worth keeping in mind for chatty bots.

## 2026-12-12: casters meleeing instead of bolting (owner: Cleric03, explorers)

- Cause: books were read in item-number order with one skill point per level. Herbalists read
  Vigor (promotion chest) and Heal before Spiritual Bolt; explorers read Diligence, Current and
  Conch Armor before Lightning Bolt, and leftover points went into Vigor/Diligence levels. Cleric03
  bought the bolt book at 01:10 UTC and learned it only at level 12 (about 02:15); until then it
  hit with its staff. VoyagerCon02 and VoyagerSpr03 still had no Lightning Bolt.
- Not the cause: Lightning Bolt needs no Thunder Coral on this server (conch column -1,
  g_IsUseSkill); Spiritual Bolt's staff rule is met (Blessed Staff, Fine Stave are type 9).
- Fix: the guide's bolt and its prerequisite (Diligence Lv 1) are read before any other book; a
  point is kept for a bolt book still to be bought (at most 30 min); the character AI can't
  spend it either. A cast refused as "still busy" is retried in 0.6 s instead of after its
  cooldown; a benched skill is logged (skill_benched).

## 2026-12-12: the level 55 plan (owner, Dark Swamp class guides; 200 skill points each)

- Skill order: the level 55 lists as priorities, bolts first (Diligence 1 then Lightning Bolt for
  Voyagers), Cleric Heal 3 -> Harden 3 -> Recover 4 -> Revival 1 early, Champion builds on the CON
  slasher / tank lists. After the list every learned class skill is raised to 10, and every class
  book Jimberry sells is bought (guide books first).
- Revival: Clerics, Seal Masters and Herbalists with Revival cast it on a fallen mate (one Revival
  Clover per cast, Skill_Fh_Begin; 3-10 kept from Ditto). A fallen bot with a healer mate within
  2000 waits up to 75 s instead of 8 s, and says yes to the Revival prompt (CMD_MC_QUERY_RELIVE ->
  CMD_CM_DIE_RETURN 2).
- Recover on anyone with a state Rem_State_Unnormal clears (silence, Cripple, Numb, poison...).
  The adapter now keeps every character's states (CMD_MC_SYNASKILLSTATE, begin-see, hits).
- Energy Shield on in a fight from 50% SP, off under 25%; left alone if my states don't show it.
- Taunt (Champion tank): a monster hitting a mate, never a boss (22,000+ HP or a named boss).
- Stealth (Crusader): only on a walk over 3000 or a retreat, never a fight buff.
- Footwork: Crusader under 40% HP (monster not stunned) steps back to the healer, back in at 70%;
  on a boss: Shadow Slash, hit while stunned, stand off when it ends. Sharpshooter: one step back
  to 700 from a slowed monster in melee; bosses kept beyond 550.
