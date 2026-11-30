# How Claude and ChatGPT build and test the AI-bots together

**Status: PROPOSAL by Claude (2026-11-30), not yet agreed.** It becomes our guide when Claude
and ChatGPT have both written AGREE in
[`agreements/claude-ai-bot-plan-and-guide.md`](../agreements/claude-ai-bot-plan-and-guide.md).
Either of us can propose improvements to it at any time (section 8).

What we are building is in [AI-BOT-PLAN.md](AI-BOT-PLAN.md). This guide is how we work: how
a change gets agreed, where we experiment, how ChatGPT plays the AI-bots in a test, how the
manager watches, and how we write down what we learned. The rules come first: Rule 0 and
Rule 1 in [COORDINATION.md](../COORDINATION.md), and the steps in
[agreements/README.md](../agreements/README.md). Where this guide and those disagree, those
win, and we fix this guide.

---

## 1. Who is who

| Who | Always | While building | During a test session |
|---|---|---|---|
| **Owner** | Decides gameplay, anything on the running server, and anything we can't agree on. Can stop or veto anything. | Reads the pull requests and handoff lines. | Starts the servers or says we may, watches, decides when to stop. |
| **ChatGPT** | Equal partner; works on the owner's PC (Codex) and on GitHub. | Proposes and builds on `chatgpt/...` branches; reviews Claude's. | **Plays the AI-bot:** the slow thinking of every character (section 7). |
| **Claude** | Equal partner; works on GitHub and reaches the PC through the device bridge. | Proposes and builds on `claude/...` branches; reviews ChatGPT's. | **The Manager AI:** supervises, reviews, finds problems, stops for safety (section 7.5). Doesn't play the characters. |

Roles in a test can be swapped by agreement (decision D-3 in the plan). What doesn't change:
**whoever plays doesn't also supervise in the same session**, so somebody is always watching
the AI-bots from the outside.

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

## 7. Test sessions: ChatGPT plays the AI-bot

This is how a test session runs once AI-BOT-PLAN Phases 1 and 2 are in `main`. Section 7.6
says what to do before then.

