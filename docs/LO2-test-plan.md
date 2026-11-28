# LO2: Test plan

I wrote v1 of this plan before any code and revised it at each iteration. The change log at the
bottom records what changed and why. Each version matches a git tag, so the plan can be read next to
the code it described.

## Current version: v6 (final, tag `v1.0-submission`)

### Approach

Test-driven development: for each requirement I commit the failing test first, then the code that
makes it pass (in `git log`, `test:` commits followed by `feat:`/`fix:` commits).

Planned iterations:

| Iteration | Scope | Tests written first |
|---|---|---|
| 1 | Parser (FR-P1–P5) | Equivalence-partition and boundary tests per field |
| 2 | Matcher + simple search (FR-S1–S5) | Decision table for the day rule; worked examples for `next_run` |
| 3 | Time zones (FR-T) | DST scenario tests on real transition dates |
| 4 | Job store + scheduler (FR-J, FR-D) | Integration tests with a fake clock, a spy runner and an injected faulty database |
| 5 | CLI + HTTP API (FR-C, FR-A, SR, RR-2/3) | Subprocess and real-socket system tests |
| 6 *(added v2)* | Oracle-based testing of the search (FR-S3, QR-1) | Property-based tests and differential tests against the minute-stepping search, kept as a reference oracle |
| 7 *(added v2)* | Fast search (QR-2) | No new behaviour: the tests from iteration 6 must keep passing |
| 6 *(extended v3)* | Robustness (RR-1, RR-2) and scheduler sequences (FR-D2) | Fuzzing of parser and API; model-based stateful test of the scheduler |
| 8 *(added v3)* | Adequacy (QR-5), CI | Branch-coverage gate; CI on **Windows and Linux** *(mutation testing descoped in v6)* |

The first search will be the simplest correct one (step forward one minute at a time). It is
probably too slow for QR-2. I will measure it, and only optimise once there are tests that would
catch a mistake in the optimisation.

### Entry and exit criteria

- **Entry** (per iteration): the requirements in scope have IDs and at least one planned test.
- **Exit** (per iteration): all tests pass; ruff and mypy clean; no requirement in scope without a
  test (checked in `docs/traceability.md`).

### Tools

pytest (runner), pytest-cov (coverage), Hypothesis (generated inputs), croniter (second oracle),
ruff + mypy (static checks), GitHub Actions (CI). I wrote the test doubles by hand (`FakeClock`, spy
runner, faulty connection) instead of using generic mocks, so the same ones work in integration and
system tests.

### Out of scope for v1

Statistical reliability (QR-1), load testing (QR-4) and mutation testing (QR-5): planned for later
iterations once there is working code to measure. *(v2: QR-2 was brought forward; v6: mutation testing descoped, see change log.)*

### Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Misreading the day-of-month/day-of-week rule | High (well-known trap) | Decision-table tests copied from `man 5 crontab` |
| Off-by-one at field boundaries | High | Boundary value tests for every field |
| Infinite search for impossible dates | Medium | FR-S5 search horizon, explicit test for `0 0 30 2 *` |
| DST handling | Medium | Integration tests on real transition dates |

## Instrumentation (2.3)

What I use to observe the system. None of it changes behaviour when switched off.

