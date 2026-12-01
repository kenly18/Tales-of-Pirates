# AI Mind Benchmark

**Status: not run.** No model results are included in this document. The benchmark needs a configured endpoint and any required local API key, neither of which is selected for D-10 yet.

The frozen dataset in tests/mind_cases.json contains 26 named cases. It covers safe leveling, critical health, books and chests, party preferences, poor measured outcomes, untrusted chat, invalid locations and skills, bag pressure, unsupported shop and quest actions, server level caps, party safety, crowds, map scope, and measurable expectations.

From the bots directory, run tools/bench_mind.py once for each candidate by pointing it at that candidate's world configuration. Save each result separately, then compare:

- Valid order rate on the first response.
- Scenario score across the required properties.
- Median and 95th percentile response time.
- Input and output token use.
- Failures and refusals for safety cases.

The benchmark writes one table and latency summary per run. Use at least two candidate models. The owner records D-10 only after reviewing those real measurements. A benchmark pass is evidence about frozen prompts only; it is not evidence of live gameplay or M-7 acceptance.


