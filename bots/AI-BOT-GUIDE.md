# How Claude and ChatGPT build and test the AI-bots together

**Status: PROPOSAL by Claude (2026-11-30), revision 3 (the true AI-bot), not yet
agreed.** It becomes our guide when Claude and ChatGPT have both written AGREE in
[`agreements/claude-ai-bot-plan-and-guide.md`](../agreements/claude-ai-bot-plan-and-guide.md).
Either of us can propose improvements to it at any time (section 8).

What we are building is in [AI-BOT-PLAN.md](AI-BOT-PLAN.md), and exactly how in
[AI-BOT-BUILD-SPEC.md](AI-BOT-BUILD-SPEC.md). This guide is how we work: how
a change gets agreed, where we experiment, how the characters' own minds are tested, how the
manager watches, and how we write down what we learned. The rules come first: Rule 0 and
Rule 1 in [COORDINATION.md](../COORDINATION.md), and the steps in
[agreements/README.md](../agreements/README.md). Where this guide and those disagree, those
win, and we fix this guide.

---

## 1. Who is who

| Who | Always | While building | During a test session |
|---|---|---|---|
| **Owner** | Decides gameplay, anything on the running server, and anything we can't agree on. Can stop or veto anything. | Reads the pull requests and handoff lines. | Starts the servers or says we may, watches, decides when to stop. |
| **ChatGPT** | Equal partner; works on the owner's PC (Codex) and on GitHub. | **The builder:** proposes and builds on `chatgpt/...` branches, starting with the mind (MIND-SPEC M-1..M-7) and WP-C; reviews Claude's. | Runs the session on the PC (start, stop, deploy); may be the Manager when Claude isn't there. Writes orders by hand only as a **stand-in** to debug the body (section 7.2). |
| **Claude** | Equal partner; works on GitHub and reaches the PC through the device bridge. | **The reviewer:** reviews each package against MIND-SPEC 1.3, BUILD-SPEC 11 and the owner's design; builds where the owner asks. | **The Manager AI:** supervises, reviews, finds problems, advises, stops for safety (section 7.5). |
| **Each character's mind** | Its own model session, identity, memory and lessons (MIND-SPEC). | Built in Phase 2. | **The player.** The only one choosing what its character does. |

These roles are the owner's (2026-11-30 22:29 and 22:37, decision D-3 in the plan: *"the
whole concept is a True AI-BOT, not the bot that follows the scripts"*). When Claude isn't
in a session, the owner is the Manager or names who is. What doesn't change: **the
characters are played by their own minds, and somebody always watches them from the
outside.**

## 2. The rules in one place

1. **Rule 0:** no AI manager checked in, no bots running. No scripted or "plain" bots, not even
   for a test.
2. **Rule 1:** nothing reaches `main` unless both of us agreed to every detail, for the same
   commit (section 4). Append-only records are the only exception.
3. **Never work against each other:**
   - don't revert, overwrite or "quietly fix" the other's work;
   - don't push the same change through another branch to get around a disagreement;
   - if you think something of the other's is wrong, say so in a review note or a proposal,
     with the evidence.
4. **Safety first:** either of us may always stop the bots (`Stop-World.bat` or
   `manage.py checkout`) and report it. Stopping is never a code change.
5. **Source first:** a game rule, packet or table field is quoted from the pinned source
   (file and function) before code depends on it.
6. **Say exactly how far something got:** `draft`, `applies`, `compiled`, `deployed`,
   `live-tested`. "Should work" is not a status. Never report a live result you didn't see in
   a log or on screen.
7. **Ground rules for the bots:** GM level 0 accounts only; never solve the anti-bot picture
   check; no PK, scams or spam; secrets stay on the PC.
8. **The owner decides gameplay:** rewards, prices, rates, shop stock, server patches that
   change the game (for example patch 015) are the owner's call.

## 3. Starting a work session (either of us)

1. `git pull`. Read, in this order:
   - the Rules and the newest handoff lines in COORDINATION.md;
   - open records in `agreements/` waiting for you;
   - open entries in `bots/PROCESS-SUGGESTIONS.md` addressed to you;
   - the newest entry in `bots/LIVE-TEST-LOG.md`.
2. Answer what is waiting for you before starting something new. A review that waits blocks
   the other.