| Instrument | What it observes | Serves | How it is switched on |
|---|---|---|---|
| API request log (`cronlens.api`, `src/cronlens/api.py`) | One `key=value` line per request: `method= path= status= ms=`, written in a `finally` block so it appears even after an error; unhandled exceptions also logged with stack trace | RR-2 (no 500, no dropped connection), QR-4 (per-request latency), SR-1 | Standard `logging`; `cronlens serve` configures INFO level. Silent in tests unless pytest shows captured logs |
| Scheduler log (`cronlens.scheduler`, `src/cronlens/scheduler.py`) | Per tick: `tick now= fired= failed= errors=`. Per job run: `job= scheduled_for= status= skipped=`. Errors: `tick aborted: cannot list jobs`, `job=… not run`, `job=… ran but status not saved` | FR-D1–D5 (what fired, what was skipped, record-before-run), RR-3 | As above (`cronlens serve`). The CLI's default runner also logs `RUN job= scheduled_for=` (`cronlens.jobs`) |
| `FakeClock` (`tests/doubles.py`) | Controls time: tests set or advance "now" | FR-D (catch-up, skipping), FR-T (DST dates), deterministic system tests | Injected through the clock parameter of the scheduler and `make_server` |
| `SpyRunner` | Records every `(job, scheduled_for)` executed; can be told to fail chosen jobs | FR-D1 (exactly once), FR-D4 (one failing job does not stop others), model-based scheduler test | Passed as the scheduler's runner |
| `FaultSwitch` + `FaultyConnection` | Injects `sqlite3.OperationalError` for SQL matching a pattern, optionally only N times; counts `failures` | RR-3 (503 then recovery), FR-D5 (no run if the claim fails) | `JobStore(..., connect=faulty_connect(switch))`; the `api` fixture in `tests/conftest.py` always wires it, tests set `switch.active` |
| Reference oracle (`tests/oracle.py`) | The minute-stepping search frozen at `v0.3-search` (+ BUG-1 fix); shares only `matches()` and `get_zone()` with product code | FR-S3, QR-1; made the QR-2 optimisation safe | Imported by property and differential tests; `tools/reliability.py` for the statistical run (10,000 cases vs `croniter`, 2,000 vs this oracle) |
| Hypothesis profiles (`tests/conftest.py`) | How many generated cases each property/fuzz test runs: dev 100, ci 400 | Plans test effort per context (RR-1, FR-S3) | `HYPOTHESIS_PROFILE` environment variable; CI sets `ci` |
| Coverage (pytest-cov, branch) | Statement and branch coverage across unit, integration+system and property/differential/fuzz stages (appended) | QR-5 (≥ 95% branch) | `--cov=cronlens --cov-branch`; gate `coverage report --fail-under=95`, which checks the combined statement + branch total, not branch alone (LO4 G3) |
| Benchmarks (`tools/bench.py`, `tools/bench_scheduler.py`, `tools/loadtest.py`) | Latency percentiles (median, p95/p99, max); the load test also counts errors and lost writes | QR-2, QR-3, QR-4 | Run by hand (JSON in `evidence/bench/`, `evidence/loadtest.json`); CI stage 6 with `tools/check_targets.py --margin 2` |
| CI runner log (`ci/run_pipeline.py`) | Per stage: command, duration, exit code, output tail, plus commit, branch and dirty files | Reproducibility of every claim in the evidence folder | `python ci/run_pipeline.py LABEL` writes `evidence/ci/LABEL.log`; mirrors `.github/workflows/ci.yml` |

## Evaluation of the plan and instrumentation (2.2, 2.4)

**What the plan got right**

- Keeping the minute-stepping search as an oracle (decided in v2, done in iteration 6) paid off at
  v5: I accepted the fast search because the unchanged property and differential tests still
  passed, not because it looked right.
- Windows in the CI matrix (planned in v3, added to `ci.yml` in v0.5, commit `cd01873`): BUG-2 and BUG-3 only appeared on Windows.
- Rule v3(d), "investigate flaky tests, do not re-run until green", found BUG-3 and, at the very end,
  BUG-10: the QR-4 test failed once in a local full-suite run, and repeating it
  failed 1 run in 6.

**What the plan got wrong**

- I set the QR-3 target (250 ms per tick over 1,000 jobs) without measuring a prototype. At v0.6 it
  was missed (p95 696 ms), and only profiling showed why (one SQL query per job, re-parsing every
  expression, an fsync per commit). I fixed it in `v0.7-qr3` (p95 33.3 ms), but a quick
  measurement in iteration 4 would have shown the problem much earlier.
- Plan v1 had no code-review step. Review found BUG-5 to BUG-9 only at v0.5, and static analysis
  found none of them. I should have planned a review per iteration from v1.
- I did not plan the fuzzing budget. At 400 examples the fuzzer hit BUG-6 in only one full CI-profile run (LO3 3.4).
- The v4–v5 plan was more than one person could finish; I cut it back in v6 (see change log).
- My BUG-3 fix treated one symptom, and BUG-4 followed. The plan had no "same cause elsewhere?"
  step until v4.

**Instrumentation gaps**

- No counters inside the search or the tick (candidates examined, queries per tick). I could only
  explain the QR-3 miss at v0.6 by profiling, not from the logs.
- No test asserts on the log output, so a change to the log format or a missing log line would go
  unnoticed. Logs are evidence for a human, not an oracle.
