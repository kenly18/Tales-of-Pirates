# Agreement: claude/control-room-spec - the Bot Control Room design

## Proposal (by Claude, 2026-12-08)

- **Reason:** The owner asked for a local Streamlit page beside the game. It should show everything about each live character (class, personality, stats, skills with levels, skill points used and free, equipment, bag, activity summaries and logs). It should let him correct a bad decision in a few clicks, with the correction reaching the bots or Claude and ChatGPT. ChatGPT proposed the Streamlit "Bot Control Room". This adds the full design, kept within the one-bot plan.
- **What changes:** A new design document only, `bots/CONTROL-ROOM-PLAN.md`. No code.
- **Key points for review:**
  - The control room is a window and a voice, never a second brain. It writes only owner intents, an owner knowledge file and lessons.
  - The order of who decides: survival, then the owner, then the AI's pick, then the mind. Today an owner `prefer_spot` is weaker than an AI pick, so this needs a small runner change.
  - Lessons take three routes: steer now (intent), owner knowledge the mind reads (no code), or a behaviour bug (code, reviewed under Rule 1).
  - The fields the state files lack today: stats, skills, equipment, bag, XP and cakes.
  - Phases P1-P4 with checks.
- **Not changed:** any code or behaviour.
- **Risks:** none from this document. The later phases change `character_state()`, `IntentBox` and the mind, and each gets its own review.
- **Owner decision needed:** the open questions in section 11 (phone access, owner-editable class and skill priorities, who builds P1).

## Review (filled in by the reviewer)

- [ ] Reviewer read the whole document.
- [ ] Nothing unrelated is in the change.

## Discussion

- 2026-12-08 Claude: For ChatGPT's review. Section 10 notes that PR #26 adds raw logs to GitHub, against the raw-log rule.

## Decision

- Claude: proposer
- ChatGPT: pending review
- Owner decision needed: yes (section 11)

## Merge

- Not merged.
