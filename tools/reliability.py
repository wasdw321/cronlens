"""Statistical reliability run for QR-1: random testing against two oracles.

Usage: python tools/reliability.py [--cases N] [--brute-cases M] [--workers W] [--seed S]
Writes evidence/reliability.json.

* Oracle A, croniter (independent code), UTC only, N cases. Cases in triaged divergence D1 are
  regenerated, not counted.
* Oracle B, the brute-force minute-stepping search (tests/oracle.py), M cases in random awkward
  zones (DST, 30/45-minute offsets). Slower, so run in parallel worker processes.

With k disagreements in n independent cases, the one-sided 95% Clopper-Pearson upper bound on the
per-call failure probability is reported. For k = 0 it is 1 - 0.05**(1/n), about 3/n ("rule of
three"). The bound assumes the input distribution in tools/cron_gen.py is representative of use;
that assumption is discussed in docs/LO4-limitations.md.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from cron_gen import random_expression, random_start  # noqa: E402

ZONES = [
    "UTC",
    "Europe/London",
    "America/New_York",
    "Australia/Lord_Howe",
    "Asia/Kathmandu",
    "Pacific/Chatham",
    "America/Santiago",
]


def upper_bound_95(k: int, n: int) -> float:
    """One-sided 95% Clopper-Pearson upper bound for a binomial proportion (k failures in n)."""
    if k >= n:
        return 1.0
    if k == 0:
        return 1 - 0.05 ** (1 / n)

    def cdf(p: float) -> float:  # P(X <= k | n, p)
        return sum(
            math.exp(
                math.lgamma(n + 1)
                - math.lgamma(i + 1)
                - math.lgamma(n - i + 1)
                + i * math.log(p)
                + (n - i) * math.log1p(-p)
            )
            for i in range(k + 1)
        )

    lo, hi = k / n, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if cdf(mid) > 0.05:
            lo = mid
        else:
            hi = mid
    return hi


def _divergent(text: str) -> bool:
    # Same triage as the differential test (D1, D3), so the two cannot drift apart.
    from tests.differential.test_vs_croniter import _known_divergence

    return _known_divergence(text)


def run_croniter(n: int, seed: int) -> dict[str, object]:
    from croniter import CroniterBadDateError, croniter

    from cronlens.parser import parse
    from cronlens.schedule import NoRunError, next_run
    from tests.differential.test_vs_croniter import _for_croniter  # ORC-1 workaround

    rng = random.Random(seed)
    done = disagreements = skipped_no_run = 0
    examples: list[str] = []
    while done < n:
        text = random_expression(rng)
        if _divergent(text):
            continue
        after = random_start(rng)
        try:
            ours = next_run(parse(text), after)
        except NoRunError:
            skipped_no_run += 1
            continue
        try:
            theirs = croniter(_for_croniter(text), after).get_next(datetime)
        except CroniterBadDateError:
            skipped_no_run += 1
            continue
        done += 1
        if ours != theirs:
            disagreements += 1
            if len(examples) < 10:
                examples.append(f"{text!r} after {after.isoformat()}: {ours} vs {theirs}")
    return {
        "oracle": "croniter (UTC)",
        "cases": n,
        "disagreements": disagreements,
        "no_run_cases_not_counted": skipped_no_run,
        "examples": examples,
        "failure_rate_upper_95": upper_bound_95(disagreements, n),
    }


def _brute_chunk(args: tuple[int, int]) -> tuple[int, int, list[str]]:
    seed, count = args
    from cronlens.parser import parse
    from cronlens.schedule import NoRunError, next_run
    from tests.oracle import oracle_next_run

    rng = random.Random(seed)
    done = bad = 0
    examples: list[str] = []
    while done < count:
        text, after, tz = random_expression(rng), random_start(rng), rng.choice(ZONES)
        expr = parse(text)
        try:
            expected = oracle_next_run(expr, after, tz)
        except NoRunError:
            expected = None
        try:
            got = next_run(expr, after, tz)
        except NoRunError:
            got = None
        done += 1
        if expected != got or (
            got is not None and expected is not None and got.utcoffset() != expected.utcoffset()
        ):
            bad += 1
            if len(examples) < 5:
                examples.append(f"{text!r} {tz} after {after.isoformat()}: {got} vs {expected}")
    return done, bad, examples


def run_brute(n: int, seed: int, workers: int) -> dict[str, object]:
    chunk = max(1, n // (workers * 4))
    jobs = [(seed * 1000 + i, min(chunk, n - i * chunk)) for i in range(math.ceil(n / chunk))]
    total = bad = 0
    examples: list[str] = []
    with ProcessPoolExecutor(workers) as pool:
        for done, b, ex in pool.map(_brute_chunk, jobs):
            total, bad = total + done, bad + b
            examples += ex
    return {
        "oracle": "brute force (all zones)",
        "cases": total,
        "disagreements": bad,
        "examples": examples[:10],
        "failure_rate_upper_95": upper_bound_95(bad, total),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=10_000)
    ap.add_argument("--brute-cases", type=int, default=2_000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=99)
    args = ap.parse_args()
    started = time.time()
    a = run_croniter(args.cases, args.seed)
    b = run_brute(args.brute_cases, args.seed, args.workers)
    combined_n = int(a["cases"]) + int(b["cases"])  # type: ignore[call-overload]
    combined_k = int(a["disagreements"]) + int(b["disagreements"])  # type: ignore[call-overload]
    result = {
        "seed": args.seed,
        "runs": [a, b],
        "combined": {
            "cases": combined_n,
            "disagreements": combined_k,
            "failure_rate_upper_95": upper_bound_95(combined_k, combined_n),
        },
        "target": "0 disagreements in >= 100,000 cases (upper bound < 3e-5)",
        "seconds": round(time.time() - started, 1),
    }
    out = ROOT / "evidence" / "reliability.json"
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
