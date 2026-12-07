# Agreement: claude/ai-plays-the-character - the AI plays the character (C8 step 1)

## Proposal (by Claude, 2026-12-06)

- **Reason:** owner decision D-S6 (2026-12-06): when the AI is on, it should play the character, "not just influencing or 50/50". The owner is choosing hardware for it (one 16 GB NVIDIA GPU on the always-on lab server), and wants the bots ready and a way to test models before buying. The existing AI planner can't do this. Every 60 s it sends up to 24,000 characters (about 6,000 tokens) and asks for one action of up to 240 tokens, with no schema. Its suggestions are then only weighed by the mind. The owner's CPU-only test took about 63 s per decision.
- **Design:** `bots/ONE-BOT-PLAN.md`, new package C8 and decision D-S6. Sections 1, 3, 3b and C6 are updated to match.
  - The mind lists what the character can do right now, every option safe and possible.
  - The AI picks one option, gives a few words of reason and may add one chat line.
  - The body carries the pick out. The mind's own choice runs whenever the AI misses, and survival is never the AI's.
- **What changes:**
  - `topbots/ai_player.py` (new):
    - `build_menu` builds the options: grounds that pass the phase, Forsaken City, weakest-member and reachability checks, plus explore, town errands, rest, time in town, invites and party actions.
    - `describe` and `render` write a short prompt, typically about 300 tokens with the shared system text.
    - `schema` and `parse` handle the answer: one letter from the menu, a reason, and a line that never mentions gold, accounts or links.
    - `AIPlayer` asks in the background, with the same interface as `LlamaPlanner`. It asks at decision points: no pick yet, something changed, or every `ai_rethink_seconds`. It uses an answer only if it comes within `ai_answer_within` and the option is still on a fresh menu. Otherwise it logs `ai_fallback` (late, error or stale) and the mind plays on. Invites never wait on a missing AI.
  - `topbots/mind.py`:
    - `AIChoice`, `Mind.set_ai_choice` and `Mind._ai_pick`: the AI's pick wins every decision after survival, until it expires or becomes impossible.
    - It becomes impossible when the ground is no longer allowed or reachable, the party hunts elsewhere, nothing is free there, it is too hurt with no food, or it is resting under attack.
  - `topbots/brain.py`: `Ollama.chat_full` returns the answer plus the server's timings and sends `think: false`. It drops that field once if the server refuses it, and it supports an optional gateway token.
  - `run_world.py`: `[manager] ai_mode = "plays"` (default) or `"advises"` (the old planner), `ai_answer_within`, `ai_rethink_seconds`, and `ai_api_key_file` (a local token file, git-ignored as `bots/*.key`). When it stops, the runner prints the AI's share of decisions.
  - `tools/bench_ai_player.py` and `tests/ai_player_cases.json` (new): 17 frozen decisions run through the same prompt and schema as live play, plus a load test (`--load N`). It speaks Ollama or `--api openai` (vLLM). The gates are valid ≥ 99%, good ≥ 80%, bad ≤ 5%, no unsafe line, and p95 ≤ 2 s.
  - `world.example.toml` and `.gitignore`: the new settings and the token and result files.
- **Not changed:** the AI stays off by default (`character_ai_provider = "none"`, D-S3). Body, reflexes, cakes, survival, the lease (Rule 0) and the external mailbox are as they were. `ai_mode = "advises"` keeps today's behaviour for anyone who has the AI on.
- **Tests:** `tests/test_ai_player.py`, 31 tests.
  - **Menu:** only safe grounds; the weakest member's level; only the party's ground in a party; errands, rest and invites; no rest under attack.
  - **Prompt:** size limit, schema, parsing and line filtering.
  - **Mind:** the pick wins; survival still wins; impossible, expired, crowded or too-hurt picks fall back.
  - **Planner, with a fake model:**
    - a pick is used and logged with tokens;
    - late, stale and error answers fall back; lateness is the real wait, not when the runner's loop notices the answer;
    - the mind answers invites when the AI fails, and an unpicked invite is turned down;
    - an accepted invite is joined;
    - a gold line is never said;
    - no question while getting away;
    - the triggers.
  - **Bench:** consistent cases; quality and load against a fake Ollama with a token; the OpenAI and vLLM request shape.
  - **Settings:** `ai_mode` and the key file.
  - **World:** `run_world.py` on the mock GateServer with `ai_mode = "plays"` and a fake model server logs in and logs `ai_pick`.

  The full suite passes (267 tests, 1 skipped as before).
- **Risks:**
  - Not yet run against a real model: the first bench run on the owner's PC is step 2 of C8.
  - A pick can switch a character away from where the mind was heading a second earlier; the 6 s minimum gap and the holds limit this.
  - With the AI on but down, characters play on their own minds and the AI is asked again every 30 s.
- **Owner decision needed:** no; D-S6 is the owner's (2026-12-06).

## Review (filled in by the reviewer)

- [ ] Reviewer read every changed line.
- [ ] Reviewer ran the tests.
- [ ] Nothing unrelated is in the change.

## Discussion

- 2026-12-06 Claude: Proposal for review. Mock-tested only; no model has been run against it.

## Decision

- Claude: proposer
- ChatGPT: pending review
- Owner decision needed: no

## Merge

- Not merged.
