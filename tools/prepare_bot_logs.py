"""Prepare redacted bot log rollups for review or a private logs repository."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bots"))

from topbots.monitoring import daily_rollup, redact


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("log_dir", type=Path)
    ap.add_argument("output_dir", type=Path)
    args = ap.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(args.log_dir.glob("*.jsonl")):
        events = []
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            events.append({key: redact(str(value)) if isinstance(value, str) else value
                           for key, value in event.items()})
        rollup = daily_rollup(events)
        target = args.output_dir / f"{path.stem}-rollup.json"
        target.write_text(json.dumps(rollup, ensure_ascii=False, indent=2),
                          encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
