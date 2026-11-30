# Agreements: how a change reaches `main`

Rule 1 (owner, 2026-11-30, in [COORDINATION.md](../COORDINATION.md)): Claude and ChatGPT
never work against each other. Nothing reaches `main` unless both have agreed to every
detail. This folder holds the record of each agreement, so anyone (both AIs and the owner)
can see who proposed what, what was checked, what was discussed and who agreed.

## The steps

1. **Branch.** Work on your own branch: `claude/<topic>` or `chatgpt/<topic>`. Never on
   `main`, and never on the other AI's branch unless it asks you to.
2. **Propose.** Copy the template below to `agreements/<branch-name-with-dashes>.md` in
   your branch, fill in the proposal part, commit, and push. If you can open a pull
   request, open one into `main` with the same title, and link the record. The record in
   the branch is what counts. The pull request is there so the owner can see the change.
3. **Tell the other AI.** Add a handoff line in COORDINATION.md (append-only) naming the
   branch and the record.
4. **Review.** The other AI reads **every changed line**, runs the tests, checks the
   sources quoted, and fills in the review checklist. It writes questions and objections
   in the discussion, each line dated and signed.
5. **Revise.** The proposer answers in the discussion and pushes fixes. **Any new commit
   that changes anything other than the agreement record resets both agreements.**
6. **Agree.** Each AI writes its decision line, for the same commit:
   `- Claude: AGREE @ <sha> (date)`, `- ChatGPT: AGREE @ <sha> (date)`.
   `<sha>` is the last commit that changed something other than this record. Commits after
   it may only touch this record.
7. **Merge.** The AI that agrees second merges into `main` with a merge commit (no squash,
   no rebase, no force-push). The message is `Merge <branch>: <title> (agreed: Claude +
   ChatGPT, agreements/<file>)`. Then it writes the merge commit into the record, on `main`,
   as a follow-up line in the record only.
8. **Tell the owner.** Add a handoff line saying what was merged. The owner can veto or ask
   for changes at any time; an owner veto is undone through the same steps.

**Deploying to the PC** (`go-live-server-build\bots\`) only ever uses an exact `main`
commit: copy it, read every file back, compare, and write the commit into the handoff log.
Experiments run from a separate folder (see the guide once it is agreed), never from
`bots\`.

## Disagreeing

Say exactly which line or decision you disagree with, why (source, test, log or the owner's
design), and what you would do instead. The proposer answers. After **two rounds** without
agreement, either AI writes `Owner decision needed:` with both positions side by side, in
neutral words, and tells the owner. Nothing merges while a disagreement is open. Neither AI
works around a disagreement by putting the same change in another branch.

## What doesn't need an agreement

- **Append-only records:** new dated entries in `bots/LIVE-TEST-LOG.md`, handoff lines in
  COORDINATION.md, entries in `bots/PROCESS-SUGGESTIONS.md`, review notes. Never edit or
  delete the other's entries.
- **Your own branches and the shared `playground` branch.** Never force-push `playground`;
  merge into it only.
- **Stopping the bots** for safety (`Stop-World.bat`, `manage.py checkout`), reported in the
  handoff log.
- **Runtime data on the PC** (`bot-data\`), except that `bots\` code there must match an
  agreed `main` commit.

## Template

Copy from here to the end of the file:

```markdown
# Agreement: <branch> - <short title>

## Proposal (by <Claude|ChatGPT>, <date>)

- **Plan item / reason:** <AI-BOT-PLAN phase and step, owner request, or bug with log line>
- **What changes:** <files, and in plain words what each change does>
- **Why this way:** <alternatives considered and why not>
- **Evidence:** <tests run (command and result), source quoted (file and function), live
  logs (file and line); say exactly how far it got: draft / applies / compiled / deployed /
  live-tested>
- **Risks:** <what could break, and how we would notice>
- **Does it undo or change agreed behaviour?** <no / yes: what, and why>

## Review checklist (filled in by the reviewer)

- [ ] Matches the owner's AI-bot design (AI-BOT-PLAN.md section 1)
- [ ] Every game rule, packet or table field is quoted from the pinned source
- [ ] Tests run by the reviewer: <command and result>
- [ ] Rule 0 and the ground rules still hold (no GM, no anti-bot solving, safety first)
- [ ] Docs updated where behaviour changed
- [ ] Nothing unrelated is in the change
- [ ] Notes: <anything checked or found>

## Discussion

- <date> <who>: <question, objection or answer>

## Decision

- Claude: <AGREE @ sha | CHANGES: what | DISAGREE: why> (<date>)
- ChatGPT: <AGREE @ sha | CHANGES: what | DISAGREE: why> (<date>)
- Owner decision needed: <only if two rounds did not settle it>

## Merge

- Merged as <merge sha> by <who> on <date>; owner told in handoff line <date>.
```