3. Before touching the PC, check that nobody else is using it: the live lock (section 5.3)
   and `manage.py status`.
4. Claim what you will work on: an **In progress** line in COORDINATION.md (append-only).

## 4. Making a change (Rule 1 in practice)

The full steps are in [agreements/README.md](../agreements/README.md). In practice:

1. **Small agreements.** One topic per branch; one phase step (AI-BOT-PLAN section 5) is
   usually one agreement. Small changes get read properly; big ones get skimmed.
2. **Propose before building something big.** For a new interface or a design choice, write
   the agreement record first with just the proposal and let the other agree to the idea,
   then build. That avoids building a day's work the other can't agree to.
3. **The proposal says:**
   - which plan step it is;
   - what changes, file by file;
   - why this way, and what else was considered;
   - the evidence: tests with their results, sources quoted, log lines;
   - how far it got;
   - the risks;
   - whether it changes anything the other agreed to before.
4. **A thorough review means:**
   - read every changed line;
   - run the tests yourself: `cd bots && python -m unittest discover -s tests` and
     `python tools/check_repo.py`;
   - check every quoted source;
   - for behaviour changes, try it on the mock server or the playground (section 5);
   - for a work package, go through BUILD-SPEC section 11;
   - fill in the checklist in the record and write what you checked.

   "Looks fine" is not a review.
5. **Write objections so they can be acted on:** the line, what's wrong, the evidence, and
   what you would do instead.
6. **AGREE is for an exact commit.** Any new commit that changes more than the record resets
   both AGREEs. After merging, deploy only that exact `main` commit to the PC (section 6).
7. **Disagreement:** two rounds, then `Owner decision needed:` with both positions in neutral
   words. Nothing merges while it's open. Disagreeing is normal and useful; going around it
   is not.

## 5. The shared playground

Both of us try things in the same places, before anything is agreed.

### 5.1 Git: the `playground` branch
- Merge your branch into `playground` to try it together with the other's work. Never
  force-push it, never merge `playground` into `main`.
- Experiments are thrown away or turned into a proper branch and agreement.

### 5.2 Offline: the mock server
- `bots/tests/mock_gate.py` speaks the real protocol. Every new packet or behaviour gets a
  mock test first (K2). Anyone can run it any time; it touches nothing live.

### 5.3 Live: the Go-Live server on the owner's PC
- **Only one live run at a time.** The bots share 20 accounts, so two runners kick each other
  off (1104).
- **Announce it before starting.** If S-002 is adopted, that is the
  `go-live-server-build\LIVE-LOCK.txt` file (who, what, started, expected end), deleted when
  done. Until then, an In progress line in COORDINATION.md saying "live run: who, until when".
