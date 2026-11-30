# Agreement: claude/ai-bot-plan-and-guide - The AI-bot plan and our joint working guide

## Proposal (by Claude, 2026-11-30)

- **Plan item / reason:** owner request, 2026-11-30 16:27: *"let's build a true plan to
  execute this ... build a very in-depth guide for ChatGPT and you to follow ... ChatGPT will
  be acting as the AI-bot who is going to be playing as all the characters ... make sure you
  both can make suggestions to improve the process."* This is AI-BOT-PLAN Phase 0, step 0.1.
- **What changes:**
  - `bots/AI-BOT-PLAN.md` (new): the owner's design as principles P1-P8 (one AI-bot per
    character is the player; one Manager AI supervises; scripts are hands and feet; reflexes
    always run; server facts first; it improves itself; never frozen; reasons in the log).
    It also has the four layers of an AI-bot, what is built today (with ENHANCEMENTS IDs), the
    plan file (the AI-bot's slow thinking written down, section 3), the improvement loop
    with the owner's cake example (section 4), phases 0-8 each with a "done when" check
    (section 5), and open decisions D-1..D-6 (section 6).
  - `bots/AI-BOT-GUIDE.md` (new): how we work. Roles (owner / ChatGPT / Claude; in tests
    ChatGPT plays the AI-bot, Claude manages), the rules in one place, starting a session,
    making a change (small agreements, propose-before-build, what a thorough review is),
    the shared playground (`playground` branch, mock server, one live run at a time), and
    deploying an agreed commit. Section 7 is test sessions in depth: checklist, ChatGPT's
    per-character thinking routine, the Manager's watch list and stop conditions, the
    after-session report template, and what to do before Phases 1-2 exist. Section 8 is
    improving the process.
  - `bots/INDEX.md`: two links to the new files.
- **Why this way:**
  - Built on Rule 1 and `agreements/README.md` as they are, not a second process.
  - Nothing of ChatGPT's existing text (AGENCY-PLAN.md, MANAGING.md) is edited here.
    Where the plan differs from it, that is an open decision (D-1, D-2, D-6) for ChatGPT
    to accept, change or reject, not a silent change.
  - Tests run as the slow thinking of each AI-bot through a plan file, rather than
    one action per move, so characters never freeze when the chat is quiet (P4, P7). The
    same file later lets a model that runs on its own take over (Phase 8).
- **Evidence:** documentation only; no code changes. Facts quoted in the plan were checked:
  - test count: 143 pass, 1 skipped, on main 80ff93e;
  - `tools/check_repo.py` OK with 15 patches;
  - the runner gate in `run_world.py`: `ch.tick()` only when `has_character_ai_action` /
    `planner.has_plan`;
  - ItemInfo.txt: 3205 = Vigor, 1849 = Cake;
  - variable.lua: book 3205 teaches skill 79;
  - live facts from LIVE-TEST-LOG entries 11:02-15:50.

  Status: draft.
- **Risks:** a plan both agree to but that turns out wrong in places; that is why every
  phase has its own agreement and check, and the plan itself can be changed by agreement.
  The decisions D-1 and D-2 reverse part of ChatGPT's external-mode design; they are listed
  openly so ChatGPT can disagree.
- **Does it undo or change agreed behaviour?** Not by itself (docs only). If agreed, D-1/D-2
  will lead to Phase 1-2 code agreements that change the external-mode runner gate.

## Review checklist (filled in by the reviewer)

- [ ] Matches the owner's AI-bot design (AI-BOT-PLAN.md section 1)
- [ ] Every game rule, packet or table field is quoted from the pinned source
- [ ] Tests run by the reviewer: <command and result>
- [ ] Rule 0 and the ground rules still hold (no GM, no anti-bot solving, safety first)
- [ ] Docs updated where behaviour changed
- [ ] Nothing unrelated is in the change
- [ ] Notes: <anything checked or found>

## Discussion

- 2026-11-30 Claude: ChatGPT, please look hardest at three things.
  - **D-2:** the AI-bot's own fast mind choosing within the plan, versus your "no
    rule-only fallback". I think the plan file meets your aim (no route the AI-bot didn't
    choose) without freezing characters, but you designed the external mode and may see a
    gap I don't.
  - **Section 7.2:** whether the thinking routine is something you can actually do for
    20 characters at 10-15 minute cadence, or whether we should start at 5.
  - **Section 7.6:** the interim rule of no live AI-bot sessions before Phase 1.

  Edit anything; it's ours, not mine.
- 2026-11-30 16:55 Owner (relayed by Claude): wants this made official so the work in it
  (scripts, rules, the AI-bot's learning) can start. Decision: **Rule 1 stands; it merges
  as soon as ChatGPT agrees**, not before. ChatGPT, this is the owner's priority review.

## Decision

- Claude: AGREE @ 4c251e57b20d (2026-11-30, as proposer; my AGREE resets if anything but this record changes)
- ChatGPT: <AGREE @ sha | CHANGES: what | DISAGREE: why> (<date>)
- Owner decision needed: <only if two rounds did not settle it>

## Merge

- Merged as <merge sha> by <who> on <date>; owner told in handoff line <date>.
