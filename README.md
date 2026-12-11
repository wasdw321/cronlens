# cronlens: guide for the marker

cronlens works out when a cron schedule runs next, including time zones and clock changes. It has a job store, a scheduler that runs each job once, a command-line tool and a JSON web API. It needs Python 3.12 and only the standard library at run time (plus `tzdata` on Windows).

## Where the evidence is

|LO|Evidence|
|-|-|
|LO1|`docs/LO1-requirements.md`|
|LO2|`docs/LO2-test-plan.md`|
|LO3|`docs/LO3-results.md`, `docs/LO3-test-results.md`|
|LO4|`docs/LO4-limitations.md`, `evidence/`|
|LO5|`docs/LO5-review-and-ci.md`, `.github/workflows/ci.yml`, `ci/run\_pipeline.py`, `evidence/ci/`|
|Portfolio|`portfolio/`|

CI runs on GitHub Actions: https://github.com/wasdw321/cronlens/actions. During development I ran the same stages locally with `ci/run\_pipeline.py`; the workflow first ran on GitHub when I pushed the repository at the end.

Tests are in `tests/`. `git log --oneline --decorate` shows the history, and each stage has a tag:

|Tag|Stage|
|-|-|
|`v0.1-plan`|Requirements (LO1), test plan v1, project skeleton|
|`v0.2-parser`|Parser tests (FR-P1..P5), then the parser|
|`v0.3-search`|Day-rule decision table and `next\_run` tests, then the minute-stepping search; the benchmark shows it misses QR-2; test plan v2|
|`v0.4-system`|Time-zone, store and scheduler tests, then CLI and API tests, each before its code; BUG-1 to BUG-3; test plan v3|
|`v0.5-oracles`|Property-based, metamorphic, differential (croniter), fuzz and model-based tests; BUG-4 to BUG-7 from these tests and code review|
|`v0.6-fast`|Field-skipping search for QR-2; BUG-8 and BUG-9 (from the same code review) fixed|
|`v0.7-qr3`|Scheduler tick over 1,000 jobs brought within QR-3 (p95 696 ms to 33 ms)|
|`v1.0-submission`|Final state as submitted (includes the coverage fix and BUG-10, found by local test runs)|

## How to run

PowerShell:

```powershell
py -3.12 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -e ".\[dev]"
pytest
$env:HYPOTHESIS\_PROFILE = "ci"; pytest; Remove-Item Env:HYPOTHESIS\_PROFILE
python ci/run\_pipeline.py local
python tools/bench.py mylabel
python tools/reliability.py
python tools/loadtest.py
```

bash:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".\[dev]"
pytest
HYPOTHESIS\_PROFILE=ci pytest
python ci/run\_pipeline.py local
python tools/bench.py mylabel
python tools/reliability.py
python tools/loadtest.py
```

The `ci` profile runs 400 generated cases per test instead of 100. The pipeline script writes `evidence/ci/<label>.log`. The other tools write their results to `evidence/`.

To try the tool:

```bash
cronlens next "0 9 \* \* MON-FRI" --tz Europe/London -n 3
cronlens serve --db jobs.db
```

NOTE: AI disclosure - AI was used to help rephrase and correct the writing. Additionally I used it to help with some technical aspects when expanding the functionality. For testing it was only used to expand test coverage of the main tests that I myself wrote.