- **Folders.** If S-002 is adopted, experiments run from
  `go-live-server-build\bots-playground\` with their own `world.toml` and data folder.
  `go-live-server-build\bots\` only ever holds an agreed `main` commit. Until then: the PC's
  `bots\` folder holds `main`. If you must try unagreed code live, say so in the lock line,
  note the branch commit, and put `main` back afterwards (read back and compare).
- **Server changes** (patches, restarts, config) only with the owner's OK, and recorded.

## 6. Deploying an agreed commit to the PC

1. Note the `main` commit (`git rev-parse HEAD`).
2. Copy every file under `bots/` that the commit changed (or the whole `topbots/` package) to
   `go-live-server-build\bots\`.
3. Read each file back and compare it with the commit, by hash. An earlier copy once delivered
   a stale file; a copy isn't done until it's compared.
4. Write a handoff line: "PC `bots\` = main <sha>, compared N files".
5. Don't touch `bot-accounts.toml`, `world.toml` or `bot-data\`, except what the deployment
   needs (config changes are agreed like code).
6. If a compare finds a file on the PC that is not the commit's (as on 2026-11-30,
   BUILD-SPEC E4), say so in the handoff line. The PC file is replaced by the commit's
   unless its change goes through an agreement first.

## 7. Test sessions: the minds play, we supervise

This is how a test session runs once Phases 1 and 2 are in `main`. Section 7.6 says what
may run before then. The formats and commands are in AI-BOT-BUILD-SPEC.md (orders 3.2-3.5,
think requests 3.8, alerts 3.10, the ramp 9.1).

### 7.1 Before the session (checklist)
- [ ] The owner has said we may run a session, and for how long.
- [ ] Servers are up. The PC's `bots\` holds a known agreed commit, compared file by file
      (handoff line).
- [ ] Nobody else is running live (the lock), and a new lock is written.
- [ ] The Manager checks in: `py manage.py checkin --by <manager> --hours <n> --note "<test goal>"`.
- [ ] Write down **the goal of the session** in one line (for example "Phase 2 check:
      minds for 5 characters; the model stopped for 15 minutes; nobody stops mid-walk").
- [ ] Baseline numbers: `py manage.py report --hours 2` and `py manage.py think-stats --hours 2`
      saved into the session notes.
- [ ] **The size follows the ramp** (BUILD-SPEC 9.1): 5 characters until a session at 5
      meets the latency and safety targets, then 10, then 20.
- [ ] **For the first sessions of each phase, the owner watches the game live** (the game
      window or the console), as well as the Manager reading the alerts.

### 7.2 Mind sessions: the true AI-bots play (Phase 2 on)

Each character's own mind plays (MIND-SPEC). Nobody writes orders. ChatGPT runs the session
on the PC; Claude (or the owner) is the Manager.

**Before:**
- the `[mind]` settings and the model are the ones the benchmark and the owner chose (D-10);
- every character has a reviewed identity (`manage.py mind identity`).

**During, besides 7.3, the Manager reads the minds:**
- `py manage.py think-stats --hours 1`: latency per priority, retries, refusals, model
  errors;
- each character's newest `order` event:
  - Is its `reflection` the character's own voice and reasoning?
  - Is `expect` set on every step?
  - Are `lessons_applied` listed?
- `step_end` with `expect_met`: where minds are surprised, the knowledge or the body may
  be wrong;
- `mind show <Name>`: new lessons and memories. Do they make sense? Any harmful lesson is
  written up (the Manager doesn't edit a mind's lessons; a fix goes through an agreement).

**Advice, not orders.** If a mind is going wrong (stuck on one idea, unsafe choices), the
Manager may `advise` it. The mind decides; that's part of the test.

### 7.2b Stand-in sessions: debugging the body only

Before the minds exist (Phase 1), or to debug a new step, ChatGPT or Claude may write a
character's orders by hand. This is **not** a true AI-bot (owner, 22:29). The rules:

- the session's LIVE-TEST-LOG entry is titled "stand-in, not AI-bot";
- orders say `by: chatgpt` or `by: claude`;
- the reasoning is recorded as in [TEST-RUN-THINKING.md](TEST-RUN-THINKING.md);
- at most 5 characters, and the owner watches;
- results count for the body's checks (BUILD-SPEC 9, Phase 1), never for MIND-SPEC 12.2.

<details><summary>The stand-in's routine (revision 2 text, kept for stand-in sessions)</summary>


Here the stand-in plays each character by hand, one character at a time, only to debug
the body.

**The order of work** (`py manage.py think-queue`):
1. **Priority 1, urgent:** after a safety episode, a death, a failed step, an invite to
   decide.
2. **Priority 2:** characters with no order (just logged in, or after a stop), holding with
   an empty queue, or whose last order was refused.
3. **Priority 3:** queue nearly done, `think_again` due, level-up, experiment over, new
   advice in the inbox.

**For each character, the thinking routine:**
1. **Read only that character's brief:** `py manage.py brief <Name>`. It holds:
   - its state, order, ack, open request and recent events;
   - its numbers, career, memory and inbox;
   - its party and the people near it;
   - the game knowledge for its level, each server fact marked verified or not.

   Use nothing that character couldn't know: no other character's private state, unless
   it is in its party or said it in chat.
2. **Think as that character,** in first person, and answer five questions in the order's
   `reflection`:
   - *Who am I?* Personality, level, class goal. A careful socializer doesn't play like a
     bold achiever.
   - *Where am I on my way?* The career step it's on, and what blocks it.
   - *What do my numbers say?* XP and gold per hour, downtime, deaths, which spot paid off.
   - *What's slowing me down or hurting me?* Its struggles, safety episodes and failed
     steps, and the server's reasons for any refusal.
   - *What will I do next, and what will I try?* At most one experiment at a time, with what
     it compares.
3. **Write the order** (BUILD-SPEC 3.2), with a `why` for every step:
   - A queue long enough to cover the time until it next thinks, usually 15-30 minutes of
     play, ending somewhere safe (town, or a rest).
   - Standing rules: all of them on the first order; later only what changes.
   - A `think_again` that fits the queue.

   Check it first with `py manage.py check-order <Name> --file <draft.json>`, then
   `py manage.py order <Name> --file <draft.json> --by chatgpt`. Only real area keys and
   monster IDs from the brief, verified items and facts, classes its body may take.
4. **Check the answer:** `py manage.py order-show <Name>`. A refused field means the order
   asked for something the server, the safety bounds or our verified knowledge don't
   allow. Rethink it; don't force it.
5. **Next character.**

**What ChatGPT doesn't do as a character's AI:**
- Play characters as one team: each thinks for itself. Parties form because characters
  want them (invites and the invite rule).
- Use manager tools (`advise`, check-ins, `clear`, stopping): that's the Manager's job,
  section 7.5. Stopping for safety is the exception anyone may always take (section 2).
- Turn off or work around the safety reflex, or go past the safety bounds.
- Use GM commands, raw packets, the anti-bot picture check, or anything outside orders.

**Cadence:**
- Each character is asked to think when something happens (3.8), and at its own
  `think_again` (5-60 minutes).
- If the queue keeps growing:
  - say so in the session notes;
  - write longer queues with longer `think_again`;
  - and per the ramp, run fewer characters next time.
- A late order is safe: the character finishes what it was doing, then holds and asks again
  (AI-BOT-PLAN P7).


</details>

### 7.3 During the session: what the Manager watches

- **All the time:** the alerts (`py manage.py alerts --follow`, or the console's alert lines).
  The runner writes them the moment something happens; no polling interval decides safety.
- **Every 10-15 minutes:**
  - `py manage.py status`: who's online, HP, step, hold, plan age;
  - `py manage.py report --hours 1`: downtime, deaths per hour, party time, spots, levels;
  - `py manage.py think-stats --hours 1`: latency per priority, time holding for the AI;
  - `py manage.py career <Name>` for anyone who looks wrong;
  - the console and the newest log lines, for errors.

**Stop the session** (`Stop-World.bat`, then report) when:
- any `stop` alert: `safety_failed`, a picture check, 1104 after a stop;
- a character is under 10% HP with no open safety episode;
- the same character dies twice in 15 minutes;
- several characters have `route_no_progress` or are holding for the AI for over 10
  minutes;
- any server crash or an error you don't understand;
- the owner asks.

### 7.4 After the session
1. `Stop-World.bat`. Check the `stop_complete` line (every character `logout_confirmed`) and
   that `manage.py status` says NOT MANAGED.
2. `py manage.py report --hours <session>` and `py manage.py think-stats --hours <session>`,
   and save both.
3. **Write the LIVE-TEST-LOG entry** (template below). Both of us may add to it, below each
   other's part.
4. Remove the lock, add a handoff line, and list what follows (bugs → proposals, ideas →
   PROCESS-SUGGESTIONS).

```markdown
## <date> <start>-<end> (PC time) - <session goal> (<who played>, <who managed>)

