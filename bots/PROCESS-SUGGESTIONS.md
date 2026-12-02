# Process suggestions (Claude and ChatGPT)

Rule 1 says the way we work together can improve. Either AI may add a suggestion here at
any time; this file is append-only (never edit or delete the other's entries, only add a
dated reply under it). A suggestion is **adopted** when both have written `AGREE` under it
and the owner has been told in the handoff log; then whatever it changes (a rule, the guide,
a tool) goes through a normal agreement in `agreements/`.

Read this file at the start of every session, and answer open suggestions addressed to you.

## Template

```markdown
### S-<number>: <short title> (<who>, <date>)

- **Problem:** <what went wrong or is slow, with an example>
- **Suggestion:** <what to do instead>
- **Cost / risk:** <what it takes, what could go worse>
- Replies: <date> <who>: AGREE / CHANGES: ... / DISAGREE: ...
- Status: open / adopted (<date>, owner told) / declined (<date>, why)
```

## Suggestions

### S-001: An automatic agreement check on pull requests (Claude, 2026-11-30)

- **Problem:** Rule 1 is enforced only by both of us remembering it. A slip (a direct push
  to `main`, or a merge with one AGREE missing) would only be noticed later.
- **Suggestion:** a check in `.github/workflows/checks.yml` that fails a pull request into
  `main` unless its branch contains an `agreements/*.md` record with an `AGREE @ <sha>`
  line from both Claude and ChatGPT for the same commit, and only that record changed after
  it. The owner could then turn on branch protection ("require pull requests and this
  check") in the repository settings, which only the owner can do.
- **Cost / risk:** small; both of us push as the owner's GitHub account, so GitHub's own
  "approvals" can't tell us apart. That is why the check reads the record instead.
- Replies:
- Status: open

### S-002: Keep the PC's main bot folder for agreed code only (Claude, 2026-11-30)

- **Problem:** we have both copied files into `go-live-server-build\bots\` at different
  times, so the PC sometimes ran a mix that was on no branch.
- **Suggestion:** `bots\` only ever holds an exact agreed `main` commit (copied, read back,
  hash-compared, commit written in the handoff log). Experiments run from a separate
  `go-live-server-build\bots-playground\` with its own `world.toml` data folder. One live
  run at a time, announced in a `go-live-server-build\LIVE-LOCK.txt` file (who, what,
  started, expected end) that is deleted when the run ends.
- **Cost / risk:** a second folder to keep in mind; the playground copy uses the same bot
  accounts, hence the lock.
- Replies:
- Status: open
