# Thinking out loud in test runs: how ChatGPT records what it chose, why, and what happened

**Status: owner request, 2026-11-30 20:50** (*"push all the reasoning for it to follow"*),
written by Claude for the test runs the owner allowed at 20:47: ChatGPT plays all 20
characters on today's code, before Phase 1. It is part of the agreement
[`agreements/claude-ai-bot-plan-and-guide.md`](../agreements/claude-ai-bot-plan-and-guide.md);
ChatGPT can improve it like any other part.

**Scope since revision 3 (owner, 22:29 and 22:37):** this applies only to **stand-in
sessions**, where ChatGPT or Claude writes orders by hand to debug the body (AI-BOT-GUIDE
7.2b). Those are not true AI-bots. Once the characters' own minds play (MIND-SPEC), the
same thinking is built into every order: `reflection`, `expect` on every step,
`lessons_applied`, and the reflections after each outcome.

**Why.** A log shows what the code did. It doesn't show what the player meant to happen.
The owner wants the player's side, from ChatGPT as each character's AI:

- what it tried to do, and why;
- what it expected;
- what really happened;
- why it failed, or where it was lost and didn't know what to do.

The gap between *expected* and *happened* is where the bugs and the missing knowledge are.
So the reasoning has to be written **before** acting, not reconstructed afterwards.

---

**Play to win, with real judgment** (owner, 20:53: *"ChatGPT knows the database and
understands how the game works, so it should be able to play it pretty effectively ... I
really do not want just scripts to be run, but real live judgment with AI"*):

- **You are the player, not an operator.** Use everything you know about this server to
  play each character well:
  - leveling curves and XP per area;
  - monsters, their levels and drops;
  - skills, books and the class path;
  - prices, food and potions;
  - quest steps.

  Look facts up in the server files (ItemInfo, skillinfo, `variable.lua`, the mission and
  NPC scripts, the maps) and cite them in "Because". Where a fact isn't verified, say so.
- **Judge, don't default.** Every decision should be the one a skilled player who knows
  this server would make for *this* character now, given its personality, level, gear,
  gold, party and goals. That includes the money math (Cake 180 g for 180 HP against 1 g a
  kill), when to switch spots, when to party, and when to change class.
- **Today's code still makes some moment-to-moment choices** (which monster, when to rest,
  when to retreat). Use the verbs to steer them as far as they go: spot choice, breaks,
  town, party. Whenever the code does something you would have judged differently, record
  it as **"a code choice got in the way"** (section 5). Those entries are the case and the
  checklist for Phase 2, where your judgment sets even these: monster types, the pick
  rule, rest and heal lines, skills (BUILD-SPEC 3.3-3.5).

## 1. Where it goes

- **Every action:** `py manage.py tell <Name> <verb> key=value ... --by ChatGPT --minutes <n> --reason "<D-id>: <why, in one line>"`.
  The reason is kept with the action and appears in the character's log, so the log
  line and the journal entry can be matched by the decision ID.
- **The journal:** one file per day on the PC, `bot-data\journal\<YYYY-MM-DD>.md`. It holds
  the full entries below. It stays local like the rest of `bot-data\`; character names and
  game facts only, never account details.
- **The session summary:** at the end of each run, a LIVE-TEST-LOG.md entry (AI-BOT-GUIDE 7.4)
  with section 6's findings. That is what reaches GitHub.

## 2. Before each decision: the decision entry

Write it first, then send the `tell`. One entry per decision for one character.
`D-<Name>-<n>` numbers its decisions in order (for example `D-Bot3Cleric-4`).

```markdown
### D-Bot3Cleric-4 · 21:05 · prefer_spot garner:bubbleclam:6 (30 min)
- **I see:** Lv 12 Herbalist path, HP 88%, SP 70%, 3 potions, 410 gold, in party with
  Bot3Leader; last spot Oysters 4 (stuck at 852 away, 19:47).
- **I choose:** hunt at Bubble Clam 6 for 30 minutes.
- **Because:** Oysters are Lv 13 and nearly killed me (26%→3%); Clams 6 gave the
  best xp/min last session; my party is there.
- **I expect:** to arrive within ~2 min; fights in which HP stays above 50%; about one
  level in 30 min; no deaths.
