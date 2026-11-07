"""Load test for QR-4: 20 concurrent clients, mixed reads and writes, against a real server.

Usage: python tools/loadtest.py [--clients 20] [--requests 50]
Writes evidence/loadtest.json.

Starts `cronlens serve` as a separate process (so client and server do not share an interpreter
lock), then each client thread sends a fixed mix: 20% POST /jobs, 40% GET /next, 30%
GET /jobs/upcoming, 10% GET /jobs. It reports errors, lost writes (jobs created but not listed
afterwards) and latency percentiles with bootstrap 95% confidence intervals.
"""

from __future__ import annotations

import argparse
import http.client
import json
import random
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from bench import bootstrap_ci, percentile  # noqa: E402


def request(port: int, method: str, path: str, body: object = None) -> tuple[int, object]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    data = None if body is None else json.dumps(body).encode()
    conn.request(method, path, body=data)
    resp = conn.getresponse()
    payload = resp.read()
    conn.close()
    return resp.status, (json.loads(payload) if payload else None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clients", type=int, default=20)
    ap.add_argument("--requests", type=int, default=50)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "cronlens",
                "serve",
                "--db",
                str(Path(tmp) / "load.db"),
                "--port",
                "0",
                "--tick-seconds",
                "1",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            cwd=ROOT,
        )
        assert proc.stdout is not None
        port = int(proc.stdout.readline().strip().rsplit(":", 1)[1])
        latencies: list[float] = []
        statuses: dict[int, int] = {}
        created: list[str] = []
        errors: list[str] = []
        lock = threading.Lock()

        def client(i: int) -> None:
            rng = random.Random(i)
            for k in range(args.requests):
                roll = rng.random()
                t0 = time.perf_counter()
                try:
                    if roll < 0.2:
                        name = f"c{i}-{k}"
                        expr = rng.choice(["*/5 * * * *", "0 9 * * MON-FRI", "@hourly"])
                        status, _ = request(port, "POST", "/jobs", {"name": name, "expr": expr})
                        if status == 201:
                            with lock:
                                created.append(name)
                    elif roll < 0.6:
                        status, _ = request(
                            port, "GET", "/next?n=10&expr=" + quote("*/7 9-17 * * 1-5")
                        )
                    elif roll < 0.9:
                        status, _ = request(port, "GET", "/jobs/upcoming?hours=24")
                    else:
                        status, _ = request(port, "GET", "/jobs")
                except OSError as exc:
                    status = -1
                    with lock:
                        errors.append(repr(exc))
                with lock:
                    latencies.append((time.perf_counter() - t0) * 1000)
                    statuses[status] = statuses.get(status, 0) + 1

        started = time.perf_counter()
        threads = [threading.Thread(target=client, args=(i,)) for i in range(args.clients)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        elapsed = time.perf_counter() - started
        listed = {j["name"] for j in request(port, "GET", "/jobs")[1]["jobs"]}  # type: ignore[index]
        proc.terminate()
        proc.wait(timeout=10)
    latencies.sort()
    ci_rng = random.Random(1)
    bad = sum(c for s, c in statuses.items() if s < 200 or s >= 300)
    result = {
        "clients": args.clients,
        "requests": len(latencies),
        "throughput_rps": round(len(latencies) / elapsed, 1),
        "statuses": {str(k): v for k, v in sorted(statuses.items())},
        "errors": bad,
        "connection_errors": errors[:5],
        "lost_writes": len(set(created) - listed),
        "median_ms": round(percentile(latencies, 0.5), 2),
        "p95_ms": round(percentile(latencies, 0.95), 2),
        "p95_ci95_ms": [round(x, 2) for x in bootstrap_ci(latencies, 0.95, ci_rng)],
        "max_ms": round(latencies[-1], 2),
        "target": "0 errors, 0 lost writes, p95 <= 100 ms",
    }
    out = ROOT / "evidence" / "loadtest.json"
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
