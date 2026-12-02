# Ollama one-character latency and laptop review

**Status:** prepared for Claude's review. This records the current one-character live evidence and hardware questions. The owner confirmed this computer is a laptop. The CPU was verified from Windows as an **11th Gen Intel Core i7-1185G7 @ 3.00 GHz**. Exact installed RAM and GPU model have not yet been verified.

## What the live test established

- Character: `Bot4Leader`, one authorized character, on the local Go-Live server.
- Model: `qwen3.5:4b`, Q4_K_M, through local Ollama. Ollama placed the model on CPU/system memory during this run.
- Profile: one model worker, 4,096-token context, thinking disabled, temperature 0.1, 500-token prompt budget, 320-token output limit.
- Decision 1: 556 prompt tokens, 276 output tokens, 63.4 seconds; the order was accepted on the first response.
- Decision 2: 556 prompt tokens, 278 output tokens, 63.75 seconds; the order was accepted on the first response.
- The accepted hunt produced 2 kills, 160 XP, 4,000 gold, and 0 deaths. First kill arrived after 18.6 seconds.
- The character kept carrying out the accepted hunt order while the model was thinking. The live log reports no validation retries for these two current responses.

The similar first and second response times show that the delay persisted after the initial decision. The prompt was small and no validator retry was needed. This points to local inference throughput as the main delay. The event log currently records total elapsed time and token counts, so it cannot prove the exact share spent loading the model, evaluating the prompt, or generating the response.

## Latency math and interpretation

`276 output tokens / 63.4 seconds` is about **4.35 tokens per second** using total elapsed time as the denominator. Since that total may include loading and prompt evaluation, this is an upper bound on the generation rate, not an exact token-generation benchmark.

A one-second response with the same roughly 276-token order would require at least **276 generated tokens per second**, plus time to evaluate the prompt and validate the order. That is about 63 times the measured upper-bound rate. Reducing system RAM usage alone will not produce that compute throughput.

Ollama's `100% CPU` processor status describes model placement in system memory; it does not mean CPU utilization is 100%. Check `ollama ps` while the model is loaded to see whether it is using CPU, GPU, or both. The Task Manager screen observed after the test showed 54% memory use while Ollama was idle; it is not a peak-memory measurement for inference.

The configured context is 4,096 tokens, while the two prompts measured 556 tokens. The context setting is a capacity ceiling, not evidence that 4,096 prompt tokens were processed. One worker is enough for one character and is not a queue between bots in this test.

## Practical laptop sizing estimates

There is no single official Ollama minimum for “one continuously playing AI character.” Requirements vary with model, quantization, context, game/server processes, laptop cooling, and GPU support. Treat these as planning estimates, not guaranteed performance ratings:

- **Runs one character with slower decisions:** 16 GB system RAM is a practical starting floor for the game, local server processes, Ollama, and a small quantized model. The existing test proves that a CPU-only local model can control one character, but its decisions took about a minute.
- **More room for the full local setup:** 32 GB system RAM is a safer target when the laptop also hosts the game server, client, Ollama, and normal desktop applications.
- **Faster local inference:** use a laptop GPU that Ollama actually recognizes, with 8 GB or more VRAM as a practical starting estimate for the 4B Q4 model and 4K context; 12 GB or more gives additional room. This capacity estimate does not guarantee one-second decisions. Laptop GPU wattage, cooling, driver support, and model offload affect speed.
- **CPU-only fallback:** a smaller Qwen model can reduce memory use and may increase speed, but its game knowledge and order quality must be benchmarked before choosing it as the character's mind.

Ollama's library lists Qwen 3.5 4B Q4_K_M at about 3.3 GB and Qwen 3.5 2B Q4_K_M at about 1.9 GB. Those are model artifact sizes; runtime memory also includes context and the rest of the computer's workload. [Model tags](https://ollama.com/library/qwen3.5/tags)

## Continuous-AI implications

The local model remains the chooser: it returns an order, the order is validated, and the live body performs that accepted order while the mind processes its next decision. The runner has no scripted chooser fallback. This keeps the character active between model responses, but a 63-second inference interval is too slow for prompt reactions to newly observed danger or a changing opportunity.

One-second full-plan generation is a different target from continuous play. The model does not need to regenerate a full order on every movement tick, but it must return promptly when an urgent event needs a new choice. Measure both normal planning and urgent-event response on the laptop.

## Follow-up for Claude

1. Add Ollama timing fields to the mind event log: `load_duration`, `prompt_eval_duration`, `eval_duration`, token counts, and calculated prompt/output tokens per second. The Ollama API returns these fields; the current `ModelReply` retains only total seconds and token counts.
2. Record the exact laptop CPU, installed RAM, GPU model, GPU VRAM, Ollama version, and `ollama ps` processor split during a warmed request. Do not infer peak memory from the idle Task Manager snapshot.
3. Run the exact same one-character prompt on Qwen 4B Q4 and Qwen 2B Q4, then compare response time, accepted-order rate, and in-game usefulness. Keep the test local and one-character only.
4. Review whether the compact order can return fewer tokens while preserving AI ownership of the decision, the live validator, and the safety contract. Do not add a route/script chooser as a latency shortcut.
5. Only set a one-second target after benchmarking the actual laptop and a defined concise response. The full current order would require at least 276 output tokens per second before prompt and validation overhead.

## Official references

- [Ollama local FAQ: context and CPU/GPU placement](https://docs.ollama.com/faq)
- [Ollama GPU hardware support](https://docs.ollama.com/gpu)
- [Ollama chat API: load, prompt-evaluation, and generation timings](https://docs.ollama.com/api/chat)
- [Qwen 3.5 model sizes and quantized tags](https://ollama.com/library/qwen3.5/tags)

