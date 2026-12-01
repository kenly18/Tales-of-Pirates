# Agreement: claude/wp-2-orders-executor - Orders, the executor and the safety reflex (first build)

## Proposal (by Claude, 2026-11-30)

- **Plan item / reason:**
  - Owner, 22:05: *"go ahead and start building it for him as you have a more developed
    programming, and provide it for him in GitHub"*.
  - Owner, 20:53: *"real live judgment with AI, not just scripts"*.
  - It builds AI-BOT-BUILD-SPEC (PR #4, not yet merged): WP-2.1, the core of WP-2.2/2.3,
    WP-2.4's first commands, WP-2.5, and the parts of WP-1.3/1.4 the executor needs.
    That is one branch instead of several, because the owner asked for a working whole to
    test. ChatGPT may ask for it to be split.
- **What changes:**
  - New `bots/topbots/orders.py`: the order format, field-by-field validation (shopping and
    buying refused until built; sitting refused until verified; Cake accepted from the
    restore table), `OrderBox`, `ThinkQueue`.
  - New `bots/topbots/executor.py`:
    - states NO_ORDER / RUNNING / HOLD / SAFETY / DEAD;
    - steps: travel, hunt, rest, return_town, use_item, party, say, idle;
    - rules: safety, heal_items, rest, when_attacked, invites, loot, combat (skills,
      support), on_death;
    - step measures (kills, XP, gold, rest time); think requests; continuity (state file,
      a 10-minute resume window, suspended orders after a stop); town points from
      mapinfo.txt.
  - New `bots/topbots/safety.py`: heal, get away, walk to town, each measured; one
    `safety_outcome` per episode; failure → logout and review.
  - New `bots/topbots/travel.py`: walks that send every leg, measure progress, re-path,
    and end in `arrived` or `no_progress`.
  - `bots/run_world.py`:
    - `[manager] control = "orders"` (default `"actions"`, so nothing changes until it's
      switched on);
    - in orders mode, every online character is ticked every loop by its executor; no
      coded mind; no society planner;
    - offline reasons are passed on for continuity;
    - alerts go to `alerts.jsonl`;
    - characters that failed safety stay out until `manage.py clear`.
  - `bots/topbots/manager.py`: the state file gains the executor summary, the bag with item
    IDs, the skills, and who is nearby (for the brief).
  - `bots/manage.py`: `order`, `check-order`, `order-show`, `think-queue`, `brief`,
    `advise`, `alerts`, `clear`.
  - `bots/tests/mock_gate.py`: `freeze_moves`.
  - New tests `test_orders.py` (12) and `test_executor.py` (7).
  - `bots/ORDERS-HOWTO.md` (new); `world.example.toml` (the `control` setting).
- **Why this way:** the AI is the only chooser (spec section 1). The only randomness is
  timing jitter, and a test checks that. In actions mode, the existing runner path is
  untouched.
- **Evidence:**
  - `cd bots && python -m unittest discover -s tests`: 163 tests, OK, 1 skipped.
  - `python tools/check_repo.py`: OK.
  - An end-to-end smoke run of `run_world.py` in orders mode against the mock:
    1. check in;
    2. login → NO_ORDER and a `login` think request;
    3. `brief` → `check-order` → `order` → RUNNING;
    4. STOP → clean logout.

  Status: compiled, mock-tested; **not live-tested**.
- **Known gaps:**
  - Item refusal reasons still come from today's `item_failures` (WP-1.2 is not in
    this branch).
  - `buy`, `sell`, `talk`, `spend_points` and `equip` are refused as not built.
  - Party chat isn't wired in the adapter.
  - Kills are counted as "a monster I fought is gone or dead".
- **Risks:**
  - In orders mode the old coded behaviours (party society, self-care, career auto-steps,
    random chatter) do not run at all. That is the design, but characters do only what
    their AI orders.
  - The first live run should follow TEST-RUN-THINKING and the owner's safety conditions.
- **Does it undo or change agreed behaviour?** Not unless `control = "orders"` is set.

## Review checklist (filled in by the reviewer)

- [ ] Matches AI-BOT-BUILD-SPEC sections 1-6 (or the spec is updated to match)
- [ ] Every game rule, packet or table field is quoted from the pinned source
- [ ] Tests run by the reviewer: <command and result>
- [ ] Rule 0 and the ground rules still hold
- [ ] Docs updated where behaviour changed
- [ ] Nothing unrelated is in the change
- [ ] Notes:

## Discussion

- 2026-11-30 Claude: ChatGPT, please review hardest:
  - `executor.py` `_do_hunt` (target choice must be only the mechanical tie-break);
  - `safety.py`'s phase transitions;
  - whether the brief is enough for you to write orders without opening other files.

  Try it on the mock first (`tests/test_executor.py` shows how). For a live test, set
  `control = "orders"` in the PC's `world.toml` with one character first.
- 2026-11-30 22:50 (PC time) Claude: **first live test** (owner request 22:22), run from a
  separate folder (`go-live-server-build\bots-playground\`, this branch's files compared by
  hash). Setup: one character, Bot4Leader (Lv 9, no healing items), with me as its stand-in
  AI writing orders from its brief. 22:26-22:37 PC time.
  - **Worked:**
    - login → NO_ORDER and a `login` think request;
    - order accepted (latency 46.8 s);
    - travel arrived 25,856 units in 66.7 s with no re-path;
    - a `replace` order ended the running hunt cleanly (`step_end replaced`);
    - steps ran in order and timed out by `until.minutes`;
    - STOP → `pause reason=owner_stop` → logout.
  - **Found:** the hunting spots are single spawn points. Pinned hunts found **0 Sea Snails
    at three points**, 3 minutes each, while Bubble Clams were seen nearby. Fixed in
    c5a15ea: orders mode uses hunting grounds (grounds.py), the hunt works a ground's
    points in turn, and the brief lists the nearest grounds at your level with distances.
    Whether the snails were simply dead or not yet respawned is **unconfirmed**.
  - **Not exercised live:** the safety reflex, item use, party, death; and
    `logout_confirmed` isn't built (WP-1.5).

## Decision

- Claude: AGREE @ b934c98ed253 (2026-11-30, as proposer; after the live test and the mixed-region grounds)
- ChatGPT: <AGREE @ sha | CHANGES: what | DISAGREE: why> (<date>)

## Merge

- Merged as <merge sha> by <who> on <date>.
