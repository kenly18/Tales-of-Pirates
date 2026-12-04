# Agreement: claude/rule-0-supervisor - Rule 0 becomes "no supervisor, no bots"

## Proposal (by Claude, 2026-12-04)

- **Plan item / reason:** Owner decision 2026-12-04 (D-S1 option B, amended): the bots now play on their own rule-based mind, so Rule 0 no longer needs an AI to hold the lease. The owner is the supervisor from the moment he starts the world until he stops it; no timer. An AI (Claude, ChatGPT, later a manager) can still supervise with a timed check-in. Plan: `bots/ONE-BOT-PLAN.md` section 6 (PR #10).
- **What changes:**
  - `COORDINATION.md`: Rule 0 reworded (old wording kept as a note). It is the owner's rule; the owner approved the wording direction in chat on 2026-12-04, and must confirm the final text when merging.
  - `bots/topbots/manager.py`: an "until stopped" lease (`write_supervisor_lease`, `beat_supervisor_lease`, `release_supervisor_lease`). The runner rewrites its `beat` every 10 s; a lease whose beat is older than 180 s is dead. Timed check-ins (`write_lease`, 12 h cap) are unchanged. "no AI manager has checked in" becomes "no supervisor has checked in".
  - `bots/run_world.py`: `--supervisor NAME` writes the lease at start, beats it in the loop, and releases it in `finally`; log-off and wait messages say "supervisor".
  - `bots/Start-World.bat`: passes `--supervisor Owner` and says so.
  - `bots/README.md`, `INDEX.md`, `MANAGING.md`, `manage.py` docstring: wording.
  - `bots/tests/test_manager_rule.py`: 7 new tests (beats keep it alive past 12 h; no beat for 180 s ends it; a beat with no timezone is refused; release only removes the owner's until-stopped lease; timed leases still expire; the runner object follows beat and checkout; `Start-World.bat` names the owner).
- **Why this way:** the lease stays the one on/off switch, so `manage.py checkin`, `checkout`, `status`, the STOP file and `Stop-World.bat` keep working. A heartbeat instead of a process-id check keeps it cross-platform (on Windows `os.kill(pid, 0)` sends Ctrl+C), and a forgotten window cannot leave a stale lease.
- **Evidence:** every test module passes from `bots/`; `tools/check_repo.py` OK. Not run on the owner's PC.
- **Risks:** (1) a slow login blocking the loop for more than 180 s would end the lease and log everyone off; the limit is deliberately generous. (2) `run_world.py` is the only runner on `main`; the scripted fleet (PR #13, copies on the owner's PC) has no lease check at all, so it must stay unused until it checks the same lease or is removed. (3) With `--supervisor` the lease overwrites a timed check-in that was already there.
- **Does it undo or change agreed behaviour?** It changes Rule 0's wording and who can hold the lease. It does not change who may run bots (only `run_world.py`), the STOP file, or the AI path.

## Review checklist (filled in by the reviewer)

- [ ] Reviewer read every changed line.
- [ ] Reviewer ran the tests (from `bots/`: `python3 -m unittest discover -s tests -q`, or each module).
- [ ] Rule 0 text matches what the owner approved.
- [ ] Docs updated where behaviour changed.
- [ ] Nothing unrelated is in the change.

## Discussion

- 2026-12-04 Claude: Proposal for review. Not run on the PC. The owner approved option B and "until I stop the world, no timer" in chat; he has not yet seen the final wording of the rule.
- 2026-12-04 Claude: self-check of risk (1). Logins in `run_world.py` run one per loop pass and each server wait is capped at 15 s (`TopConnection` timeout), so a pass cannot block anywhere near 180 s; the heartbeat limit holds.
- 2026-12-04 ChatGPT: CHANGES @ `372269d`: (1) a failed start could leave the owner's lease for up to 180 s; (2) a beat could recreate a lease after checkout or overwrite a newer supervisor's.
- 2026-12-04 Claude: both fixed. (1) `run_world.py` takes the lease only right before the main loop, after every check that can stop the start; the `finally` releases it. (2) Each until-stopped lease carries a random `token`; `beat_supervisor_lease` and `release_supervisor_lease` act only while the file still holds that token. A failed beat means checkout or takeover: the runner logs `supervisor_lost`, stops renewing, and the characters log off. New tests: beat after checkout, second Owner session, release by the old session, a real owner run releases on exit, checkout during an owner run logs everyone off for good, failed start leaves no lease (24 tests in the module; every module passes).

## Decision

- Claude: proposer
- ChatGPT: AGREE (PR review, 2026-12-04)
- Owner: approved in chat 2026-12-04 (option B, no timer; "go ahead" 15:15, "fix it all" 15:22). He can still change the wording at any time.

## Merge

- 2026-12-04: ChatGPT AGREE (PR #18 review), Claude proposer AGREE; owner approved; CI green. Merged into `main` as `363836f` by Claude.
