# cronlens: guide for the auditor

cronlens is a cron-expression engine that handles time zones and DST. It also has a SQLite job store, a scheduler that fires each job exactly once (including across restarts), a `cronlens` command-line tool and a JSON HTTP API. It targets Python 3.12 and uses only the standard library at run time (plus `tzdata` on Windows).



## Where the evidence for each LO is

| LO | Evidence |
|---|---|
| LO1 | `docs/LO1-requirements.md` |
| LO2 | `docs/LO2-test-plan.md` (including its change log) |
| LO3 | `docs/LO3-results.md`, `docs/bug-log.md`, `docs/traceability.md` |
| LO4 | `docs/LO4-limitations.md`, `evidence/` |
| LO5 | `docs/LO5-review-and-ci.md`, `.github/workflows/ci.yml`, `ci/run_pipeline.py`, `evidence/ci/` |
| Portfolio | `portfolio/` (`portfolio.pdf`, `self-assessment.md`) |

## How the project developed

`git log --oneline --decorate` shows the history. For each feature I committed the failing tests first, then the implementation. Bug fixes are separate commits that name the bug (`BUG-n`, see `docs/bug-log.md`).

| Tag | Stage |
|---|---|
| `v0.1-plan` | Requirements (LO1), test plan v1, project skeleton |
| `v0.2-parser` | Parser tests (FR-P1..P5), then the parser |
| `v0.3-search` | Day-rule decision table and `next_run` tests, then the minute-stepping search; the benchmark shows it misses QR-2; test plan v2 |
| `v0.4-system` | Time-zone, store and scheduler tests, then CLI and API tests, each before its code; BUG-1 to BUG-3; test plan v3 |
| `v0.5-oracles` | Property-based, metamorphic, differential (croniter), fuzz and model-based tests; BUG-4 to BUG-7 from these tests and code review |
| `v0.6-fast` | Field-skipping search for QR-2; BUG-8 and BUG-9 (from the same code review) fixed |
| `v0.7-qr3` | Scheduler tick over 1,000 jobs brought within QR-3 (p95 696 ms to 33 ms) |
| `v1.0-submission` | Final state as submitted (includes the coverage fix and BUG-10, found by local test runs) |

## Quick start

PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
$env:HYPOTHESIS_PROFILE = "ci"; pytest; Remove-Item Env:HYPOTHESIS_PROFILE
python ci/run_pipeline.py local
python tools/bench.py mylabel
python tools/reliability.py
python tools/loadtest.py
```

bash:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
HYPOTHESIS_PROFILE=ci pytest
python ci/run_pipeline.py local
python tools/bench.py mylabel
python tools/reliability.py
python tools/loadtest.py
```

The `ci` profile runs 400 generated cases per property or fuzz test instead of 100. `run_pipeline.py` runs the CI stages locally, stops at the first failing stage and writes `evidence/ci/<label>.log`. `bench.py` writes `evidence/bench/<label>.json`; `reliability.py` and `loadtest.py` write `evidence/reliability.json` and `evidence/loadtest.json`.

Using the CLI:

```bash
cronlens next "0 9 * * MON-FRI" --tz Europe/London -n 3
cronlens serve --db jobs.db
```

`serve` listens on `127.0.0.1:8080` by default and runs the scheduler against the given database.

## Test layout

| Path | Contents |
|---|---|
| `tests/unit/` | Parser and schedule-search tests, including the day-rule decision table |
| `tests/integration/` | Time zones and DST, SQLite job store, scheduler with a fake clock |
| `tests/system/` | The CLI and the HTTP API, run as real processes and servers |
| `tests/property/` | Hypothesis properties and metamorphic relations for the engine, plus a model-based scheduler test |
| `tests/differential/` | Comparison against croniter, with known divergences triaged |
| `tests/fuzz/` | Fuzzing the parser and API with malformed input |
| `tests/oracle.py` | Brute-force minute-stepping reference search, frozen at `v0.3-search` plus the BUG-1 fix |
| `tests/doubles.py` | Hand-written test doubles: `FakeClock` stub, `SpyRunner` spy, `faulty_connect` fault injection |
| `tests/strategies.py` | Grammar-based Hypothesis generators for expressions, times and zones, weighted towards boundary values |

## Known limitations

See `docs/LO4-limitations.md`: what the tests do not show, the assumptions behind the reliability figure, and what more testing would need.
