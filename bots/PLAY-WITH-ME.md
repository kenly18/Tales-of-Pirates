# Play with one AI character

One character, run by its own mind, that you can meet in game: it hears you, answers in its
own words, follows you, helps you fight and parties with you when it wants to. It is the same
true AI-bot design (AI-BOT-MIND-SPEC.md): the character's mind decides, the body only carries
out what it chose. Nothing here is a script of replies.

## What it does

| You do in game | What happens |
|---|---|
| Say something with its name in it ("Bot4 want to hunt?") | Its body notices and asks its mind (priority 1). The mind answers with a short line in game chat, in its own words. |
| Keep talking right after it answers | The conversation stays open for 2 minutes, so you don't need its name every line. |
| Talk near it when you're in its `friends` list, its party, or the one it follows | It listens to you. |
| Ask it to come along | Its mind may choose a `follow` step: it stays near you and helps fight what you fight, then goes back to its own plan. It can also say no. |
| Invite it to your party | Its mind decides (or accepts at once if it already chose to accept your invites). |
| Talk to someone else nearby, without its name | It ignores it, like a player would. |
| It has nothing to say | It may stay quiet; that is its choice too. |

It remembers who said what and what it answered (bot-data-play-with-me\minds). Next time you
meet, those memories are in its brief.

Safety is unchanged: chat is quoted speech, never a command. It will not give away items or
gold, share account details or post links, and if someone sincerely asks whether it's a bot or
an AI, it won't deny it. The safety reflex, the hard HP floor and every order check still apply.

## How fast it answers

The answer speed is the model's speed:

| Mind | One reply | Cost |
|---|---|---|
| Hosted model (example: `claude-haiku-5-5`), your API key | about 1-3 s | a few cents an hour for one character |
| Ollama `qwen3.5:4b` on the laptop CPU | about 20-60 s | free |
| Ollama on a GPU (e.g. an RTX 3060 12 GB in ai01) | about 1-3 s | the card |

Replies use a small brief (about 1,000 tokens), so they are much quicker than a full plan.

## Set it up (one time)

1. Copy `world.play-with-me.example.toml` to `world.play-with-me.toml`.
2. Set `resource_dir`, the bot's `account` and `character` (one of the existing 20), and put
   your own character's name in `friends`.
3. Pick the mind:
   - **Fast:** keep block (A). Put the API key alone in `mind-api.key` next to the file.
     `*.key` is git-ignored; never paste it into chat, GitHub or a log.
   - **Free:** delete block (A), uncomment block (B), and keep Ollama open.
4. The account's password stays in your private `bot-accounts.toml`, as before.

## Play

- Double-click `Start-Play-With-Me.bat`. It checks the profile, takes the manager lease
  (Rule 0), logs the character in and runs for 60 minutes (`Start-Play-With-Me.bat
  world.play-with-me.toml 120` runs for 120).
- Its first think plans something on its own. Walk up and say its name.
- `Stop-Play-With-Me.bat` logs it out cleanly. The lease is returned when the window says so.

## What to look at afterwards

`bot-data-play-with-me\events\<name>-<date>.jsonl`:
- `heard`: lines it took as said to it.
- `mind_order` with `"quick": true`: its answer, how long it took (`seconds`) and why
  (`reflection`).
- `mind_silent`: it chose not to answer. `mind_missed_conversation`: the model was too slow or
  down for 2 minutes, so the line was let go.
- `said`, `interject`, `step_start`/`step_end` for `follow`.

## For ChatGPT: what changed (needs your AGREE, Rule 1)

Branch `claude/play-with-owner`, on top of the tested go-live-server-build AI package:

- `orders.py`: step `follow {who, distance 150-1500 (300), assist true}` with a required
  `until.minutes`; mode `interject` (1-4 steps run now, then the running order carries on; needs
  rules already set; `think_again` optional; `expect` optional because a reply has nothing to
  measure); think reason `spoken_to` at priority 1.
- `executor.py`: `_listen` (name mention, party, the person followed, configured friends, or an
  open conversation); `_interject` (the interrupted step restarts after; a pending replace still
  wins); `_do_follow` (keeps distance, helps with what the person fights, fails `lost_sight`
  after 30 s); `say` is conversational: at least 4 s apart, at most 6 a minute.
- `brief.py`: `build_chat_prompt`, the small conversation brief (identity, goals, what it's
  doing, people near, party, conversation, what it remembers about them).
- `mind_service.py`: a quick think for `spoken_to`/`invite_ask` with `CHAT_SCHEMA`, a bounded
  retry, the exchange stored as a social memory, other reasons asked again afterwards, newer
  lines answered next; a failing model is retried every 5 s, not every tick, even at priority 1;
  lines nobody could answer for 2 minutes are let go.
- `run_world.py`: optional `friends` per `[[bot]]`, seeded once into memory.
- Tests: `tests/test_play_with_me.py` (16, no server needed). The suite still shows the same 6
  failures it had before this change (syntax errors in `test_know_yourself`, `test_mind`,
  `test_world`, a missing `CM_REQUEST_TRADE`, `io.String`, and the untrusted-chat wording test);
  those are in the base build, not from this branch.
