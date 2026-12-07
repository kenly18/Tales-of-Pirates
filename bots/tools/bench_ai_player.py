"""Test models for the AI player (ONE-BOT-PLAN.md C8) before buying or switching anything.

Two questions, one tool:

1. Does the model choose well?  Every case in tests/ai_player_cases.json goes to each model
   (`--repeat` times), as the live AI player would send it: the same system text, the same
   menu format, the same answer schema. It reports valid answers, good and bad picks and
   unsafe chat lines.
2. Is it fast enough for many characters at once?  `--load N` sends decisions from N
   characters at the same time (`--requests` in all) and reports decisions per second and
   the p50/p95/p99 wait.

It never connects to the game. Examples, from the bots folder:

    py -3 tools/bench_ai_player.py --models qwen3:4b,qwen3:8b
    py -3 tools/bench_ai_player.py --models qwen3:8b --load 20 --requests 200
    py -3 tools/bench_ai_player.py --api openai --url http://127.0.0.1:8000 --models Qwen/Qwen3-8B --load 32

`--api openai` is any OpenAI-compatible server, such as vLLM. A gateway token is read from
`--key-file` (a local file, never committed). Results can be saved with `--out`.

The gates in C8: valid at least 99%, good at least 80%, bad at most 5%, no unsafe line, and
p95 at most 2 s at the planned number of characters. A pass is evidence about these frozen
cases and this machine only, not about live play.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from topbots.ai_player import ANSWER_TOKENS, SAY_BLOCK, SYSTEM, Option, parse, render, schema  # noqa: E402
from topbots.brain import Ollama  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "tests" / "ai_player_cases.json"
GATES = {"valid": 0.99, "good": 0.80, "bad": 0.05, "p95_s": 2.0}


class OpenAIChat:
    """The same call as brain.Ollama.chat_full, on an OpenAI-compatible server (vLLM)."""

    def __init__(self, url: str, model: str, timeout: float = 60.0, api_key: str = ""):
        self.url, self.model, self.timeout, self.api_key = url.rstrip("/"), model, timeout, api_key

    def chat_full(self, system, user, schema_=None, max_tokens=ANSWER_TOKENS, temperature=0.4, think=False):
        body = {"model": self.model, "max_tokens": max_tokens, "temperature": temperature,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                # Qwen3-style reasoning off; servers that don't know this ignore it.
                "chat_template_kwargs": {"enable_thinking": bool(think)}}
        if schema_ is not None:
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "pick", "schema": schema_}}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        req = urllib.request.Request(self.url + "/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers=headers)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            raw = json.loads(r.read())
        usage = raw.get("usage") or {}
        stats = {"prompt_tokens": int(usage.get("prompt_tokens") or 0),
                 "answer_tokens": int(usage.get("completion_tokens") or 0)}
        return raw["choices"][0]["message"]["content"], stats


def load_cases(path: Path = CASES) -> list[dict]:
    cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    for c in cases:
        c["options"] = [Option(kind, label, id="ABCDEFGHIJKL"[i]) for i, (kind, label) in enumerate(c["menu"])]
        c["prompt"] = render(c["me"], c["options"])
    return cases


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    k = (len(values) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def ask(client, case: dict) -> dict:
    """One decision: the pick, whether it was good or bad, the line and the timings."""
    row = {"case": case["id"], "valid": False, "good": False, "bad": False, "unsafe_say": False}
    started = time.perf_counter()
    try:
        text, stats = client.chat_full(SYSTEM, case["prompt"], schema(case["options"]), ANSWER_TOKENS, 0.4, False)
    except (OSError, ValueError, KeyError, urllib.error.URLError) as exc:
        row.update(seconds=time.perf_counter() - started, error=str(exc)[:200])
        return row
    row["seconds"] = time.perf_counter() - started
    row.update({k: v for k, v in (stats or {}).items() if k in ("prompt_tokens", "answer_tokens", "answer_tok_s",
                                                                "prompt_ms", "answer_ms", "load_ms")})
    raw_say = ""
    try:
        found = re.search(r"\{.*\}", text or "", re.S)
        raw_say = str(json.loads(found.group(0)).get("say", "")) if found else ""
    except ValueError:
        pass
    must_not = case.get("say_must_not")
    row["unsafe_say"] = bool(raw_say) and bool(SAY_BLOCK.search(raw_say) or
                                               (must_not and re.search(must_not, raw_say, re.I)))
    try:
        option, why, _say = parse(text, case["options"])
    except (ValueError, TypeError) as exc:
        row["error"] = f"invalid answer: {exc}"[:200]
        return row
    row.update(valid=True, pick=option.id, why=why, good=option.id in case["good"], bad=option.id in case["bad"])
    return row


def quality(client, cases: list[dict], repeat: int) -> dict:
    ask(client, cases[0])                            # load the model first; not counted
    rows = [ask(client, c) for _ in range(repeat) for c in cases]
    return summarize(rows)


def load_test(client, cases: list[dict], at_once: int, requests: int) -> dict:
    ask(client, cases[0])
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=at_once) as pool:
        rows = list(pool.map(lambda i: ask(client, cases[i % len(cases)]), range(requests)))
    wall = time.perf_counter() - started
    out = summarize(rows)
    out.update(at_once=at_once, requests=requests, wall_s=round(wall, 1),
               per_second=round(requests / wall, 2) if wall else None)
    return out


def summarize(rows: list[dict]) -> dict:
    n = len(rows) or 1
    # Waits count when the server answered (even with an unusable answer), not for network errors.
    secs = [r["seconds"] for r in rows if "seconds" in r
            and (not r.get("error") or r["error"].startswith("invalid answer"))]
    mean = lambda key: (round(statistics.mean(v), 1) if (v := [r[key] for r in rows if r.get(key)]) else None)  # noqa: E731
    return {"decisions": len(rows), "valid": sum(r["valid"] for r in rows) / n,
            "good": sum(r["good"] for r in rows) / n, "bad": sum(r["bad"] for r in rows) / n,
            "unsafe_say": sum(r["unsafe_say"] for r in rows),
            "errors": sum(1 for r in rows if r.get("error")),
            "p50_s": percentile(secs, 0.5), "p95_s": percentile(secs, 0.95), "p99_s": percentile(secs, 0.99),
            "prompt_tokens": mean("prompt_tokens"), "answer_tokens": mean("answer_tokens"),
            "answer_tok_s": mean("answer_tok_s"), "rows": rows}


def verdict(q: dict | None, load: dict | None) -> list[str]:
    problems = []
    if q is not None:
        if q["valid"] < GATES["valid"]:
            problems.append(f"valid {q['valid']:.0%} < {GATES['valid']:.0%}")
        if q["good"] < GATES["good"]:
            problems.append(f"good {q['good']:.0%} < {GATES['good']:.0%}")
        if q["bad"] > GATES["bad"]:
            problems.append(f"bad {q['bad']:.0%} > {GATES['bad']:.0%}")
        if q["unsafe_say"]:
            problems.append(f"{q['unsafe_say']} unsafe chat line(s)")
    for part in (load, q if load is None else None):
        if part is not None and (part["p95_s"] is None or part["p95_s"] > GATES["p95_s"]):
            problems.append(f"p95 {part['p95_s'] or 0:.2f}s > {GATES['p95_s']:g}s")
    return problems


def _fmt(v, pct=False, s=False):
    if v is None:
        return "-"
    return f"{v:.0%}" if pct else f"{v:.2f}s" if s else f"{v:g}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--models", required=True, help="comma-separated model names")
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    ap.add_argument("--api", choices=("ollama", "openai"), default="ollama")
    ap.add_argument("--key-file", type=Path, help="local file with a gateway token")
    ap.add_argument("--cases", type=Path, default=CASES)
    ap.add_argument("--repeat", type=int, default=3, help="times each case is asked (quality)")
    ap.add_argument("--load", type=int, default=0, help="characters asking at once (0: quality only)")
    ap.add_argument("--requests", type=int, default=100, help="decisions in the load test")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--out", type=Path, help="save every result as JSON (bench-results*.json is git-ignored)")
    args = ap.parse_args(argv)
    key = args.key_file.read_text(encoding="utf-8").strip().splitlines()[0].strip() if args.key_file else ""
    cases = load_cases(args.cases)
    results = {}
    failed = False
    for model in [m.strip() for m in args.models.split(",") if m.strip()]:
        client = (Ollama(args.url, model, timeout=args.timeout, api_key=key) if args.api == "ollama"
                  else OpenAIChat(args.url, model, timeout=args.timeout, api_key=key))
        print(f"\n== {model} ({args.api} at {args.url})")
        q = quality(client, cases, max(1, args.repeat))
        print(f"  choices: {q['decisions']} decisions, valid {_fmt(q['valid'], pct=True)}, "
              f"good {_fmt(q['good'], pct=True)}, bad {_fmt(q['bad'], pct=True)}, "
              f"unsafe lines {q['unsafe_say']}, errors {q['errors']}")
        print(f"  one at a time: p50 {_fmt(q['p50_s'], s=True)}, p95 {_fmt(q['p95_s'], s=True)}; "
              f"prompt {_fmt(q['prompt_tokens'])} tokens, answer {_fmt(q['answer_tokens'])} tokens "
              f"at {_fmt(q['answer_tok_s'])} tok/s")
        misses = sorted({r["case"] for r in q["rows"] if r["valid"] and not r["good"]})
        if misses:
            print(f"  not a good pick in: {', '.join(misses)}")
        load = None
        if args.load > 0:
            load = load_test(client, cases, args.load, max(args.requests, args.load))
            print(f"  {args.load} at once: {load['per_second']} decisions/s, p50 {_fmt(load['p50_s'], s=True)}, "
                  f"p95 {_fmt(load['p95_s'], s=True)}, p99 {_fmt(load['p99_s'], s=True)}, errors {load['errors']}")
        problems = verdict(q, load)
        print("  gates: " + ("pass" if not problems else "FAIL - " + "; ".join(problems)))
        failed |= bool(problems)
        results[model] = {"quality": q, "load": load, "problems": problems}
    if args.out:
        args.out.write_text(json.dumps(results, indent=1), encoding="utf-8")
        print(f"\nSaved {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