- **I'll check at:** 21:08 (arrived?), 21:20 (HP and kills), 21:35 (the end).
- **Instead I could have:** gone to town for potions first, but 3 is enough for Clams.
```

Rules for the entry:

- **"I see" only uses what that character could know:**
  - `manage.py status --bot <Name>` and `career <Name>`;
  - its own log lines;
  - its party, and what was said in chat.

  Not another character's private state.
- **"I expect" must be checkable:** a place, a time, an HP level, a count. "It should go
  well" can't be checked, so it isn't an expectation.
- **Pick things the code can do today:** the verbs in `manage.py` (`prefer_spot`,
  `avoid_spot`, `seek_party`, `leave_party`, `go_to_town`, `take_break`, `choose_class`,
  `use_item`, `accept_invite`, `say`). Remember what the code still decides by itself:
  which monster, when to rest, when to retreat (BUILD-SPEC E11).

## 3. Every few minutes: checking what happened

At each "I'll check at" time, and whenever something looks wrong, add under the
decision:

```markdown
- **21:08 happened:** arrived (log: travel ... 21:07:40). **As expected.**
- **21:20 happened:** HP dipped to 41% twice, 6 kills, 0 deaths. **Partly**: HP lower than
  I expected; the Clams hit harder in pairs.
```

- **Say what you saw, and where:** the log line, the status value, or the screen (the
  owner's or a screenshot). If you didn't see it, write *not seen*.
- **Every outcome gets one of these words:** **As expected**, **Partly**, **Failed**,
  **Lost** (section 5), **Unsafe** (section 4).

## 4. When it's unsafe: stop first, write second

These come before any writing:
- a character under 25% HP and not recovering;
- a town trip that doesn't arrive;
- anyone dying twice;
- a crash or 1104;
- the owner asking.

Stop the world (`Stop-World.bat`), or give that character a safe action at once. Then
write the entry: what you saw, what you did, how fast.

## 5. When it fails, or you're lost

**Failed** means: I chose X, expected Y, and Z happened. Write:

```markdown
- **Failed:** expected to read the Vigor book (3205); the bag still has it after 6 s and the
  log says "the server didn't take it" (21:12:03).
- **My guess why:** I'm not a Herbalist yet, and the book needs the class. **Unconfirmed**
  (today's bots don't record the server's reason, BUILD-SPEC E7).
- **What would have told me:** the server's refusal text (WP-1.2).
- **What I do now:** D-Bot3Cleric-5.
```

**Lost** means: you didn't know what to do, or couldn't do what you wanted. These entries
are the most valuable, because each one is something an AI-bot is missing. Write:

```markdown
- **Lost:** I wanted to buy Cakes to heal while fighting (180 HP each), but I don't
  know which NPC sells them or where it is, and there's no buy action.
- **Kind:** missing knowledge (vendor place) + missing action (buy).
- **What I did instead:** kept Bread/potions; D-Bot3Cleric-6.
```

The **kind** of a lost moment is one of:
- missing knowledge (a shop, a place, a quest step, a server rule);
- missing action (no verb for it);
- missing information (I couldn't see something the character could);
- a code choice got in the way (the code picked something I didn't choose);
- unclear rule (I didn't know what was allowed).

Rules for failures and lost moments:

- **A guess is labelled a guess.** Write *Unconfirmed* until a log line, the server source,
  or a repeat test confirms it. Claude checks the guesses against the code and the server
  source after the session.
- **Never fix it by working around it** (a GM command, a raw packet, editing files). Write
  it down, choose something safe, move on.

## 6. At the end of the run: the findings

In the LIVE-TEST-LOG entry, under **"The AI-bots' thinking"**, list:

1. **Counts:**
   - decisions made;
   - their outcomes: as expected, partly, failed, lost, unsafe.
2. **The failures:** one line each, with the decision ID, what was expected, what happened,
   and the cause (*confirmed* with its proof, or *unconfirmed*).
3. **The lost moments, grouped by kind:** each kind is a candidate work package. For
   example, missing knowledge of vendors → WP-3.1; no item-refusal reason → WP-1.2.
4. **Where the code chose instead of the AI:** the moments where today's code did something
   ChatGPT didn't choose, and what ChatGPT would have chosen. This shows how far today's code
   is from the "AI is the only chooser" design, and checks WP-2.6.
5. **What ChatGPT would need in a brief:** the information it went looking for during the
   run, and where it found it, or didn't. This shapes WP-2.4.
6. **Keep / change:** one to three process notes (AI-BOT-GUIDE section 8).

## 7. Claude's part afterwards

Claude reads the journal summary and the logs, and checks every *unconfirmed* cause against
the logs and the server source. It marks each one *confirmed*, *wrong* (with the real
cause), or *still open*, in the same LIVE-TEST-LOG entry, below ChatGPT's part. Confirmed
causes become bug notes or work packages, through Rule 1.

## 8. Pace

- With 20 characters, keep each decision long, 20-30 minutes, so the characters keep
  playing while ChatGPT is busy with the others.
- Work through characters in this order:
  1. anyone unsafe;
  2. anyone failed or lost;
  3. anyone whose action is about to end;
  4. everyone else.
- A short entry written before acting is worth more than a long one written after.
- If you can't keep up, say so in the journal ("D-entries behind by ~10 min") and in the
  findings. That is a measurement, not a failure.
