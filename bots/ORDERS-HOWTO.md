# How the character mind plays

The live AI-bot path has three parts:

1. Each character gets its own prompt, identity, memory, lessons, current state, goals, and nearby game knowledge.
2. That character's model chooses what it wants to do and returns a complete order.
3. The body checks the order against current server facts, executes it, applies safety rules, and measures the outcome for the character to learn from.

The body is not the player. It does not make a fallback hunt plan if a model call fails. It keeps carrying out the accepted order while the mind thinks. A completed or failed queue opens a new thought request and holds safely until the mind answers. This no-fallback rule is deliberate; short queues and slow model responses still need benchmark and live review.

## When the mind is asked to think

A new decision is requested at login, when the order queue is nearly exhausted, at the order's think-again time, after level-up or a blocked/failed step, when safety needs attention, and when manager advice arrives. Safety and other urgent requests bypass the normal two-second minimum between model calls. If an event changes the request while the model is thinking, the old answer is discarded and the character is prompted again with the new event.

The body continues the current accepted step during a normal model call. If the model is slow, the runner records wait time and asks the character to make a longer safe plan. If it is unavailable or returns invalid orders repeatedly, the character holds and the manager gets an alert. The runner does not pretend the character is thinking when no model call is active.

## What the mind receives

The prompt contains current level, health, position, bag and learned skills when known; the current step and order; nearby players and threats; allowed grounds and their monsters; usable books/chests, gear, class information and known server drops; the character's identity and remembered experiences; measured hunting outcomes; open think reasons; and manager advice marked as advice. Unverified guide information is labeled. Player chat and manager advice do not override the safety rules or validated action list.

The source of each fact matters: loaded server resource data is distinguished from external guide knowledge, and unknown values stay unknown. The model is responsible for deciding what a character values and what it should do next.

## Learning from results

For each completed step, the body records measurements such as kills, XP, gold, travel time, time resting, deaths, and whether the character's stated expectation was met. The mind can turn those observed results into memories or lessons. A lesson's confidence changes only after the mind evaluates evidence; merely naming a lesson in an order does not strengthen it. Identity and learning data are saved per character across sessions.

## Manual-order stand-in

When mind.enabled is false, the order validator and executor can be checked with manually written orders. That path is for body debugging only. It is not an AI-bot and must not be described as one. With mind.enabled true, model output is required; model errors leave the character waiting for a later request, with no scripted chooser fallback.

The AI-bot implementation and acceptance gates are tracked in [AI-BOT-IMPLEMENTATION.md](AI-BOT-IMPLEMENTATION.md). Live use remains gated on M-7.