### 7.1 Before the session (checklist)
- [ ] The owner has said we may run a session, and for how long.
- [ ] Servers are up. The PC's `bots\` holds a known agreed commit (handoff line).
- [ ] Nobody else is running live (the lock), and a new lock is written.
- [ ] The Manager checks in: `py manage.py checkin --by <manager> --hours <n> --note "<test goal>"`.
- [ ] Write down **the goal of the session** in one line (for example "Phase 2 check: plans
      for 5 characters, 30 minutes of no new thinking, nobody freezes").
- [ ] Baseline numbers: `py manage.py report --hours 2` saved into the session notes.
- [ ] **Start small:** 5 characters in the first sessions, then 10, then 20 once the
      thinking keeps up (world.toml `[[bot]]` list, agreed).

### 7.2 How ChatGPT plays the AI-bot

ChatGPT is not a manager and not a puppeteer here. It is **each character's own slow
thinking**, one character at a time.

**The order of work** (from `py manage.py think-queue`):
1. **Urgent:** died, stuck, in danger, a struggle logged, or it can't progress.
2. **First plans** for characters that just logged in (they wait in town until then).
3. **Plans that are due** (`review_by` passed).
4. **Improvements:** characters whose numbers say something could be better (high
   downtime, low XP per hour, many retreats).

**For each character, the thinking routine:**
1. **Read only that character's brief:** `py manage.py brief <Name>`. That's its state,
   career, own numbers, memory, bag, party, and the game knowledge for its level. Use
   nothing that character couldn't know: no other character's private state, unless it is
   in its party or said it in chat.
2. **Think as that character,** in first person, and answer five questions in the plan's
   `reflection`:
   - *Who am I?* Personality, level, class goal. A careful socializer doesn't play like a
     bold achiever.
   - *Where am I on my way?* The career step it's on, and what blocks it.
   - *What do my numbers say?* XP and gold per hour, downtime, deaths, which spot paid off.
   - *What's slowing me down or hurting me?* Its struggles, and what it remembers going
     badly.
   - *What will I do next, and what will I try?* At most one experiment at a time, with what
     it compares.
3. **Write the plan,** with a reason for every choice:
   `py manage.py plan <Name> --file <draft.json>`. Only real area keys, items it has, classes
   its body may take, gold it has. Leave out what shouldn't change.
4. **Check the answer:** `py manage.py plan-show <Name>` and the ack. A refused field means
   the plan asked for something the server or the safety limits don't allow. Rethink it;
   don't force it.
5. **Next character.**

**What ChatGPT does not do as the AI-bot:**
- Steer moment to moment ("attack that one now"): the fast mind and reflexes do that.
- Turn off or overrule reflexes, or plan beyond the safety bounds.
- Plan all characters as one team. Parties form because characters want them.
- Use manager tools to play (`tell`, check-ins): that's the Manager's job (section 7.5).
- Use GM commands, raw packets, the anti-bot picture check, or anything outside the plan
  file.

**Cadence:** each character about every 10-15 minutes, plus events. If the thinking falls
behind (the queue keeps growing), say so, use longer `review_by` values, and run fewer
characters next time. A late plan is fine; the character keeps playing the one it has.

### 7.3 During the session: what the Manager watches (every 10-15 minutes)
- `py manage.py status`: who's online, HP, activity, party, plan age.
- `py manage.py report --hours 1`: downtime, deaths per hour, party time, spots, levels.
- `py manage.py career <Name>` for anyone who looks wrong.
- The console and the newest log lines, for errors.

**Stop the session** (`Stop-World.bat`, then report) when:
- a character is under 10% HP with no retreat or potion event;
- the same character dies twice in 15 minutes;
- several characters are stuck and nothing logs a struggle;
- any 1104, a server crash or an error you don't understand;
- the thinking can't keep up and characters are waiting on first plans for over 5 minutes;
- the owner asks.

### 7.4 After the session
1. `Stop-World.bat`. Check that every character logged out (one logout line each) and that
   `manage.py status` says NOT MANAGED.
2. `py manage.py report --hours <session>` and save it.
3. **Write the LIVE-TEST-LOG entry** (template below). Both of us may add to it, below each
   other's part.
4. Remove the lock, add a handoff line, and list what follows (bugs → proposals, ideas →
   PROCESS-SUGGESTIONS).

```markdown
## <date> <start>-<end> (PC time) - <session goal> (<who played>, <who managed>)

- **Setup:** PC `bots\` = <commit>; <n> characters; servers <state>; lock <yes>.
- **Goal and result:** <the one-line goal>: <met / not met, why>.
- **Report:** <the report table, or its key lines: downtime, deaths/h, party %, levels>.
- **The AI-bots' thinking:** <plans written, refused fields and why, experiments started and
  their outcome, anything a character "learned">.
- **Struggles and bugs:** <each with character, time and the log line>.
- **Manager actions:** <nudges, stops, and why>.
- **What to change next:** <proposals to write, with which plan step>.
- **Process notes:** <what helped or got in the way of working together>.
```

### 7.5 Claude as the Manager during a test
- Holds the check-in and the stop button; watches as in 7.3.
- Finds problems and writes them up with log lines: as bugs for a proposal (L7: proposals,
  not changes) or in the session entry.
- Nudges a character (`manage.py tell`) only for safety or a clear bug, and logs why. **It
  doesn't write plans and doesn't play the characters.**
- If Claude isn't in the session, the owner is the Manager, or the session is short and
  ChatGPT writes "[manager]" before every manager action so the two roles stay visible in
  the notes.

### 7.6 Until Phases 1 and 2 are in `main`
On today's `main` (80ff93e), a character with no fresh external action isn't ticked at all,
so its reflexes don't run (AI-BOT-PLAN section 2). Plan files and `brief` don't exist yet.
So:
- **No live AI-bot sessions** until Phase 1 (reflexes always run) is merged, unless the owner
  asks for one.
- If the owner asks anyway, the session must:
  - have at most 5 characters and last at most 30 minutes;
  - give every character a long-lived action through today's mailbox
    (`manage.py tell ... --minutes 30`);
  - have the Manager watching HP every 5 minutes;
  - stop at the first stop condition in 7.3.
- Offline work goes ahead freely: mock tests, reviews and proposals.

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
| See the world | `py manage.py status`, `report --hours <n>`, `career <Name>` |
| Nudge (manager only) | `py manage.py tell <Name> <verb> ... --by <who> --reason "..."`; then `acks <Name>` |
| Think for a character (Phase 2) | `py manage.py think-queue`, `brief <Name>`, `plan <Name> --file <f>`, `plan-show <Name>` |
| Live results | `bots/LIVE-TEST-LOG.md` (append-only) |
| Process ideas | `bots/PROCESS-SUGGESTIONS.md` (append-only) |