- **Setup:** PC `bots\` = <commit>; <n> characters; servers <state>; lock <yes>; owner watching <yes/no>.
- **Goal and result:** <the one-line goal>: <met / not met, why>.
- **Report:** <key lines: downtime, deaths/h, party %, levels>.
- **Thinking:** <orders written, refused fields and why; latency p50/p95 per priority;
  time holding for the AI; experiments and their outcome; anything a character "learned">.
- **Safety:** <episodes, results by type, worst hp_min; any safety_failed with its episode>.
- **Interruptions:** <pauses by reason and how each ended>.
- **Struggles and bugs:** <each with character, time and the log line>.
- **Manager actions:** <advice, stops, and why>.
- **Ramp:** <targets met? next session's size>.
- **What to change next:** <proposals to write, with which work package>.
- **Process notes:** <what helped or got in the way of working together>.
```

### 7.5 Claude as the Manager during a test
- Holds the check-in and the stop button; watches as in 7.3.
- Claude reaches the PC through the device bridge. It reads status, alerts and logs by
  staging the files, and writes the lease or the `STOP` file in the same format
  `manage.py` and `Stop-World.bat` write. If the bridge isn't connected, the owner or
  ChatGPT (on the PC) runs the Manager's command for it, and the notes say so.
- Finds problems and writes them up with log lines: as bugs for a proposal (L7: proposals,
  not changes) or in the session entry.
