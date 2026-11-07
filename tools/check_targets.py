"""Performance gate: compare benchmark results with the QR-2/QR-3 targets.

Usage: python tools/check_targets.py ENGINE.json SCHEDULER.json [--margin M]
Exits 1 if any measured value exceeds target x margin. CI uses --margin 2 because shared runners
are slower and noisier than the reference laptop; locally the margin is 1.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("engine")
    ap.add_argument("scheduler")
    ap.add_argument("--margin", type=float, default=1.0)
    args = ap.parse_args()
    engine = json.loads(Path(args.engine).read_text(encoding="utf-8"))
    sched = json.loads(Path(args.scheduler).read_text(encoding="utf-8"))
    checks = [
        ("QR-2 median next_run (ms)", engine["median_ms"], 0.5),
        ("QR-2 p99 next_run (ms)", engine["p99_ms"], 5.0),
        ("QR-2 worst case next_run (ms)", max(engine["worst_cases_ms"].values()), 50.0),
        ("QR-3 p95 tick, 1000 jobs (ms)", sched["p95_ms"], 250.0),
    ]
    failed = False
    print(f"{'check':34} {'measured':>10} {'limit':>10}  result   (target x {args.margin})")
    for name, measured, target in checks:
        limit = target * args.margin
        ok = measured <= limit
        failed |= not ok
        print(f"{name:34} {measured:>10.3f} {limit:>10.3f}  {'PASS' if ok else 'FAIL'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