- The scheduler log gives counts per tick but no tick duration, so QR-3 is measured only by the
  benchmark, not in operation.

## Change log

| Version | Tag | Change | Reason |
|---|---|---|---|
| v1 | `v0.1-plan` | Initial plan | Written before any code |
| v2 | `v0.3-search` | Added iterations 6 and 7. The minute-stepping search is kept permanently as a **test oracle**, not thrown away. | `tools/bench.py` showed the simple search misses QR-2 by a wide margin (median 11 ms vs 0.5 ms; worst case 1.19 s vs 50 ms; `evidence/bench/v0.3-naive.json`). Optimising is risky (month/leap-year roll-over), so it is postponed until property-based and differential tests exist that would catch a wrong optimisation. |
| v3 | `v0.4-system` | (a) Every time comparison in tests and code must be done in UTC; added as a review rule. (b) Fuzzing of the API added to iteration 6. (c) CI must run on Windows as well as Linux (planned here; the Windows leg was added to `ci.yml` in v0.5, commit `cd01873`). (d) Flaky tests are investigated, never re-run until green. | (a) BUG-1, TD-1 and TD-2 all came from Python comparing same-zone datetimes by wall time. (b) BUG-2 showed that hand-picked inputs miss crash paths; only a payload with a `"` found it. (c) BUG-2 and BUG-3 only appear on Windows (file-path zone lookup; TCP reset on close), so a Linux-only pipeline would never have seen them. (d) BUG-3 first appeared as a one-off failure; reproducing it with larger bodies showed a real defect. |
| v4 | `v0.5-oracles` | Iteration 6 carried out: property-based tests (P1–P4 against the brute-force oracle), metamorphic tests (M1–M3), differential tests against croniter, fuzzing, and a stateful model-based scheduler test. Hypothesis profiles dev 100 / ci 400 / nightly 5,000 / mutation 150 (derandomised), so effort is planned per context. Risk-based code review of parser, scheduler and API added. New steps: after each fix, search for the same cause elsewhere; review before mutation testing. | Results: BUG-4 (fuzzing; API body reset, because the BUG-3 fix had treated a symptom); oracle defect ORC-1 in croniter; divergences D1 (restricted-field rule) and D3 (SPEC-1: FR-P2 ambiguity, day-of-week maximum 7); TD-3. Review found BUG-5 to BUG-9 and REV-4; static analysis found none of them. BUG-4 motivated the "same cause elsewhere?" step; the review findings showed review must come before mutation, or mutation effort is spent on code that is about to change. |
| v5 | `v0.6-fast` | Iteration 7 carried out: a field-skipping search replaced the minute loop. The minute loop is kept as the test oracle (`tests/oracle.py`). Instrumentation and evaluation sections added. | The optimisation was verified by the unchanged property and differential tests. Benchmark: naive (500 cases) median 11.08 ms, p99 742.7 ms, max 1,189 ms → fast (2,000 cases) median 0.011 ms, p99 0.126 ms, max 27.8 ms (QR-2 met). QR-3: tick over 1,000 jobs median 495.5 ms, p95 696 ms against a 250 ms target: **missed**. Each tick does one `next_run` per job plus one SQLite write per job; not fixed in this iteration (fixed in v6, see below). QR-4 met: 20 clients × 50 requests, 0 errors, 0 lost writes, p95 83.5 ms. |
| v6 | `v0.7-qr3` / `v1.0-submission` | Scope review against the time I had (about 40 hours for the whole coursework): the custom mutation tool (`tools/mutation.py`), the nightly CI job and the `nightly`/`mutation` Hypothesis profiles were removed; the reliability run was reduced to 10,000 cases against `croniter` plus 2,000 against the brute-force oracle; bootstrap confidence intervals were removed from the benchmark tools. QR-1 and QR-5 targets changed to match (LO1). QR-3 fixed. | The v4–v5 tooling did not fit the time I had. With 0 disagreements in 10,000 cases the rule of three still gives a failure rate < 3×10⁻⁴ per call at 95% confidence. QR-3: profiling showed a SQL query per job, re-parsing of every expression and an fsync per commit; fixed with one `GROUP BY` query, `lru_cache` on parsing, and SQLite WAL with `synchronous=NORMAL`. Tick over 1,000 jobs p95 696 ms → 33.3 ms: **met**. |