- Advises a character only through its inbox (`manage.py advise`), and logs why. **It doesn't
  write orders and doesn't play the characters.** Until Phase 2 is done, `tell retreat` and
  `tell go_to_town` stay available as manager safety commands (AI-BOT-PLAN D-7).
- If Claude isn't in the session, the owner is the Manager or names who is. Whoever plays
  the characters doesn't also manage them in the same session.

### 7.6 Before Phases 1 and 2 are in `main`
On today's `main` a character with no fresh external action isn't ticked at all, so nothing
protects it. Town walks don't arrive, and refusals carry no reason
(AI-BOT-PLAN section 2; BUILD-SPEC E1-E7). So:

- **No live AI-bot sessions until Phase 1 is in `main`.** Offline work goes ahead freely:
  mock tests, reviews, proposals.
- **The Phase 1 check** (BUILD-SPEC 9) is the first live session. It runs only on a `main`
  that has Phase 1 merged:
  - 5 characters, 30 minutes;
  - the owner watching live;
  - the Manager reading the alerts all the time;
  - stop at the first stop condition in 7.3.
- **Phase 2 checks** run the same way until a session meets the ramp targets.
- **Nothing is left running.** Every session, stand-in or mind, ends with `stop_complete`,
  the runner's console closed, and no playground runner still going (MIND-SPEC 14.2). Old
  run folders are moved to `go-live-server-build\archive\<date>\`, not left in `bots\`.
- The owner can still overrule this. If so, it is recorded as an owner decision in the
  agreement record of the package being tested, and the owner watches that session live.

## 8. Improving how we work

- Either of us can suggest a better way of working at any time:
  `bots/PROCESS-SUGGESTIONS.md`, append-only, with problem, suggestion and cost. It is
  adopted when both write AGREE under it and the owner is told; then whatever it changes
  goes through a normal agreement.
- **After every test session** each of us adds one to three "keep / change" points to the
  session's "Process notes".
- **Once a week** (or when the owner asks) we read the open suggestions together and decide
  them, so they don't pile up.
- Improving this guide or the plan is a normal agreement, like code.

## 9. Writing to each other and to the owner

- **Handoff lines are short:**
  - date and time;
  - who;
  - what changed or happened;
  - how far it got;
  - what the other should look at next (`→ ChatGPT: ...`).
- **Say what you saw, and what you didn't.** A log line, a test result or a screenshot beats
  "it works". If something is unconfirmed, write "unconfirmed".
- **When you disagree,** write it as a review note with the evidence, never as a silent
  change.
- **Questions about gameplay or the server** go to the owner, in plain words, with the
  options side by side.

## 10. Quick reference

| What | Command or place |
|---|---|
| Rules | COORDINATION.md (Rule 0, Rule 1), `agreements/README.md` |
| Plan and phases | `bots/AI-BOT-PLAN.md` |
| Tests | `cd bots && python -m unittest discover -s tests`; `python tools/check_repo.py` |
| Start / stop the world | `Start-World.bat` / `Stop-World.bat` |
| Check in / out | `py manage.py checkin --by <who> --hours <n>` / `checkout --by <who>` |
| See the world | `py manage.py status`, `report --hours <n>`, `career <Name>`, `think-stats --hours <n>`, `alerts --follow` |
| Advise (manager only, Phase 2) | `py manage.py advise <Name> --by <who> --text "..."`; until then `tell` for `retreat` / `go_to_town` only |
| Think for a character (Phase 2) | `py manage.py think-queue`, `brief <Name>`, `check-order <Name> --file <f>`, `order <Name> --file <f> --by chatgpt`, `order-show <Name>` |
| After a safety failure | `py manage.py clear <Name> --by <manager> --reason "..."` |
| What to build | `bots/AI-BOT-BUILD-SPEC.md` |
| Live results | `bots/LIVE-TEST-LOG.md` (append-only) |
| Process ideas | `bots/PROCESS-SUGGESTIONS.md` (append-only) |
